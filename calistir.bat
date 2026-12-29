@echo off
cd /d "%~dp0"
title DentaVision AI
echo Gerekli kutuphaneler kontrol ediliyor, ilk seferde birkac dakika surebilir...
python -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo.
  echo Kurulum basarisiz. Python kurulu mu? https://www.python.org/downloads/
  echo Python kurarken "Add python.exe to PATH" kutusunu isaretleyin.
  pause
  exit /b 1
)
echo Uygulama baslatiliyor...
python -m streamlit run app.py
pause
