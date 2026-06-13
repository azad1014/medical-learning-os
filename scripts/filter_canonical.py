"""V2.15 经典疾病筛选"""
import sys, os
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
os.chdir("C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import init_db, get_session
from src.extraction import CanonicalDiseaseFilter
from pathlib import Path

init_db(); session = get_session()
filter_svc = CanonicalDiseaseFilter(session)
stats = filter_svc.filter_all(threshold=0.7)
report = filter_svc.generate_report()

rpt_path = Path("reports") / "CANONICAL_DISEASE_REPORT.md"
rpt_path.write_text(report, encoding="utf-8")

print(f"核心: {stats['core']}, 次级: {stats['secondary']}")
print(f"报告: {rpt_path}")
session.close()
