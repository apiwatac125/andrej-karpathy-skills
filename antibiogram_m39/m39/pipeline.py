"""Pipeline หลักของโปรแกรม.

ลำดับ: dictionary (ชื่อคอลัมน์) -> กรอง gram-stain -> dictionary (ค่าเชื้อ/specimen/ward/ผลยา) ->
ตัด no_growth / exclude / surveillance / ไม่มี AST -> แจ้งเตือนเชื้อ -> รวมกลุ่ม (CoNS) ->
join HIS (CAI/HAI) ->
filter -> dedup -> rollup -> antibiogram.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import (alerts, antibiogram, classify, clean, corrections, dedup, dictionary, grouping,
               his_join, intrinsic, mdr, rollup, subsets, suppress)


@dataclass
class Result:
    long_form: pd.DataFrame
    matrix: pd.DataFrame
    totals: dict
    drug_name: dict
    steps: dict = field(default_factory=dict)  # log จำนวนแถวแต่ละขั้น
    mdr: pd.DataFrame | None = None            # สรุป MDR type ต่อเชื้อ
    date_range: str = ""                       # ช่วงวันที่จริงของข้อมูลที่ใช้
    subsets: dict = field(default_factory=dict)  # แถวย่อย -> แถวหลัก (เช่น MRSA -> S. aureus)


def date_range_str(df: pd.DataFrame, col: str = "collect_datetime") -> str:
    """คืนช่วงวันที่จริงจากข้อมูล เช่น '1 January 2026 – 30 June 2026'."""
    if col not in df.columns:
        return ""
    s = pd.to_datetime(df[col], errors="coerce").dropna()
    if s.empty:
        return ""
    lo, hi = s.min(), s.max()
    return f"{lo.day} {lo:%B %Y} – {hi.day} {hi:%B %Y}"


@dataclass
class Source:
    """ไฟล์ข้อมูล 1 ไฟล์ — หลายไฟล์ (หลายช่วงเวลา / หลายโรงพยาบาล) รวมกันหลังแปลงชื่อคอลัมน์ทีละไฟล์."""
    name: str                     # ชื่อที่แสดง (path ใต้ data/)
    df: pd.DataFrame
    hospital: str | None = None   # ชื่อโฟลเดอร์ย่อย = ชื่อโรงพยาบาล (ใช้เมื่อแถวนั้นไม่มีชื่อโรงพยาบาล)


def _sources(data) -> list[Source]:
    return [Source("", data)] if isinstance(data, pd.DataFrame) else list(data)


def _apply_each(sources: list[Source], apply) -> list[tuple]:
    """แปลงชื่อคอลัมน์ทีละไฟล์ (แต่ละไฟล์ตั้งชื่อคอลัมน์ต่างกันได้) -> [(source, std, *ส่วนที่เหลือ)].

    ต้องทำก่อนรวมไฟล์: ตัวแปร 1 ตัวใช้คอลัมน์เดียว ถ้ารวมก่อน แถวของไฟล์ที่ใช้อีกชื่อจะว่าง.
    """
    out = []
    for s in sources:
        try:
            std, *rest = apply(s.df)
        except dictionary.DictionaryError as e:
            raise dictionary.DictionaryError(f"{s.name}: {e}" if s.name else str(e)) from None
        if s.hospital:
            old = std["hospital"] if "hospital" in std.columns else pd.Series(None, index=std.index, dtype=object)
            std["hospital"] = old.map(lambda v: s.hospital if dictionary._blank(v) else v)
        out.append((s, std, *rest))
    return out


def _tables(parts: list[tuple[str, pd.DataFrame]]) -> pd.DataFrame:
    """ตาราง log ของแต่ละไฟล์ -> ตารางเดียว (หลายไฟล์: เพิ่มคอลัมน์ file นำหน้า)."""
    if len(parts) == 1:
        return parts[0][1]
    return pd.concat([t.assign(file=name)[["file", *t.columns]] for name, t in parts], ignore_index=True)


def _warn(log: dict, raw_values: str, n_rows: int, message: str) -> None:
    """เพิ่มแถวแจ้งเตือนเรื่องไฟล์ admission ต่อท้าย log["warnings"] (sheet warnings)."""
    row = pd.DataFrame([["ไฟล์ admission", n_rows, raw_values, message]], columns=alerts.COLUMNS)
    log["warnings"] = pd.concat([w for w in (log["warnings"], row) if not w.empty], ignore_index=True)


def prepare(
    micro_df: pd.DataFrame | list[Source],
    settings: dict,
    micro_dict: dictionary.MicroDictionary | None = None,
    his_df: pd.DataFrame | list[Source] | None = None,
    his_dict: dictionary.HospitalDictionary | None = None,
):
    """ข้อมูลดิบ -> std (ฟิลด์ของโปรแกรม, จำแนก CAI/HAI แล้ว) ก่อน filter/dedup.

    micro_df / his_df = DataFrame เดียว หรือ list ของ Source (หลายไฟล์ -> รวมกัน)
    คืน (std, ab_cols, steps, log) — log = ตารางสำหรับ dictionary_check.xlsx
    (ไฟล์ที่อ่าน, คอลัมน์ที่พบ/ไม่พบ, ค่าที่ยังไม่มีใน dictionary, คอลัมน์ที่ไม่ได้ใช้).
    """
    micro_dict = micro_dict or dictionary.MicroDictionary.load()
    dayfirst = bool(settings.get("input", {}).get("dayfirst", True))
    _clean = settings.get("cleaning", {})
    hai_days = int(settings.get("classification", {}).get("hai_threshold_days", 2))
    missing_admit_as = settings.get("classification", {}).get("missing_admit_as", "CAI")
    micro_src = _sources(micro_df)
    his_src = _sources(his_df) if his_df is not None else []
    steps = {"input": sum(len(s.df) for s in micro_src)}

    parts = _apply_each(micro_src, lambda df: micro_dict.apply_columns(df, dayfirst=dayfirst))
    std = pd.concat([p[1] for p in parts], ignore_index=True)
    found = {d for p in parts for d in p[2]}
    ab_cols = [d for d in dict.fromkeys(d for d, _ in micro_dict.antibiotics) if d in found]
    log = {k: _tables([(p[0].name, p[3][k]) for p in parts]) for k in parts[0][3]}
    log["files"] = pd.DataFrame(
        [(s.name, kind, s.hospital or "", len(s.df))
         for kind, src in (("แลป", micro_src), ("admission", his_src)) for s in src],
        columns=["file", "data", "hospital_from_folder", "n_rows"])

    # Gram stain/smear: ใช้โค้ดเชื้อ (ค่าที่มี "." / ช่องว่าง) — ชื่อเชื้อมีช่องว่างอยู่แล้ว
    # จึงใช้กติกาตัวอักษรได้เฉพาะเมื่อ map organism_code ไว้ ไม่งั้นตัดเฉพาะแถวเชื้อว่าง
    has_code = bool(std["organism_code"].notna().any())
    std, _ = clean.filter_culture_rows(
        std,
        organism_field="organism_code" if has_code else "organism",
        exclude_substrings=tuple(_clean.get("drop_if_organism_contains", [".", " "])) if has_code else (),
        drop_blank=_clean.get("drop_if_organism_blank", True),
    )
    steps["after_culture_filter"] = len(std)

    std, bad_results = micro_dict.apply_values(std, ab_cols)
    std = std[std["organism"] != dictionary.NO_GROWTH]
    steps["after_no_growth_filter"] = len(std)

    # เชื้อที่ dictionary ตั้งเป็น exclude (เชื้อรา/ยังระบุไม่ได้) -> ตัดออก, สรุปค่าดิบลง log
    is_excl = std["organism"] == dictionary.EXCLUDE
    vc = std.loc[is_excl, "organism_raw"].value_counts()
    log["excluded_organisms"] = pd.DataFrame({"value": vc.index.astype(str), "n_rows": vc.values.astype(int)})
    std = std[~is_excl]
    steps["after_exclude_filter"] = len(std)

    excluded = set(_clean.get("exclude_specimen_groups", []))
    std = std[~std["specimen"].isin(excluded)]
    steps["after_surveillance_filter"] = len(std)

    std, _ = clean.filter_has_ast(std, ab_cols)
    steps["after_ast_filter"] = len(std)

    # ค่าที่ยังไม่มีใน dictionary (นับจากแถวที่ใช้วิเคราะห์จริง)
    log["unmatched_organisms"] = dictionary.unmatched_values(std, "organism")
    log["unmatched_specimens"] = dictionary.unmatched_values(std, "specimen")
    log["unmatched_wards"] = dictionary.unmatched_values(std, "ward")
    log["unmatched_results"] = bad_results
    # แก้ผลรายตัวตาม CLSI (iMLSB -> clindamycin R, MRS -> beta-lactam R) แล้วค่อยเตือน
    std, log["corrections"] = corrections.apply(std, ab_cols)
    warns = [w for w in (alerts.check(std), alerts.clindamycin_check(std)) if not w.empty]
    log["warnings"] = pd.concat(warns, ignore_index=True) if warns else pd.DataFrame(columns=alerts.COLUMNS)

    std = grouping.apply_groups(std, organism_field="organism")

    if his_src:
        his_dict = his_dict or dictionary.HospitalDictionary.load()
        parts = _apply_each(his_src, lambda df: his_dict.apply_columns(df, dayfirst=dayfirst))
        his = pd.concat([p[1] for p in parts], ignore_index=True)
        log["hospital_variables"] = _tables([(p[0].name, p[2]) for p in parts])
        if "an" in his.columns:   # AN ว่าง = ไม่ใช่ admission
            his = his[his["an"].notna() & (his["an"].astype(str).str.strip() != "")]
        # HN ซ้ำกันข้ามโรงพยาบาลได้ -> ใช้ HN + ชื่อโรงพยาบาล เมื่อทั้ง 2 ไฟล์มีโรงพยาบาล
        lab_n = std["hospital"].nunique()
        his_n = his["hospital"].nunique() if "hospital" in his.columns else 0
        lookup = his_join.build_admit_lookup(
            his, "hn", "admit_datetime", admit_format=None,
            discharge_col="discharge_datetime" if "discharge_datetime" in his.columns else None,
            hospital_col="hospital" if lab_n and his_n else None)
        std = his_join.attach_admit(std.drop(columns=["admit_datetime"]), lookup)
        steps["admit_matched"] = int(std["admit_datetime"].notna().sum())
        if (lab_n > 1 and not his_n) or (his_n > 1 and not lab_n):
            have, lack, dict_file = (
                ("ไฟล์แลป", "ไฟล์ admission", "dictionary_for_hospital_admission_data.xlsx") if lab_n
                else ("ไฟล์ admission", "ไฟล์แลป", "dictionary_for_microbiology_data.xlsx"))
            _warn(log, f"{lack} ไม่มีคอลัมน์ affiliated_hospital", len(std),
                  f"{have} มีหลายโรงพยาบาล แต่{lack} ไม่มีชื่อโรงพยาบาล จึงจับคู่วัน admit ด้วย HN "
                  "อย่างเดียว — HN ที่ซ้ำกันข้ามโรงพยาบาลอาจทำให้ CAI/HAI ผิด: ใส่ชื่อคอลัมน์ที่ "
                  f"{dict_file} sheet variables แถว affiliated_hospital")
        elif "hosp_norm" in lookup.columns:
            # ช่องว่างก็ต้องตรวจ: แถวแลปที่ไม่มีชื่อ จับคู่ได้แค่แถว admission ที่ไม่มีชื่อเหมือนกัน
            lab_key = std["hospital"].map(his_join.norm_hospital)
            unknown = std["hospital"].fillna("(ว่าง)")[~lab_key.isin(set(lookup["hosp_norm"]))]
            if len(unknown):
                _warn(log, ", ".join(sorted(unknown.unique())), len(unknown),
                      "ชื่อโรงพยาบาลนี้ไม่พบในไฟล์ admission — แถวเหล่านี้ไม่มีวัน admit "
                      f"(นับเป็น {missing_admit_as}): ตรวจว่าทั้ง 2 ไฟล์กรอกชื่อโรงพยาบาลครบและสะกดตรงกัน")

    std = classify.classify_infection_origin(std, hai_threshold_days=hai_days,
                                             missing_admit_as=missing_admit_as)
    log["steps"] = pd.DataFrame(list(steps.items()), columns=["step", "rows"])
    return std, ab_cols, steps, log


def finalize(
    std: pd.DataFrame,
    ab_cols: list[str],
    conditions: dict,
    specimens: list | None = None,
    wards: list | None = None,
    origins: list | None = None,
    show_unreportable: bool = False,
    steps: dict | None = None,
    hospitals: list | None = None,
) -> Result:
    """filter -> dedup -> rollup -> antibiogram."""
    min_iso = int(conditions.get("reporting", {}).get("min_isolates", 30))
    do_dedup = bool(conditions.get("deduplication", {}).get("enabled", True))
    scope = list(conditions.get("deduplication", {}).get("scope", ["hn", "organism"]))
    # HN เป็นเลขของแต่ละโรงพยาบาล -> ข้อมูลหลายโรงพยาบาลต้องนับผู้ป่วยแยกตามโรงพยาบาล
    if "hospital" in std.columns and std["hospital"].notna().any() and "hospital" not in scope:
        scope.append("hospital")
    steps = dict(steps or {})

    work = std
    if specimens is not None:
        work = work[work["specimen"].isin(specimens)]
    if wards is not None:
        work = work[work["ward"].isin(wards)]
    if origins is not None:
        work = work[work["infection_origin"].isin(origins)]
    if hospitals is not None:
        work = work[work["hospital"].isin(hospitals)]
    work = work.copy()
    steps["after_filter"] = len(work)

    pre = work
    if do_dedup:
        work = dedup.first_isolate_per_patient(work, scope=scope)
    steps["after_dedup"] = len(work)

    work = rollup.apply_rollup(work, min_iso, organism_field="organism",
                               keep_groups=set(grouping.load_groups().values()))
    # แถวย่อย MRSA/MSSA, S. epidermidis/S. lugdunensis — first isolate ของชุดตัวเอง (M39 3.10.2)
    extra, parent_of = subsets.build(pre, work, min_iso, scope if do_dedup else None)
    calc = pd.concat([work, extra], ignore_index=True) if len(extra) else work

    drug_name = {ab: ab for ab in ab_cols}   # คอลัมน์ผลยาเป็นชื่อมาตรฐานแล้ว (dictionary)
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


def run(micro_df, settings, micro_dict=None, his_df=None, his_dict=None,
        specimens=None, wards=None, origins=None, show_unreportable=False) -> Result:
    """prepare + finalize รวบเดียว."""
    std, ab_cols, steps, _ = prepare(micro_df, settings, micro_dict, his_df, his_dict)
    return finalize(std, ab_cols, settings, specimens, wards, origins,
                    show_unreportable, steps)
