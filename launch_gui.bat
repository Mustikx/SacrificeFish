@echo off
title SacrificeFish 1.2.0 Yerel Satranc Arayuzu
python "%~dp0gui\server.py" --open
if errorlevel 1 pause
