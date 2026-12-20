"""M0 闸口入口：python run_m0.py [seeds.json]"""
import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from trustlayer.m0_verify import run
import json

path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "seeds_template.json")
result = run(path)
print(json.dumps(result, ensure_ascii=False, indent=2))
