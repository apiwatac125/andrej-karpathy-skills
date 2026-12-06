"""เทสต์หลายไฟล์: หลายช่วงเวลา (ไฟล์ในโฟลเดอร์เดียวกัน) + หลายโรงพยาบาล (โฟลเดอร์ละ 1 โรงพยาบาล).

รัน: python -m pytest -q tests/test_multi_file.py
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import run_antibiogram as runner  # noqa: E402
import synthetic as syn  # noqa: E402
from m39 import dictionary, pipeline  # noqa: E402
from m39.settings import load_settings  # noqa: E402

# ไฟล์ไตรมาส 2 ตั้งชื่อคอลัมน์ HN ต่างจากไฟล์อื่น -> ใส่ทั้ง 2 ชื่อใน dictionary
MICRO_DICT = dict(syn.MICRO_DICT, variables=syn.MICRO_DICT["variables"] + [("hospital_number", "HN")])


def lab(hn: str, date: str, hn_col: str = "Patient ID") -> dict:
    return {hn_col: hn, "Collect Date": date, "Organism Name": "E. coli", "Sample": "H/C",
            "Location": "MICU", "MEM (Meropenem)": "Sen"}


@pytest.fixture
def data(tmp_path, monkeypatch):
    """data/รพ.A: แลป 2 ไตรมาส + admission · data/รพ.B: แลป + admission — HN 1 มีทั้ง 2 โรงพยาบาล."""
    monkeypatch.setattr(runner, "HERE", tmp_path)
    a, b = tmp_path / "data" / "รพ.A", tmp_path / "data" / "รพ.B"
    a.mkdir(parents=True), b.mkdir()
    pd.DataFrame([lab("1", "10/03/2568")]).to_csv(a / "microbiology_data_Q1.csv", index=False)
    pd.DataFrame([lab("1", "20/04/2568", "HN")]).to_csv(a / "microbiology_data_Q2.csv", index=False)
    pd.DataFrame([lab("1", "10/03/2568")]).to_csv(b / "microbiology_data.csv", index=False)
    for folder, admit in ((a, "2025-03-01"), (b, "2025-03-09")):   # A: 9 วันก่อนส่งตรวจ, B: 1 วัน
        pd.DataFrame([{"PID": "1", "Admit Date": admit, "Discharge Date": "2025-03-30",
                       "AdmitNo": "AN1"}]).to_csv(folder / "hospital_admission_data.csv", index=False)
    return tmp_path


def prepare(data, micro_dict=MICRO_DICT):
    settings = load_settings()
    md = dictionary.MicroDictionary.load(syn.write_dictionary(data / "m.xlsx", micro_dict))
    hd = dictionary.HospitalDictionary.load(syn.write_dictionary(data / "h.xlsx", syn.HOSPITAL_DICT))
    return settings, *pipeline.prepare(
        runner.sources(runner.find_data("microbiology_data"), settings), settings, md,
        runner.sources(runner.find_data("hospital_admission_data"), settings), hd)


def test_files_by_period_and_hospital(data):
    settings, std, ab_cols, steps, log = prepare(data)
    assert log["files"][["file", "hospital_from_folder", "n_rows"]].values.tolist() == [
        ["รพ.A/microbiology_data_Q1.csv", "รพ.A", 1], ["รพ.A/microbiology_data_Q2.csv", "รพ.A", 1],
        ["รพ.B/microbiology_data.csv", "รพ.B", 1],
        ["รพ.A/hospital_admission_data.csv", "รพ.A", 1], ["รพ.B/hospital_admission_data.csv", "รพ.B", 1]]
    assert steps["input"] == 3 and len(std) == 3
    assert std["hn"].tolist() == ["1", "1", "1"]                  # ไฟล์ Q2 ใช้คอลัมน์ HN ก็อ่านได้
    # HN 1 ของแต่ละโรงพยาบาลได้วัน admit ของโรงพยาบาลตัวเอง (โฟลเดอร์เดียวกัน)
    got = dict(zip(zip(std["hospital"], std["collect_datetime"].dt.month), std["infection_origin"]))
    assert got == {("รพ.A", 3): "HAI", ("รพ.A", 4): "CAI", ("รพ.B", 3): "CAI"}
    assert log["warnings"].empty
    assert "file" in log["variables"].columns                      # dictionary_check แยกตามไฟล์
    # ผู้ป่วย = HN + โรงพยาบาล: รพ.A 2 ไตรมาส = 1 คน, รพ.B = อีก 1 คน
    assert pipeline.finalize(std, ab_cols, settings, steps=steps).steps["after_dedup"] == 2


def test_file_missing_required_column_names_the_file(data):
    with pytest.raises(dictionary.DictionaryError, match=r"^รพ\.A/microbiology_data_Q2\.csv: "):
        prepare(data, syn.MICRO_DICT)                              # dictionary ไม่รู้จักคอลัมน์ HN
