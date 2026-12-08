"""Report suppression — คู่ (เชื้อ x ยา) ที่ "ไม่ต้องรายงาน" (ซ่อนช่อง เว้นว่าง).

ต่างจาก intrinsic (ที่แสดง "R"): คู่ใน suppress จะไม่ออกในตารางเลย (ไม่มีแถว/ช่องว่าง)
เช่น CLSI ตัด breakpoint gentamicin ของ P. aeruginosa, ยาที่ไม่ได้ผลทางคลินิกกับ Salmonella/Shigella

แก้/เพิ่มได้ที่ config/report_suppress.csv (คอลัมน์: organism, drug, only_report_in_specimen, reason)
- organism ลงท้ายด้วย "*" = ทุกชื่อที่ขึ้นต้นด้วยคำนั้น (เช่น Salmonella* = ทุก serogroup และ Salmonella species)
- only_report_in_specimen = กลุ่ม specimen ที่ยังรายงานได้ (คั่นด้วย ;) เช่น Urine
  -> ซ่อนในตารางอื่นทั้งหมด แต่แสดงในตารางที่กรองเฉพาะ specimen กลุ่มนั้น (เช่น เลือก specimen = Urine อย่างเดียว)
จับคู่ด้วยชื่อมาตรฐาน (เชื้อ = report_organism, ยา = standard drug name) ไม่สนตัวพิมพ์/ช่องว่าง.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
SUPPRESS_PATH = CONFIG_DIR / "report_suppress.csv"


def _key(name: str) -> str:
    return " ".join(str(name).strip().upper().split())


class SuppressTable:
    def __init__(self, rules: list[tuple[str, str, frozenset]]):
        self._rules = rules  # (org_key หรือ prefix ลงท้าย "*", drug_key, specimen groups ที่ยังรายงานได้)

    @classmethod
    def from_csv(cls, path: Path = SUPPRESS_PATH) -> "SuppressTable":
        if not path.exists():
            return cls([])
        df = pd.read_csv(path, dtype=str).fillna("")
        if "only_report_in_specimen" not in df.columns:
            df["only_report_in_specimen"] = ""
        rules = [
            (_key(r["organism"]), _key(r["drug"]),
             frozenset(_key(s) for s in r["only_report_in_specimen"].split(";") if s.strip()))
            for _, r in df.iterrows()
            if r["organism"].strip() and r["drug"].strip()
        ]
        return cls(rules)

    def scoped(self, specimens) -> "SuppressTable":
        """ตารางสำหรับขอบเขตที่กรอง specimen ไว้: กฎที่ specimen ทุกกลุ่มในขอบเขตอยู่ใน
        only_report_in_specimen จะไม่ซ่อน (เช่น ตาราง Urine แสดง amikacin ของ P. aeruginosa)."""
        if not specimens:
            return self
        scope = {_key(s) for s in specimens}
        return SuppressTable([r for r in self._rules if not (r[2] and scope <= r[2])])

    def is_suppressed(self, organism: str, drug: str) -> bool:
        org, d = _key(organism), _key(drug)
        for o, dk, _ in self._rules:
            if dk == d and (o == org or (o.endswith("*") and org.startswith(o[:-1].strip()))):
                return True
        return False


def load_suppress(path: Path = SUPPRESS_PATH) -> SuppressTable:
    return SuppressTable.from_csv(path)
