#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
????????? + ???
??: D:\python.exe scripts\run_all.py
"""
import sys, os, subprocess, time

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(project_root)
sys.stdout.reconfigure(encoding='utf-8')

scripts = [
    ('batch_extract.py',      '?????'),
    ('standardize_diseases.py','??????+????+??+???'),
]

for script, label in scripts:
    path = os.path.join(project_root, 'scripts', script)
    print(f'\n{"="*60}')
    print(f'STEP: {label} ({script})')
    print(f'{"="*60}\n')
    t0 = time.time()
    result = subprocess.run([sys.executable, path], capture_output=False)
    elapsed = time.time() - t0
    if result.returncode == 0:
        print(f'\n[OK] {label} ????? {elapsed:.0f} ?')
    else:
        print(f'\n[ERROR] {label} ?????? {result.returncode}')

print(f'\n{"="*60}')
print('?????')
print(f'???? Streamlit ????')
print(f'{"="*60}')
