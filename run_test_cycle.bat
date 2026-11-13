@echo off
set "PYTHON_EXE=C:\Users\maxdv\AppData\Local\Programs\Python\Python39\python.exe"
echo === TEST 2: GRAPH WITH CYCLES ===
"%PYTHON_EXE%" src/main.py config_cycle.json
pause