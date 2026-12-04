"""เทสต์ชุดแก้ไข A1-A6.

- A1 เลือกคอลัมน์ "โค้ดเชื้อ" เป็นคอลัมน์ชื่อเชื้อเดียวกัน -> ไม่ตัดทุกแถวทิ้ง (ชื่อเชื้อมีช่องว่าง)
- A2 %S ปัดครึ่งขึ้น (1/8 = 12.5% -> 13 ไม่ใช่ 12)
- A3 วันที่ไทย วัน/เดือน/ปี และปี พ.ศ. อ่านถูก (05/03/2568 = 5 มี.ค. 2025)
- A4 ยาที่ไม่มีใน antibiotic_classes ยังแสดงในตาราง publish (กลุ่ม "Other")
- A5 ชื่อกลุ่มยา Cephalosporins สะกดถูก
- A6 specimen กลุ่ม "Surveillance (screening)" ถูกตัดออกก่อนคำนวณ (CLSI M39)
"""
import io
import json
import sys
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ab import antibiogram, config as cfg, export, loader, pipeline, specimen_group  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
PROF = json.loads((HERE / "config" / "mlab_profile.json").read_text(encoding="utf-8"))


def _rows(n, start=0, org="Escherichia coli", code="ECO", specimen="Hemoculture-Blood",
          date="05/03/2568", **ab):
    return [{"HN": f"{start + i:07d}", "CORGANISM": org, "ORGANISM": code, "CSOURCE_A": specimen,
             "CWARD": "OPD", "SPCDATE": date, **ab} for i in range(n)]


def test_a1_same_column_for_code_and_name():
    conds = cfg.load_conditions()
    df = pd.DataFrame(_rows(5, MEM="S") + _rows(2, 100, org="Gram negative bacilli", code=".GNB", MEM="S"))
    # แยกคอลัมน์โค้ด: แถว Gram stain (.GNB) ถูกตัด
    std, _ = pipeline.prepare(df, PROF["col_map"], ["MEM"], conds)
    assert len(std) == 5
    # ใช้คอลัมน์ชื่อเชื้อเป็นโค้ดด้วย: เดิมตัดทุกแถว (เพราะ "Escherichia coli" มีช่องว่าง)
    col_map = dict(PROF["col_map"], organism_code="CORGANISM")
    std, _ = pipeline.prepare(df, col_map, ["MEM"], conds)
    assert (std["organism"] == "Escherichia coli").sum() == 5


def test_a2_round_half_up():
    assert antibiogram.percent(1, 8) == 13        # 12.5 -> 13 (round() ได้ 12)
    assert antibiogram.percent(179, 200) == 90    # 89.5 -> 90
    assert antibiogram.percent(0, 0) is None


def test_a3_thai_dates():
    s = pd.Series(["05/03/2025", "05/03/2568", "2025-03-05", "5/3/2568 14:20", 45721, "", None, "abc"],
                  dtype=object)
    got = loader.parse_dates(s)
    for i in range(4):
        assert got[i].date() == pd.Timestamp("2025-03-05").date(), (i, got[i])
    assert got[4] == pd.Timestamp("2025-03-05")    # Excel serial
    assert got[5:].isna().all()
    # ผ่าน pipeline
    std, _ = pipeline.prepare(pd.DataFrame(_rows(3, MEM="S")), PROF["col_map"], ["MEM"],
                              cfg.load_conditions())
    assert (std["collect_datetime"] == pd.Timestamp("2025-03-05")).all()


def test_a4_unknown_drug_in_publish():
    conds = cfg.load_conditions()
    df = pd.DataFrame(_rows(30, MEM="S", FOS="S"))
    res = pipeline.run(df, PROF["col_map"], ["MEM", "FOS"], conds)
    data = export.to_publish_excel(res.long_form, res.drug_name, res.totals)
    ws = load_workbook(io.BytesIO(data)).active
    head1 = [c.value for c in ws[4]]
    head2 = [c.value for c in ws[5]]
    assert "Other" in head1 and "FOS" in head2, (head1, head2)
    assert head2.index("Meropenem") < head2.index("FOS")   # ยาที่ไม่รู้จักอยู่ท้ายตาราง


def test_a5_class_spelling():
    classes = pd.read_csv(HERE / "config" / "antibiotic_classes.csv")["class"]
    assert "Cepalosporins" not in set(classes)
    assert (classes == "Cephalosporins").sum() == 5


def test_a6_exclude_surveillance():
    conds = cfg.load_conditions()
    assert "Surveillance (screening)" in conds["cleaning"]["exclude_specimen_groups"]
    fake = specimen_group.SpecimenGroups({"HEMOCULTURE-BLOOD": "Blood",
                                          "RECTAL SWAB": "Surveillance (screening)"})
    orig = specimen_group.load_specimen_groups
    specimen_group.load_specimen_groups = lambda *a, **k: fake
    try:
        df = pd.DataFrame(_rows(4, MEM="S") + _rows(3, 100, specimen="Rectal swab", MEM="R"))
        std, steps = pipeline.prepare(df, PROF["col_map"], ["MEM"], conds)
    finally:
        specimen_group.load_specimen_groups = orig
    assert set(std["specimen"]) == {"Blood"}
    assert steps["after_ast_filter"] == 7 and steps["after_surveillance_filter"] == 4


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK", name)


if __name__ == "__main__":
    main()
