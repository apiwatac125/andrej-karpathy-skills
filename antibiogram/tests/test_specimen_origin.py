"""เทสต์ไขว้ specimen × CAI/HAI ใน build_summary.

- ได้ stratum แบบ "<specimen> · CAI/HAI" ต่อ specimen + ยังมี "CAI"/"HAI" (All × origin) เดิม
- ยาที่รายงานเฉพาะ specimen (Nitrofurantoin -> Urine) แสดงในทุก origin ของ Urine แต่ไม่โผล่กลุ่มอื่น
"""
import random
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import daily_etl  # noqa: E402
from ab import config as cfg  # noqa: E402


def main():
    conds = cfg.load_conditions()
    rng = random.Random(11)
    rows = []
    for spec in ("Urine", "Blood"):
        for org in ("Escherichia coli", "Klebsiella pneumoniae"):
            for i in range(50):
                rows.append({"hn": f"{spec[0]}{org[0]}{i:05d}", "organism": org, "specimen": spec,
                             "ward": "ICU", "infection_origin": "CAI" if i % 2 else "HAI",
                             "collect_datetime": pd.Timestamp(2026, rng.randint(1, 12), rng.randint(1, 28)),
                             "NI": "S", "MEM": "S"})
    summ = daily_etl.build_summary(pd.DataFrame(rows), ["NI", "MEM"], conds, rolling_months=12)
    strata = set(summ["stratum"])

    # ไขว้ specimen × origin + backward-compat All×origin
    for need in ("All", "Urine", "Blood", "CAI", "HAI",
                 "Urine · CAI", "Urine · HAI", "Blood · CAI", "Blood · HAI"):
        assert need in strata, f"ขาด stratum: {need}"

    # Nitrofurantoin เฉพาะ Urine ทุก origin เท่านั้น
    ni = sorted(summ[summ.drug == "Nitrofurantoin"]["stratum"].unique())
    assert ni == ["Urine", "Urine · CAI", "Urine · HAI"], ni
    # Meropenem มีทั้ง All และกลุ่มไขว้
    mem = set(summ[summ.drug == "Meropenem"]["stratum"])
    assert {"All", "Blood · CAI", "Urine · HAI"} <= mem, mem

    print(f"OK — specimen×origin strata ครบ · Nitrofurantoin={ni}")


if __name__ == "__main__":
    main()
