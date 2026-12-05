"""เทสต์กติกาจาก CLSI M39-Ed5 / M100-Ed36 (dictionary ที่แนบมา, หน้าตาไฟล์ MLAB).

- intrinsic ตาม M100 Appendix B · Enterococcus gentamicin (high-level) ไม่ใช่ R
- P. aeruginosa amikacin: ซ่อนทุกตาราง ยกเว้นตาราง Urine · Salmonella: ซ่อน AG / cephalosporin รุ่น 1-2 / cephamycin
- แถว MRSA/MSSA (M39 3.10.2) และ S. epidermidis แยกจาก CoNS เมื่อ >= 30
- แก้ผลรายตัว: iMLSB -> clindamycin R, MRS -> beta-lactam R · เตือน Ery R / Clinda S
- หมายเหตุใต้ตาราง (Colistin %I ฯลฯ)

รัน: python tests/test_clsi_rules.py หรือ pytest
"""
import io
import sys
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from m39 import dictionary, export, intrinsic, pipeline  # noqa: E402
from m39.settings import load_settings  # noqa: E402


def _rows(n, org, start, specimen="Hemoculture-Blood", day="2025-01-05", **ab):
    return [{"HN": str(start + i), "SPCDATE": pd.Timestamp(day), "CORGANISM": org, "ORGANISM": "X",
             "CSOURCE_A": specimen, "CWARD": "OPD", **ab} for i in range(n)]


def _run(rows, **kw):
    settings = load_settings()
    std, ab_cols, steps, log = pipeline.prepare(pd.DataFrame(rows), settings, dictionary.MicroDictionary.load())
    return pipeline.finalize(std, ab_cols, settings, **kw), log


def _cell(res, org, drug):
    lf = res.long_form
    hit = lf[(lf.organism == org) & (lf.antibiotic == drug)]
    return None if hit.empty else hit.iloc[0]


def test_intrinsic_from_appendix_b():
    t = intrinsic.load_intrinsic()
    assert t.is_intrinsic("Enterobacter cloacae", "Cefazolin")            # B1
    assert not t.is_intrinsic("Enterobacter cloacae", "Cefuroxime")       # B1: ช่องว่าง
    assert t.is_intrinsic("Providencia stuartii", "Gentamicin")           # footnote e
    assert not t.is_intrinsic("Providencia stuartii", "Amikacin")
    assert t.is_intrinsic("Enterococcus faecalis", "Amikacin")
    assert not t.is_intrinsic("Enterococcus faecalis", "Gentamicin")      # แลปทำ high-level
    assert t.is_intrinsic("Enterococcus casseliflavus", "Vancomycin")
    assert t.is_intrinsic("Stenotrophomonas maltophilia", "Tetracycline")
    assert not t.is_intrinsic("Stenotrophomonas maltophilia", "Minocycline")  # footnote b
    assert t.is_intrinsic("Staphylococcus aureus (MRSA)", "Meropenem")    # B3 NOTE 2
    assert not t.is_intrinsic("Acinetobacter species", "Ampicillin")      # App B มีแค่ A. baumannii complex


def test_amikacin_pseudomonas_urine_only_and_salmonella():
    rows = (_rows(20, "Pseudomonas aeruginosa", 1000, AK="S", MEM="S")
            + _rows(30, "Pseudomonas aeruginosa", 2000, specimen="Urine", AK="S", MEM="S")
            + _rows(5, "Salmonella serogroup D", 3000, GM="S", FOX="S", CRO="S"))
    res, _ = _run(rows)
    assert _cell(res, "Pseudomonas aeruginosa", "Amikacin") is None       # ซ่อนในตารางรวม
    assert _cell(res, "Pseudomonas aeruginosa", "Meropenem") is not None
    urine, _ = _run(rows, specimens=["Urine"])
    assert _cell(urine, "Pseudomonas aeruginosa", "Amikacin")["n_tested"] == 30
    for drug in ("Gentamicin", "Cefoxitin"):
        assert _cell(res, "Other Enterobacterales", drug) is not None     # Salmonella < 30 รวมกลุ่ม
    sal, _ = _run(_rows(30, "Salmonella serogroup D", 3000, GM="S", FOX="S", CRO="S"))
    assert _cell(sal, "Salmonella serogroup D", "Gentamicin") is None
    assert _cell(sal, "Salmonella serogroup D", "Cefoxitin") is None
    assert _cell(sal, "Salmonella serogroup D", "Ceftriaxone")["pct_susceptible"] == 100


def test_mrsa_mssa_and_cons_rows():
    rows = (_rows(32, "Staphylococcus aureus", 1000, OX="S", AUG="S", VA="S")       # MSSA
            + _rows(10, "Staphylococcus aureus", 2000, OX="R", AUG="S", VA="S")     # MRSA (AUG -> R)
            # ผู้ป่วย 1000-1004 มี MRSA ทีหลัง -> อยู่ทั้งแถว MRSA และ MSSA แต่แถว S. aureus นับครั้งเดียว
            + _rows(5, "Staphylococcus aureus", 1000, day="2025-03-01", OX="R", VA="S")
            + _rows(30, "Staphylococcus epidermidis", 4000, OX="S", VA="S")
            + _rows(5, "Staphylococcus hominis", 5000, OX="S", VA="S")
            + _rows(3, "Staphylococcus lugdunensis", 6000, OX="S", VA="S")
            # โค้ด STPCNG แปลงเป็น "Coagulase Negative Staphylococci" ตรงๆ -> ยังต้องโดนกฎ MRS
            + [dict(r, ORGANISM="STPCNG") for r in
               _rows(2, "Coagulase Negative Staphylococci", 7000, OX="R", AUG="S", VA="S")])
    res, log = _run(rows)
    t = res.totals
    assert t["Staphylococcus aureus"] == 42
    assert t["Staphylococcus aureus (MRSA)"] == 15 and t["Staphylococcus aureus (MSSA)"] == 32
    assert t["Coagulase Negative Staphylococci"] == 40 and t["Staphylococcus epidermidis"] == 30
    assert "Staphylococcus lugdunensis" not in t                         # < 30 -> ไม่แยกแถว
    assert _cell(res, "Staphylococcus aureus", "Amoxicillin/Cla")["pct_susceptible"] == 76  # 32/42 (MRS -> R)
    assert bool(_cell(res, "Staphylococcus aureus (MRSA)", "Oxacillin")["intrinsic"])     # แสดง "R"
    assert log["corrections"].set_index("rule").loc["MRS -> beta-lactam R", "n_isolates"] == 12  # S. aureus 10 + CoNS 2

    ws = load_workbook(io.BytesIO(export.to_publish_workbook([("ALL", res, "x")])))["ALL"]
    names = [r[0] for r in ws.iter_rows(min_row=6, values_only=True) if r[0]]
    i = names.index("Staphylococcus aureus")
    assert names[i + 1:i + 3] == ["Staphylococcus aureus (MRSA)", "Staphylococcus aureus (MSSA)"]
    assert names[names.index("Coagulase Negative Staphylococci") + 1] == "Staphylococcus epidermidis"
    assert any("MRSA/MSSA" in n for n in names)                         # หมายเหตุใต้ตาราง


def test_clindamycin_inducible_resistance():
    rows = (_rows(3, "Staphylococcus aureus (iMLSB resistant strain)", 1000, OX="S", E="R", DA="S")
            + _rows(2, "Staphylococcus aureus", 2000, OX="S", E="R", DA="S"))
    settings = load_settings()
    std, *_, log = pipeline.prepare(pd.DataFrame(rows), settings, dictionary.MicroDictionary.load())
    assert list(std["Clindamycin"]) == ["R", "R", "R", "S", "S"]
    w = log["warnings"].set_index("organism")
    assert w.loc["Erythromycin R / Clindamycin S", "n_rows"] == 2           # ยังไม่มีผล D-test


def test_footnotes_colistin_and_enterococcus_gentamicin():
    rows = (_rows(30, "Enterococcus faecalis", 1000, GM="S", AK="S", VA="S")
            + _rows(30, "Escherichia coli", 2000, CL="I", MEM="S"))
    res, _ = _run(rows)
    assert _cell(res, "Escherichia coli", "Colistin")["pct_susceptible"] == 100      # %I
    assert _cell(res, "Enterococcus faecalis", "Gentamicin")["pct_susceptible"] == 100
    assert bool(_cell(res, "Enterococcus faecalis", "Amikacin")["intrinsic"])
    ws = load_workbook(io.BytesIO(export.to_publish_workbook([("ALL", res, "x")])))["ALL"]
    text = " ".join(str(r[0]) for r in ws.iter_rows(min_row=6, values_only=True) if r[0])
    assert "Colistin: แสดงเป็น %I" in text and "high-level gentamicin" in text
    assert "R = ดื้อโดยธรรมชาติ" in text


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"OK  {name}")
