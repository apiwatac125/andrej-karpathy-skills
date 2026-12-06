@echo off
chcp 65001 >nul
title Antibiogram (CLSI M39)
cd /d "%~dp0"

REM ตรวจ Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [!] ไม่พบ Python - ติดตั้ง Python 3.12 จาก https://www.python.org/downloads/ ^(ติ๊ก "Add Python to PATH"^)
    pause
    exit /b 1
)

REM ติดตั้งไลบรารีครั้งแรก
python -c "import pandas, openpyxl, yaml, dbfread, xlrd" >nul 2>&1
if errorlevel 1 python -m pip install -r requirements.txt

REM แบบ AMASS: อ่าน data\microbiology_data* (+ data\hospital_admission_data* ถ้ามี) — หลายไฟล์/โฟลเดอร์ละโรงพยาบาลได้
REM ผล: output\antibiogram.xlsx และ output\dictionary_check.xlsx
python run_antibiogram.py --split --by specimen %*

pause
