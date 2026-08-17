# -*- coding: utf-8 -*-
"""S18D — 腿1 精度 v3.3 复算(2026-08-17,E10 裁定;原拟名 S18B′)

冻结 400 人标(round-1 导出,不重标) × v3.3 L3 后验(lca_report.json,rescreen 链)
交叉验证。argv 覆盖 _l1_precision.py;campaign=v3.3。
产物:output/reports/l1_precision_report_v33.json。
"""
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(BASE, 'output', 'gate_samples', 'precision_400_annotation_export.csv')
SMP = os.path.join(BASE, 'output', 'gate_samples', 'precision_400.csv')
LCA = os.path.join(BASE, 'output', 'reports', 'lca_report.json')
OUT = os.path.join(BASE, 'output', 'reports', 'l1_precision_report_v33.json')

cmd = [sys.executable, os.path.join(BASE, 'scripts', '_l1_precision.py'),
       EXP, SMP, LCA, OUT, 'v3.3']
raise SystemExit(subprocess.call(cmd))
