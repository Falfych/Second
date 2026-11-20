@echo off
set "PYTHON_EXE=C:\Users\maxdv\AppData\Local\Programs\Python\Python39\python.exe"
echo === TEST 3: REVERSE DEPENDENCIES (TREE) ===
"%PYTHON_EXE%" src/main.py config_rev_tree.json
pause
