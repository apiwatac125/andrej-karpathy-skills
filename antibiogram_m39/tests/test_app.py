"""เทสต์หน้าเว็บ app.py ด้วย Streamlit AppTest (ข้ามถ้ายังไม่ได้ติดตั้ง streamlit).

รัน: python -m pytest -q tests/test_app.py
"""
import os
import sys
import time
from pathlib import Path

import pytest
from openpyxl import load_workbook

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import run_antibiogram  # noqa: E402
import synthetic as syn  # noqa: E402
from m39 import dictionary  # noqa: E402
from test_selection import HOSP_DICT, with_hospitals  # noqa: E402

APP = str(HERE.parent / "app.py")


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    """โฟลเดอร์ data/ output/ และ dictionary ชั่วคราว แทนของจริง."""
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(run_antibiogram, "HERE", tmp_path)
    monkeypatch.setattr(dictionary, "MICRO_PATH",
                        syn.write_dictionary(tmp_path / "micro_dict.xlsx", HOSP_DICT))
    return tmp_path


def test_no_data_file(workdir):
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert "ไม่พบไฟล์แลป" in at.error[0].value


def test_select_and_build(workdir):
    with_hospitals(syn.micro_data()).to_csv(workdir / "data" / "microbiology_data.csv", index=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any(c.value.startswith("© 2026") and "สงวนลิขสิทธิ์" in c.value for c in at.caption)

    # ตัวเลือกมาจากข้อมูลในไฟล์
    assert at.multiselect(key="pick_specimen").options == ["Blood (86)", "Urine (35)"]
    assert at.multiselect(key="pick_hospital").options == ["รพ.B (81)", "รพ.A (40)"]
    assert at.multiselect(key="pick_ward_group").options == ["ICU (66)", "Medicine (55)"]
    assert at.multiselect(key="pick_ward").options == ["MICU (66)", "Med 1 (55)"]

    at.text_input[0].input("โรงพยาบาลทดสอบ")
    at.multiselect(key="pick_specimen").select("Blood")
    at.multiselect(key="pick_hospital").select("รพ.A").select("รพ.B")
    at.run()
    assert not at.exception
    assert "sheet ที่จะได้: Selected, รพ.A, รพ.B, Details (+ MDR ถ้ามี)" in [m.value for m in at.markdown]

    next(b for b in at.button if b.label == "สร้าง antibiogram").click().run()
    assert not at.exception
    assert len(at.dataframe) == 1

    wb = load_workbook(workdir / "output" / "antibiogram.xlsx")
    assert wb.sheetnames == ["Selected", "รพ.A", "รพ.B", "MDR", "Details"]
    assert wb["Selected"]["B1"].value == "โรงพยาบาลทดสอบ — Percentage of susceptible bacteria"
    assert wb["รพ.A"]["B3"].value == "Specimen: Blood · Hospital: รพ.A"
    assert (workdir / "output" / "dictionary_check.xlsx").exists()

    # เปลี่ยนตัวเลือกหลังสร้าง -> ต้องบอกให้กดสร้างใหม่ (ไม่โชว์ผลเก่า)
    at.multiselect(key="pick_specimen").unselect("Blood").run()
    assert "กด 'สร้าง antibiogram' อีกครั้ง" in at.info[0].value


def build(workdir) -> AppTest:
    with_hospitals(syn.micro_data()).to_csv(workdir / "data" / "microbiology_data.csv", index=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    next(b for b in at.button if b.label == "สร้าง antibiogram").click().run()
    assert not at.exception
    return at


def test_dictionary_edit_needs_rebuild(workdir):
    """แก้ dictionary หลังสร้างไฟล์ (ตัวเลือกเหมือนเดิม) -> ผลเก่าใช้ไม่ได้ ต้องบอกให้สร้างใหม่."""
    at = build(workdir)
    assert at.success
    organisms = [("exclude" if std == "Escherichia coli" else std, raw) for std, raw in HOSP_DICT["organisms"]]
    syn.write_dictionary(dictionary.MICRO_PATH, dict(HOSP_DICT, organisms=organisms))
    os.utime(dictionary.MICRO_PATH, (time.time() + 5,) * 2)     # เวลาแก้ไฟล์ต่างจากเดิมแน่ ๆ
    at.run()
    assert not at.success
    assert "กด 'สร้าง antibiogram' อีกครั้ง" in at.info[0].value


def test_output_open_in_excel(workdir, monkeypatch):
    """Windows ล็อกไฟล์ที่ Excel เปิดอยู่ -> บอกให้ปิดไฟล์ ไม่ขึ้น error และยังดาวน์โหลดได้."""
    def locked(path, data):
        raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(Path, "write_bytes", locked)
    at = build(workdir)
    assert not at.success
    assert any("antibiogram.xlsx" in w.value and "Excel" in w.value for w in at.warning)
    assert "ดาวน์โหลด antibiogram.xlsx" in [b.label for b in at.download_button]


def test_hospital_folders(workdir):
    """data/<โฟลเดอร์>/ = 1 โรงพยาบาล: ตัวเลือกโรงพยาบาลมาจากชื่อโฟลเดอร์ และแสดงทุกไฟล์."""
    for hosp in ("รพ.A", "รพ.B"):
        (workdir / "data" / hosp).mkdir()
        syn.micro_data().to_csv(workdir / "data" / hosp / "microbiology_data.csv", index=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert at.multiselect(key="pick_hospital").options == ["รพ.A (121)", "รพ.B (121)"]
    facts = at.get("html")[0].proto.body
    assert "รพ.A/microbiology_data.csv (132 แถว)" in facts and "รพ.B/microbiology_data.csv" in facts


def test_wards_without_groups(workdir):
    """sheet wards ยังว่าง: เลือก ward ได้เลย ส่วนกลุ่ม ward ปิดไว้พร้อมบอกว่าจัดกลุ่มที่ไหน."""
    syn.write_dictionary(dictionary.MICRO_PATH, dict(HOSP_DICT, wards=[]))
    syn.micro_data().to_csv(workdir / "data" / "microbiology_data.csv", index=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert at.multiselect(key="pick_ward").options == ["MICU (66)", "Med 1 (55)"]
    assert at.multiselect(key="none_ward_group").disabled
    assert any("sheet wards" in c.value for c in at.caption)
    assert not any("ward" in w.value for w in at.warning)     # ward ไม่มีกลุ่ม ไม่ใช่ข้อผิดพลาด
