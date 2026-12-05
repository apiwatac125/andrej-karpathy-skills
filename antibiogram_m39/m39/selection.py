"""เลือกขอบเขตรายงานจากข้อมูลจริง (ใช้กับหน้าเว็บ app.py): specimen / ward / โรงพยาบาลในสังกัด.

- ตัวเลือก = ค่าที่พบในไฟล์ data (หลังแปลงด้วย dictionary และตัดแถวที่ไม่ใช้แล้ว) พร้อมจำนวนแถว
- ไม่เลือกค่าใดในหัวข้อนั้น = ใช้ทุกค่า (รวมแถวที่ค่าว่าง)
- ผล: sheet รวมตามที่เลือก 1 sheet แล้วแยก sheet ละค่า เฉพาะหัวข้อที่เลือกไว้ตั้งแต่ 2 ค่าขึ้นไป
  (เลือกค่าเดียว = sheet รวมคือค่านั้นอยู่แล้ว)
"""

from __future__ import annotations

import re

import pandas as pd

from . import pipeline

FIELDS = {"specimen": "Specimen", "ward": "Ward", "hospital": "Hospital"}
FILTER_KW = {"specimen": "specimens", "ward": "wards", "hospital": "hospitals"}
ORIGINS = ["CAI", "HAI"]
RESERVED = ("MDR", "Details")       # sheet ที่ export.to_publish_workbook ใช้เอง
_BAD_CHARS = re.compile(r"[\[\]:*?/\\]")


def options(std: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """{หัวข้อ: DataFrame(value, n_rows)} เรียงมาก -> น้อย — หัวข้อที่ไม่มีข้อมูลเลยไม่คืน."""
    out = {}
    for field in FIELDS:
        if field not in std.columns:
            continue
        vc = std[field].dropna().value_counts()
        if len(vc):
            out[field] = pd.DataFrame({"value": list(vc.index), "n_rows": vc.values.astype(int)})
    return out


def scope_label(chosen: dict) -> str:
    parts = [f"{FIELDS[f]}: {', '.join(map(str, v))}" for f, v in chosen.items() if v]
    return " · ".join(parts) or "All specimen & ward"


def sheet_names(raw: list[str]) -> list[str]:
    """ชื่อ sheet ที่ Excel ยอมรับ: ไม่มี []:*?/\\ , ยาวไม่เกิน 31 ตัว, ไม่ซ้ำ (ไม่สนตัวพิมพ์)."""
    used = {n.lower() for n in RESERVED}
    out = []
    for r in raw:
        base = _BAD_CHARS.sub("-", str(r)).strip().strip("'")[:31].strip() or "Sheet"
        name, i = base, 2
        while name.lower() in used:
            suffix = f" ({i})"
            name = base[:31 - len(suffix)] + suffix
            i += 1
        used.add(name.lower())
        out.append(name)
    return out


def plan(chosen: dict, split_origin: bool = False) -> list[tuple[str, str, dict]]:
    """chosen = {หัวข้อ: [ค่าที่เลือก]} -> [(ชื่อ sheet, ขอบเขต, kwargs ของ pipeline.finalize)]."""
    chosen = {f: list(chosen[f]) for f in FIELDS if chosen.get(f)}

    def kwargs(sel, origins):
        return dict({FILTER_KW[f]: v for f, v in sel.items()}, origins=origins)

    label = scope_label(chosen)
    rows = [("Selected" if chosen else "ALL", label, kwargs(chosen, ORIGINS))]
    if split_origin:
        rows += [(o, f"{label} - {o}", kwargs(chosen, [o])) for o in ORIGINS]
    for field, values in chosen.items():
        if len(values) < 2:
            continue
        for v in values:
            sub = dict(chosen, **{field: [v]})
            rows.append((str(v), scope_label(sub), kwargs(sub, ORIGINS)))
    names = sheet_names([r[0] for r in rows])
    return [(n, label, kw) for n, (_, label, kw) in zip(names, rows)]


def build_sections(std, ab_cols, settings, chosen: dict, split_origin: bool = False, steps=None):
    """คืน sections สำหรับ export.to_publish_workbook: [(ชื่อ sheet, Result, ขอบเขต)]."""
    return [(name, pipeline.finalize(std, ab_cols, settings, steps=steps, **kw), label)
            for name, label, kw in plan(chosen, split_origin)]
