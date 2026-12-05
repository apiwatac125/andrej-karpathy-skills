"""แจ้งเตือนเมื่อพบเชื้อที่ต้องตรวจสอบ — ตั้งได้ที่ reference/organism_alerts.csv (organism, message).

ผลแจ้งเตือนอยู่ใน dictionary_check.xlsx (sheet warnings) และพิมพ์บนหน้าจอตอนรัน.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ALERTS_PATH = Path(__file__).resolve().parent.parent / "reference" / "organism_alerts.csv"
COLUMNS = ["organism", "n_rows", "raw_values", "message"]
CLINDA_CHECK_GROUPS = ("Beta-hemolytic Streptococci",)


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


def clindamycin_check(std: pd.DataFrame, rollup_groups: dict[str, str] | None = None) -> pd.DataFrame:
    """Staphylococcus / S. pneumoniae / beta-hemolytic streptococci ที่ Erythromycin R แต่ Clindamycin S
    (หลังแก้ iMLSB แล้ว) -> เตือนให้ยืนยันว่าแลปทำ D-test และส่งผลที่แก้แล้ว (CLSI M39 ข้อ 3.7)."""
    if not {"Erythromycin", "Clindamycin"} <= set(std.columns):
        return pd.DataFrame(columns=COLUMNS)
    if rollup_groups is None:
        from .rollup import load_rollup_groups
        rollup_groups = load_rollup_groups()
    org = std["organism"].astype(str)
    target = (org.str.contains("Staphylococc") | (org == "Streptococcus pneumoniae")   # รวม CoNS
              | org.map(lambda o: rollup_groups.get(o) in CLINDA_CHECK_GROUPS))
    hit = std[target & (std["Erythromycin"] == "R") & (std["Clindamycin"] == "S")]
    if hit.empty:
        return pd.DataFrame(columns=COLUMNS)
    vc = hit["organism"].value_counts()
    return pd.DataFrame([{
        "organism": "Erythromycin R / Clindamycin S", "n_rows": len(hit),
        "raw_values": ", ".join(f"{v} ({n})" for v, n in vc.items()),
        "message": "ต้องทำ D-test (inducible clindamycin resistance) — ถ้าผลบวก clindamycin ต้องเป็น R "
                   "(CLSI M39 ข้อ 3.7) ตรวจว่าไฟล์จากแลปเป็นผลที่แก้แล้ว",
    }], columns=COLUMNS)
