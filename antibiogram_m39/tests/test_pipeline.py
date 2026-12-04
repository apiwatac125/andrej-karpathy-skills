"""เทสต์ทั้งเส้น (ข้อมูลสังเคราะห์ระบบใหม่ -> dictionary -> CLSI M39 -> Excel).

รัน: python tests/test_pipeline.py หรือ pytest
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
from m39 import antibiogram, dictionary, export, pipeline  # noqa: E402
from m39.settings import load_settings  # noqa: E402


def _prepare():
    tmp = Path(tempfile.mkdtemp())
    md = dictionary.MicroDictionary.load(syn.write_dictionary(tmp / "m.xlsx", syn.MICRO_DICT))
    hd = dictionary.HospitalDictionary.load(syn.write_dictionary(tmp / "h.xlsx", syn.HOSPITAL_DICT))
    settings = load_settings()
    std, ab_cols, steps, log = pipeline.prepare(syn.micro_data(), settings, md,
                                                syn.hospital_data(), hd)
    return settings, std, ab_cols, steps, log


def _cell(res, org, drug):
    lf = res.long_form
    return lf[(lf.organism == org) & (lf.antibiotic == drug)].iloc[0]


def test_m39_rules():
    settings, std, ab_cols, steps, log = _prepare()
    assert steps["after_no_growth_filter"] == steps["input"] - 1        # no growth ถูกตัด
    assert steps["after_surveillance_filter"] == steps["after_no_growth_filter"] - 10  # rectal swab
    assert not std["specimen"].eq("Surveillance (screening)").any()

    res = pipeline.finalize(std, ab_cols, settings, origins=["CAI", "HAI"])
    # first isolate per patient per species: 40 ราย (isolate ซ้ำที่ดื้อถูกทิ้ง แม้ชื่อดิบต่างกัน)
    assert res.totals["Escherichia coli"] == 40
    mem = _cell(res, "Escherichia coli", "Meropenem")
    assert (mem.n_tested, mem.n_susceptible, mem.pct_susceptible) == (40, 36, 90)  # I ไม่นับเป็น S
    assert _cell(res, "Escherichia coli", "Colistin").pct_susceptible == 100     # Colistin คิด %I
    assert _cell(res, "Escherichia coli", "Ciprofloxacin").n_tested == 40        # รวม 2 คอลัมน์
    assert bool(_cell(res, "Klebsiella pneumoniae", "Ampicillin").intrinsic)     # แสดง "R"
    assert "Other Enterobacterales" in res.totals                               # Serratia 5 ตัว < 30
    assert not bool(_cell(res, "Other Enterobacterales", "Meropenem").reportable)


def test_cai_hai_from_admission_file():
    settings, std, ab_cols, steps, _ = _prepare()
    first = std.sort_values("collect_datetime").drop_duplicates(["hn", "organism"])
    eco = first[first.organism == "Escherichia coli"]
    assert (eco["infection_origin"] == "HAI").sum() == 20      # admit ก่อนส่งตรวจ >= 2 วัน
    k = first[first.hn == "2000"]
    assert (k["infection_origin"] == "CAI").all()              # AN ว่าง -> ไม่นับเป็น admission
    hai = pipeline.finalize(std, ab_cols, settings, origins=["HAI"])
    assert hai.totals == {"Other Enterobacterales": 20}        # E. coli 20 < 30 -> rollup


def test_percent_rounds_half_up():
    assert antibiogram.percent(1, 8) == 13          # 12.5 -> 13 (round() ของ Python ได้ 12)
    assert antibiogram.percent(179, 200) == 90      # 89.5 -> 90
    assert antibiogram.percent(0, 0) is None


def test_publish_workbook_and_check_log():
    settings, std, ab_cols, steps, log = _prepare()
    sections = [("ALL", pipeline.finalize(std, ab_cols, settings), "All specimen & ward"),
                ("Blood", pipeline.finalize(std, ab_cols, settings, specimens=["Blood"]), "Specimen: Blood")]
    wb = load_workbook(io.BytesIO(export.to_publish_workbook(sections)))
    assert wb.sheetnames[:2] == ["ALL", "Blood"] and "Details" in wb.sheetnames
    rows = list(wb["ALL"].iter_rows(values_only=True))
    drugs = rows[4]
    eco = next(r for r in rows if r[0] == "Escherichia coli")
    kpn = next(r for r in rows if r[0] == "Klebsiella pneumoniae")
    assert eco[drugs.index("Meropenem")] == 90
    assert kpn[drugs.index("Ampicillin")] == "R"

    chk = load_workbook(io.BytesIO(export.to_check_excel(log)))
    assert chk.sheetnames[0] == "summary"
    vals = [r[0] for r in chk["unmatched_organisms"].iter_rows(values_only=True)]
    assert "Weird bug" in vals


def test_unknown_drug_goes_to_other_class():
    lf = pd.DataFrame([{"organism": "Escherichia coli", "antibiotic": "Brandnewcillin",
                        "n_tested": 40, "n_susceptible": 40, "pct_susceptible": 100,
                        "reportable": True, "intrinsic": False}])
    res = pipeline.Result(lf, pd.DataFrame(), {"Escherichia coli": 40}, {})
    wb = load_workbook(io.BytesIO(export.to_publish_workbook([("ALL", res, "x")])))
    rows = list(wb["ALL"].iter_rows(values_only=True))
    assert rows[3][2] == "Other" and rows[4][2] == "Brandnewcillin"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"OK  {name}")
