# ลิขสิทธิ์และส่วนประกอบของผู้อื่น

**Antibiogram M39** — Copyright © 2026 นาย อภิวัฒน์ พรศิริวัฒนากุล · สงวนลิขสิทธิ์ทั้งหมด
เงื่อนไขการใช้อยู่ใน [LICENSE](LICENSE): ใช้ ทำซ้ำ หรือแจกจ่ายต้องได้รับอนุญาตเป็นลายลักษณ์อักษร

ผลจากโปรแกรมใช้ประกอบการตัดสินใจเท่านั้น ต้องให้ผู้เชี่ยวชาญตรวจทานก่อนเผยแพร่หรือนำไปใช้

## ส่วนประกอบที่แนบมากับโปรแกรม

| ส่วนประกอบ | ที่อยู่ | สัญญาอนุญาต |
|---|---|---|
| ฟอนต์ IBM Plex Sans Thai Looped (© 2017 IBM Corp.) | `static/fonts/` | SIL Open Font License 1.1 — ข้อความเต็มใน `static/fonts/OFL.txt` · Reserved Font Name "Plex" (ถ้าดัดแปลงฟอนต์ ห้ามใช้ชื่อ Plex) |

## ไลบรารีที่ติดตั้งผ่าน pip (ไม่ได้แนบมา)

ติดตั้งจาก `requirements.txt` แต่ละตัวมีสัญญาอนุญาตของตัวเอง:
pandas (BSD-3-Clause) · openpyxl (MIT) · xlrd (BSD) · PyYAML (MIT) · dbfread (MIT) · Streamlit (Apache-2.0)

## เนื้อหาที่อ้างอิงเอกสาร CLSI

กติกาการทำ antibiogram อิง CLSI M39 และตารางบางส่วนถอดจาก CLSI M100:
- `reference/intrinsic_resistance.csv` — จาก M100 Appendix B (คอลัมน์ `source` บอกตารางต้นทาง)
- `reference/report_suppress.csv` — จากหมายเหตุใน M100
- ข้อความหมายเหตุใต้ตารางใน `m39/export.py` และกติกาใน `m39/corrections.py` ที่อ้าง M100

เอกสาร CLSI M39 และ M100 เป็นลิขสิทธิ์ของ Clinical and Laboratory Standards Institute (CLSI)
ซึ่งกำหนดให้ขออนุญาตเป็นลายลักษณ์อักษรเมื่อนำเนื้อหาไปใช้ในซอฟต์แวร์ ก่อนแจกจ่ายโปรแกรมนี้ให้หน่วยงานอื่น
ควรขออนุญาต CLSI ([permissions policy](https://clsi.org/agreements-and-disclaimers/clsi-permissions-policy/))
หรือให้แต่ละหน่วยงานตรวจตารางเหล่านี้กับ M100 ฉบับที่หน่วยงานมีสิทธิ์ใช้

## แรงบันดาลใจ

รูปแบบไฟล์ dictionary (Excel ที่ผู้ใช้แก้เองโดยไม่ต้องแก้โค้ด) ได้แนวคิดจากโปรแกรม AMASS
ของ Mahidol Oxford Tropical Medicine Research Unit (MORU) — โปรแกรมนี้ไม่ได้ใช้โค้ดของ AMASS
