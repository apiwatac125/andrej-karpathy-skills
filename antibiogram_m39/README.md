# Antibiogram M39 — dictionary แบบ AMASS

โปรแกรมสร้าง cumulative antibiogram ตาม **CLSI M39** (clone จาก `../antibiogram/`)
ที่อ่านข้อมูลดิบจาก **ระบบแลปใดก็ได้** โดยแปลงชื่อคอลัมน์และค่าในไฟล์ผ่าน
**ไฟล์ dictionary (Excel) แบบเดียวกับ AMASS**: ไม่ต้องแก้โค้ด แก้แค่ dictionary

> สถานะ: ยังไม่มีข้อมูลดิบชุดใหม่ — ทดสอบด้วยข้อมูลสังเคราะห์ (`tests/synthetic.py`)
> dictionary ที่แนบมาตั้งค่าไว้ตามไฟล์ MLAB (ATB<ปี>.xlsx) + HIS QR-10-020 ของเลิดสิน

## ใช้งาน (แบบ AMASS)
1. วางไฟล์ใน `data/` : `microbiology_data.xlsx` (จำเป็น) และ `hospital_admission_data.xlsx` (ถ้ามี, ใช้แยก CAI/HAI)
   รองรับ `.xlsx/.xls/.csv/.dbf` · หลายไฟล์ / หลายโรงพยาบาลได้ (หัวข้อ "หลายไฟล์" ด้านล่าง)
2. ดับเบิลคลิก **`run_antibiogram_app.bat`** — เปิดหน้าเว็บในเครื่อง (ดูหัวข้อถัดไป)
   หรือ `run_antibiogram.bat` (ไม่มีหน้าจอ: ทุก specimen + CAI/HAI + แยกราย specimen)
3. เปิดผลใน `output/`
   - `antibiogram.xlsx` — ตาราง %S รูปแบบ publish (sheet ALL / CAI / HAI / ราย specimen) + MDR + Details
   - `dictionary_check.xlsx` — log ตรวจ dictionary (คล้าย logfile ของ AMASS)

### หลายไฟล์: หลายช่วงเวลา / หลายโรงพยาบาล
ทุกไฟล์ที่ชื่อขึ้นต้นด้วย `microbiology_data` / `hospital_admission_data` ถูกอ่านแล้วรวมกัน
(แปลงชื่อคอลัมน์ทีละไฟล์ — แต่ละไฟล์ตั้งชื่อคอลัมน์ต่างกันได้ ถ้าใส่ทุกชื่อไว้ใน dictionary)
```
data/                                  data/
├── microbiology_data_Q1.xlsx          ├── รพ.A/                     ← โฟลเดอร์ละ 1 โรงพยาบาล
├── microbiology_data_Q2.xlsx          │   ├── microbiology_data_2567.xlsx
├── microbiology_data_Q3.xlsx          │   ├── microbiology_data_2568.xlsx
└── hospital_admission_data.xls        │   └── hospital_admission_data.xls
   (ก) โรงพยาบาลเดียว หลายช่วงเวลา       └── รพ.B/
                                           ├── microbiology_data.dbf
                                           └── hospital_admission_data.csv
                                          (ข) หลายโรงพยาบาล (+ หลายช่วงเวลาในโฟลเดอร์ได้)
```
- ชื่อโฟลเดอร์ = ชื่อโรงพยาบาล เมื่อแถวนั้นไม่มีชื่อโรงพยาบาล (ไม่ได้ map `affiliated_hospital` หรือช่องว่าง)
  ไฟล์แลปกับไฟล์ admission ในโฟลเดอร์เดียวกันจึงจับคู่ด้วย HN + โรงพยาบาลเอง (HN ซ้ำข้ามโรงพยาบาลไม่ชนกัน)
- ทุกโฟลเดอร์ย่อยใน `data/` (ลึก 1 ชั้น) ถือเป็น 1 โรงพยาบาล — ไฟล์เก่า/สำรองให้ย้ายออกจาก `data/`
- ช่วงเวลาซ้อนกัน (แถวเดียวกันอยู่ 2 ไฟล์) ไม่ทำให้นับ isolate เกิน: isolate ซ้ำถูกตัดตาม HN + เชื้อ + โรงพยาบาล
- ไฟล์ที่ขาดคอลัมน์จำเป็น: ข้อความ error ขึ้นต้นด้วยชื่อไฟล์ · `dictionary_check.xlsx` มี sheet `files`
  และคอลัมน์ `file` ใน sheet คอลัมน์ต่าง ๆ บอกว่าไฟล์ไหนพบคอลัมน์อะไร
- dictionary ชุดเดียวใช้กับทุกไฟล์ — ถ้า 2 โรงพยาบาลใช้โค้ดเดียวกันแต่หมายถึงเชื้อต่างกัน ต้องแก้ค่าในไฟล์ก่อน

### หน้าเว็บ: เลือก specimen / กลุ่ม ward / ward / โรงพยาบาลในสังกัด
หน้าเว็บอ่านไฟล์ใน `data/` ก่อน แล้วสร้างตัวเลือกจากค่าที่พบจริง (หลังแปลงด้วย dictionary) พร้อมจำนวนแถว
- **ชื่อโรงพยาบาล** — แสดงที่หัวตารางทุก sheet (`<ชื่อ> — Percentage of susceptible bacteria`)
- **สิ่งส่งตรวจ / กลุ่ม ward / ward / โรงพยาบาลในสังกัด** — ไม่เลือก = ใช้ทุกค่า (ดู [ward และกลุ่ม ward](#ward-และกลุ่ม-ward))
- ผล `output/antibiogram.xlsx`: sheet **Selected** (รวมตามที่เลือก) → CAI / HAI (ถ้ามีวัน admit) →
  **sheet ละค่า** ของหัวข้อที่เลือกไว้ ≥ 2 ค่า (เช่น เลือก Blood + Urine ได้ sheet Blood, Urine;
  แต่ละ sheet ยังกรองตามหัวข้ออื่นที่เลือกไว้) → MDR → Details
- โรงพยาบาลในสังกัด: ใส่ชื่อคอลัมน์ในไฟล์ที่ sheet `variables` แถว `affiliated_hospital`
  (ไม่ map = ไม่มีตัวเลือกนี้) — ค่าที่แสดงคือค่าในไฟล์ตรง ๆ
- เปิดได้เฉพาะเครื่องนี้ (`.streamlit/config.toml`: `address = "localhost"`, ไม่ถามอีเมล, ไม่ส่งสถิติ,
  ซ่อนปุ่ม Deploy) — ข้อมูลผู้ป่วยไม่ออกนอกเครื่อง · เปิดเองได้ด้วย `python -m streamlit run app.py`
- โหมดสว่าง/มืด: เมนู ⋮ มุมขวาบน → **System** (ตามเครื่อง, ค่าเริ่มต้น) / **Light** / **Dark**
- หน้าตา: สีตั้งใน `.streamlit/config.toml` (`[theme.light]` / `[theme.dark]`), ฟอนต์/ขนาดใน `[theme]`;
  `static/app.css` อิงสีตัวอักษรของ theme (สีตายตัวมีแค่ฟ้าของเส้นโฟกัส) จึงแก้สีที่ config ที่เดียว
  ฟอนต์ IBM Plex Sans Thai Looped (ไทยแบบมีหัว อ่านง่าย + อังกฤษในฟอนต์เดียว, สัญญาอนุญาต OFL) อยู่ใน `static/fonts/` เสิร์ฟจากเครื่องเอง
  ไม่โหลดจากอินเทอร์เน็ต · ตารางตัวอย่างหลังสร้างไฟล์ใช้สีแบนด์ %S เดียวกับไฟล์ publish

### ward และกลุ่ม ward
- **ward** = ชื่อ ward ในไฟล์ตรง ๆ: ใส่ชื่อคอลัมน์ที่ sheet `variables` แถว `ward` แล้วเลือก/แยก sheet ตาม ward ได้ทันที
- **กลุ่ม ward** (ไม่บังคับ) จัดทีหลังได้ที่ sheet `wards`: คอลัมน์ A = ชื่อกลุ่มหรือประเภทที่ตั้งเอง,
  B = ชื่อ ward ในไฟล์ — ward หนึ่งอยู่ได้หลายกลุ่ม (เพิ่มแถว) จึงจัดได้ทั้งแผนกและประเภทในชีตเดียว

  | A (กลุ่ม/ประเภท) | B (ward ในไฟล์) |
  |---|---|
  | ICU | MICU |
  | Non-ICU | Med 1 |
  | อายุรกรรม | MICU |
  | อายุรกรรม | Med 1 |

- เลือกกลุ่ม = ทุก ward ในกลุ่มนั้น · เลือกทั้งกลุ่มและ ward = เฉพาะ ward ที่อยู่ในกลุ่มที่เลือก
- ตรวจการจัดกลุ่มที่ `dictionary_check.xlsx` sheet `ward_groups` (กลุ่มว่าง = ward ที่ยังไม่ได้จัดกลุ่ม)

```bash
python run_antibiogram.py --check                      # ตรวจ dictionary อย่างเดียว
python run_antibiogram.py --split --by ward            # CAI/HAI + แยก sheet ละ ward (ชื่อในไฟล์)
python run_antibiogram.py --by ward_group              # แยก sheet ละกลุ่ม ward (sheet wards)
python run_antibiogram.py --micro ATB2025.xlsx --his QR1020.xls --paired --as-of 2025-12-31
                                                       # ตารางคู่ รายปี + rolling 12 เดือน + Δ
python run_antibiogram.py --micro ATB_H1.xlsx ATB_H2.xlsx   # หลายไฟล์ (รวมกัน)
```

## Dictionary (โฟลเดอร์ `dictionaries/`)
ทุก sheet: **คอลัมน์ A (เทา) = ชื่อที่โปรแกรมใช้ ห้ามแก้** · **คอลัมน์ B (เหลือง) = ชื่อในไฟล์ของคุณ**
(ยกเว้น sheet `wards`: คอลัมน์ A = ชื่อกลุ่มที่ตั้งเอง)
- ค่าเดียวมีหลายชื่อในไฟล์ -> เพิ่มแถว (คอลัมน์ A ซ้ำค่าเดิม)
- คอลัมน์ B ว่าง = ไม่มีในข้อมูล · จับคู่ไม่สนตัวพิมพ์เล็ก-ใหญ่/ช่องว่างซ้ำ

`dictionary_for_microbiology_data.xlsx`

| sheet | แปลงอะไร | ตัวอย่าง (A ← B) |
|---|---|---|
| `variables` | ชื่อคอลัมน์ | `hospital_number` ← `HN`, `specimen_collection_date` ← `SPCDATE`, `organismname` ← `CORGANISM` |
| `antibiotics` | คอลัมน์ผลยา | `Meropenem` ← `MEM` |
| `organisms` | ค่าชื่อ/โค้ดเชื้อ | `Klebsiella pneumoniae` ← `KLBP1M`; `no_growth` ← `No growth` (ตัดทิ้ง); `exclude` ← `CNDALB` (เชื้อรา/ยังระบุไม่ได้ — ตัดทิ้ง) |
| `specimens` | ค่าสิ่งส่งตรวจ -> กลุ่ม | `Blood` ← `Hemoculture-Blood`; `Surveillance (screening)` ← `Rectal swab` (ตัดทิ้ง) |
| `wards` | จัดกลุ่ม ward (ไม่แปลงค่า, ไม่บังคับ) — ward หนึ่งอยู่ได้หลายกลุ่ม | `ICU` ← `MICU`, `อายุรกรรม` ← `MICU` |
| `sir_values` | ค่าผลยา -> S / I / R / NT | `R` ← `N` (MLAB), `S` ← `$` |

ตัวแปรที่จำเป็น: `hospital_number`, `specimen_collection_date`, `organismname`
(ที่เหลือไม่บังคับ: `specimen_type`, `organism_code`, `ward`, `date_of_admission`, `affiliated_hospital`)

`dictionary_for_hospital_admission_data.xlsx` (sheet `variables`):
`hospital_number`, `date_of_admission` (จำเป็น), `admission_number`, `date_of_discharge`, `affiliated_hospital`

### เมื่อได้ข้อมูลดิบชุดใหม่
1. วางไฟล์ใน `data/` แล้วรัน `python run_antibiogram.py --check`
2. ถ้าขาดคอลัมน์จำเป็น โปรแกรมจะบอกว่าตัวไหน -> แก้ sheet `variables`
3. เปิด `output/dictionary_check.xlsx`:
   `unused_columns` (คอลัมน์ผลยาที่ยังไม่ map) -> เพิ่มใน `antibiotics` ·
   `unmatched_organisms/specimens/results` -> เพิ่มแถวใน sheet ที่ตรงกัน ·
   `ward_groups` -> ward ที่ยังไม่มีกลุ่ม (ไม่บังคับ — รายงานตาม ward ได้อยู่แล้ว)
4. รันซ้ำจนรายการ unmatched ว่าง (หรือเหลือแต่ที่ตั้งใจไม่ map) แล้วรันจริง
5. ดู sheet `warnings` (พิมพ์บนหน้าจอด้วย) — เชื้อที่ต้องตรวจสอบ เช่น S. argenteus, Ery R / Clinda S
   · `corrections` — จำนวน isolate ที่ผลถูกแก้ (iMLSB, MRS)
   และ `excluded_organisms` — ค่าที่ถูกตัดเพราะตั้งเป็น `exclude`

### ชื่อเชื้อ: 1 เชื้อ = 1 ชื่อ
ชื่อเดียวกันที่ระบบแลปเขียนหลายแบบต้องชี้ไปชื่อเดียวในคอลัมน์ A (ไม่งั้นการตัด isolate ซ้ำ
ต่อผู้ป่วยจะแยกนับ) — ที่รวมไว้แล้ว: *Aeromonas hydrophila complex* (hydrophila / complex / ssp),
*A. caviae complex*, *A. veronii* (รวม bv veronii), *Streptococcus mitis group* (mitis / mitis/oralis),
*Burkholderia cepacia complex*, *Pseudomonas putida group*, *S. capitis*, *S. hominis* (รวม ssp),
*Streptococcus viridans group*, *Beta-hemolytic Streptococci* — คอลัมน์ C บอกชื่อเดิม

## กติกา CLSI M39 ที่โปรแกรมทำ
| กติกา | ตั้งค่าที่ |
|---|---|
| ตัดแถวที่ไม่ใช่เชื้อเพาะ (Gram stain/smear: โค้ดเชื้อมี `.`/ช่องว่าง) และ `no_growth` | `settings.yaml` · `organisms` |
| ไม่รวม surveillance/screening culture | `settings.yaml: exclude_specimen_groups` · `specimens` |
| ใช้เฉพาะ isolate ที่มีผล AST | – |
| first isolate per patient per species (เรียงตามวันส่งตรวจ) | `settings.yaml: deduplication` |
| รายงาน **%S** เท่านั้น (I/SDD ไม่นับเป็น S) ยกเว้น Colistin คิด %I | `settings.yaml: susceptibility` |
| เชื้อ < 30 isolate ไม่รายงาน %S และรวมกลุ่ม (genus / Other Enterobacterales) | `settings.yaml: min_isolates` · `reference/taxonomy.csv` |
| Streptococcus < 30 รวมเป็น **Streptococcus viridans group** หรือ **Beta-hemolytic Streptococci** (สมาชิกกลุ่มตาม M100-Ed36 Table 2H-1/2H-2 comment 4: S. anginosus group = viridans) | `reference/rollup_groups.csv` |
| ตัดเชื้อรา/ยีสต์และเชื้อที่ยังระบุไม่ได้ (`exclude`) | `organisms` |
| แจ้งเตือนเชื้อที่ต้องตรวจสอบ (S. argenteus) | `reference/organism_alerts.csv` |
| เชื้อดื้อโดยธรรมชาติแสดง "R" — ถอดจาก **M100-Ed36 Appendix B** (B1–B4 + NOTE, คอลัมน์ `source` บอกที่มา) | `reference/intrinsic_resistance.csv` |
| คู่เชื้อ×ยาที่ไม่รายงาน = เว้นว่าง: P. aeruginosa gentamicin · P. aeruginosa **amikacin แสดงเฉพาะตาราง Urine** (`only_report_in_specimen`) · `Salmonella*`/`Shigella*` aminoglycoside, cephalosporin รุ่น 1–2, cephamycin | `reference/report_suppress.csv` |
| แก้ผลรายตัวก่อนคำนวณ (M39 3.7 corrected interpretation): iMLSB → Clindamycin R · Staphylococcus ที่ Oxacillin/Cefoxitin R → β-lactam อื่น R (M100 B3 NOTE 2) | `m39/corrections.py` · ดู sheet `corrections` |
| แถว **MRSA / MSSA** ใต้ S. aureus (M39 3.10.2: first isolate แยกต่อ subset) · **S. epidermidis / S. lugdunensis** แยกใต้ CoNS เมื่อ ≥ 30 | `m39/subsets.py` |
| เตือน Erythromycin R / Clindamycin S (Staphylococcus, S. pneumoniae, BHS) ที่ยังไม่มีผล D-test | sheet `warnings` |
| Enterococcus gentamicin = ผล high-level (synergy) จึงรายงานตามปกติ (ไม่ใช่ intrinsic R) | หมายเหตุใต้ตาราง |
| หมายเหตุใต้ตารางขึ้นตามที่มีในตาราง: Colistin = %I, R = intrinsic, HL gentamicin, amikacin urine-only, Salmonella/Shigella, MRSA/MSSA, CoNS แยกชนิด | `m39/export.py` |
| %S ปัดเป็นจำนวนเต็ม — M39 ไม่ได้กำหนดกรณีครึ่ง (ตัวอย่างใน M39 ปัดเข้าจำนวนเต็มใกล้สุด) โปรแกรมเลือกปัดครึ่งขึ้น (89.5 -> 90) | – |
| แยก CAI/HAI: (วันส่งตรวจ − วัน admit) ≥ 2 วัน = HAI | `settings.yaml: classification` |

วันที่: รองรับ วว/ดด/ปปปป, ปี-เดือน-วัน, **ปี พ.ศ.** (แปลงอัตโนมัติ), วันที่จาก Excel/DBF

## โครงสร้าง
```
antibiogram_m39/
├── LICENSE / NOTICE.md         # ลิขสิทธิ์ (สงวนสิทธิ์) + ส่วนประกอบของผู้อื่น
├── app.py                      # หน้าเว็บในเครื่อง (Streamlit) — เปิดด้วย run_antibiogram_app.bat
├── .streamlit/config.toml      # ผูกหน้าเว็บไว้ที่ localhost + theme สว่าง/มืด
├── static/                     # app.css (layout + สีที่อิง theme) + fonts/ (IBM Plex Sans Thai Looped, OFL)
├── run_antibiogram.py / .bat   # ตัวรันไม่มีหน้าจอ (แบบ AMASS อ่านจาก data/)
├── settings.yaml               # กติกาการวิเคราะห์ (M39)
├── dictionaries/               # ★ ผู้ใช้แก้ที่นี่ (Excel แบบ AMASS)
├── reference/                  # ตารางของโปรแกรม: ยา+class, intrinsic R, taxonomy, CoNS
├── data/                       # ข้อมูลดิบ (ไม่ commit) — หลายไฟล์ / โฟลเดอร์ละโรงพยาบาลได้
├── m39/                        # โค้ด (clone จาก antibiogram/ab)
│   ├── dictionary.py           # ★ อ่าน/ใช้ dictionary + เก็บค่าที่ map ไม่ได้
│   ├── loader.py               # อ่านไฟล์ + แปลงวันที่
│   ├── pipeline.py             # dictionary -> clean -> dedup -> rollup -> %S
│   ├── selection.py            # ตัวเลือกจากข้อมูล + แผน sheet ของหน้าเว็บ
│   └── ...                     # clean, dedup, classify, his_join, rollup, intrinsic, mdr, rolling, export
└── tests/                      # pytest หรือ python tests/<ไฟล์>.py
```

## ต่างจาก `../antibiogram/` อย่างไร
- **ใช้ dictionary แบบ AMASS แทน** `column_profiles.json` / `mlab_profile.json` / `organisms.csv` / `antibiotics.csv` / `specimens.csv` / ค่า S/I/R ใน `conditions.yaml`
- คอลัมน์ผลยาเปลี่ยนเป็นชื่อมาตรฐานตั้งแต่ต้น (ยาเดียวมีหลายคอลัมน์ได้ — ใช้ค่าแรกที่ไม่ว่าง)
- หน้าเว็บเลือกขอบเขตอย่างเดียว (specimen / กลุ่ม ward / ward / โรงพยาบาลในสังกัด) — ไม่มี daily ETL / dashboard / rolling ในหน้าเว็บ
- เพิ่ม: ตัด surveillance, `no_growth`, รองรับวันที่ พ.ศ., log ค่าที่ map ไม่ได้, ยาที่ไม่อยู่ใน reference ไม่หาย (ไปอยู่ class "Other")
- แก้: กรอง Gram stain ด้วยตัวอักษร `.`/ช่องว่าง ใช้กับ **โค้ดเชื้อ** เท่านั้น
  (ตัวเดิม fallback ไปใช้กับชื่อเชื้อเมื่อไม่มีโค้ด -> ตัดทุกเชื้อที่ชื่อมีช่องว่าง) · %S ปัดครึ่งขึ้น (เดิม `round()` ปัดครึ่งเข้าหาเลขคู่)

## ข้อจำกัด / ต้องยืนยันเมื่อได้ข้อมูลจริง
- รองรับไฟล์แบบ **1 แถว = 1 isolate, ยาเป็นคอลัมน์** (แบบ WHONET/MLAB) — ถ้าข้อมูลใหม่เป็น 1 แถว = 1 ยา ต้องเพิ่มขั้น pivot
- การ join กับไฟล์ admission ใช้ **เฉพาะตัวเลขใน HN** (ถ้ายาว ≥ 10 หลักตัด 2 หลักหน้า — กติกาเดิมของเลิดสิน)
- dedup ทำภายในขอบเขตที่กรองแล้ว (เช่น sheet Blood = first isolate ของผู้ป่วยในกลุ่ม Blood)
- เมื่อ map `affiliated_hospital`: ผู้ป่วย 1 คน = **HN + ชื่อโรงพยาบาล** (HN ซ้ำกันข้ามโรงพยาบาล = คนละคน)
  ทั้งตอนตัด isolate ซ้ำ และตอน join ไฟล์ admission — ใส่ `affiliated_hospital` ใน dictionary ของไฟล์ admission ด้วย
  (ชื่อต้องสะกดตรงกับไฟล์แลป ไม่สนตัวพิมพ์/ช่องว่าง) · ถ้าไฟล์หนึ่งมีหลายโรงพยาบาลแต่อีกไฟล์ไม่มีชื่อโรงพยาบาล
  จะ join ด้วย HN อย่างเดียวและแจ้งเตือนใน sheet `warnings` · แถวแลปที่ชื่อโรงพยาบาลไม่พบในไฟล์ admission
  (รวมช่องที่ว่าง) จะไม่มีวัน admit และแจ้งเตือนเช่นกัน

```bash
pip install -r requirements.txt
python -m pytest -q tests
```

## ลิขสิทธิ์และเงื่อนไขการใช้
Copyright © 2026 นาย อภิวัฒน์ พรศิริวัฒนากุล · **สงวนลิขสิทธิ์ทั้งหมด** — ใช้ ทำซ้ำ หรือแจกจ่ายต้องได้รับอนุญาตเป็นลายลักษณ์อักษร
ดูเงื่อนไขเต็มที่ [LICENSE](LICENSE) และส่วนประกอบของผู้อื่น (ฟอนต์ OFL, ไลบรารี Python, เนื้อหาจาก CLSI) ที่ [NOTICE.md](NOTICE.md)
ผลจากโปรแกรมใช้ประกอบการตัดสินใจ ต้องให้ผู้เชี่ยวชาญตรวจทานก่อนเผยแพร่หรือนำไปใช้
