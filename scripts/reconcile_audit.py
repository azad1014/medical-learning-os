import sys
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text
s = get_session()

CORE = {"癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征"}
ORGS = {"肺","肝","肾","胃","肠","脑","心","骨","胆","胰","脾","乳","宫","卵","前"}

total = s.execute(text("SELECT COUNT(*) FROM disease_v2")).scalar()
contain_shang = [r[0] for r in s.execute(text("SELECT name FROM disease_v2 WHERE name LIKE '%伤%'")).fetchall()]
end_shang = [r[0] for r in s.execute(text("SELECT name FROM disease_v2 WHERE name LIKE '%伤'")).fetchall()]

# PHASE A
print("="*70)
print("PHASE A: 统计")
print("="*70)
print(f"DiseaseV2 总数: {total}")
print(f"含伤条目: {len(contain_shang)}")
print(f"以伤结尾: {len(end_shang)}")

# Check which end_shang entries ALSO have other CORE suffixes or organs
via_shang_only = []
via_other = []
for n in end_shang:
    has_core = any(n.endswith(s) for s in CORE)
    has_organ = any(o in n for o in ORGS)
    if has_core or has_organ:
        via_other.append((n, "core" if has_core else "organ"))
    else:
        via_shang_only.append(n)

print(f"因伤进入(且无其他规则): {len(via_shang_only)}")
print(f"以伤结尾但同时有其他规则: {len(via_other)}")
for n, r in via_other:
    print(f"  {n} (also passes via {r})")

# PHASE B
print("\n"+"="*70)
print("PHASE B: 以伤结尾列表")
print("="*70)
rows = s.execute(text("SELECT name, source_chunk_ids FROM disease_v2 WHERE name LIKE '%伤'")).fetchall()
print(f"{'名称':<25} {'教材出现':>6}")
print("-"*35)
for n, cids in rows:
    tb = "是" if (cids or "").strip() else "否"
    print(f"{n:<25} {tb:>6}")

# PHASE C
print("\n"+"="*70)
print("PHASE C: 移除伤后实际影响")
print("="*70)
print(f"实际剔除(仅因伤进入): {len(via_shang_only)}")
for n in via_shang_only:
    print(f"  剔除: {n}")
print(f"保留(以伤结尾但有其他规则): {len(via_other)}")
for n, r in via_other:
    print(f"  保留: {n} ({r})")

n1 = len(contain_shang)  # 63
n2 = len(end_shang)      # end with shang
n3 = len(via_shang_only) # only via shang
print(f"\n三项统计对比:")
print(f"  名称含伤({n1}) > 以伤结尾({n2}) > 仅因伤进入({n3})")

# PHASE D
print("\n"+"="*70)
print("PHASE D: 指定条目检查")
print("="*70)
checks = ["脑外伤后遗症", "烧伤", "脊髓损伤", "颅脑损伤", "脑外伤", "创伤后应激障碍"]
for name in checks:
    rows2 = s.execute(text(f"SELECT name, source_chunk_ids FROM disease_v2 WHERE name = '{name}'")).fetchall()
    in_v2 = len(rows2) > 0
    if not in_v2:
        print(f"{name:<15} 不在DiseaseV2中")
        continue
    n = rows2[0][0]
    ends_shang = n.endswith("伤")
    has_core = any(n.endswith(s) for s in CORE)
    has_organ = any(o in n for o in ORGS)
    would_be_removed = ends_shang and not has_core and not has_organ
    status = "剔除" if would_be_removed else "保留"
    print(f"{name:<15} 以伤结尾={int(ends_shang)} 其他CORE后缀={int(has_core)} 含器官={int(has_organ)} → {status}")

print("\n"+"="*70)
print("结论: 两轮审计并不矛盾")
print("="*70)
print(f"  第1轮(admission_rules): 拒绝23条(GENERAL+PATHOLOGY)")
print(f"  第2轮(final_audit):      发现63条含伤条目")
print(f"  其中{len(via_shang_only)}条仅因伤进入 → 实际剔除")
print(f"  其余{len(via_other)}条有CORE后缀/器官 → 保留")
print(f"  两份报告差异原因:")
print(f"    - admission_rules 检查的是classify()分类结果")
print(f"    - final_audit 检查的是LIKE '%伤%'(过于宽松)")
print(f"  实际剔除应采纳{len(via_shang_only)}条(仅因伤进入)")

s.close()
