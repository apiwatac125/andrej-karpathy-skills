"""อ่านไฟล์ Excel และ normalize เข้าสู่ dataframe มาตรฐาน.

หมายเหตุ: รูปแบบวันที่/เวลา และค่าผล S/I/R จริง ขึ้นกับไฟล์ของผู้ใช้
เมื่อได้ไฟล์ตัวอย่างแล้วจะยืนยัน/ปรับ parsing ให้ตรงอีกครั้ง.
"""

from __future__ import annotations

import datetime as _dt
import numbers
import re

import pandas as pd

_ISO = re.compile(r"^\s*\d{4}-\d{1,2}-\d{1,2}")
_YEAR = re.compile(r"\d{4}")
BE_OFFSET = 543          # พ.ศ. - 543 = ค.ศ.
BE_MIN_YEAR = 2400       # ปีตั้งแต่ 2400 ขึ้นไปถือเป็น พ.ศ.


def read_excel(file, sheet_name: int | str = 0) -> pd.DataFrame:
    """อ่าน Excel เป็น dataframe (file = path หรือ uploaded file object)."""
    return pd.read_excel(file, sheet_name=sheet_name, dtype=object)


def read_dbf(file, encoding: str = "cp874") -> pd.DataFrame:
    """อ่านไฟล์ .DBF (ฐานข้อมูล dBASE ที่ MLAB export) เป็น dataframe.

    ต้องการแพ็กเกจ dbfread; ถ้าไม่มีจะแจ้งวิธีติดตั้ง.
    """
    try:
        from dbfread import DBF
    except ImportError as e:  # pragma: no cover
        raise ImportError("ต้องติดตั้งแพ็กเกจ dbfread ก่อน (pip install dbfread)") from e

    # DBF ต้องการ path จริง — ถ้าเป็น uploaded object ให้เขียนลงไฟล์ชั่วคราว
    path = getattr(file, "name", file)
    if hasattr(file, "read"):
        import tempfile
        if hasattr(file, "seek"):
            file.seek(0)
        tmp = tempfile.NamedTemporaryFile(suffix=".dbf", delete=False)
        tmp.write(file.read()); tmp.close()
        path = tmp.name
    # ignore_missing_memofile: DBF ที่มี memo field แต่ไม่มีไฟล์ .FPT/.DBT คู่กัน (เช่น range export
    # ที่ copy มาไฟล์เดียว) จะ error ถ้าไม่ตั้ง -> ข้ามช่อง memo แทนที่จะอ่านไฟล์ไม่ได้ทั้งไฟล์
    table = DBF(path, encoding=encoding, char_decode_errors="ignore",
                ignore_missing_memofile=True)
    return pd.DataFrame(iter(table))


def read_table(file, sheet_name: int | str = 0) -> pd.DataFrame:
    """อ่านไฟล์ตาราง รองรับ .xlsx/.xls, .csv และ .dbf (เดา encoding ไทยให้).

    file = path หรือ uploaded file object (มี .name).
    """
    name = str(getattr(file, "name", file)).lower()
    if name.endswith(".dbf"):
        return read_dbf(file)
    if name.endswith(".csv"):
        for enc in ("utf-8-sig", "utf-8", "cp874", "tis-620", "latin-1"):
            try:
                if hasattr(file, "seek"):
                    file.seek(0)
                return pd.read_csv(file, dtype=object, encoding=enc)
            except UnicodeDecodeError:
                continue
        if hasattr(file, "seek"):
            file.seek(0)
        return pd.read_csv(file, dtype=object, encoding="latin-1", encoding_errors="replace")
    return pd.read_excel(file, sheet_name=sheet_name, dtype=object)


def apply_mapping(
    df: pd.DataFrame,
    mapping: dict[str, str | None],
    antibiotic_columns: list[str],
) -> pd.DataFrame:
    """สร้าง dataframe มาตรฐาน: คอลัมน์ identity เปลี่ยนชื่อเป็นฟิลด์มาตรฐาน
    ตามด้วยคอลัมน์ผลยา (คงชื่อเดิม)."""
    out = pd.DataFrame(index=df.index)
    for field, source_col in mapping.items():
        if source_col and source_col in df.columns:
            out[field] = df[source_col]
        else:
            out[field] = pd.NA

    for col in antibiotic_columns:
        if col in df.columns:
            out[col] = df[col]

    # แปลงคอลัมน์วันที่เป็น datetime: ข้อความแบบ วัน/เดือน/ปี (ไทย) และปี พ.ศ.
    for dt_field in ("admit_datetime", "collect_datetime"):
        if dt_field in out.columns:
            out[dt_field] = parse_dates(out[dt_field])

    return out


def antibiotic_columns_from_std(df: pd.DataFrame) -> list[str]:
    """คืนรายชื่อคอลัมน์ผลยาใน dataframe มาตรฐาน (ที่ไม่ใช่ identity fields)."""
    from .mapping import IDENTITY_FIELDS

    return [c for c in df.columns if c not in IDENTITY_FIELDS]


def _parse_one(v, dayfirst: bool):
    """แปลงค่าวันที่ 1 ค่า -> Timestamp หรือ NaT."""
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return pd.NaT
    if isinstance(v, (_dt.date, _dt.datetime, pd.Timestamp)):
        if v.year >= BE_MIN_YEAR:
            try:
                v = v.replace(year=v.year - BE_OFFSET)
            except ValueError:              # 29 ก.พ. ที่ไม่มีจริงในปีที่แปลงแล้ว
                return pd.NaT
        return pd.Timestamp(v)
    if isinstance(v, numbers.Real):
        # Excel serial date (เซลล์วันที่ที่ไม่ได้จัด format)
        return pd.Timestamp("1899-12-30") + pd.Timedelta(days=float(v)) if 20000 < v < 80000 else pd.NaT
    s = str(v).strip()
    if not s:
        return pd.NaT
    m = _YEAR.search(s)
    if m and int(m.group()) >= BE_MIN_YEAR:
        s = s[:m.start()] + str(int(m.group()) - BE_OFFSET) + s[m.end():]
    # ISO (ปี-เดือน-วัน) ห้ามใช้ dayfirst ไม่งั้น 2025-03-05 กลายเป็น 3 พ.ค.
    return pd.to_datetime(s, dayfirst=dayfirst and not _ISO.match(s), errors="coerce")


def parse_dates(series: pd.Series, dayfirst: bool = True) -> pd.Series:
    """แปลงคอลัมน์วันที่ที่มีหลายรูปแบบปนกัน -> datetime64.

    รองรับ: datetime/date จาก Excel/DBF, ข้อความ วัน/เดือน/ปี (dayfirst) หรือ ปี-เดือน-วัน,
    ปี พ.ศ. (แปลงเป็น ค.ศ. อัตโนมัติ), Excel serial number. ค่าที่อ่านไม่ได้ -> NaT.
    (เดิมใช้ pd.to_datetime ตรง ๆ ซึ่งอ่าน "05/03/2025" เป็น 3 พ.ค.)
    """
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    obj = series.astype(object)
    # วันที่ซ้ำกันมาก -> แปลงเฉพาะค่าที่ไม่ซ้ำ แล้ว map กลับ
    uniq = {v: _parse_one(v, dayfirst) for v in obj.dropna().unique()}
    return pd.to_datetime(obj.map(uniq), errors="coerce")
