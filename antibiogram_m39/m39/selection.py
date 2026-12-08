"""เลือกขอบเขตรายงานจากข้อมูลจริง (ใช้กับหน้าเว็บ app.py): specimen / กลุ่ม ward / ward / โรงพยาบาลในสังกัด.

- ตัวเลือก = ค่าที่พบในไฟล์ data (หลังแปลงด้วย dictionary และตัดแถวที่ไม่ใช้แล้ว) พร้อมจำนวนแถว
- ward = ค่าในไฟล์ตรง ๆ · กลุ่ม ward = ชื่อกลุ่มใน dictionary sheet wards (ward หนึ่งอยู่ได้หลายกลุ่ม)
  เลือกกลุ่ม = ทุก ward ในกลุ่มนั้น · เลือกทั้งกลุ่มและ ward = เฉพาะ ward ที่อยู่ในกลุ่มที่เลือก
- ไม่เลือกค่าใดในหัวข้อนั้น = ใช้ทุกค่า (รวมแถวที่ค่าว่าง)
- ผล: sheet รวมตามที่เลือก 1 sheet แล้วแยก sheet ละค่า เฉพาะหัวข้อที่เลือกไว้ตั้งแต่ 2 ค่าขึ้นไป
  (เลือกค่าเดียว = sheet รวมคือค่านั้นอยู่แล้ว)
"""

from __future__ import annotations

import re

import pandas as pd

from . import pipeline

FIELDS = {"specimen": "Specimen", "ward_group": "Ward group", "ward": "Ward", "hospital": "Hospital"}
FILTER_KW = {"specimen": "specimens", "ward": "wards", "hospital": "hospitals"}   # กลุ่ม ward -> wards
ORIGINS = ["CAI", "HAI"]
RESERVED = ("MDR", "Details")       # sheet ที่ export.to_publish_workbook ใช้เอง
_BAD_CHARS = re.compile(r"[\[\]:*?/\\]")


def ward_members(ward_groups: pd.DataFrame | None) -> dict[str, list[str]]:
    """ตาราง ward_groups ของ pipeline.prepare (log["ward_groups"]) -> {กลุ่ม: [ward ในข้อมูล]} เรียงกลุ่มใหญ่ -> เล็ก."""
    if ward_groups is None:
        return {}
    g = ward_groups.dropna(subset=["ward_group"])
    order = g.groupby("ward_group")["n_rows"].sum().sort_values(ascending=False, kind="stable").index
    return {k: g.loc[g["ward_group"] == k, "ward"].tolist() for k in order}


def options(std: pd.DataFrame, ward_groups: pd.DataFrame | None = None) -> dict[str, pd.DataFrame]:
    """{หัวข้อ: DataFrame(value, n_rows)} เรียงมาก -> น้อย — หัวข้อที่ไม่มีข้อมูลเลยไม่คืน."""
    out = {}
    for field in FIELDS:
        if field == "ward_group":
            vc = pd.Series({g: int(std["ward"].isin(w).sum()) for g, w in ward_members(ward_groups).items()},
                           dtype=int)
        elif field in std.columns:
            vc = std[field].dropna().value_counts()
        else:
            continue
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


def plan(chosen: dict, split_origin: bool = False,
         ward_groups: pd.DataFrame | None = None) -> list[tuple[str, str, dict]]:
    """chosen = {หัวข้อ: [ค่าที่เลือก]} -> [(ชื่อ sheet, ขอบเขต, kwargs ของ pipeline.finalize)]."""
    chosen = {f: list(chosen[f]) for f in FIELDS if chosen.get(f)}
    members = ward_members(ward_groups)

    def kwargs(sel, origins):
        kw = {FILTER_KW[f]: v for f, v in sel.items() if f in FILTER_KW}
        if "ward_group" in sel:   # กลุ่ม -> ward ในกลุ่ม (เลือก ward ด้วย = เฉพาะ ward ที่อยู่ในกลุ่ม)
            in_groups = dict.fromkeys(w for g in sel["ward_group"] for w in members.get(g, []))
            kw["wards"] = [w for w in sel.get("ward", in_groups) if w in in_groups]
        return dict(kw, origins=origins)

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


def build_sections(std, ab_cols, settings, chosen: dict, split_origin: bool = False, steps=None,
                   ward_groups: pd.DataFrame | None = None):
    """คืน sections สำหรับ export.to_publish_workbook: [(ชื่อ sheet, Result, ขอบเขต)]."""
    return [(name, pipeline.finalize(std, ab_cols, settings, steps=steps, **kw), label)
            for name, label, kw in plan(chosen, split_origin, ward_groups)]
