"""หน้าเว็บในเครื่อง (Streamlit): อ่านไฟล์ใน data/ -> เลือก specimen / ward / โรงพยาบาลในสังกัด
-> output/antibiogram.xlsx (sheet รวมตามที่เลือก + แยก sheet ละค่า).

เปิด: ดับเบิลคลิก run_antibiogram_app.bat (หรือ python -m streamlit run app.py)
ข้อมูลไม่ออกนอกเครื่อง — .streamlit/config.toml ผูกหน้าเว็บไว้ที่ localhost
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

import run_antibiogram as runner
from m39 import dictionary, export, pipeline, selection
from m39.settings import SETTINGS_PATH, load_settings


def _stamp(path: Path | None):
    return (str(path), path.stat().st_mtime) if path else None


@st.cache_data(show_spinner="กำลังอ่านไฟล์ข้อมูล...")
def _prepare(micro, his, micro_dict, his_dict, settings_file):
    """อ่าน + แปลงด้วย dictionary (cache ตาม path และเวลาแก้ไฟล์ — แก้ไฟล์แล้วอ่านใหม่เอง)."""
    settings = load_settings(Path(settings_file[0]))
    micro_df = runner.read(Path(micro[0]), settings)
    his_df = runner.read(Path(his[0]), settings) if his else None
    std, ab_cols, steps, log = pipeline.prepare(
        micro_df, settings,
        micro_dict=dictionary.MicroDictionary.load(Path(micro_dict[0])),
        his_df=his_df,
        his_dict=dictionary.HospitalDictionary.load(Path(his_dict[0])) if his_df is not None else None)
    return std, ab_cols, steps, log


st.set_page_config(page_title="Antibiogram (CLSI M39)", layout="wide")
st.title("Antibiogram (CLSI M39)")

micro_path = runner.find_data("microbiology_data")
his_path = runner.find_data("hospital_admission_data")
if micro_path is None:
    st.error("ไม่พบไฟล์แลป — วางไฟล์ไว้ที่ data/microbiology_data.xlsx (หรือ .xls / .csv / .dbf) "
             "แล้วกดปุ่ม Rerun หรือรีเฟรชหน้านี้")
    st.stop()

try:
    std, ab_cols, steps, log = _prepare(
        _stamp(micro_path), _stamp(his_path), _stamp(dictionary.MICRO_PATH),
        _stamp(dictionary.HOSPITAL_PATH), _stamp(SETTINGS_PATH))
except dictionary.DictionaryError as e:
    st.error(str(e))
    st.stop()
settings = load_settings(SETTINGS_PATH)

# ── 1. ข้อมูลที่อ่านได้ ─────────────────────────────────────────────────────
st.subheader("1. ข้อมูลในโฟลเดอร์ data")
st.write(f"ไฟล์แลป: **{micro_path.name}** ({steps['input']:,} แถว) · "
         + (f"ไฟล์ admission: **{his_path.name}**" if his_path
            else "ไม่มีไฟล์ admission (hospital_admission_data.*)"))
st.write(f"ใช้วิเคราะห์ได้ **{len(std):,}** แถว · ยา {len(ab_cols)} ตัว · "
         f"ช่วงวันที่ {pipeline.date_range_str(std) or '-'}")

unmatched = {"เชื้อ": "unmatched_organisms", "สิ่งส่งตรวจ": "unmatched_specimens",
             "ward": "unmatched_wards", "ผลยา": "unmatched_results"}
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

opts = selection.options(std)
headers = {"specimen": "สิ่งส่งตรวจ (specimen)", "ward": "หอผู้ป่วย (ward)",
           "hospital": "โรงพยาบาลในสังกัด"}
variable_of = {"specimen": "specimen_type", "ward": "ward", "hospital": "affiliated_hospital"}
chosen = {}
for col, field in zip(st.columns(3), selection.FIELDS):
    with col:
        if field not in opts:
            st.markdown(f"**{headers[field]}**")
            st.caption("ไม่มีข้อมูลนี้ในไฟล์ — ใส่ชื่อคอลัมน์ในไฟล์ที่ dictionary sheet variables "
                       f"แถว {variable_of[field]}")
            continue
        counts = dict(zip(opts[field]["value"], opts[field]["n_rows"]))
        chosen[field] = st.multiselect(
            headers[field], list(counts), key=f"pick_{field}",
            format_func=lambda v, c=counts: f"{v} ({c[v]:,})",
            placeholder="ทั้งหมด (ไม่เลือก = ใช้ทุกค่า)")
st.caption("ตัวเลขในวงเล็บ = จำนวนแถวก่อนตัด isolate ซ้ำ · เลือกตั้งแต่ 2 ค่าในหัวข้อใด "
           "จะได้ sheet แยกค่าละ 1 sheet ต่อจาก sheet รวม")

has_origin = his_path is not None or bool(std["admit_datetime"].notna().any())
split_origin = has_origin and st.checkbox("เพิ่ม sheet CAI / HAI ของขอบเขตที่เลือก", value=True)
plan = selection.plan(chosen, split_origin)
st.write("sheet ที่จะได้: " + ", ".join(name for name, _, _ in plan) + ", Details (+ MDR ถ้ามี)")

# ── 3. สร้างไฟล์ ───────────────────────────────────────────────────────────
signature = (hospital_name, tuple((f, tuple(v)) for f, v in chosen.items()), split_origin,
             _stamp(micro_path), _stamp(his_path))
if st.button("สร้าง antibiogram", type="primary"):
    with st.spinner("กำลังคำนวณ..."):
        sections = selection.build_sections(std, ab_cols, settings, chosen, split_origin, steps)
        title = "Percentage of susceptible bacteria"
        data = export.to_publish_workbook(sections, title=f"{hospital_name} — {title}"
                                          if hospital_name else title)
        out_dir = runner.HERE / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "antibiogram.xlsx").write_bytes(data)
        (out_dir / "dictionary_check.xlsx").write_bytes(export.to_check_excel(log))
    st.session_state["built"] = (signature, data, sections[0])

built = st.session_state.get("built")
if built and built[0] == signature:
    _, data, (name, res, label) = built
    st.success(f"บันทึกแล้ว: {runner.HERE / 'output' / 'antibiogram.xlsx'}")
    st.download_button("ดาวน์โหลด antibiogram.xlsx", data, file_name="antibiogram.xlsx", type="primary")
    min_iso = int(settings.get("reporting", {}).get("min_isolates", 30))
    st.markdown(f"**ตัวอย่าง sheet {name}** — {label} (%S, ช่องว่าง = N < {min_iso})")
    table = res.matrix.apply(lambda col: col.map(
        lambda v: v if isinstance(v, str) else ("" if pd.isna(v) else f"{int(v)}")))
    table.insert(0, "N", pd.Series(res.totals).reindex(table.index).fillna(0).astype(int))
    st.dataframe(table.sort_values("N", ascending=False))
elif built:
    st.info("เปลี่ยนตัวเลือกแล้ว — กด 'สร้าง antibiogram' อีกครั้ง")
