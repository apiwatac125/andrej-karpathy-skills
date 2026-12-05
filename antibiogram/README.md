# Antibiogram Generator (CLSI M39)

เว็บแอปรันในเครื่อง (Streamlit) สำหรับสร้าง antibiogram จากไฟล์ Excel
โดยอ้างอิงหลัก CLSI M39 — ข้อมูลผู้ป่วยไม่ออกนอกเครื่อง (เหมาะกับ PDPA)

> สถานะ: **โครงเริ่มต้น (scaffold)** — logic หลักพร้อมใช้กับข้อมูลที่ map แล้ว
> ยังรอไฟล์ตัวอย่างจริงเพื่อยืนยันรูปแบบวันที่/เวลา และค่าผล S/I/R

## ความสามารถ
- อัปโหลดไฟล์ Excel แล้วเลือกวิเคราะห์ผ่านหน้าจอ
- **จับคู่คอลัมน์** อัตโนมัติ + ปรับเองได้ (รองรับชื่อคอลัมน์ต่างระบบ)
- **Dictionary** แปลงชื่อเชื้อ/ยา ให้เป็นชื่อมาตรฐาน (แก้ใน Excel/CSV ได้)
- แยก **CAI / HAI** ด้วยเกณฑ์ 48 ชม. (ปรับได้)
- **First isolate per patient/species** (dedup ตาม M39)
- รายงาน **%Susceptible** พร้อมเกณฑ์จำนวน isolate ขั้นต่ำ (default 30)
- กรองตาม **specimen / ward / CAI-HAI**
- ดาวน์โหลดผลเป็น Excel

## โครงสร้าง
```
antibiogram/
├── app.py                  # หน้าจอ Streamlit
├── requirements.txt
├── config/
│   ├── conditions.yaml     # เงื่อนไขวิเคราะห์ (default, ปรับใน UI ได้)
│   ├── organisms.csv       # dictionary ชื่อเชื้อ (raw -> standard)
│   ├── antibiotics.csv     # dictionary ชื่อยา (raw -> standard)
│   └── column_profiles.json# profile การ map คอลัมน์ที่บันทึกไว้
└── ab/                     # โมดูลหลัก
    ├── config.py           # โหลด/บันทึก conditions
    ├── dictionary.py       # normalize ชื่อเชื้อ/ยา
    ├── mapping.py          # เดา/บันทึก column mapping
    ├── loader.py           # อ่าน Excel + apply mapping
    ├── classify.py         # แยก CAI/HAI (48 ชม.)
    ├── dedup.py            # first isolate per patient/species
    ├── antibiogram.py      # คำนวณ %S + เกณฑ์ min isolate
    └── export.py           # ส่งออก Excel
```

## การใช้งาน
```bash
pip install -r requirements.txt
streamlit run app.py                                   # หน้าจอ
python cli.py --micro ATB.xlsx --his HIS.csv --split   # ออกไฟล์ ALL/CAI/HAI

# ตารางคู่ "รายปี + rolling" (ย้อนหลัง 12 เดือน) + แผ่นเทียบ Δ ในไฟล์เดียว
python cli.py --micro ATB.xlsx --his HIS.csv --split --paired \
             --rolling-months 12 --as-of 2026-06-30
```

### Rolling antibiogram (หน้าต่างเลื่อน)
`ab/rolling.py` คิด %S จากหน้าต่างเวลาบน `collect_datetime` ด้วย pipeline เดิม
(dedup first-isolate, เกณฑ์ N≥30) — `annual()` = ปีปฏิทิน, `rolling()` = ย้อนหลัง N เดือน,
`compare()` = Δ รายคู่ (เชื้อ×ยา). `--paired` ออก Excel 3 แผ่น Annual · Rolling · Compare
(แถวที่ไวลดลง ≥10 จุดไฮไลต์แดง เพื่อเฝ้าระวังการดื้อยาที่เปลี่ยนเร็วกว่าตารางรายปี)
เทสต์: `python tests/test_rolling.py`

### กติกาที่แก้เพิ่ม (เทสต์: `python tests/test_fixes.py`)
- %S ปัด **ครึ่งขึ้น** (12.5 → 13) ไม่ใช้ `round()` ของ Python ที่ปัดเข้าหาเลขคู่
- วันที่ข้อความอ่านแบบ **วัน/เดือน/ปี** และแปลงปี **พ.ศ.** เป็น ค.ศ. อัตโนมัติ (ISO `ปี-เดือน-วัน` ก็อ่านได้)
- ยาที่ไม่มีใน `config/antibiotic_classes.csv` ยังแสดงในตาราง publish (กลุ่ม **Other** ท้ายตาราง)
- ถ้าเลือก "โค้ดเชื้อ" เป็นคอลัมน์เดียวกับชื่อเชื้อ จะไม่ใช้กฎตัด "." / ช่องว่าง (กันตัดทุกแถว)
- **ตัด surveillance/screening culture** (CLSI M39): ใส่ชื่อ specimen ดิบที่เป็น screening
  (เช่น rectal swab สำหรับคัด CRE/VRE) ลง `config/specimens.csv` กลุ่ม `Surveillance (screening)`
  — กลุ่มที่ตัดตั้งได้ที่ `cleaning.exclude_specimen_groups` ใน `config/conditions.yaml`

### กติกา CLSI M100-Ed36 / M39 (เทสต์: `python tests/test_clsi_rules.py`)
- **intrinsic "R"** ถอดจาก M100-Ed36 Appendix B (B1–B4 + NOTE) — `config/intrinsic_resistance.csv`
  คอลัมน์ `source` บอกที่มา (เดิมตั้งจากไฟล์ publish 2025; ตัด 4 แถวของ "Acinetobacter species"
  เพราะ App B มีแค่ A. baumannii complex)
- Enterococcus **gentamicin ไม่ใช่ intrinsic** — แลปทดสอบ high-level จึงรายงานตามปกติ (มีหมายเหตุใต้ตาราง)
- `config/report_suppress.csv` (เว้นว่างในตาราง): P. aeruginosa gentamicin ทุกตาราง ·
  P. aeruginosa **amikacin แสดงเฉพาะเมื่อเลือก specimen Urine อย่างเดียว** (คอลัมน์ `only_report_in_specimen`;
  daily ETL กลุ่ม Urine ก็แสดง) · `Salmonella*` / `Shigella*` aminoglycoside, cephalosporin รุ่น 1–2, cephamycin
- **แก้ผลรายตัวก่อนคิด %S** (M39 ข้อ 3.7, `ab/corrections.py`): ชื่อเชื้อดิบมี "iMLSB"/"inducible" → Clindamycin R ·
  Staphylococcus (รวม CoNS) ที่ Oxacillin/Cefoxitin ไม่ไว → beta-lactam อื่นเป็น R (M100 B3 NOTE 2)
  — จำนวนที่แก้อยู่ใน `steps` และแสดงบนหน้าจอ / CLI / daily ETL
- **เตือน** Erythromycin R / Clindamycin S (Staphylococcus, S. pneumoniae, beta-hemolytic strep) ที่ยังไม่มีผล D-test
- แถว **MRSA / MSSA** ใต้ S. aureus (first isolate แยกต่อชุด, M39 ข้อ 3.10.2) ·
  **S. epidermidis / S. lugdunensis** ใต้ CoNS เมื่อมี ≥ 30 isolate (`ab/subsets.py`)
- หมายเหตุใต้ตาราง publish ขึ้นตามที่มีในตาราง: Colistin = %I, R = intrinsic, HL gentamicin,
  amikacin urine-only, Salmonella/Shigella, MRSA/MSSA, CoNS แยกชนิด

### ชื่อเชื้อ (เทสต์: `python tests/test_organisms.py`)
- **1 เชื้อ = 1 ชื่อ** ใน `config/organisms.csv` (ทั้งโค้ดและชื่อที่แลปเขียน) ก่อนตัด isolate ซ้ำต่อผู้ป่วย —
  รวมแล้ว: *Aeromonas hydrophila complex* (hydrophila / complex / ssp), *A. caviae complex*,
  *A. veronii* (รวม bv veronii), *Streptococcus mitis group* (mitis / mitis/oralis), *Burkholderia cepacia complex*,
  *Pseudomonas putida group*, *S. capitis*, *S. hominis* (รวม ssp), *Streptococcus viridans group*,
  *Beta-hemolytic Streptococci* — คอลัมน์ `note` บอกชื่อเดิม
- Streptococcus ที่ < 30 รวมเป็น **Streptococcus viridans group** หรือ **Beta-hemolytic Streptococci**
  (สมาชิกตาม M100-Ed36 Table 2H-1/2H-2 comment 4: S. anginosus group = viridans) แทน "Streptococcus species"
  — `config/rollup_groups.csv`
- `standard_name = exclude` → ตัดออก: เชื้อรา/ยีสต์ และ Unidentified GPB/GPC (`steps["after_exclude_filter"]`)
- "S. aureus complex (S.argenteus)" นับเป็น **S. argenteus** (ไม่ใช่ S. aureus / MRSA) และมี**แจ้งเตือน**
  บนหน้าจอ / CLI / daily ETL — ตั้งเชื้อที่ต้องเตือนได้ที่ `config/organism_alerts.csv`

## สิ่งที่จะยืนยันหลังได้ไฟล์จริง
- รูปแบบวันที่/เวลา (มีเวลาด้วยไหม เพื่อคำนวณ 48 ชม. แม่นยำ)
- ค่าผลจริงเป็น S/I/R หรือรูปแบบอื่น
- ชื่อเชื้อ/ยา/คอลัมน์จริง → เติมลง dictionary ตั้งต้นให้
- หน้าตาไฟล์ผลปีที่แล้ว → จัด format output ให้ตรง
