"""Dictionary แบบ AMASS — แปลง "ชื่อในไฟล์ของผู้ใช้" -> "ชื่อที่โปรแกรมใช้".

ไฟล์ Excel 2 ไฟล์ในโฟลเดอร์ dictionaries/ (ทุก sheet: คอลัมน์ A = ชื่อของโปรแกรม ห้ามแก้,
คอลัมน์ B = ชื่อในไฟล์ของผู้ใช้ — ค่าหนึ่งมีได้หลายชื่อโดยเพิ่มแถว):

    dictionary_for_microbiology_data.xlsx
        variables   : ชื่อคอลัมน์ (hospital_number, specimen_collection_date, organismname, ...,
                      affiliated_hospital = โรงพยาบาลในสังกัด/หน่วยส่งตรวจ — ค่าใช้ตามที่อยู่ในไฟล์)
        antibiotics : ชื่อคอลัมน์ผลยา -> ชื่อยามาตรฐาน
        organisms   : ค่าชื่อ/โค้ดเชื้อ -> ชื่อเชื้อมาตรฐาน (no_growth / exclude = ตัดทิ้ง)
        specimens   : ค่าสิ่งส่งตรวจ -> กลุ่ม specimen
        wards       : จัดกลุ่ม ward (ไม่แปลงค่า — รายงานตาม ward ในไฟล์ได้เลย): A = ชื่อกลุ่ม/ประเภท
                      ที่ตั้งเอง, B = ward ในไฟล์ — ward หนึ่งอยู่ได้หลายกลุ่ม (เช่น ICU และ อายุรกรรม)
        sir_values  : ค่าผลยา -> S / I / R / NT
    dictionary_for_hospital_admission_data.xlsx
        variables   : hospital_number, date_of_admission, admission_number, date_of_discharge,
                      affiliated_hospital (ถ้ามี -> join ด้วย HN + ชื่อโรงพยาบาล)

การจับคู่ทั้งชื่อคอลัมน์และค่า ไม่สนตัวพิมพ์เล็ก-ใหญ่และช่องว่างซ้ำ/หัวท้าย.
ค่าที่ไม่มีใน dictionary ไม่ถูกทิ้งเงียบ ๆ — เก็บค่าดิบไว้ใน <field>_raw ให้ pipeline สรุปลง log.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import loader

DICT_DIR = Path(__file__).resolve().parent.parent / "dictionaries"
MICRO_PATH = DICT_DIR / "dictionary_for_microbiology_data.xlsx"
HOSPITAL_PATH = DICT_DIR / "dictionary_for_hospital_admission_data.xlsx"

# ชื่อตัวแปรใน dictionary -> ชื่อฟิลด์ภายในโปรแกรม
MICRO_VARIABLES = {
    "hospital_number": "hn",
    "specimen_collection_date": "collect_datetime",
    "organismname": "organism",
    "specimen_type": "specimen",
    "organism_code": "organism_code",
    "ward": "ward",
    "date_of_admission": "admit_datetime",
    "affiliated_hospital": "hospital",
}
MICRO_REQUIRED = ["hospital_number", "specimen_collection_date", "organismname"]

HOSPITAL_VARIABLES = {
    "hospital_number": "hn",
    "date_of_admission": "admit_datetime",
    "admission_number": "an",
    "date_of_discharge": "discharge_datetime",
    "affiliated_hospital": "hospital",
}
HOSPITAL_REQUIRED = ["hospital_number", "date_of_admission"]

DATE_FIELDS = ("collect_datetime", "admit_datetime", "discharge_datetime")
NO_GROWTH = "no_growth"   # ไม่ใช่เชื้อ (ไม่ขึ้นเชื้อ/normal flora)
EXCLUDE = "exclude"       # เป็นเชื้อแต่ไม่ใช้ทำ antibiogram (เชื้อรา/ยีสต์, ยังระบุเชื้อไม่ได้)
RESULT_VALUES = ("S", "I", "R", "NT")


class DictionaryError(ValueError):
    """ไฟล์ข้อมูลไม่มีคอลัมน์ที่จำเป็นตาม dictionary."""


def key(value) -> str:
    return " ".join(str(value).strip().upper().split())


def _blank(v) -> bool:
    return v is None or (not isinstance(v, str) and pd.isna(v)) or str(v).strip() == ""


def read_pairs(path: Path, sheet: str) -> list[tuple[str, str]]:
    """อ่าน sheet -> [(ชื่อของโปรแกรม, ชื่อของผู้ใช้)] ข้ามแถวที่คอลัมน์ใดว่าง (อ่านตามตำแหน่ง A/B)."""
    df = pd.read_excel(path, sheet_name=sheet, dtype=str, header=0)
    pairs = []
    for prog, local in zip(df.iloc[:, 0], df.iloc[:, 1]):
        if _blank(prog) or _blank(local):
            continue
        pairs.append((str(prog).strip(), str(local).strip()))
    return pairs


def _value_map(pairs) -> dict[str, str]:
    return {key(local): prog for prog, local in pairs}


def _resolve_columns(columns, pairs, variables: dict, required: list[str], what: str):
    """หา column จริงของแต่ละตัวแปร (ชื่อแรกที่พบในไฟล์) -> (rename {col: field}, ตาราง log)."""
    header = {key(c): c for c in columns}
    found: dict[str, str] = {}
    tried: dict[str, list[str]] = {}
    for prog, local in pairs:
        if prog not in variables:
            continue
        tried.setdefault(prog, []).append(local)
        if prog not in found and key(local) in header:
            found[prog] = header[key(local)]

    rows = []
    for prog in variables:
        req = "Required" if prog in required else "Optional"
        col = found.get(prog)
        status = "OK" if col else ("MISSING (required)" if prog in required else "not in data")
        rows.append({"variable": prog, "requirement": req,
                     "names_in_dictionary": ", ".join(tried.get(prog, [])) or "-",
                     "column_found": col or "-", "status": status})
    log = pd.DataFrame(rows)
    missing = [p for p in required if p not in found]
    if missing:
        raise DictionaryError(
            f"ไฟล์ {what} ไม่มีคอลัมน์ที่จำเป็น: {', '.join(missing)} — "
            f"แก้คอลัมน์ B ของ sheet 'variables' ใน dictionary ให้ตรงชื่อคอลัมน์ในไฟล์\n"
            + log.to_string(index=False))
    return {col: variables[prog] for prog, col in found.items()}, log


class MicroDictionary:
    def __init__(self, variables, antibiotics, organisms, specimens, wards, results):
        self.variables = variables          # [(program_var, local_col)]
        self.antibiotics = antibiotics      # [(program_drug, local_col)]
        self.organisms = _value_map(organisms)
        self.specimens = _value_map(specimens)
        self.ward_groups: dict[str, list[str]] = {}    # key(ward ในไฟล์) -> [กลุ่ม] (หลายกลุ่มได้)
        for group, ward in wards:
            groups = self.ward_groups.setdefault(key(ward), [])
            if group not in groups:
                groups.append(group)
        self.results = _value_map(results)
        bad = sorted({v for v in self.results.values() if v not in RESULT_VALUES})
        if bad:
            raise DictionaryError(f"sheet sir_values คอลัมน์ A ต้องเป็น S/I/R/NT เท่านั้น พบ: {bad}")

    @classmethod
    def load(cls, path: Path = MICRO_PATH) -> "MicroDictionary":
        return cls(*(read_pairs(path, s) for s in
                     ("variables", "antibiotics", "organisms", "specimens", "wards", "sir_values")))

    # ── ขั้นที่ 1: ชื่อคอลัมน์ ──────────────────────────────────────────────
    def apply_columns(self, raw: pd.DataFrame, dayfirst: bool = True):
        """เปลี่ยนชื่อคอลัมน์เป็นฟิลด์ของโปรแกรม (ค่ายังเป็นค่าดิบ) + รวมคอลัมน์ผลยา.

        คืน (std, ab_cols, log) — ab_cols = ชื่อยามาตรฐานที่พบในไฟล์ (เรียงตาม dictionary)
        ยาตัวเดียวมีหลายคอลัมน์ (เช่น export ต่างรุ่น) -> ใช้ค่าแรกที่ไม่ว่าง.
        """
        rename, var_log = _resolve_columns(raw.columns, self.variables, MICRO_VARIABLES,
                                           MICRO_REQUIRED, "microbiology")
        std = pd.DataFrame(index=raw.index)
        for col, field in rename.items():
            std[field] = raw[col]
        for field in MICRO_VARIABLES.values():
            if field not in std.columns:
                std[field] = pd.NA
        for field in DATE_FIELDS:
            if field in std.columns:
                std[field] = loader.parse_dates(std[field], dayfirst=dayfirst)

        header = {key(c): c for c in raw.columns}
        cols_of: dict[str, list[str]] = {}
        for drug, local in self.antibiotics:
            col = header.get(key(local))
            found = cols_of.setdefault(drug, [])
            if col is not None and col not in found:
                found.append(col)
        ab_cols, abx_log = [], []
        for drug, cols in cols_of.items():
            abx_log.append({"antibiotic": drug, "columns_found": ", ".join(cols) or "-"})
            if not cols:
                continue
            merged = raw[cols[0]].astype(object)
            for c in cols[1:]:
                merged = merged.where(~merged.map(_blank), raw[c].astype(object))
            std[drug] = merged
            ab_cols.append(drug)

        used = set(rename) | {c for cols in cols_of.values() for c in cols}
        unused = [{"column": c, "n_non_blank": int((~raw[c].map(_blank)).sum()),
                   "example_values": ", ".join(map(str, raw[c].dropna().astype(str).unique()[:5]))}
                  for c in raw.columns if c not in used]
        log = {"variables": var_log,
               "antibiotics": pd.DataFrame(abx_log, columns=["antibiotic", "columns_found"]),
               "unused_columns": pd.DataFrame(unused, columns=["column", "n_non_blank", "example_values"])}
        return std, ab_cols, log

    # ── ขั้นที่ 2: ค่า ─────────────────────────────────────────────────────
    def apply_values(self, std: pd.DataFrame, ab_cols: list[str]):
        """แปลงค่าเชื้อ/specimen/ผลยา ตาม dictionary.

        - เชื้อ/specimen ที่ไม่มีใน dictionary -> คงค่าดิบไว้ (ค่าดิบทุกแถวอยู่ใน <field>_raw)
        - ward / โรงพยาบาลในสังกัด -> ใช้ค่าในไฟล์ (ตัดช่องว่างซ้ำ/หัวท้าย); กลุ่ม ward ดู ward_table()
        - ผลยา -> "S" / "I" / "R" หรือว่าง (NT, ว่าง, ค่าที่ไม่รู้จัก) — คืนตารางค่าที่ไม่รู้จักด้วย
        """
        out = std.copy()
        for field, vmap in (("organism", self.organisms), ("specimen", self.specimens)):
            raw = out[field].astype(object).map(lambda v: None if _blank(v) else str(v).strip())
            mapped = raw.map(lambda v: None if v is None else vmap.get(key(v)))
            out[f"{field}_raw"] = raw
            out[f"{field}_matched"] = mapped.notna()
            out[field] = mapped.where(mapped.notna(), raw)
        for field in ("ward", "hospital"):
            if field in out.columns:
                out[field] = out[field].map(lambda v: None if _blank(v) else " ".join(str(v).split()))

        unknown = []
        for drug in ab_cols:
            vals = out[drug].astype(object)
            mapped = vals.map(lambda v: None if _blank(v) else self.results.get(key(v), "?"))
            bad = vals[mapped == "?"]
            for v, n in bad.astype(str).str.strip().value_counts().items():
                unknown.append({"antibiotic": drug, "value": v, "n_rows": int(n)})
            out[drug] = mapped.where(mapped.isin(["S", "I", "R"]), None)
        return out, pd.DataFrame(unknown, columns=["antibiotic", "value", "n_rows"])

    def ward_table(self, std: pd.DataFrame) -> pd.DataFrame:
        """ward ที่พบในข้อมูล x กลุ่มจาก sheet wards: 1 แถวต่อ (กลุ่ม, ward) — ward ที่ยังไม่มีกลุ่ม = กลุ่มว่าง."""
        vc = std["ward"].dropna().value_counts()
        rows = [(g, w, int(n)) for w, n in vc.items() for g in self.ward_groups.get(key(w), [None])]
        return pd.DataFrame(rows, columns=["ward_group", "ward", "n_rows"])


class HospitalDictionary:
    def __init__(self, variables):
        self.variables = variables

    @classmethod
    def load(cls, path: Path = HOSPITAL_PATH) -> "HospitalDictionary":
        return cls(read_pairs(path, "variables"))

    def apply_columns(self, raw: pd.DataFrame, dayfirst: bool = True):
        """คืน (his_std มีคอลัมน์ hn/admit_datetime/an/discharge_datetime/hospital, log)."""
        rename, log = _resolve_columns(raw.columns, self.variables, HOSPITAL_VARIABLES,
                                       HOSPITAL_REQUIRED, "hospital admission")
        out = pd.DataFrame(index=raw.index)
        for col, field in rename.items():
            out[field] = raw[col]
        for field in DATE_FIELDS:
            if field in out.columns:
                out[field] = loader.parse_dates(out[field], dayfirst=dayfirst)
        return out, log


def unmatched_values(std: pd.DataFrame, field: str) -> pd.DataFrame:
    """ค่าดิบของ field ที่ไม่มีใน dictionary พร้อมจำนวนแถว (เรียงมาก -> น้อย)."""
    raw_col, ok_col = f"{field}_raw", f"{field}_matched"
    if raw_col not in std.columns:
        return pd.DataFrame(columns=["value", "n_rows"])
    s = std.loc[~std[ok_col].astype(bool) & std[raw_col].notna(), raw_col]
    vc = s.value_counts()
    return pd.DataFrame({"value": vc.index.astype(str), "n_rows": vc.values.astype(int)})
