"""รัน Antibiogram (CLSI M39) — ใช้ dictionary แบบ AMASS แปลงชื่อคอลัมน์/ค่าในไฟล์.

แบบ AMASS: วางไฟล์ไว้ในโฟลเดอร์ data/ แล้วรันโดยไม่ต้องใส่ argument
    data/microbiology_data.xlsx        (หรือ .xls / .csv / .dbf) — line-list แลป (ต้องมี)
    data/hospital_admission_data.xlsx  (หรือ .xls / .csv)       — วัน admit (ไม่บังคับ, ใช้แยก CAI/HAI)
หลายไฟล์ได้ (รวมกันก่อนคำนวณ):
    data/microbiology_data_Q1.xlsx, data/microbiology_data_Q2.xlsx ...   — หลายช่วงเวลา
    data/รพ.A/microbiology_data.xlsx, data/รพ.A/hospital_admission_data.xls — โฟลเดอร์ละ 1 โรงพยาบาล
      (ชื่อโฟลเดอร์ = ชื่อโรงพยาบาล เมื่อไฟล์ไม่มีคอลัมน์ affiliated_hospital)

ตัวอย่าง:
  python run_antibiogram.py --check                 # ตรวจ dictionary อย่างเดียว
  python run_antibiogram.py                         # ออก output/antibiogram.xlsx
  python run_antibiogram.py --split --by specimen   # + CAI/HAI + แยกตามกลุ่มสิ่งส่งตรวจ
  python run_antibiogram.py --by ward                # แยก sheet ละ ward (ชื่อ ward ในไฟล์)
  python run_antibiogram.py --by ward_group          # แยก sheet ละกลุ่ม ward (dictionary sheet wards)
  python run_antibiogram.py --micro ATB2025.xlsx --his QR1020.xls --paired --as-of 2025-12-31
  python run_antibiogram.py --micro ATB_H1.xlsx ATB_H2.xlsx       # หลายไฟล์

ทุกครั้งที่รันจะเขียน output/dictionary_check.xlsx (คอลัมน์ที่พบ/ไม่พบ + ค่าที่ยังไม่มีใน dictionary)
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

from m39 import dictionary, export, loader, pipeline, selection
from m39.settings import load_settings

HERE = Path(__file__).resolve().parent
EXTS = (".xlsx", ".xls", ".csv", ".dbf")


def find_data(name: str) -> list[Path]:
    """data/<name>*.<ext> และ data/<โฟลเดอร์โรงพยาบาล>/<name>*.<ext> — ทุกไฟล์ที่พบจะถูกรวมกัน."""
    data = HERE / "data"
    return sorted(p for pattern in (f"{name}*", f"*/{name}*")
                  for p in data.glob(pattern) if p.suffix.lower() in EXTS)


def read(path: Path, settings: dict) -> pd.DataFrame:
    if path.suffix.lower() == ".dbf":
        return loader.read_dbf(str(path), encoding=settings.get("input", {}).get("dbf_encoding", "cp874"))
    return loader.read_table(str(path))


def sources(paths: list[Path], settings: dict) -> list[pipeline.Source]:
    """อ่านทุกไฟล์ — ไฟล์ในโฟลเดอร์ย่อยของ data/ ได้ชื่อโฟลเดอร์เป็นชื่อโรงพยาบาล."""
    data = (HERE / "data").resolve()
    out = []
    for p in map(Path.resolve, paths):
        name = p.relative_to(data).as_posix() if p.is_relative_to(data) else p.name
        hospital = p.parent.name if p.parent.parent == data else None
        out.append(pipeline.Source(name, read(p, settings), hospital))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Antibiogram (CLSI M39) — AMASS-style dictionary")
    ap.add_argument("--micro", nargs="+", help="ไฟล์ line-list แลป 1 ไฟล์ขึ้นไป (ปริยาย data/microbiology_data*)")
    ap.add_argument("--his", nargs="+",
                    help="ไฟล์ hospital admission 1 ไฟล์ขึ้นไป (ปริยาย data/hospital_admission_data* ถ้ามี)")
    ap.add_argument("--micro-dict", default=str(dictionary.MICRO_PATH))
    ap.add_argument("--his-dict", default=str(dictionary.HOSPITAL_PATH))
    ap.add_argument("--out", default=str(HERE / "output"))
    ap.add_argument("--check", action="store_true", help="ตรวจ dictionary อย่างเดียว ไม่คำนวณ")
    ap.add_argument("--split", action="store_true", help="เพิ่ม sheet CAI / HAI")
    ap.add_argument("--by", choices=["specimen", "ward", "ward_group"],
                    help="เพิ่ม sheet แยกตามกลุ่ม specimen, ward (ค่าในไฟล์) หรือกลุ่ม ward (sheet wards)")
    ap.add_argument("--paired", action="store_true",
                    help="ออกตารางคู่ รายปี + rolling (ย้อนหลัง N เดือน) + แผ่นเทียบ Δ")
    ap.add_argument("--rolling-months", type=int, default=12)
    ap.add_argument("--as-of", default=None, help="วันปลายหน้าต่าง rolling (ปริยาย = วันล่าสุดในข้อมูล)")
    args = ap.parse_args()

    settings = load_settings()
    micro_paths = [Path(p) for p in args.micro] if args.micro else find_data("microbiology_data")
    if not micro_paths or not all(p.exists() for p in micro_paths):
        print("[!] ไม่พบไฟล์แลป — วางไฟล์ไว้ที่ data/microbiology_data.xlsx (หรือ .csv/.dbf) "
              "หรือระบุ --micro", file=sys.stderr)
        return 1
    his_paths = [Path(p) for p in args.his] if args.his else find_data("hospital_admission_data")
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    micro = sources(micro_paths, settings)
    his = sources(his_paths, settings)
    for s in micro + his:
        print(f"อ่าน {s.name}: {len(s.df):,} แถว" + (f" (โรงพยาบาล {s.hospital})" if s.hospital else ""))
    print(f"อ่านครบ {len(micro) + len(his)} ไฟล์ ({time.time() - t0:.1f}s)")

    try:
        std, ab_cols, steps, log = pipeline.prepare(
            micro, settings,
            micro_dict=dictionary.MicroDictionary.load(Path(args.micro_dict)),
            his_df=his or None,
            his_dict=dictionary.HospitalDictionary.load(Path(args.his_dict)) if his else None)
    except dictionary.DictionaryError as e:
        print(f"[!] {e}", file=sys.stderr)
        return 1

    check_path = out_dir / "dictionary_check.xlsx"
    check_path.write_bytes(export.to_check_excel(log))
    print(f"ขั้นตอน: {steps}")
    print(f"ยาที่พบ {len(ab_cols)} ตัว: {', '.join(ab_cols)}")
    for name in ("unmatched_organisms", "unmatched_specimens", "unmatched_results"):
        n = len(log[name])
        if n:
            print(f"  ⚠ {name}: {n} ค่ายังไม่มีใน dictionary")
    for w in log["warnings"].itertuples(index=False):
        print(f"  ⚠ แจ้งเตือน {w.organism} {w.n_rows} แถว ({w.raw_values}): {w.message}")
    print(f"-> {check_path}")
    if args.check:
        return 0

    has_origin = bool(his) or std["admit_datetime"].notna().any()
    scopes = [("ALL", "All specimen & ward", dict(origins=["CAI", "HAI"]))]
    if args.split and has_origin:
        scopes += [("CAI", "All specimen & ward - CAI", dict(origins=["CAI"])),
                   ("HAI", "All specimen & ward - HAI", dict(origins=["HAI"]))]
    if args.by == "ward_group":
        groups = selection.ward_members(log["ward_groups"])
        if not groups:
            print("  ⚠ ยังไม่ได้จัดกลุ่ม ward — กรอก dictionary sheet wards (A = ชื่อกลุ่ม, B = ward ในไฟล์)")
        for group, wards in groups.items():
            scopes.append((str(group), f"Ward group: {group}", {"wards": wards, "origins": ["CAI", "HAI"]}))
    elif args.by:
        field = "specimen" if args.by == "specimen" else "ward"
        for value in std[field].dropna().value_counts().index:
            kw = {"specimens" if field == "specimen" else "wards": [value], "origins": ["CAI", "HAI"]}
            scopes.append((str(value), f"{field.capitalize()}: {value}", kw))

    if args.paired:
        from m39 import rolling
        for name, label, kw in scopes:
            ann = rolling.annual(std, ab_cols, settings, **kw)
            rol = rolling.rolling(std, ab_cols, settings, end=args.as_of,
                                  months=args.rolling_months, **kw)
            fp = out_dir / f"antibiogram_paired_{name.replace('/', '-')}.xlsx"
            fp.write_bytes(export.to_paired_excel(ann, rol, scope=label))
            print(f"[{name}] {ann.window['label']} · {rol.window['label']} -> {fp}")
        return 0

    sections = []
    for name, label, kw in scopes:
        res = pipeline.finalize(std, ab_cols, settings, steps=steps, **kw)
        min_iso = int(settings.get("reporting", {}).get("min_isolates", 30))
        n_rep = sum(1 for n in res.totals.values() if n >= min_iso)
        print(f"[{name}] isolate หลัง dedup={res.steps.get('after_dedup')} · เชื้อที่ N>={min_iso}: {n_rep}")
        sections.append((name.replace("/", "-"), res, label))
    fp = out_dir / "antibiogram.xlsx"
    fp.write_bytes(export.to_publish_workbook(sections))
    print(f"-> {fp}  ({time.time() - t0:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
