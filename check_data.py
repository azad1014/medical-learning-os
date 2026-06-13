import sys, pathlib
sys.path.insert(0, str(pathlib.Path(".").resolve()))
from sqlalchemy import text
from src.database.connection import get_session
s=get_session()
total=s.execute(text("SELECT count(1) FROM disease_v2")).scalar()
print("DiseaseV2 total:", total)
for f in ["definition","pathology","ct_findings","mri_findings","xray_findings","high_freq_points","system_name","organ_name"]:
    c=s.execute(text("SELECT count(1) FROM disease_v2 WHERE %s IS NOT NULL AND %s!='' AND %s IS NOT 'None'" % (f,f,f))).scalar()
    print("  %s: %d/%d (%.1f%%)" % (f, c, total, c/total*100 if total else 0))
# Compare with old table
old=s.execute(text("SELECT count(1) FROM diseases")).scalar()
print()
print("Old Disease total:", old)
for f in ["definition","pathology","ct_findings","mri_findings","xray_findings","high_freq_points","system_name","organ_name"]:
    c=s.execute(text("SELECT count(1) FROM diseases WHERE %s IS NOT NULL AND %s!='' AND %s IS NOT 'None'" % (f,f,f))).scalar()
    print("  %s: %d/%d (%.1f%%)" % (f, c, old, c/old*100 if old else 0))
# V2 overlap test: how many V2 diseases exist in old table
overlap = s.execute(text("SELECT count(1) FROM disease_v2 WHERE name IN (SELECT name FROM diseases)")).scalar()
print()
print("V2 diseases with old table match:", overlap, "(%d%%)" % (overlap/total*100 if total else 0))
