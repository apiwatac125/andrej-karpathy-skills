"""แก้ผลรายตัว (ระดับ isolate) ตามกติกา CLSI ก่อนคำนวณ %S — M39 ข้อ 3.7: ต้องใช้ผลที่แก้แล้ว.

1. Inducible clindamycin resistance (iMLSB): เชื้อที่แลประบุว่า iMLSB/inducible (ในชื่อหรือโค้ดเชื้อ)
   -> Clindamycin = R
2. Methicillin-resistant staphylococci (M100 Appendix B3 NOTE 2): Staphylococcus ที่ Oxacillin หรือ
   Cefoxitin = R ถือว่าดื้อ beta-lactam อื่น (penicillins, BL/BLI, cephems ยกเว้น ceftaroline, carbapenems)
   -> ผล S/I ของยาเหล่านั้นเปลี่ยนเป็น R
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

CLASSES_PATH = Path(__file__).resolve().parent.parent / "reference" / "antibiotics.csv"
BETA_LACTAM_CLASSES = {"Penicillins", "Cephalosporins", "β-lactam/β-lactamase inhibitor", "Carbapenems"}
MR_DRUGS = ("Oxacillin", "Cefoxitin")
ICR_MARKERS = ("IMLS", "INDUCIBLE")
COLUMNS = ["rule", "n_isolates", "detail"]


def _beta_lactams(ab_cols) -> list[str]:
    df = pd.read_csv(CLASSES_PATH, dtype=str)
    names = set(df.loc[df["class"].isin(BETA_LACTAM_CLASSES), "standard_name"])
    return [c for c in ab_cols if c in names and c not in MR_DRUGS]


def methicillin_resistant(df: pd.DataFrame) -> pd.Series:
    """True = Oxacillin หรือ Cefoxitin เป็น R."""
    out = pd.Series(False, index=df.index)
    for c in MR_DRUGS:
        if c in df.columns:
            out |= df[c] == "R"
    return out


def apply(std: pd.DataFrame, ab_cols: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """คืน (std ที่แก้แล้ว, ตารางสรุปการแก้ สำหรับ dictionary_check.xlsx)."""
    out = std.copy()
    log = []

    if "Clindamycin" in out.columns:
        text = pd.Series("", index=out.index)
        for c in ("organism_raw", "organism_code"):
            if c in out.columns:
                text = text + " " + out[c].fillna("").astype(str).str.upper()
        icr = text.str.contains("|".join(ICR_MARKERS)) & out["Clindamycin"].isin(["S", "I"])
        out.loc[icr, "Clindamycin"] = "R"
        log.append({"rule": "iMLSB -> Clindamycin R", "n_isolates": int(icr.sum()),
                    "detail": "เชื้อที่ระบุ iMLSB/inducible ในชื่อหรือโค้ดเชื้อ (CLSI M39 ข้อ 3.7)"})

    # รวม "Coagulase Negative Staphylococci" ที่บางโค้ด (เช่น STPCNG) แปลงมาตรงๆ
    staph = out["organism"].astype(str).str.contains("Staphylococc")
    mrs = staph & methicillin_resistant(out)
    changed = pd.Series(False, index=out.index)
    for c in _beta_lactams(ab_cols):
        hit = mrs & out[c].isin(["S", "I"])
        out.loc[hit, c] = "R"
        changed |= hit
    log.append({"rule": "MRS -> beta-lactam R", "n_isolates": int(changed.sum()),
                "detail": "Staphylococcus ที่ Oxacillin/Cefoxitin = R: ผล S/I ของ beta-lactam อื่นเป็น R "
                          "(CLSI M100 Appendix B3 NOTE 2)"})
    return out, pd.DataFrame(log, columns=COLUMNS)
