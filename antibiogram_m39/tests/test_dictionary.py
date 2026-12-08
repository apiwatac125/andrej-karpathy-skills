"""เทสต์ dictionary แบบ AMASS (รัน: python tests/test_dictionary.py หรือ pytest).

- dictionary ที่แนบมา (ค่า MLAB) อ่านได้ และ map ไฟล์หน้าตา MLAB ได้
- dictionary ของ "ระบบใหม่" (tests/synthetic.py): ชื่อคอลัมน์ไม่สนตัวพิมพ์, ยาเดียวหลายคอลัมน์,
  ค่าที่ไม่รู้จักถูกเก็บลง log, ขาดคอลัมน์จำเป็น -> DictionaryError
- วันที่: พ.ศ. / วัน-เดือน-ปี / ISO
"""
import sys
import tempfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import synthetic as syn  # noqa: E402
from m39 import dictionary, loader, pipeline  # noqa: E402
from m39.settings import load_settings  # noqa: E402


def _tmp_dict(sheets) -> Path:
    return syn.write_dictionary(Path(tempfile.mkdtemp()) / "d.xlsx", sheets)


def test_shipped_dictionary_maps_mlab_layout():
    md = dictionary.MicroDictionary.load()
    hd = dictionary.HospitalDictionary.load()
    raw = pd.DataFrame({
        "HN": ["66000001", "66000001", "66000002", "66000003"],
        "SPCDATE": [pd.Timestamp("2025-02-01")] * 4,
        "CORGANISM": ["Klebsiella pneumoniae 1", "WBC", "Escherichia coli", "Staphylococcus epidermidis"],
        "ORGANISM": ["KLBP1M", ".PMN", "ESCCLI", "STPEPD"],      # ".PMN" = gram stain -> ตัด
        "CSOURCE_A": ["Hemoculture-Blood", "Respiratory Tract", "urine", "Hemoculture-Blood"],
        "CWARD": ["ICU-MED", "ICU-MED", "OPD", "OPD"],
        "MEM": ["S", "", "N", "S"], "CL": ["I", "", "", ""], "OX": ["", "", "", "R"],
        "IGNORED_COL": [1, 2, 3, 4],
    })
    std, ab_cols, steps, log = pipeline.prepare(raw, load_settings(), md)
    assert steps["after_culture_filter"] == 3                    # แถว gram stain ถูกตัด
    assert set(ab_cols) >= {"Meropenem", "Colistin", "Oxacillin"}
    assert list(std["organism"]) == ["Klebsiella pneumoniae", "Escherichia coli",
                                     "Coagulase Negative Staphylococci"]  # รวมกลุ่ม CoNS
    assert list(std["specimen"]) == ["Blood", "Urine", "Blood"]  # "urine" ตัวพิมพ์เล็กก็จับได้
    assert list(std["Meropenem"]) == ["S", "R", "R"]            # MLAB "N" -> R; CoNS OX=R -> MRS -> R
    assert "IGNORED_COL" in set(log["unused_columns"]["column"])
    # sheet wards ยังว่าง: ward ในไฟล์ใช้ได้เลย ยังไม่มีกลุ่ม
    assert dict(zip(log["ward_groups"]["ward"], log["ward_groups"]["n_rows"])) == {"OPD": 2, "ICU-MED": 1}
    assert log["ward_groups"]["ward_group"].isna().all()
    assert set(hd.apply_columns(pd.DataFrame({"HN": ["1"], "วันที่ลงทะเบียน": ["01/02/2025"],
                                              "AN": ["A1"], "วันที่จำหน่าย": [""]}))[0].columns) \
        == {"hn", "admit_datetime", "an", "discharge_datetime"}


def test_new_source_dictionary():
    md = dictionary.MicroDictionary.load(_tmp_dict(syn.MICRO_DICT))
    raw = syn.micro_data()
    std, ab_cols, log = md.apply_columns(raw)
    assert ab_cols == ["Meropenem", "Colistin", "Ampicillin", "Ciprofloxacin"]
    abx = log["antibiotics"].set_index("antibiotic")["columns_found"]
    assert abx["Ciprofloxacin"] == "Cipro, Cipro_old"
    assert abx["Vancomycin"] == "-"                              # อยู่ใน dictionary แต่ไม่มีในไฟล์
    # "Cipro" ว่าง -> ใช้ "Cipro_old"
    assert std["Ciprofloxacin"].notna().sum() >= 40
    # วันที่ พ.ศ. แบบ วว/ดด/ปปปป -> ค.ศ.
    assert std["collect_datetime"].min() == pd.Timestamp("2025-03-10")

    std, bad = md.apply_values(std, ab_cols)
    assert set(std["Meropenem"].dropna()) == {"S", "I", "R"}
    assert bad.to_dict("records") == [{"antibiotic": "Meropenem", "value": "??", "n_rows": 1}]
    assert "Weird bug" in set(dictionary.unmatched_values(std, "organism")["value"])
    assert (std.loc[std["organism_raw"] == "Weird bug", "organism"] == "Weird bug").all()  # คงค่าดิบ


def test_missing_required_column_raises():
    md = dictionary.MicroDictionary.load(_tmp_dict(syn.MICRO_DICT))
    raw = syn.micro_data().drop(columns=["Patient ID"])
    try:
        md.apply_columns(raw)
    except dictionary.DictionaryError as e:
        assert "hospital_number" in str(e)
    else:
        raise AssertionError("ต้อง error เมื่อไม่มีคอลัมน์ HN")


def test_bad_result_code_in_dictionary_raises():
    sheets = dict(syn.MICRO_DICT, sir_values=[("Susceptible", "S")])
    try:
        dictionary.MicroDictionary.load(_tmp_dict(sheets))
    except dictionary.DictionaryError:
        pass
    else:
        raise AssertionError("sheet sir_values คอลัมน์ A ต้องเป็น S/I/R/NT")


def test_parse_dates():
    s = pd.Series(["2025-03-05", "05/03/2025", "5/3/2568", "15/03/2568 10:20", "", None,
                   pd.Timestamp("2025-07-01"), 45658, "garbage"], dtype=object)
    got = loader.parse_dates(s, dayfirst=True).tolist()
    assert got[:4] == [pd.Timestamp("2025-03-05")] * 3 + [pd.Timestamp("2025-03-15 10:20")]
    assert pd.isna(got[4]) and pd.isna(got[5]) and pd.isna(got[8])
    assert got[6] == pd.Timestamp("2025-07-01")
    assert got[7] == pd.Timestamp("2025-01-01")                 # Excel serial


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"OK  {name}")
