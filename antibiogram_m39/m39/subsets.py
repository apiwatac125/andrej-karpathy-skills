"""แถวย่อยในตาราง antibiogram — วิเคราะห์แยกชุด (first isolate ของชุดนั้นเอง) แล้วแสดงใต้แถวหลัก.

- Staphylococcus aureus -> (MRSA) / (MSSA): CLSI M39 ข้อ 3.10.2 และตาราง 11 — วิเคราะห์ 3 ชุดแยกกัน
  (S. aureus ทั้งหมด, MRSA, MSSA) แต่ละชุดใช้ first isolate ต่อผู้ป่วยของตัวเอง
  MRSA = Oxacillin หรือ Cefoxitin เป็น R · MSSA = ทดสอบแล้วไม่ R · ไม่ได้ทดสอบทั้งคู่ = ไม่นับ
- Coagulase Negative Staphylococci -> S. epidermidis / S. lugdunensis (breakpoint เฉพาะ):
  M39 ตาราง 11 แนะนำแยกแถวเมื่อจำนวนพอ -> แสดงเมื่อ first isolate >= เกณฑ์ขั้นต่ำ
"""

from __future__ import annotations

import pandas as pd

from . import corrections, dedup

SAU = "Staphylococcus aureus"
MRSA = "Staphylococcus aureus (MRSA)"
MSSA = "Staphylococcus aureus (MSSA)"
CONS = "Coagulase Negative Staphylococci"
CONS_SPLIT = ("Staphylococcus epidermidis", "Staphylococcus lugdunensis")


def build(pre: pd.DataFrame, work: pd.DataFrame, min_isolates: int, dedup_scope=None):
    """pre = แถวในขอบเขตก่อน dedup, work = หลัง dedup/rollup (มี report_organism).

    คืน (DataFrame แถวย่อยที่มี report_organism = ชื่อแถวย่อย, dict ชื่อแถวย่อย -> แถวหลัก).
    """
    reported = set(work["report_organism"])
    parts, parent_of = [], {}

    def take(rows, label, parent, need_min=False):
        if dedup_scope:
            rows = dedup.first_isolate_per_patient(rows, scope=dedup_scope)
        if rows.empty or (need_min and len(rows) < min_isolates):
            return
        parts.append(rows.assign(report_organism=label))
        parent_of[label] = parent

    if SAU in reported:
        sau = pre[pre["organism"] == SAU]
        mr = corrections.methicillin_resistant(sau)
        tested = pd.Series(False, index=sau.index)
        for c in corrections.MR_DRUGS:
            if c in sau.columns:
                tested |= sau[c].isin(["S", "I", "R"])
        take(sau[mr], MRSA, SAU)
        take(sau[tested & ~mr], MSSA, SAU)

    if CONS in reported and "organism_species" in pre.columns:
        cons = pre[pre["organism"] == CONS]
        for sp in CONS_SPLIT:
            take(cons[cons["organism_species"] == sp], sp, CONS, need_min=True)

    extra = pd.concat(parts, ignore_index=True) if parts else work.iloc[0:0]
    return extra, parent_of
