"""หน้าเว็บในเครื่อง (Streamlit): อ่านไฟล์ใน data/ (หลายไฟล์ / โฟลเดอร์ละโรงพยาบาลได้)
-> เลือก specimen / กลุ่ม ward / ward / โรงพยาบาลในสังกัด
-> output/antibiogram.xlsx (sheet รวมตามที่เลือก + แยก sheet ละค่า).

เปิด: ดับเบิลคลิก run_antibiogram_app.bat (หรือ python -m streamlit run app.py)
ข้อมูลไม่ออกนอกเครื่อง — .streamlit/config.toml ผูกหน้าเว็บไว้ที่ localhost
หน้าตา: สี/ฟอนต์ใน .streamlit/config.toml ([theme.light] / [theme.dark] — สลับที่เมนู ⋮) + static/app.css
"""

from __future__ import annotations

from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

import run_antibiogram as runner
from m39 import dictionary, export, pipeline, selection
from m39.settings import SETTINGS_PATH, load_settings

STATIC = Path(__file__).resolve().parent / "static"


def _stamp(path: Path | None):
    return (str(path), path.stat().st_mtime) if path else None


@st.cache_data(show_spinner="กำลังอ่านไฟล์ข้อมูล...")
def _prepare(micro, his, micro_dict, his_dict, settings_file):
    """อ่าน + แปลงด้วย dictionary (cache ตาม path และเวลาแก้ไฟล์ — แก้ไฟล์แล้วอ่านใหม่เอง)."""
    settings = load_settings(Path(settings_file[0]))
    his_src = runner.sources([Path(p) for p, _ in his], settings)
    return pipeline.prepare(
        runner.sources([Path(p) for p, _ in micro], settings), settings,
        micro_dict=dictionary.MicroDictionary.load(Path(micro_dict[0])),
        his_df=his_src or None,
        his_dict=dictionary.HospitalDictionary.load(Path(his_dict[0])) if his_src else None)


def _facts(rows: list[tuple[str, str]]) -> str:
    items = "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in rows)
    return f'<dl class="facts">{items}</dl>'


def _file_list(files: pd.DataFrame, kind: str) -> str:
    """บรรทัดละไฟล์ พร้อมจำนวนแถว (ไฟล์ในโฟลเดอร์ย่อยแสดงชื่อโฟลเดอร์ = โรงพยาบาลนำหน้า)."""
    return "\n".join(f"{r.file} ({r.n_rows:,} แถว)" for r in files[files["data"] == kind].itertuples())


def _band(value) -> str:
    """สีพื้นช่อง %S ในตารางตัวอย่าง = แบนด์เดียวกับไฟล์ publish (m39/export.py)."""
    if isinstance(value, str) and value.isdigit():
        return f"background-color: #{export._band_fill(int(value))[2:]}; color: #000"
    return ""


def _legend(min_iso: int) -> str:
    bands = [(95, "90 ขึ้นไป"), (85, "80–89"), (75, "70–79"), (60, "51–69"), (50, "50 ลงมา")]
    items = "".join(f'<li><span class="swatch" style="--swatch: #{export._band_fill(p)[2:]}"></span>'
                    f"{escape(text)}</li>" for p, text in bands)
    items += ("<li><b>R</b> ดื้อโดยธรรมชาติ (intrinsic)</li>"
              f"<li>ช่องว่าง: N น้อยกว่า {min_iso}</li>")
    return f'<ul class="legend" aria-label="ความหมายของสีในตาราง">{items}</ul>'


st.set_page_config(page_title="Antibiogram (CLSI M39)", layout="wide")
st.html(f"<style>{(STATIC / 'app.css').read_text(encoding='utf-8')}</style>")
st.title("Antibiogram (CLSI M39)")

micro_paths = runner.find_data("microbiology_data")
his_paths = runner.find_data("hospital_admission_data")
if not micro_paths:
    st.error("ไม่พบไฟล์แลป — วางไฟล์ไว้ที่ data/microbiology_data.xlsx (หรือ .xls / .csv / .dbf) "
             "แล้วรีเฟรชหน้านี้")
    st.caption("หลายไฟล์ได้: microbiology_data_1.xlsx, microbiology_data_2.xlsx ... "
               "หรือแยกโฟลเดอร์ละโรงพยาบาล data/<ชื่อโรงพยาบาล>/ · "
               "ไฟล์ admission (hospital_admission_data.*) ไม่บังคับ ใช้แยก CAI/HAI ถ้ามี")
    st.stop()

# ไฟล์ทุกไฟล์ที่ใช้คำนวณ (path + เวลาแก้): แก้ไฟล์ใด = อ่านใหม่ และผลที่สร้างไว้ต้องสร้างใหม่
files = (tuple(map(_stamp, micro_paths)), tuple(map(_stamp, his_paths)), _stamp(dictionary.MICRO_PATH),
         _stamp(dictionary.HOSPITAL_PATH), _stamp(SETTINGS_PATH))
try:
    std, ab_cols, steps, log = _prepare(*files)
except dictionary.DictionaryError as e:
    message, _, table = str(e).partition("\n")
    st.error(message)
    if table:
        st.code(table, language=None)
    st.stop()
settings = load_settings(SETTINGS_PATH)
min_iso = int(settings.get("reporting", {}).get("min_isolates", 30))

# ── 1. ข้อมูลที่อ่านได้ ─────────────────────────────────────────────────────
st.subheader("1. ข้อมูลในโฟลเดอร์ data")
st.html(_facts([
    ("ไฟล์แลป", _file_list(log["files"], "แลป")),
    ("ไฟล์ admission", _file_list(log["files"], "admission") or "ไม่มี (hospital_admission_data.*)"),
    ("ใช้วิเคราะห์ได้", f"{len(std):,} แถว"),
    ("ยา", f"{len(ab_cols)} ตัว"),
    ("ช่วงวันที่", pipeline.date_range_str(std) or "-"),
]))

unmatched = {"เชื้อ": "unmatched_organisms", "สิ่งส่งตรวจ": "unmatched_specimens", "ผลยา": "unmatched_results"}
missing = [f"{label} {len(log[k])} ค่า" for label, k in unmatched.items() if len(log[k])]
if missing:
    st.warning("ค่าที่ยังไม่มีใน dictionary: " + ", ".join(missing)
               + " — ดูรายละเอียดใน dictionary_check.xlsx")
for w in log["warnings"].itertuples(index=False):
    st.warning(f"{w.organism} {w.n_rows} แถว ({w.raw_values}): {w.message}")
st.download_button("ดาวน์โหลด dictionary_check.xlsx", export.to_check_excel(log),
                   file_name="dictionary_check.xlsx")

# ── 2. เลือกขอบเขต ─────────────────────────────────────────────────────────
st.subheader("2. เลือกขอบเขตรายงาน")
hospital_name = st.text_input("ชื่อโรงพยาบาล (แสดงที่หัวตารางทุก sheet)").strip()

opts = selection.options(std, log["ward_groups"])
headers = {"specimen": "สิ่งส่งตรวจ (specimen)", "ward_group": "กลุ่ม ward", "ward": "หอผู้ป่วย (ward)",
           "hospital": "โรงพยาบาลในสังกัด"}
variable_of = {"specimen": "specimen_type", "ward_group": "ward", "ward": "ward",
               "hospital": "affiliated_hospital"}
chosen = {}
# 2 แถว x 2 ช่อง: ช่องกว้างพอให้เลือกหลาย ward (4 ช่องในแถวเดียวแคบจนตัวที่เลือกล้นช่อง)
cells = [(col, field) for row in (("specimen", "hospital"), ("ward_group", "ward"))
         for col, field in zip(st.columns(2), row)]
for col, field in cells:
    with col:
        if field not in opts:
            grouping = field == "ward_group" and "ward" in opts   # มี ward แต่ยังไม่ได้จัดกลุ่ม
            st.multiselect(headers[field], [], disabled=True, key=f"none_{field}",
                           placeholder="ยังไม่ได้จัดกลุ่ม" if grouping else "ไม่มีข้อมูลนี้ในไฟล์")
            st.caption("จัดกลุ่มที่ dictionary sheet wards: A = ชื่อกลุ่ม, B = ward ในไฟล์" if grouping else
                       f"ใส่ชื่อคอลัมน์ในไฟล์ที่ dictionary sheet variables แถว {variable_of[field]}")
            continue
        counts = dict(zip(opts[field]["value"], opts[field]["n_rows"]))
        chosen[field] = st.multiselect(
            headers[field], list(counts), key=f"pick_{field}",
            format_func=lambda v, c=counts: f"{v} ({c[v]:,})",
            placeholder="ทั้งหมด (ไม่เลือก = ใช้ทุกค่า)")
st.caption("ตัวเลขในวงเล็บคือจำนวนแถวก่อนตัด isolate ซ้ำ "
           "เลือกตั้งแต่ 2 ค่าในหัวข้อใด จะได้ sheet แยกค่าละ 1 sheet ต่อจาก sheet รวม")

has_origin = bool(his_paths) or bool(std["admit_datetime"].notna().any())
split_origin = has_origin and st.checkbox("เพิ่ม sheet CAI / HAI ของขอบเขตที่เลือก", value=True)
plan = selection.plan(chosen, split_origin, log["ward_groups"])

# ── 3. สร้างไฟล์ ───────────────────────────────────────────────────────────
st.subheader("3. สร้างไฟล์ผล")
st.write("sheet ที่จะได้: " + ", ".join(name for name, _, _ in plan) + ", Details (+ MDR ถ้ามี)")

signature = (hospital_name, tuple((f, tuple(v)) for f, v in chosen.items()), split_origin, files)
built = st.session_state.get("built")
current = bool(built and built[0] == signature)
# ปุ่มหลัก (สีเต็ม) มีทีละปุ่ม: ก่อนสร้าง = สร้าง, หลังสร้าง = ดาวน์โหลด
if st.button("สร้าง antibiogram", key="build", type="secondary" if current else "primary"):
    with st.spinner("กำลังคำนวณ..."):
        sections = selection.build_sections(std, ab_cols, settings, chosen, split_origin, steps,
                                            log["ward_groups"])
        title = "Percentage of susceptible bacteria"
        data = export.to_publish_workbook(sections, title=f"{hospital_name} — {title}"
                                          if hospital_name else title)
        out_dir = runner.HERE / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        try:
            (out_dir / "antibiogram.xlsx").write_bytes(data)
            (out_dir / "dictionary_check.xlsx").write_bytes(export.to_check_excel(log))
            locked = None
        except PermissionError as e:   # Windows: เปิดไฟล์นี้ค้างใน Excel -> เขียนทับไม่ได้
            locked = Path(e.filename).name
    st.session_state["built"] = (signature, data, sections[0], locked)
    st.rerun()

if current:
    _, data, (name, res, label), locked = built
    if locked:
        st.warning(f"บันทึก {locked} ลงโฟลเดอร์ output ไม่ได้ เพราะเปิดไฟล์นี้ค้างใน Excel อยู่ — "
                   "ปิดไฟล์แล้วกด 'สร้าง antibiogram' อีกครั้ง หรือดาวน์โหลดจากปุ่มด้านล่าง")
    else:
        st.success(f"บันทึกแล้ว: {runner.HERE / 'output' / 'antibiogram.xlsx'}")
    st.download_button("ดาวน์โหลด antibiogram.xlsx", data, file_name="antibiogram.xlsx", type="primary")
    st.markdown(f"**ตัวอย่าง sheet {name}** — {label}")
    table = res.matrix.apply(lambda col: col.map(
        lambda v: v if isinstance(v, str) else ("" if pd.isna(v) else f"{int(v)}")))
    table.insert(0, "N", pd.Series(res.totals).reindex(table.index).fillna(0).astype(int))
    table.index.name = "เชื้อ"
    table = table.sort_values("N", ascending=False)
    st.dataframe(table.style.apply(lambda c: [_band(v) for v in c], subset=list(table.columns[1:])))
    st.html(_legend(min_iso))
elif built:
    st.info("เปลี่ยนตัวเลือกแล้ว — กด 'สร้าง antibiogram' อีกครั้ง")

st.divider()
st.caption("© 2026 นาย อภิวัฒน์ พรศิริวัฒนากุล · สงวนลิขสิทธิ์ ห้ามทำซ้ำหรือแจกจ่ายโดยไม่ได้รับอนุญาต "
           "(ดู LICENSE และ NOTICE.md) · ผลใช้ประกอบการตัดสินใจ ต้องให้ผู้เชี่ยวชาญตรวจทานก่อนใช้")
