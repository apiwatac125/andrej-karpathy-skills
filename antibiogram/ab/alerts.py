"""แจ้งเตือนเมื่อพบเชื้อที่ต้องตรวจสอบ — ตั้งได้ที่ config/organism_alerts.csv (organism, message).

จำนวนแถวที่พบเก็บใน steps (คีย์ "alert: <ชื่อเชื้อ>") และแสดงบนหน้าจอ / CLI / daily ETL.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ALERTS_PATH = Path(__file__).resolve().parent.parent / "config" / "organism_alerts.csv"
PREFIX = "alert: "


def load_alerts(path: Path = ALERTS_PATH) -> dict[str, str]:
    if not path.exists():
        return {}
    df = pd.read_csv(path, dtype=str).fillna("")
    return {r["organism"].strip(): r["message"].strip() for _, r in df.iterrows()
            if r["organism"].strip()}


def counts(std: pd.DataFrame, alerts: dict[str, str] | None = None) -> dict[str, int]:
    """จำนวนแถวต่อเชื้อที่ต้องแจ้งเตือน (เฉพาะที่พบ) -> ใส่ใน steps."""
    alerts = load_alerts() if alerts is None else alerts
    vc = std["organism"].value_counts()
    return {PREFIX + org: int(vc[org]) for org in alerts if org in vc.index}


def messages(steps: dict, alerts: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """[("warning", ข้อความ)] ของเชื้อที่พบ."""
    alerts = load_alerts() if alerts is None else alerts
    return [("warning", f"{org} {steps[PREFIX + org]:,} isolate: {msg}")
            for org, msg in alerts.items() if steps.get(PREFIX + org)]
