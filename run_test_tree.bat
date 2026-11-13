@echo off
set "PYTHON_EXE=C:\Users\maxdv\AppData\Local\Programs\Python\Python39\python.exe"
echo === TEST 1: TREE WITHOUT CYCLES ===
"%PYTHON_EXE%" src/main.py config_tree.json
pause