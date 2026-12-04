"""แจ้งเตือนเมื่อพบเชื้อที่ต้องตรวจสอบ — ตั้งได้ที่ reference/organism_alerts.csv (organism, message).

ผลแจ้งเตือนอยู่ใน dictionary_check.xlsx (sheet warnings) และพิมพ์บนหน้าจอตอนรัน.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ALERTS_PATH = Path(__file__).resolve().parent.parent / "reference" / "organism_alerts.csv"
COLUMNS = ["organism", "n_rows", "raw_values", "message"]


def load_alerts(path: Path = ALERTS_PATH) -> dict[str, str]:
    df = pd.read_csv(path, dtype=str).fillna("")
    return {r["organism"].strip(): r["message"].strip() for _, r in df.iterrows()
            if r["organism"].strip()}


def check(std: pd.DataFrame, alerts: dict[str, str] | None = None) -> pd.DataFrame:
    """คืนตารางแจ้งเตือน 1 แถวต่อเชื้อที่พบ: จำนวนแถว, ค่าดิบในไฟล์ที่ถูกแปลงมา, ข้อความ."""
    alerts = load_alerts() if alerts is None else alerts
    rows = []
    for org, msg in alerts.items():
        hit = std[std["organism"] == org]
        if hit.empty:
            continue
        raw = hit["organism_raw"].value_counts() if "organism_raw" in hit.columns else pd.Series(dtype=int)
        rows.append({"organism": org, "n_rows": len(hit),
                     "raw_values": ", ".join(f"{v} ({n})" for v, n in raw.items()),
                     "message": msg})
    return pd.DataFrame(rows, columns=COLUMNS)
