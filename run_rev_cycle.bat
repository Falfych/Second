@echo off
set "PYTHON_EXE=C:\Users\maxdv\AppData\Local\Programs\Python\Python39\python.exe"
echo === TEST 4: REVERSE DEPENDENCIES (CYCLE) ===
"%PYTHON_EXE%" src/main.py config_rev_cycle.json
pause
