import sys
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from src.database.models import Disease, ChunkDisease
from sqlalchemy import text

s = get_session()

DISEASE_SFX = {"癌","瘤","症","病","肿","炎","伤","骨折","梗死","栓塞","狭窄","畸形","综合征"}
CORE_SFX = {"癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征"}
build_only = DISEASE_SFX - CORE_SFX
total = s.execute(text("SELECT COUNT(*) FROM disease_v2")).scalar()

print("="*70)
print("重建前最终验收报告")
print("="*70)

print("\n=== PHASE A: 后缀一致性审计 ===")
print(f"  DISEASE_SUFFIXES: {sorted(DISEASE_SFX)}")
print(f"  CORE_SFX:         {sorted(CORE_SFX)}")
print(f"  仅存在于构建脚本的后缀: {build_only}")
if "伤" in build_only:
    print('  结论: "伤" 仍存在于 DISEASE_SUFFIXES，需移除')

print("\n=== PHASE B: 重建模拟 ===")
affected = s.execute(text("SELECT name FROM disease_v2 WHERE name LIKE '%伤%'")).fetchall()
affected_names = [r[0] for r in affected]
print(f"  当前 DiseaseV2: {total}")
print(f"  含'伤'条目: {len(affected_names)}")
print(f"  移除'伤'后保留: {total - len(affected_names)}")
print(f"  移除'伤'后删除: {len(affected_names)}")
for n in affected_names:
    print(f"    {n}")

print("\n=== PHASE C: 删除风险分析 ===")
risk = []
safe = []
for name in affected_names:
    d = s.query(Disease).filter(Disease.name == name).first()
    has_chunk = False
    if d:
        cd = s.query(ChunkDisease).filter(ChunkDisease.disease_id == d.id).first()
        if cd: has_chunk = True
    is_core = any(name.endswith(s) for s in CORE_SFX)
    entry = {"name":name,"has_chunk":has_chunk,"is_core":is_core}
    if has_chunk and is_core:
        risk.append(entry)
    else:
        safe.append(entry)

if risk:
    print(f"  ❌ 发现 {len(risk)} 条存在误删风险的条目:")
    for r in risk:
        print(f"    {r['name']} (有Chunk关联, 含核心后缀)")
    print("  ⚠️  禁止重建！需要手动处理风险条目")
else:
    print(f"  ✅ 无真实疾病被误删风险")

print(f"\n  安全删除 ({len(safe)}):")
for r in safe:
    print(f"    {r['name']}")

print("\n=== PHASE D: 最终执行建议 ===")
if risk:
    print("  1. 是否可以安全重建: 否")
    print("  2. 重建后预计数量: 不确定（需先处理风险）")
    print("  3. 是否需要人工审核: 是")
    print("  4. 推荐: 先评审风险条目，决定是否保留")
else:
    print("  1. 是否可以安全重建: 是")
    print(f"  2. 重建后预计数量: {total - len(affected_names)}")
    print("  3. 是否需要人工审核: 否（所有删除项已确认安全）")
    print("  4. 推荐执行命令:")
    print("     Step 1: 修改 build_knowledge_base.py 移除 '伤'")
    print("     Step 2: D:\\python.exe scripts\\build_knowledge_base.py")

print("\n"+"="*70)
print(f"总计: DiseaseV2={total}, 含伤={len(affected_names)}, 风险={len(risk)}, 安全={len(safe)}")
s.close()
