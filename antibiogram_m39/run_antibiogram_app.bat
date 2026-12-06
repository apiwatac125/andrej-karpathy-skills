@echo off
chcp 65001 >nul
title Antibiogram (CLSI M39) - web
cd /d "%~dp0"

REM ตรวจ Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [!] ไม่พบ Python - ติดตั้ง Python 3.12 จาก https://www.python.org/downloads/ ^(ติ๊ก "Add Python to PATH"^)
    pause
    exit /b 1
)

REM ติดตั้งไลบรารีครั้งแรก
python -c "import streamlit, pandas, openpyxl, yaml, dbfread, xlrd" >nul 2>&1
if errorlevel 1 python -m pip install -r requirements.txt

REM หน้าเว็บในเครื่อง: อ่าน data\microbiology_data* (+ data\hospital_admission_data* ถ้ามี) — หลายไฟล์/โฟลเดอร์ละโรงพยาบาลได้
REM เลือก specimen / ward / โรงพยาบาลในสังกัด แล้วกดสร้าง -> output\antibiogram.xlsx
echo [*] กำลังเปิดหน้าเว็บ... เบราว์เซอร์จะเปิดขึ้นเอง
echo     ปิดโปรแกรม: กลับมาที่หน้าต่างนี้แล้วกด Ctrl + C
python -m streamlit run app.py

pause
