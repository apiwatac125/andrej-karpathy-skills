"""เทสต์หน้าเว็บ app.py ด้วย Streamlit AppTest (ข้ามถ้ายังไม่ได้ติดตั้ง streamlit).

รัน: python -m pytest -q tests/test_app.py
"""
import sys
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

    # ตัวเลือกมาจากข้อมูลในไฟล์
    assert at.multiselect(key="pick_specimen").options == ["Blood (86)", "Urine (35)"]
    assert at.multiselect(key="pick_hospital").options == ["รพ.B (81)", "รพ.A (40)"]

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
