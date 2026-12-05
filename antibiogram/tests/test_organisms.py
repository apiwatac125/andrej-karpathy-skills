"""เทสต์ชื่อเชื้อ (config/organisms.csv, โปรไฟล์ MLAB) — B1-B4.

- B1 Streptococcus ที่ไม่ถึงเกณฑ์ rollup แยกเป็น "Streptococcus viridans group" กับ
     "Beta-hemolytic Streptococci" (ไม่ใช่ "Streptococcus species")
- B2 ชื่อเชื้อเดียวกันหลายแบบ (เช่น Aeromonas hydrophila / ... complex) ถูกรวมเป็นชื่อเดียวก่อนตัดซ้ำ
- B3 "S. aureus complex (S.argenteus)" -> S. argenteus และมีแจ้งเตือน
- B4 เชื้อรา/ยังระบุเชื้อไม่ได้ (exclude) ถูกตัดออกแม้มีผลยา

รัน: python tests/test_organisms.py หรือ pytest
"""
import io
import json
import sys
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from ab import config as cfg, dictionary, export, grouping, pipeline, rollup  # noqa: E402

PROF = json.loads((HERE / "config" / "mlab_profile.json").read_text(encoding="utf-8"))
AB = ["MEM", "VA"]

# (HN, วันที่ส่งตรวจ, ชื่อเชื้อ CORGANISM, โค้ด ORGANISM)
ROWS = [
    ("1001", "2025-01-05", "Aeromonas hydrophila", "ARMHDR"),
    ("1001", "2025-01-20", "Aeromonas hydrophila complex", "ARMHDC"),      # คนเดิม ชื่อต่าง -> ซ้ำ
    ("1002", "2025-01-05", "Staphylococcus aureus complex (S.argenteus)", "STPACA"),
    ("1003", "2025-01-05", "Staphylococcus argenteus", "STPART"),
    ("1004", "2025-01-05", "Staphylococcus aureus complex", "STPACA"),
    ("1005", "2025-01-05", "Candida albicans", "CNDALB"),                  # เชื้อรา -> exclude
    ("1006", "2025-01-05", "Unidentified Gram Positive Cocci", "*G+CUN"),  # ยังระบุไม่ได้ -> exclude
    ("1007", "2025-01-05", "viridans group Streptococci", "STTVRD"),
    ("1008", "2025-01-05", "Streptococcus mitis/oralis", "STTMTO"),
    ("1009", "2025-01-05", "Streptococcus anginosus", "STTANG"),
    ("1010", "2025-01-05", "Streptococcus pyogenes (Strep. group A)", "STTPGN"),
    ("1011", "2025-01-05", "Streptococcus agalactiae (Strep. Group B)", "STTAGL"),
    ("1012", "2025-01-05", "Streptococcus dysgalactiae", "STTDSG"),
]


def _raw():
    return pd.DataFrame([{"HN": hn, "SPCDATE": pd.Timestamp(d), "CORGANISM": org, "ORGANISM": code,
                          "CSOURCE_A": "Hemoculture-Blood", "CWARD": "OPD", "MEM": "S", "VA": "S"}
                         for hn, d, org, code in ROWS])


def _prepare():
    return pipeline.prepare(_raw(), PROF["col_map"], AB, cfg.load_conditions())


def test_b2_same_organism_one_name():
    std, _ = _prepare()
    assert set(std[std["hn"] == "1001"]["organism"]) == {"Aeromonas hydrophila complex"}
    res = pipeline.finalize(std, AB, cfg.load_conditions())
    assert res.totals["Aeromonas species"] == 1          # 2 แถวคนเดิม = 1 isolate


def test_b3_argenteus_and_warning():
    std, steps = _prepare()
    org = dict(zip(std["hn"], std["organism"]))
    assert org["1002"] == org["1003"] == "Staphylococcus argenteus"
    assert org["1004"] == "Staphylococcus aureus"
    assert steps["alert: Staphylococcus argenteus"] == 2
    msgs = [m for level, m in pipeline.notices(steps) if level == "warning"]
    assert len(msgs) == 1 and msgs[0].startswith("Staphylococcus argenteus 2 isolate")


def test_b4_exclude_fungi_and_unidentified():
    std, steps = _prepare()
    assert dictionary.EXCLUDE not in set(std["organism"])
    assert not std["hn"].isin(["1005", "1006"]).any()
    assert steps["after_ast_filter"] - steps["after_exclude_filter"] == 2


def test_b1_viridans_vs_beta_hemolytic():
    std, _ = _prepare()
    res = pipeline.finalize(std, AB, cfg.load_conditions())
    assert res.totals["Streptococcus viridans group"] == 3     # viridans + mitis/oralis + anginosus
    assert res.totals["Beta-hemolytic Streptococci"] == 3      # group A + group B + dysgalactiae
    assert "Streptococcus species" not in res.totals
    ws = load_workbook(io.BytesIO(export.to_publish_excel(res.long_form, res.drug_name, res.totals))).active
    names = {r[0] for r in ws.iter_rows(min_row=6, values_only=True) if r[0]}
    assert {"Streptococcus viridans group", "Beta-hemolytic Streptococci"} <= names
    # เชื้อที่ถึงเกณฑ์ยังแยกแถวของตัวเอง
    counts = {"Streptococcus pyogenes (Strep. group A)": 30, "Streptococcus dysgalactiae": 2}
    m = rollup.build_report_mapping(counts, 30, rollup.load_primary(), rollup.load_taxonomy(),
                                    rollup_groups=rollup.load_rollup_groups())
    assert m == {"Streptococcus pyogenes (Strep. group A)": "Streptococcus pyogenes (Strep. group A)",
                 "Streptococcus dysgalactiae": "Beta-hemolytic Streptococci"}


def test_dictionary_names_known_to_config_tables():
    """ชื่อใน config/*.csv ต้องเป็นชื่อที่ organisms.csv ใช้จริง (กันชื่อไม่ตรงแบบ viridans เดิม)."""
    names = set(pd.read_csv(HERE / "config" / "organisms.csv", dtype=str)["standard_name"])
    groups = set(rollup.load_rollup_groups().values()) | set(grouping.load_groups().values())
    used = set(pd.read_csv(HERE / "config" / "primary_organisms.csv")["standard_name"])
    used |= set(pd.read_csv(HERE / "config" / "organism_alerts.csv")["organism"])
    assert used <= names | groups, used - names - groups


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"OK  {name}")
