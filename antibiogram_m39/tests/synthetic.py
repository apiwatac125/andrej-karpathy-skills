"""ข้อมูลสังเคราะห์สำหรับเทสต์ (ยังไม่มีข้อมูลดิบจริง) — จำลอง "ระบบแลปใหม่" ที่ชื่อคอลัมน์/ค่า
ไม่เหมือน MLAB เลย เพื่อยืนยันว่าแค่แก้ dictionary ก็รันได้.

ไฟล์แลป (1 แถว = 1 isolate): Patient ID, Collect Date (ข้อความ วว/ดด/ปปปป พ.ศ.), Organism Name,
Sample, Location, ผลยาเป็นคอลัมน์ "MEM (Meropenem)", "Colistin", "AMP", "Cipro" (+ "Cipro_old" ซ้ำยาเดิม)
HN เป็นตัวเลข (การ join กับไฟล์ admission ใช้เฉพาะตัวเลขของ HN)
ค่าผล: "Sen" / "Int" / "Res" / "ND" (ไม่ได้ทำ)
ไฟล์ admission: PID, Admit Date, Discharge Date, AdmitNo
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook

MICRO_DICT = {
    "variables": [
        ("hospital_number", "Patient ID"),
        ("specimen_collection_date", "collect date"),      # ตัวพิมพ์ต่างจากไฟล์ก็ได้
        ("organismname", "Organism Name"),
        ("specimen_type", "Sample"),
        ("ward", "Location"),
    ],
    "antibiotics": [
        ("Meropenem", "MEM (Meropenem)"),
        ("Colistin", "Colistin"),
        ("Ampicillin", "AMP"),
        ("Ciprofloxacin", "Cipro"),
        ("Ciprofloxacin", "Cipro_old"),                     # ยาเดียวหลายคอลัมน์
        ("Vancomycin", "VAN"),                              # ไม่มีในไฟล์ -> ข้าม
    ],
    "organisms": [
        ("Escherichia coli", "E. coli"),
        ("Escherichia coli", "E.coli"),
        ("Klebsiella pneumoniae", "K. pneumoniae"),
        ("Serratia marcescens", "S. marcescens"),
        ("no_growth", "No growth"),
    ],
    "specimens": [
        ("Blood", "H/C"),
        ("Urine", "U/C"),
        ("Surveillance (screening)", "Rectal swab"),
    ],
    "wards": [
        ("ICU", "MICU"),
        ("Medicine", "Med 1"),
    ],
    "sir_values": [
        ("S", "Sen"), ("I", "Int"), ("R", "Res"), ("NT", "ND"),
    ],
}

HOSPITAL_DICT = {
    "variables": [
        ("hospital_number", "PID"),
        ("date_of_admission", "Admit Date"),
        ("admission_number", "AdmitNo"),
        ("date_of_discharge", "Discharge Date"),
    ],
}


def write_dictionary(path: Path, sheets: dict) -> Path:
    """เขียน dictionary แบบ AMASS (A = ของโปรแกรม, B = ของผู้ใช้)."""
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        ws.append(["Names used in program (do not change)", "Names used in your data file"])
        for r in rows:
            ws.append(list(r))
    wb.save(path)
    return path


def be(ts: pd.Timestamp) -> str:
    """วันที่ข้อความแบบไทย วว/ดด/ปปปป (พ.ศ.)."""
    return f"{ts.day:02d}/{ts.month:02d}/{ts.year + 543}"


def micro_data() -> pd.DataFrame:
    rows = []
    base = pd.Timestamp("2025-03-10")

    def add(pid, org, day, sample="H/C", ward="MICU", mem="Sen", col="ND", amp="ND",
            cip="", cip_old=""):
        rows.append({"Patient ID": pid, "Collect Date": be(base + pd.Timedelta(days=day)),
                     "Organism Name": org, "Sample": sample, "Location": ward,
                     "MEM (Meropenem)": mem, "Colistin": col, "AMP": amp,
                     "Cipro": cip, "Cipro_old": cip_old})

    # E. coli 40 ราย: MEM S 36 / I 2 / R 2 -> %S = 36/40 = 90 (I ไม่นับเป็น S)
    #   Colistin: I ทั้งหมด -> คิด %I เป็น susceptible = 100
    #   Cipro: ครึ่งแรกอยู่คอลัมน์ "Cipro", ครึ่งหลังอยู่ "Cipro_old" (รวมกันได้ 40)
    for i in range(40):
        mem = "Sen" if i < 36 else ("Int" if i < 38 else "Res")
        cip, cip_old = ("Sen", "") if i < 20 else ("", "Res")
        add(f"{1000 + i}", "E. coli" if i % 2 else "E.coli", day=i % 5, ward="MICU" if i < 20 else "Med 1",
            mem=mem, col="Int", cip=cip, cip_old=cip_old)
        # isolate ซ้ำของผู้ป่วยเดิม (หลังตัวแรก) ผลดื้อ -> ต้องถูก dedup ทิ้ง
        add(f"{1000 + i}", "E. coli", day=20, mem="Res", col="Res", cip="Res")
    # K. pneumoniae 35 ราย: Ampicillin = intrinsic R
    for i in range(35):
        add(f"{2000 + i}", "K. pneumoniae", day=3, sample="U/C", ward="Med 1", amp="Res", mem="Sen")
    # S. marcescens 5 ราย (<30) -> rollup เป็น Other Enterobacterales
    for i in range(5):
        add(f"{3000 + i}", "S. marcescens", day=1, mem="Sen")
    # surveillance (rectal swab) -> ตัดออก
    for i in range(10):
        add(f"{4000 + i}", "K. pneumoniae", day=1, sample="Rectal swab", mem="Res")
    # no growth -> ตัดออก
    add("5001", "No growth", day=1, mem="")
    # เชื้อที่ยังไม่อยู่ใน dictionary + ค่าผลแปลก ("??") -> ต้องโผล่ใน log
    add("6001", "Weird bug", day=1, mem="??", cip="Sen")
    return pd.DataFrame(rows)


def hospital_data() -> pd.DataFrame:
    """HN 1000–1019 (E. coli) admit ก่อนส่งตรวจ 5 วัน (-> HAI) · คนอื่นไม่มี admission (-> CAI)."""
    rows = []
    for i in range(20):
        rows.append({"PID": f"{1000 + i}", "Admit Date": "2025-03-01",
                     "Discharge Date": "2025-04-30", "AdmitNo": f"AN{i}"})
    rows.append({"PID": "2000", "Admit Date": "2025-03-01", "Discharge Date": "", "AdmitNo": ""})  # AN ว่าง
    return pd.DataFrame(rows)
