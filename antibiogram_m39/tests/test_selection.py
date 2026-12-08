"""เทสต์การเลือกขอบเขต (หน้าเว็บ): ตัวเลือกจากข้อมูล, โรงพยาบาลในสังกัด, ชื่อ sheet, ไฟล์ผล.

รัน: python -m pytest -q tests/test_selection.py
"""
import io
import sys
import tempfile
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import synthetic as syn  # noqa: E402
from m39 import dictionary, export, pipeline, selection  # noqa: E402
from m39.settings import load_settings  # noqa: E402

HOSP_DICT = dict(syn.MICRO_DICT, variables=syn.MICRO_DICT["variables"] + [("affiliated_hospital", "Hosp")])


def with_hospitals(df: pd.DataFrame) -> pd.DataFrame:
    """HN 1000–1019 อยู่ รพ.A (ช่องว่างหัวท้ายต้องถูกตัด) คนอื่นอยู่ รพ.B."""
    df = df.copy()
    hn = df["Patient ID"].astype(int)
    df["Hosp"] = ["  รพ.A " if 1000 <= h < 1020 else "รพ.B" for h in hn]
    return df


def prepare(micro: pd.DataFrame, sheets: dict = HOSP_DICT):
    tmp = Path(tempfile.mkdtemp())
    md = dictionary.MicroDictionary.load(syn.write_dictionary(tmp / "m.xlsx", sheets))
    settings = load_settings()
    std, ab_cols, steps, log = pipeline.prepare(micro, settings, md)
    return settings, std, ab_cols, steps, log


def test_options_from_data():
    _, std, _, _, log = prepare(with_hospitals(syn.micro_data()))
    opts = selection.options(std, log["ward_groups"])
    spec = dict(zip(opts["specimen"]["value"], opts["specimen"]["n_rows"]))
    assert spec == {"Blood": 86, "Urine": 35}        # rectal swab / no growth ถูกตัดแล้ว
    # ward = ค่าในไฟล์ตรง ๆ (ไม่ต้องจัดกลุ่มก่อน) · กลุ่ม ward มาจาก sheet wards
    assert dict(zip(opts["ward"]["value"], opts["ward"]["n_rows"])) == {"MICU": 66, "Med 1": 55}
    assert dict(zip(opts["ward_group"]["value"], opts["ward_group"]["n_rows"])) == {"ICU": 66, "Medicine": 55}
    assert "ward_group" not in selection.options(std)          # ไม่มีตารางกลุ่ม = ไม่มีตัวเลือกกลุ่ม
    hosp = dict(zip(opts["hospital"]["value"], opts["hospital"]["n_rows"]))
    assert hosp == {"รพ.A": 40, "รพ.B": 81}

    # ไม่ได้ map คอลัมน์โรงพยาบาล -> ไม่มีตัวเลือกโรงพยาบาล
    _, std2, _, _, _ = prepare(syn.micro_data(), syn.MICRO_DICT)
    assert "hospital" not in selection.options(std2)


def test_same_hn_at_two_hospitals_counts_twice():
    """HN เป็นเลขของแต่ละโรงพยาบาล: HN เดียวกันต่างโรงพยาบาล = คนละคน."""
    rows = [{"Patient ID": str(i), "Collect Date": "01/02/2568", "Organism Name": "E. coli",
             "Sample": "H/C", "Location": "MICU", "MEM (Meropenem)": "Sen", "Hosp": h}
            for h in ("A", "B") for i in range(30)]
    df = pd.DataFrame(rows)
    settings, std, ab_cols, steps, _ = prepare(df)
    res = pipeline.finalize(std, ab_cols, settings, steps=steps)
    assert res.totals["Escherichia coli"] == 60
    res_a = pipeline.finalize(std, ab_cols, settings, steps=steps, hospitals=["A"])
    assert res_a.totals["Escherichia coli"] == 30

    settings, std, ab_cols, steps, _ = prepare(df.drop(columns="Hosp"), syn.MICRO_DICT)
    assert pipeline.finalize(std, ab_cols, settings, steps=steps).totals["Escherichia coli"] == 30


def test_sheet_names():
    names = selection.sheet_names(["ALL", "Pus/Wound/Soft tissue", "mdr", "x" * 40, "x" * 40, "a:b?"])
    assert names == ["ALL", "Pus-Wound-Soft tissue", "mdr (2)", "x" * 31, "x" * 27 + " (2)", "a-b-"]
    assert all(len(n) <= 31 for n in names)


def test_plan():
    # ไม่เลือกอะไร = ทุกค่า, sheet เดียว
    assert selection.plan({}) == [("ALL", "All specimen & ward", {"origins": ["CAI", "HAI"]})]
    # specimen 2 ค่า -> แยก sheet, ward ค่าเดียว -> ไม่แยก (ซ้ำกับ sheet รวม)
    p = selection.plan({"ward": ["ICU"], "specimen": ["Blood", "Urine"], "hospital": []},
                       split_origin=True)
    assert [name for name, _, _ in p] == ["Selected", "CAI", "HAI", "Blood", "Urine"]
    assert p[0][1] == "Specimen: Blood, Urine · Ward: ICU"
    assert p[0][2] == {"specimens": ["Blood", "Urine"], "wards": ["ICU"], "origins": ["CAI", "HAI"]}
    assert p[2][2]["origins"] == ["HAI"]
    assert p[3][1] == "Specimen: Blood · Ward: ICU"
    assert p[3][2]["specimens"] == ["Blood"] and p[3][2]["wards"] == ["ICU"]


def test_ward_in_several_groups():
    """ward หนึ่งอยู่ได้หลายกลุ่ม (ประเภท ICU + แผนกอายุรกรรม) · ward ที่ยังไม่มีกลุ่มก็ยังเลือกเป็น ward ได้."""
    sheets = dict(HOSP_DICT, wards=[("ICU", "MICU"), ("อายุรกรรม", " micu"), ("อายุรกรรม", "Med 1")])
    settings, std, ab_cols, steps, log = prepare(with_hospitals(syn.micro_data()), sheets)
    groups = log["ward_groups"]
    assert sorted(groups[["ward_group", "ward"]].values.tolist()) == [
        ["ICU", "MICU"], ["อายุรกรรม", "MICU"], ["อายุรกรรม", "Med 1"]]
    assert selection.ward_members(groups) == {"อายุรกรรม": ["MICU", "Med 1"], "ICU": ["MICU"]}

    p = selection.plan({"ward_group": ["ICU", "อายุรกรรม"]}, ward_groups=groups)
    assert [(name, kw["wards"]) for name, _, kw in p] == [
        ("Selected", ["MICU", "Med 1"]), ("ICU", ["MICU"]), ("อายุรกรรม", ["MICU", "Med 1"])]
    # เลือกทั้งกลุ่มและ ward = เฉพาะ ward ที่อยู่ในกลุ่มที่เลือก
    assert selection.plan({"ward_group": ["อายุรกรรม"], "ward": ["Med 1"]}, ward_groups=groups)[0][2]["wards"] == ["Med 1"]
    assert selection.plan({"ward_group": ["ICU"], "ward": ["Med 1"]}, ward_groups=groups)[0][2]["wards"] == []
    res = selection.build_sections(std, ab_cols, settings, {"ward_group": ["อายุรกรรม"]}, steps=steps,
                                   ward_groups=groups)
    assert res[0][1].steps["after_filter"] == len(std)       # อายุรกรรม = MICU + Med 1 = ทุกแถว

    # กรอกกลุ่มให้ MICU อย่างเดียว -> Med 1 ไม่มีกลุ่ม แต่ยังเป็นตัวเลือก ward
    _, std, _, _, log = prepare(with_hospitals(syn.micro_data()), dict(HOSP_DICT, wards=[("ICU", "MICU")]))
    assert log["ward_groups"].set_index("ward")["ward_group"].isna().to_dict() == {"MICU": False, "Med 1": True}
    opts = selection.options(std, log["ward_groups"])
    assert list(opts["ward_group"]["value"]) == ["ICU"] and set(opts["ward"]["value"]) == {"MICU", "Med 1"}


def test_workbook_from_selection():
    settings, std, ab_cols, steps, log = prepare(with_hospitals(syn.micro_data()))
    chosen = {"specimen": ["Blood", "Urine"], "ward_group": ["ICU"], "hospital": ["รพ.A", "รพ.B"]}
    sections = selection.build_sections(std, ab_cols, settings, chosen, steps=steps,
                                        ward_groups=log["ward_groups"])
    wb = load_workbook(io.BytesIO(export.to_publish_workbook(sections, title="รพ.ทดสอบ — %S")))
    assert wb.sheetnames == ["Selected", "Blood", "Urine", "รพ.A", "รพ.B", "MDR", "Details"]
    ws = wb["Selected"]
    assert ws["B1"].value == "รพ.ทดสอบ — %S"
    assert ws["B3"].value == "Specimen: Blood, Urine · Ward group: ICU · Hospital: รพ.A, รพ.B"

    res = dict((name, r) for name, r, _ in sections)
    # ICU: E. coli 40 ราย (20 รายแรกของ รพ.A + isolate ซ้ำจาก MICU ของอีก 20 ราย ซึ่งเป็นตัวแรก
    # ในขอบเขตนี้ — กรองก่อนแล้วจึงตัดซ้ำ) + S. marcescens 5 + Weird bug 1
    assert res["Selected"].steps["after_dedup"] == 46
    assert res["รพ.A"].steps["after_dedup"] == 20
    assert res["Urine"].steps["after_filter"] == 0     # Urine อยู่ Med 1 ทั้งหมด -> sheet ว่างได้ ไม่ error


def test_admission_join_uses_hn_and_hospital():
    """HN 1 มีทั้ง รพ.A และ รพ.B — ไฟล์ admission มีแค่ HN 1 ของ รพ.A (admit ก่อนส่งตรวจ 9 วัน)."""
    micro = pd.DataFrame([{"Patient ID": "1", "Collect Date": "10/03/2568", "Organism Name": "E. coli",
                           "Sample": "H/C", "Location": "MICU", "MEM (Meropenem)": "Sen", "Hosp": h}
                          for h in ("A", "B")])
    his = pd.DataFrame([{"PID": "1", "Admit Date": "2025-03-01", "Discharge Date": "2025-03-30",
                         "AdmitNo": "AN1", "Hosp": " a "}])      # ตัวพิมพ์/ช่องว่างต่างกันยังจับคู่ได้
    tmp = Path(tempfile.mkdtemp())
    md = dictionary.MicroDictionary.load(syn.write_dictionary(tmp / "m.xlsx", HOSP_DICT))

    def origins(his_sheets):
        hd = dictionary.HospitalDictionary.load(syn.write_dictionary(tmp / "h.xlsx", his_sheets))
        std, _, _, log = pipeline.prepare(micro, load_settings(), md, his, hd)
        return dict(zip(std["hospital"], std["infection_origin"])), log["warnings"]

    with_hosp = dict(syn.HOSPITAL_DICT, variables=syn.HOSPITAL_DICT["variables"] + [("affiliated_hospital", "Hosp")])
    got, warns = origins(with_hosp)
    assert got == {"A": "HAI", "B": "CAI"}
    assert warns["raw_values"].tolist() == ["B"]          # รพ.B ไม่มีในไฟล์ admission -> แจ้ง

    got, warns = origins(syn.HOSPITAL_DICT)                # ไฟล์ admission ไม่มีโรงพยาบาล -> HN อย่างเดียว
    assert got == {"A": "HAI", "B": "HAI"}                 # HN ชนกัน: รพ.B ได้วัน admit ของ รพ.A
    assert "ไฟล์ admission ไม่มีคอลัมน์ affiliated_hospital" in warns["raw_values"].tolist()


def test_admission_join_warns_on_blank_or_one_sided_hospital():
    """ช่องโรงพยาบาลว่าง หรือมีชื่อโรงพยาบาลแค่ฝั่งเดียว -> ต้องแจ้งเตือน ไม่ใช่ได้ CAI/HAI ผิดเงียบ ๆ."""
    micro = pd.DataFrame([{"Patient ID": "1", "Collect Date": "10/03/2568", "Organism Name": "E. coli",
                           "Sample": "H/C", "Location": "MICU", "MEM (Meropenem)": "Sen", "Hosp": h}
                          for h in (None, "Branch")])          # รพ.แม่ข่ายเว้นช่องโรงพยาบาลว่าง
    his = pd.DataFrame([{"PID": "1", "Admit Date": "2025-03-01", "Discharge Date": "2025-03-30",
                         "AdmitNo": f"AN{i}", "Hosp": h} for i, h in enumerate(("Main", "Branch"))])
    tmp = Path(tempfile.mkdtemp())
    hd = dictionary.HospitalDictionary.load(syn.write_dictionary(
        tmp / "h.xlsx", dict(syn.HOSPITAL_DICT, variables=syn.HOSPITAL_DICT["variables"] + [("affiliated_hospital", "Hosp")])))

    def prepare_with(micro, sheets):
        md = dictionary.MicroDictionary.load(syn.write_dictionary(tmp / "m.xlsx", sheets))
        std, _, _, log = pipeline.prepare(micro, load_settings(), md, his, hd)
        return std, log["warnings"]

    std, warns = prepare_with(micro, HOSP_DICT)
    assert std["infection_origin"].tolist() == ["CAI", "HAI"]  # แถวว่างจับคู่ "Main" ไม่ได้ ...
    assert warns["raw_values"].tolist() == ["(ว่าง)"]            # ... แต่ต้องแจ้ง

    # ไฟล์แลปไม่ได้ map โรงพยาบาล แต่ไฟล์ admission มี 2 โรงพยาบาล -> HN อย่างเดียว + แจ้ง
    _, warns = prepare_with(micro.drop(columns="Hosp"), syn.MICRO_DICT)
    assert warns["raw_values"].tolist() == ["ไฟล์แลป ไม่มีคอลัมน์ affiliated_hospital"]
