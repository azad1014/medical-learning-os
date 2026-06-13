import sys
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text
s = get_session()

total = s.execute(text("SELECT COUNT(*) FROM disease_v2")).scalar()
with_sys = s.execute(text("SELECT COUNT(*) FROM disease_v2 WHERE system_name IS NOT NULL AND system_name != ''")).scalar()
with_org = s.execute(text("SELECT COUNT(*) FROM disease_v2 WHERE organ_name IS NOT NULL AND organ_name != ''")).scalar()

print("Phase 4 验收报告")
print(f"DiseaseV2 总数: {total}")
print(f"system 覆盖率: {with_sys}/{total} ({with_sys/total*100:.1f}%)")
print(f"organ 覆盖率:  {with_org}/{total} ({with_org/total*100:.1f}%)")

# Sample 50 random entries
print("\n随机抽样 50 条:")
rows = s.execute(text("SELECT name, system_name, organ_name FROM disease_v2 ORDER BY RANDOM() LIMIT 50")).fetchall()
correct = 0
for n,sys_n,org_n in rows:
    has_sys = bool(sys_n and sys_n.strip())
    has_org = bool(org_n and org_n.strip())
    reasonable = True
    if has_sys:
        sys_names = {"呼吸","消化","循环","神经","泌尿","生殖","运动","内分泌","免疫","血液","心血管"}
        if not any(k in sys_n for k in sys_names):
            reasonable = False
    correct += 1 if reasonable else 0
    print(f"  {n:<20} sys={sys_n or '-':<10} org={org_n or '-':<10} {'?' if not reasonable else ''}")

print(f"\n正确率: {correct}/{len(rows)} ({correct/len(rows)*100:.1f}%)")

# Check 728 missing entries
missing = s.execute(text("""SELECT name FROM disease_v2 
    WHERE (system_name IS NULL OR system_name = '') 
    AND (organ_name IS NULL OR organ_name = '')
    LIMIT 20""")).fetchall()
print(f"\n缺失 system/organ 的条目(前20):")
for r in missing:
    print(f"  {r[0]}")

# Phase 4 pass/fail
sys_ok = with_sys/total >= 0.8
org_ok = with_org/total >= 0.7
print(f"\nSystem >= 80%: {'PASS' if sys_ok else 'FAIL'} ({with_sys/total*100:.1f}%)")
print(f"Organ >= 70%:  {'PASS' if org_ok else 'FAIL'} ({with_org/total*100:.1f}%)")
print(f"Verification: {'PASS' if sys_ok and org_ok else 'NEEDS REVIEW'}")

s.close()
