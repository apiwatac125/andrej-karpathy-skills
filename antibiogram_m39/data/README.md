# วางไฟล์ข้อมูลดิบไว้ที่นี่ (ไม่ถูก commit — ดู .gitignore)

ตั้งชื่อแบบ AMASS แล้วเปิด `run_antibiogram_app.bat` (หน้าเว็บเลือก specimen/ward/โรงพยาบาล) หรือรัน `run_antibiogram.bat` (หรือ `python run_antibiogram.py`) ได้เลย:

| ไฟล์ | จำเป็น | เนื้อหา |
|---|---|---|
| `microbiology_data.xlsx` (หรือ `.xls` / `.csv` / `.dbf`) | ✔ | line-list แลป 1 แถว = 1 isolate, ผลยาเป็นคอลัมน์ |
| `hospital_admission_data.xlsx` (หรือ `.xls` / `.csv`) | – | วัน admit (ใช้แยก CAI/HAI) |

ชื่อคอลัมน์/ค่าในไฟล์ไม่ต้องตรงกับโปรแกรม — แก้ที่ `../dictionaries/*.xlsx`
