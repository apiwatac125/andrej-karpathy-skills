# วางไฟล์ข้อมูลดิบไว้ที่นี่ (ไม่ถูก commit — ดู .gitignore)

ตั้งชื่อแบบ AMASS แล้วเปิด `run_antibiogram_app.bat` (หน้าเว็บเลือก specimen/ward/โรงพยาบาล) หรือรัน `run_antibiogram.bat` (หรือ `python run_antibiogram.py`) ได้เลย:

| ไฟล์ | จำเป็น | เนื้อหา |
|---|---|---|
| `microbiology_data.xlsx` (หรือ `.xls` / `.csv` / `.dbf`) | ✔ | line-list แลป 1 แถว = 1 isolate, ผลยาเป็นคอลัมน์ |
| `hospital_admission_data.xlsx` (หรือ `.xls` / `.csv`) | – | วัน admit (ใช้แยก CAI/HAI) |

ชื่อคอลัมน์/ค่าในไฟล์ไม่ต้องตรงกับโปรแกรม — แก้ที่ `../dictionaries/*.xlsx`

หลายไฟล์ได้ — ทุกไฟล์ที่ชื่อขึ้นต้นแบบนี้จะถูกรวมกัน:
- หลายช่วงเวลา: `microbiology_data_Q1.xlsx`, `microbiology_data_Q2.xlsx`, ... วางไว้ด้วยกัน
- หลายโรงพยาบาล: โฟลเดอร์ละ 1 โรงพยาบาล เช่น `รพ.A/microbiology_data.xlsx` + `รพ.A/hospital_admission_data.xls`
  (ชื่อโฟลเดอร์ = ชื่อโรงพยาบาล เมื่อไฟล์ไม่มีคอลัมน์ชื่อโรงพยาบาล) — ทุกโฟลเดอร์ย่อยถือเป็นโรงพยาบาล
  ไฟล์เก่า/สำรองให้ย้ายออกจากโฟลเดอร์นี้
