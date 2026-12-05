"""เทสต์ยาที่รายงานเฉพาะบางกลุ่ม specimen (config/specimen_only_drugs.csv).

ตรวจว่า Nitrofurantoin (NI) คิด %S เฉพาะ stratum = specimen:Urine เท่านั้น
ส่วนยาตัวอื่นยังรายงานครบทุกกลุ่ม (All / specimen อื่น / CAI / HAI).
"""
import random
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import daily_etl  # noqa: E402
from ab import config as cfg  # noqa: E402


def _strata_of(summary, drug):
    d = summary[summary.drug == drug][["stratum_type", "stratum"]].drop_duplicates()
    return sorted((d.stratum_type + ":" + d.stratum).unique())


def main():
    conds = cfg.load_conditions()
    rng = random.Random(7)
    rows = []
    for spec in ("Urine", "Blood"):
        for i in range(40):
            rows.append({"hn": f"{spec[:2]}{i:05d}", "organism": "Escherichia coli",
                         "specimen": spec, "ward": "ICU",
                         "infection_origin": "CAI" if i % 2 else "HAI",
                         "collect_datetime": pd.Timestamp(2026, rng.randint(1, 12), rng.randint(1, 28)),
                         "NI": "S", "MEM": "S"})
    std = pd.DataFrame(rows)
    summ = daily_etl.build_summary(std, ["NI", "MEM"], conds, rolling_months=12)

    # Nitrofurantoin: เฉพาะ Urine เท่านั้น
    assert _strata_of(summ, "Nitrofurantoin") == ["specimen:Urine"], _strata_of(summ, "Nitrofurantoin")
    # ยาอื่น (Meropenem): ต้องมีใน All และกลุ่มอื่นด้วย
    mem = _strata_of(summ, "Meropenem")
    assert "all:All" in mem and "specimen:Blood" in mem, mem
    # ไม่มี Nitrofurantoin หลุดไปกลุ่ม Blood/All/CAI/HAI
    assert not ((summ.drug == "Nitrofurantoin") & (summ.stratum != "Urine")).any()

    print(f"OK — Nitrofurantoin เฉพาะ {_strata_of(summ, 'Nitrofurantoin')} · Meropenem ครบทุกกลุ่ม")


if __name__ == "__main__":
    main()
