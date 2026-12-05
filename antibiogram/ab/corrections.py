"""แก้ผลรายตัว (ระดับ isolate) ตามกติกา CLSI ก่อนคำนวณ %S — M39 ข้อ 3.7: ต้องใช้ผลที่แก้แล้ว.

1. Inducible clindamycin resistance (iMLSB): เชื้อที่แลประบุว่า iMLSB/inducible ในชื่อเชื้อดิบหรือโค้ดเชื้อ
   เช่น "Staphylococcus aureus (iMLSB resistant strain)" -> Clindamycin = R
2. Methicillin-resistant staphylococci (M100 Appendix B3 NOTE 2): Staphylococcus ที่ Oxacillin หรือ
   Cefoxitin = R ถือว่าดื้อ beta-lactam อื่น (penicillins, BL/BLI, cephems, carbapenems) -> ผล S/I เป็น R
3. เตือน: Staphylococcus / S. pneumoniae / beta-hemolytic streptococci ที่ Erythromycin R แต่ Clindamycin S
   -> ต้องยืนยันว่าแลปทำ D-test และส่งผลที่แก้แล้ว

คอลัมน์ผลยาเป็นโค้ดดิบ (เช่น OX, DA) และค่าผลเป็นค่าดิบ (เช่น S, N, $) — แปลงด้วย
config/antibiotics.csv และ conditions.yaml (susceptibility) แบบเดียวกับตอนคิด %S.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import dictionary
from .rollup import load_rollup_groups

CLASSES_PATH = Path(__file__).resolve().parent.parent / "config" / "antibiotic_classes.csv"
BETA_LACTAM_CLASSES = {"Penicillin", "Cephalosporins", "β-lactam/β-lactamase inhibitor", "Carbapenem"}
MR_DRUGS = ("Oxacillin", "Cefoxitin")
ICR_MARKERS = ("IMLS", "INDUCIBLE")
CLINDA_CHECK_GROUPS = ("Beta-hemolytic Streptococci",)   # กลุ่มใน config/rollup_groups.csv


def _norm(v) -> str:
    return str(v).strip().upper()


def _value_sets(conditions: dict) -> dict[str, set[str]]:
    susc = conditions.get("susceptibility", {})
    return {k: {_norm(x) for x in susc.get(f"{name}_values", [])}
            for k, name in (("S", "susceptible"), ("I", "intermediate"), ("R", "resistant"))}


def _is(series: pd.Series, values: set[str]) -> pd.Series:
    return series.map(lambda v: pd.notna(v) and _norm(v) in values).astype(bool)


def _is_staph(organism: pd.Series) -> pd.Series:
    # รวม "Coagulase Negative Staphylococci" ที่บางโค้ด (เช่น STPCNG) แปลงมาตรงๆ
    return organism.astype(str).str.contains("Staphylococc")


def drug_columns(df: pd.DataFrame, ab_cols: list[str], names) -> list[str]:
    """คอลัมน์ผลยา (โค้ดดิบ) ที่มีใน df และชื่อมาตรฐานอยู่ใน names."""
    abx = dictionary.load_antibiotic_dictionary()
    return [c for c in ab_cols if c in df.columns and abx.normalize(c) in set(names)]


def methicillin_status(df: pd.DataFrame, ab_cols: list[str], conditions: dict):
    """คืน (mr, tested): mr = Oxacillin หรือ Cefoxitin เป็น R · tested = มีผลอย่างน้อยหนึ่งตัว."""
    sets = _value_sets(conditions)
    mr = pd.Series(False, index=df.index)
    tested = pd.Series(False, index=df.index)
    for c in drug_columns(df, ab_cols, MR_DRUGS):
        mr |= _is(df[c], sets["R"])
        tested |= _is(df[c], sets["S"] | sets["I"] | sets["R"])
    return mr, tested


def apply(std: pd.DataFrame, ab_cols: list[str], conditions: dict) -> tuple[pd.DataFrame, dict]:
    """คืน (std ที่แก้แล้ว, จำนวน isolate ที่แก้/ที่ต้องเตือน — ใส่ใน steps)."""
    sets = _value_sets(conditions)
    s_or_i = sets["S"] | sets["I"]
    r_value = str((conditions.get("susceptibility", {}).get("resistant_values") or ["R"])[0])
    out = std.copy()
    counts = {}

    text = pd.Series("", index=out.index)
    for c in ("organism_raw", "organism_code"):
        if c in out.columns:
            text = text + " " + out[c].fillna("").astype(str).str.upper()
    icr = text.str.contains("|".join(ICR_MARKERS))
    changed = pd.Series(False, index=out.index)
    for c in drug_columns(out, ab_cols, ("Clindamycin",)):
        hit = icr & _is(out[c], s_or_i)
        out.loc[hit, c] = r_value
        changed |= hit
    counts["corrected_clindamycin_iMLSB"] = int(changed.sum())

    classes = pd.read_csv(CLASSES_PATH, dtype=str)
    beta = set(classes.loc[classes["class"].isin(BETA_LACTAM_CLASSES), "standard_name"]) - set(MR_DRUGS)
    mrs = _is_staph(out["organism"]) & methicillin_status(out, ab_cols, conditions)[0]
    changed = pd.Series(False, index=out.index)
    for c in drug_columns(out, ab_cols, beta):
        hit = mrs & _is(out[c], s_or_i)
        out.loc[hit, c] = r_value
        changed |= hit
    counts["corrected_beta_lactam_MRS"] = int(changed.sum())

    # เตือน Ery R / Clinda S (หลังแก้ iMLSB แล้ว)
    org = out["organism"].astype(str)
    groups = load_rollup_groups()
    target = (_is_staph(org) | (org == "Streptococcus pneumoniae")
              | org.map(lambda o: groups.get(o) in CLINDA_CHECK_GROUPS))
    ery_r = pd.Series(False, index=out.index)
    for c in drug_columns(out, ab_cols, ("Erythromycin",)):
        ery_r |= _is(out[c], sets["R"])
    da_s = pd.Series(False, index=out.index)
    for c in drug_columns(out, ab_cols, ("Clindamycin",)):
        da_s |= _is(out[c], sets["S"])
    counts["warn_ery_R_clinda_S"] = int((target & ery_r & da_s).sum())
    return out, counts


def messages(steps: dict) -> list[tuple[str, str]]:
    """ข้อความสรุปการแก้ผล/คำเตือนสำหรับหน้าจอและ CLI — [(ระดับ "info"/"warning", ข้อความ)]."""
    out = []
    if steps.get("corrected_clindamycin_iMLSB"):
        out.append(("info", f"แก้ Clindamycin เป็น R ในเชื้อ iMLSB {steps['corrected_clindamycin_iMLSB']:,} isolate "
                            "(CLSI M39 ข้อ 3.7)"))
    if steps.get("corrected_beta_lactam_MRS"):
        out.append(("info", f"แก้ beta-lactam เป็น R ใน Staphylococcus ที่ดื้อ Oxacillin/Cefoxitin "
                            f"{steps['corrected_beta_lactam_MRS']:,} isolate (CLSI M100 Appendix B3)"))
    if steps.get("warn_ery_R_clinda_S"):
        out.append(("warning", f"Erythromycin R / Clindamycin S {steps['warn_ery_R_clinda_S']:,} isolate: "
                               "ต้องทำ D-test (inducible clindamycin resistance) — ถ้าผลบวก clindamycin ต้องเป็น R "
                               "(CLSI M39 ข้อ 3.7) ตรวจว่าไฟล์จากแลปเป็นผลที่แก้แล้ว"))
    return out
