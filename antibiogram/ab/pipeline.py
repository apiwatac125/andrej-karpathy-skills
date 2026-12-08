"""Pipeline หลักของโปรแกรม — ใช้ร่วมกันทั้งหน้าจอ Streamlit และ CLI.

ลำดับ: map -> กรอง gram-stain -> กรองไม่มี AST -> normalize ชื่อเชื้อ ->
ตัด exclude (เชื้อรา/ยังระบุไม่ได้) -> รวมกลุ่ม (CoNS) -> ตัด surveillance -> แจ้งเตือนเชื้อ ->
แก้ผลรายตัวตาม CLSI (iMLSB, MRS) -> join HIS (CAI/HAI) ->
filter -> dedup -> rollup -> แถวย่อย (MRSA/MSSA, S. epidermidis) -> antibiogram.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import (alerts, antibiogram, classify, clean, corrections, dedup, dictionary, grouping,
               his_join, intrinsic, loader, mapping, mdr, rollup, specimen_group,
               subsets, suppress)


@dataclass
class Result:
    long_form: pd.DataFrame
    matrix: pd.DataFrame
    totals: dict
    drug_name: dict
    steps: dict = field(default_factory=dict)  # log จำนวนแถวแต่ละขั้น
    mdr: pd.DataFrame | None = None            # สรุป MDR type ต่อเชื้อ
    date_range: str = ""                       # ช่วงวันที่จริงของข้อมูลที่ใช้
    subsets: dict = field(default_factory=dict)  # แถวย่อย -> แถวหลัก (MRSA -> S. aureus ฯลฯ)


def date_range_str(df: pd.DataFrame, col: str = "collect_datetime") -> str:
    """คืนช่วงวันที่จริงจากข้อมูล เช่น '1 January 2026 – 30 June 2026'."""
    if col not in df.columns:
        return ""
    s = pd.to_datetime(df[col], errors="coerce").dropna()
    if s.empty:
        return ""
    lo, hi = s.min(), s.max()
    return f"{lo.day} {lo:%B %Y} – {hi.day} {hi:%B %Y}"


def notices(steps: dict) -> list[tuple[str, str]]:
    """ข้อความแจ้งเตือน/สรุปการแก้ผลจาก steps — [(ระดับ "info"/"warning", ข้อความ)] สำหรับหน้าจอ/CLI."""
    return alerts.messages(steps) + corrections.messages(steps)


def prepare(
    micro_df: pd.DataFrame,
    col_map: dict,
    ab_cols: list[str],
    conditions: dict,
    his_df: pd.DataFrame | None = None,
    his_hn_col: str | None = None,
    his_admit_col: str | None = None,
    his_an_col: str | None = None,
    his_discharge_col: str | None = None,
) -> tuple[pd.DataFrame, dict]:
    """map -> clean -> normalize -> group -> join HIS -> classify CAI/HAI.

    คืน (std_df ที่จำแนก origin แล้ว, steps) ก่อน filter/dedup — ใช้เติม filter บนหน้าจอ.
    """
    hai_days = int(conditions.get("classification", {}).get("hai_threshold_days", 2))
    missing_admit_as = conditions.get("classification", {}).get("missing_admit_as", "CAI")
    nt = conditions.get("susceptibility", {}).get("not_tested_values", ["", "NT", "NA", "N/A", "-"])
    steps = {"input": len(micro_df)}

    std = loader.apply_mapping(micro_df, col_map, ab_cols)

    _clean = conditions.get("cleaning", {})
    # กรอง Gram stain ด้วยตัวอักษร "." / ช่องว่าง เฉพาะคอลัมน์ "โค้ดเชื้อ" เท่านั้น
    # (ชื่อเชื้อมีช่องว่างเสมอ เช่น "Escherichia coli" -> ถ้ากรองที่ชื่อจะตัดทุกแถว)
    # ไม่ได้เลือกคอลัมน์โค้ด หรือเลือกคอลัมน์เดียวกับชื่อเชื้อที่เป็นชื่อจริง -> ตัดเฉพาะแถวเชื้อว่าง
    use_code = bool(col_map.get("organism_code"))
    if use_code and col_map.get("organism_code") == col_map.get("organism"):
        use_code = not clean.looks_like_names(std["organism_code"])
    std, _ = clean.filter_culture_rows(
        std,
        organism_field="organism_code" if use_code else "organism",
        exclude_substrings=tuple(_clean.get("drop_if_organism_contains", [".", " "])) if use_code else (),
        drop_blank=_clean.get("drop_if_organism_blank", True),
    )
    steps["after_culture_filter"] = len(std)

    std, _ = clean.filter_has_ast(std, ab_cols, not_tested_values=nt)
    steps["after_ast_filter"] = len(std)

    org_dict = dictionary.load_organism_dictionary()
    std["organism_raw"] = std["organism"]
    std["organism"] = std["organism"].map(lambda v: org_dict.normalize(v) if pd.notna(v) else v)
    # เชื้อที่ dictionary ตั้งเป็น exclude (เชื้อรา/ยีสต์, ยังระบุเชื้อไม่ได้) -> ตัดออก
    std = std[std["organism"] != dictionary.EXCLUDE]
    steps["after_exclude_filter"] = len(std)
    std = grouping.apply_groups(std, organism_field="organism")

    # จัดกลุ่มสิ่งส่งตรวจ: CSOURCE_A ดิบ -> กลุ่ม (config/specimens.csv) · ไม่มีใน dict = คงชื่อเดิม
    if "specimen" in std.columns:
        spg = specimen_group.load_specimen_groups()
        std["specimen"] = std["specimen"].map(lambda s: spg.group_of(s) or s if pd.notna(s) else s)
        # CLSI M39: ไม่รวม surveillance/screening culture (กลุ่มตั้งใน config/specimens.csv)
        excluded = set(_clean.get("exclude_specimen_groups", []))
        std = std[~std["specimen"].isin(excluded)]
        steps["after_surveillance_filter"] = len(std)

    steps.update(alerts.counts(std))   # เชื้อที่ต้องตรวจสอบ (config/organism_alerts.csv)
    # แก้ผลรายตัวตาม CLSI (iMLSB -> clindamycin R, MRS -> beta-lactam R) ก่อนคิด %S (M39 ข้อ 3.7)
    std, fixes = corrections.apply(std, ab_cols, conditions)
    steps.update(fixes)

    if his_df is not None and his_hn_col and his_admit_col:
        adm = his_df
        if his_an_col and his_an_col in his_df.columns:
            adm = his_df[his_df[his_an_col].notna() & (his_df[his_an_col].astype(str).str.strip() != "")]
        lookup = his_join.build_admit_lookup(adm, his_hn_col, his_admit_col,
                                             discharge_col=his_discharge_col)
        std = std.drop(columns=["admit_datetime"], errors="ignore")
        std = his_join.attach_admit(std, lookup)
        steps["admit_matched"] = int(std["admit_datetime"].notna().sum())

    std = classify.classify_infection_origin(std, hai_threshold_days=hai_days,
                                             missing_admit_as=missing_admit_as)
    return std, steps


def finalize(
    std: pd.DataFrame,
    ab_cols: list[str],
    conditions: dict,
    specimens: list | None = None,
    wards: list | None = None,
    origins: list | None = None,
    show_unreportable: bool = False,
    steps: dict | None = None,
) -> Result:
    """filter -> dedup -> rollup -> antibiogram."""
    min_iso = int(conditions.get("reporting", {}).get("min_isolates", 30))
    do_dedup = bool(conditions.get("deduplication", {}).get("enabled", True))
    scope = conditions.get("deduplication", {}).get("scope", ["hn", "organism"])
    steps = dict(steps or {})

    work = std
    if specimens is not None:
        work = work[work["specimen"].isin(specimens)]
    if wards is not None:
        work = work[work["ward"].isin(wards)]
    if origins is not None:
        work = work[work["infection_origin"].isin(origins)]
    work = work.copy()
    steps["after_filter"] = len(work)

    pre = work
    if do_dedup:
        work = dedup.first_isolate_per_patient(work, scope=scope)
    steps["after_dedup"] = len(work)

    work = rollup.apply_rollup(work, min_iso, organism_field="organism",
                               keep_groups=set(grouping.load_groups().values()))
    # แถวย่อย MRSA/MSSA, S. epidermidis/S. lugdunensis — first isolate ของชุดตัวเอง (M39 3.10.2)
    extra, parent_of = subsets.build(pre, work, min_iso, ab_cols, conditions,
                                     scope if do_dedup else None)
    calc = pd.concat([work, extra], ignore_index=True) if len(extra) else work

    abx = dictionary.load_antibiotic_dictionary()
    drug_name = {ab: abx.normalize(ab) for ab in ab_cols}
    long_form = antibiogram.compute_antibiogram(
        calc, ab_cols, conditions, organism_field="report_organism",
        intrinsic=intrinsic.load_intrinsic(), suppress=suppress.load_suppress().scoped(specimens),
        drug_name=drug_name,
    )
    matrix = antibiogram.to_matrix(long_form, show_unreportable=show_unreportable)
    totals = calc["report_organism"].value_counts().to_dict()

    # จำแนก MDR type ต่อ isolate แล้วสรุปต่อเชื้อ
    work_mdr = mdr.classify_mdr(work, drug_name, conditions, organism_field="organism")
    mdr_df = mdr.mdr_summary(work_mdr, report_field="report_organism")

    return Result(long_form, matrix, totals, drug_name, steps, mdr=mdr_df,
                  date_range=date_range_str(work), subsets=parent_of)


def run(micro_df, col_map, ab_cols, conditions, his_df=None, his_hn_col=None,
        his_admit_col=None, his_an_col=None, specimens=None, wards=None,
        origins=None, show_unreportable=False) -> Result:
    """prepare + finalize รวบเดียว (ใช้ใน CLI)."""
    std, steps = prepare(micro_df, col_map, ab_cols, conditions, his_df,
                         his_hn_col, his_admit_col, his_an_col)
    return finalize(std, ab_cols, conditions, specimens, wards, origins,
                    show_unreportable, steps)
