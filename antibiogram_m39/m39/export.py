"""ส่งออกผล antibiogram เป็น Excel รูปแบบเดียวกับไฟล์ publish ของโรงพยาบาล.

หน้าตา:
- แถวหัวเรื่อง + ขอบเขต
- หัวตารางเขียว (006600 ตัวอักษรขาว): แถว class (merge) + แถวชื่อยา
- แต่ละเชื้อ 2 แถว: บน = %S, ล่าง = จำนวน N (ระบายสีตามแบนด์ %S)
- ช่อง intrinsic = "R"
- คอลัมน์ Organism Name, Quality (จำนวนรวม)

to_paired_excel() ออกไฟล์เดียว 3 แผ่น: Annual (รายปี) + Rolling (ย้อนหลัง N เดือน) + Compare (Δ).
"""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

REF_DIR = Path(__file__).resolve().parent.parent / "reference"
CLASSES_PATH = REF_DIR / "antibiotics.csv"

# สีตามแบนด์ %S (ตรงกับไฟล์ publish)
GREEN, YELLOW, ORANGE, RED, GREY = "FF92D050", "FFFFFF00", "FFFFC000", "FFFF0000", "FF7F7F7F"
HEAD = "FF006600"
THIN = Side(style="thin", color="FFBFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _band_fill(pct: float) -> str:
    if pct >= 90:
        return GREEN
    if pct >= 80:
        return YELLOW
    if pct >= 70:
        return ORANGE
    if pct >= 51:
        return RED
    return GREY


def _load_classes(path: Path = CLASSES_PATH) -> dict[str, tuple[str, int]]:
    df = pd.read_csv(path, dtype={"standard_name": str, "class": str, "order": int})
    return {r["standard_name"].strip(): (r["class"].strip(), int(r["order"]))
            for _, r in df.iterrows()}


def _write_publish_sheet(ws, long_form, drug_name, organism_totals, classes,
                         title="Percentage of susceptible bacteria",
                         scope="All specimen & ward", date_range="",
                         organism_order=None, subsets=None):
    """เขียนตาราง antibiogram รูปแบบ publish ลงใน worksheet ที่ให้มา.

    subsets = {แถวย่อย: แถวหลัก} (เช่น MRSA -> S. aureus) — แถวย่อยแสดงต่อท้ายแถวหลัก.
    """
    subsets = subsets or {}
    # คอลัมน์ยาที่จะแสดง = ยาที่มีในข้อมูล เรียงตาม reference/antibiotics.csv
    # ยาที่ไม่มีใน reference (เพิ่มเองใน dictionary) ไปอยู่ท้ายตาราง class "Other"
    classes = dict(classes)
    present_std = {}
    for ab in long_form["antibiotic"].unique():
        std = drug_name.get(ab, ab)
        if std not in present_std:
            present_std[std] = ab
            classes.setdefault(std, ("Other", 10**6 + len(present_std)))
    ordered = sorted(present_std, key=lambda s: classes[s][1])

    # cell lookup: (organism, std_drug) -> (value, n)
    cell = {}
    for _, r in long_form.iterrows():
        std = drug_name.get(r["antibiotic"], r["antibiotic"])
        if bool(r.get("intrinsic")):
            val = "R"
        elif r["reportable"] and pd.notna(r["pct_susceptible"]):
            val = int(round(float(r["pct_susceptible"])))
        else:
            val = None
        cell[(r["organism"], std)] = (val, int(r["n_tested"]))

    if organism_order:
        organisms = organism_order
    else:
        organisms = []
        for org in sorted((o for o in organism_totals if o not in subsets),
                          key=lambda o: organism_totals.get(o, 0), reverse=True):
            organisms.append(org)
            organisms += [s for s, p in subsets.items() if p == org and s in organism_totals]

    ws.cell(row=1, column=2, value=title)
    ws.cell(row=2, column=2, value=date_range)
    ws.cell(row=3, column=2, value=scope)
    r0 = 4

    head_font = Font(bold=True, color="FFFFFFFF")
    head_fill = PatternFill("solid", fgColor=HEAD)

    def style_head(c):
        c.fill = head_fill; c.font = head_font; c.alignment = CENTER; c.border = BORDER

    ws.merge_cells(start_row=r0, start_column=1, end_row=r0 + 1, end_column=1)
    ws.merge_cells(start_row=r0, start_column=2, end_row=r0 + 1, end_column=2)
    c = ws.cell(row=r0, column=1, value="Organism Name"); style_head(c)
    c = ws.cell(row=r0, column=2, value="Quality"); style_head(c)

    col = 3
    i = 0
    while i < len(ordered):
        cls = classes[ordered[i]][0]
        j = i
        while j < len(ordered) and classes[ordered[j]][0] == cls:
            j += 1
        span = j - i
        if span > 1:
            ws.merge_cells(start_row=r0, start_column=col, end_row=r0, end_column=col + span - 1)
        c = ws.cell(row=r0, column=col, value=cls); style_head(c)
        for k in range(span):
            dc = ws.cell(row=r0 + 1, column=col + k, value=ordered[i + k]); style_head(dc)
        col += span
        i = j

    row = r0 + 2
    for org in organisms:
        top, bot = row, row + 1
        ws.merge_cells(start_row=top, start_column=1, end_row=bot, end_column=1)
        ws.merge_cells(start_row=top, start_column=2, end_row=bot, end_column=2)
        oc = ws.cell(row=top, column=1, value=org)
        oc.alignment = Alignment(vertical="center", wrap_text=True); oc.border = BORDER
        qc = ws.cell(row=top, column=2, value=organism_totals.get(org))
        qc.alignment = CENTER; qc.border = BORDER; qc.font = Font(bold=True)
        for idx, std in enumerate(ordered):
            ccol = 3 + idx
            val, n = cell.get((org, std), (None, 0))
            tcell = ws.cell(row=top, column=ccol)
            bcell = ws.cell(row=bot, column=ccol)
            tcell.alignment = CENTER; bcell.alignment = CENTER
            tcell.border = BORDER; bcell.border = BORDER
            if val == "R":
                tcell.value = "R"
            elif val is not None:
                tcell.value = val
                bcell.value = n
                bcell.fill = PatternFill("solid", fgColor=_band_fill(val))
        row += 2

    for k, note in enumerate(_footnotes(long_form, drug_name, organisms, ordered, subsets), start=1):
        ws.cell(row=row + k, column=1, value=note)

    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 8
    for idx in range(len(ordered)):
        ws.column_dimensions[get_column_letter(3 + idx)].width = 6
    return ordered


def _footnotes(long_form, drug_name, organisms, drugs, subsets) -> list[str]:
    """หมายเหตุใต้ตาราง — แสดงเฉพาะข้อที่เกี่ยวกับแถว/คอลัมน์ที่อยู่ในตารางนี้."""
    drugs, orgs = set(drugs), set(organisms)
    shown = {(r["organism"], drug_name.get(r["antibiotic"], r["antibiotic"])) for _, r in long_form.iterrows()}
    notes = ["( ) = จำนวนเชื้อที่ทดสอบ"]
    if long_form["intrinsic"].eq(True).any():
        notes.append("R = ดื้อโดยธรรมชาติ หรือถือว่าดื้อตามกติกา (CLSI M100 Appendix B)")
    if "Colistin" in drugs:
        notes.append("Colistin: แสดงเป็น %I (ร้อยละ intermediate) เพราะ CLSI M100 ไม่มีหมวด susceptible สำหรับ colistin")
    if "Gentamicin" in drugs and any(o.startswith("Enterococcus") for o in orgs):
        notes.append("Enterococcus: Gentamicin = การทดสอบ high-level gentamicin (synergy)")
    if any(o.startswith("Pseudomonas") and (o, "Amikacin") not in shown for o in orgs) and "Amikacin" in drugs:
        notes.append("Pseudomonas aeruginosa: Amikacin รายงานเฉพาะเชื้อจากปัสสาวะ (CLSI M100) — ดูตาราง Urine")
    if any(o.startswith(("Salmonella", "Shigella")) for o in orgs):
        notes.append("Salmonella/Shigella: ไม่แสดง aminoglycoside, cephalosporin รุ่น 1-2 และ cephamycin "
                     "เพราะไม่ได้ผลทางคลินิก (CLSI M100 Appendix B)")
    sub = {s for s in subsets if s in orgs}
    if any(s.endswith(("(MRSA)", "(MSSA)")) for s in sub):
        notes.append("MRSA/MSSA = S. aureus ที่ Oxacillin หรือ Cefoxitin ดื้อ/ไม่ดื้อ — แต่ละแถวนับ first isolate "
                     "ต่อผู้ป่วยของชุดนั้นเอง ผลรวมจึงอาจมากกว่าแถว S. aureus (CLSI M39 ข้อ 3.10.2)")
    if any(subsets[s] == "Coagulase Negative Staphylococci" for s in sub):
        notes.append("S. epidermidis / S. lugdunensis แสดงแยกเมื่อมีตั้งแต่ 30 isolate ขึ้นไป และยังนับรวมในแถว CoNS")
    return notes


def _write_mdr_sheet(wb, mdr_df):
    ws2 = wb.create_sheet("MDR")
    ws2.cell(row=1, column=1, value="จำนวน isolate ตาม MDR type").font = Font(bold=True)
    headers = list(mdr_df.columns)
    for j, h in enumerate(headers, start=1):
        c = ws2.cell(row=2, column=j, value=h)
        c.font = Font(bold=True, color="FFFFFFFF"); c.fill = PatternFill("solid", fgColor=HEAD)
        c.alignment = CENTER; c.border = BORDER
    for i, (_, r) in enumerate(mdr_df.iterrows(), start=3):
        for j, h in enumerate(headers, start=1):
            cc = ws2.cell(row=i, column=j, value=r[h])
            cc.border = BORDER
            if j > 1:
                cc.alignment = CENTER
    ws2.column_dimensions["A"].width = 28


def _write_compare_sheet(wb, cmp_df, drop_flag: int = -10):
    """แผ่นเทียบ %S รายปี vs rolling — แถวที่ไวลดลง ≥10 จุด (Δ ≤ −10) ไฮไลต์แดงอ่อน."""
    ws = wb.create_sheet("Compare")
    note = ("เทียบ %S: รายปี → rolling (ย้อนหลัง) · Δ = rolling − รายปี "
            "(ติดลบ = ไวลดลง/ดื้อเพิ่ม) · แถวแดง = ลดลง ≥ 10 จุด ควรเฝ้าระวัง")
    ws.cell(row=1, column=1, value=note).font = Font(italic=True, color="FF7F7F7F")
    cols = ["Organism", "Antibiotic", "%S รายปี", "N รายปี", "%S rolling", "N rolling", "Δ"]
    hr = 2
    for j, h in enumerate(cols, start=1):
        c = ws.cell(row=hr, column=j, value=h)
        c.font = Font(bold=True, color="FFFFFFFF"); c.fill = PatternFill("solid", fgColor=HEAD)
        c.alignment = CENTER; c.border = BORDER
    for i, (_, r) in enumerate(cmp_df.iterrows(), start=hr + 1):
        vals = [r["organism"], r["antibiotic"], int(r["pct_annual"]), int(r["n_annual"]),
                int(r["pct_rolling"]), int(r["n_rolling"]), int(r["delta"])]
        flag = int(r["delta"]) <= drop_flag
        for j, v in enumerate(vals, start=1):
            cc = ws.cell(row=i, column=j, value=v); cc.border = BORDER
            if j >= 3:
                cc.alignment = CENTER
            if flag:
                cc.fill = PatternFill("solid", fgColor="FFFFC7CE")
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 20
    ws.freeze_panes = f"A{hr + 1}"


def to_publish_excel(
    long_form: pd.DataFrame,
    drug_name: dict[str, str],
    organism_totals: dict[str, int],
    title: str = "Percentage of susceptible bacteria",
    scope: str = "All specimen & ward",
    date_range: str = "",
    organism_order: list[str] | None = None,
    classes_path: Path = CLASSES_PATH,
    mdr_df: pd.DataFrame | None = None,
) -> bytes:
    classes = _load_classes(classes_path)
    wb = Workbook()
    ws = wb.active
    ws.title = "Antibiogram"
    _write_publish_sheet(ws, long_form, drug_name, organism_totals, classes,
                         title=title, scope=scope, date_range=date_range,
                         organism_order=organism_order)
    if mdr_df is not None and not mdr_df.empty:
        _write_mdr_sheet(wb, mdr_df)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def to_publish_workbook(sections, classes_path: Path = CLASSES_PATH,
                        title: str = "Percentage of susceptible bacteria") -> bytes:
    """ไฟล์เดียวหลาย sheet (เหมือนไฟล์ publish ที่มีหลายขอบเขต).

    sections = [(sheet_name, Result, scope_label)] — sheet แรกถือเป็นขอบเขตหลัก
    title = หัวตารางแถวแรกของทุก sheet (หน้าเว็บใส่ชื่อโรงพยาบาลนำหน้า)
    เพิ่ม sheet "MDR" (ของขอบเขตหลัก) และ "Details" (long form ทุกขอบเขต ไว้ตรวจสอบ/ทำ dashboard).
    """
    classes = _load_classes(classes_path)
    wb = Workbook()
    wb.remove(wb.active)
    details = []
    for name, res, scope in sections:
        ws = wb.create_sheet(name[:31])
        _write_publish_sheet(ws, res.long_form, res.drug_name, res.totals, classes, title=title,
                             scope=scope, date_range=res.date_range, subsets=res.subsets)
        d = res.long_form.copy()
        d.insert(0, "scope", scope)
        details.append(d)
    main = sections[0][1]
    if main.mdr is not None and not main.mdr.empty:
        _write_mdr_sheet(wb, main.mdr)
    ws = wb.create_sheet("Details")
    det = pd.concat(details, ignore_index=True)
    ws.append(list(det.columns))
    for row in det.itertuples(index=False):
        ws.append([None if (not isinstance(v, str) and pd.isna(v)) else v for v in row])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


CHECK_SHEETS = [
    ("files", "ไฟล์ที่อ่าน (หลายไฟล์ = รวมกัน) — โฟลเดอร์ย่อยใน data/ = ชื่อโรงพยาบาล"),
    ("steps", "จำนวนแถวหลังแต่ละขั้น"),
    ("warnings", "แจ้งเตือน: พบเชื้อที่ต้องตรวจสอบ (ตั้งได้ที่ reference/organism_alerts.csv)"),
    ("variables", "คอลัมน์ไฟล์แลป: พบ/ไม่พบ ตาม sheet variables"),
    ("hospital_variables", "คอลัมน์ไฟล์ admission: พบ/ไม่พบ"),
    ("antibiotics", "ยาใน dictionary กับคอลัมน์ที่พบในไฟล์ ('-' = ไม่มีในไฟล์)"),
    ("unmatched_organisms", "ค่าเชื้อที่ยังไม่มีใน sheet organisms (ใช้ค่าดิบไปก่อน)"),
    ("unmatched_specimens", "ค่าสิ่งส่งตรวจที่ยังไม่มีใน sheet specimens (ใช้ค่าดิบไปก่อน)"),
    ("ward_groups", "ward ที่พบในข้อมูล + กลุ่มจาก sheet wards (กลุ่มว่าง = ยังไม่ได้จัดกลุ่ม — รายงานตาม ward ได้อยู่แล้ว)"),
    ("unmatched_results", "ค่าผลยาที่ยังไม่มีใน sheet sir_values (ไม่นับ = ถือว่าไม่ได้ทดสอบ)"),
    ("corrections", "ผลรายตัวที่แก้ตามกติกา CLSI ก่อนคำนวณ (iMLSB -> clindamycin R, MRS -> beta-lactam R)"),
    ("excluded_organisms", "ค่าเชื้อที่ตั้งเป็น exclude ใน sheet organisms (เชื้อรา/ยังระบุไม่ได้) — ตัดออก"),
    ("unused_columns", "คอลัมน์ในไฟล์ที่ไม่ได้ใช้ — ถ้าเป็นผลยา ให้เพิ่มใน sheet antibiotics"),
]


def to_check_excel(log: dict) -> bytes:
    """ไฟล์ log ตรวจ dictionary (คล้าย logfile ของ AMASS): sheet summary + ตารางละ sheet."""
    wb = Workbook()
    ws = wb.active
    ws.title = "summary"
    ws.append(["sheet", "รายการ", "คำอธิบาย"])
    for name, desc in CHECK_SHEETS:
        if name in log:
            ws.append([name, len(log[name]), desc])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFFFF"); c.fill = PatternFill("solid", fgColor=HEAD)
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["C"].width = 80
    for name, _ in CHECK_SHEETS:
        if name not in log:
            continue
        df = log[name]
        sh = wb.create_sheet(name)
        sh.append(list(df.columns))
        for c in sh[1]:
            c.font = Font(bold=True)
        for row in df.itertuples(index=False):
            sh.append([None if (not isinstance(v, str) and pd.isna(v)) else v for v in row])
        sh.column_dimensions["A"].width = 32
        sh.column_dimensions["B"].width = 24
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def to_paired_excel(annual_res, rolling_res, scope: str = "All specimen & ward",
                    classes_path: Path = CLASSES_PATH) -> bytes:
    """ไฟล์เดียว 3 แผ่น: Annual (รายปี) · Rolling (ย้อนหลัง) · Compare (Δ rolling−annual).

    annual_res / rolling_res เป็น Result จาก ab.rolling.annual() / ab.rolling.rolling()
    (มี .window ติดมาด้วย).
    """
    from . import rolling as _rolling
    classes = _load_classes(classes_path)
    wb = Workbook()
    wsa = wb.active
    wsa.title = "Annual"
    _write_publish_sheet(wsa, annual_res.long_form, annual_res.drug_name, annual_res.totals,
                         classes, scope=scope, subsets=annual_res.subsets,
                         date_range=getattr(annual_res, "window", {}).get("label", annual_res.date_range))
    wsr = wb.create_sheet("Rolling")
    _write_publish_sheet(wsr, rolling_res.long_form, rolling_res.drug_name, rolling_res.totals,
                         classes, scope=scope, subsets=rolling_res.subsets,
                         date_range=getattr(rolling_res, "window", {}).get("label", rolling_res.date_range))
    _write_compare_sheet(wb, _rolling.compare(annual_res, rolling_res))
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def to_excel_bytes(matrix: pd.DataFrame, long_form: pd.DataFrame) -> bytes:
    """ส่งออกแบบเรียบง่าย (สรุป + รายละเอียด) — ใช้เมื่อไม่ต้องการรูปแบบ publish."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        matrix.to_excel(writer, sheet_name="Antibiogram")
        long_form.to_excel(writer, sheet_name="Details", index=False)
    return buffer.getvalue()
