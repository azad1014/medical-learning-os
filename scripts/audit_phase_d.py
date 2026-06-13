import sys, json, collections
from datetime import datetime
from pathlib import Path
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from src.database.models import MedicalConcept, Disease, ChunkDisease
from sqlalchemy import text, func as f

s = get_session()

CORE_SFX = ("癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征")
SUBTYPE_SFX = ("细胞癌","腺癌","鳞癌","肉瘤","淋巴瘤","母细胞瘤")
PATH_KW = ("坏死","增生","化生","变性","纤维化","钙化","水肿","出血","感染")
PRIORITY = {"imaging_sign":5,"modality":4,"anatomy":3,"symptom":2,"disease":1}

def classify(name):
   n=name.strip()
   if any(n.endswith(s) for s in SUBTYPE_SFX) and len(n)>=4: return "SUBTYPE"
   if any(k in n for k in PATH_KW) and len(n)<=10: return "PATHOLOGY_PROCESS"
   if any(n.endswith(s) for s in CORE_SFX) and len(n)>=2: return "CORE_DISEASE"
   if len(n)<=4: return "GENERAL_CONCEPT"
   return "UNKNOWN"

# === PHASE A: Trie Conflict Audit ===
print("="*70)
print("PHASE A: MedicalConcept 类型冲突审计")
print("="*70)

rows=s.execute(text("""
   SELECT name, GROUP_CONCAT(DISTINCT type) as types, COUNT(*) as cnt
   FROM medical_concepts
   GROUP BY name
   HAVING COUNT(DISTINCT type) > 1
   ORDER BY cnt DESC
""")).fetchall()

print(f"\n冲突术语总数: {len(rows)}")

combo_count = collections.Counter()
for r in rows:
   types = sorted(r[1].split(","))
   combo = "+".join(types)
   combo_count[combo] += 1

print(f"\n{'Name':<30} {'Types':<30} {'Count':>6}")
print("-"*70)
for r in rows[:50]:
   print(f"{r[0]:<30} {r[1]:<30} {r[2]:>6}")

print(f"\n类型组合分布:")
for combo, cnt in sorted(combo_count.items(), key=lambda x:-x[1]):
   print(f"  {combo:<30} {cnt:>4} terms")

# === PHASE B: Priority Resolution ===
print("\n"+"="*70)
print("PHASE B: 优先级修复方案")
print("="*70)
print(f"优先级: imaging_sign(5) > modality(4) > anatomy(3) > symptom(2) > disease(1)")

fixed_before = {}
fixed_after = {}
for r in rows:
   name = r[0]
   types = r[1].split(",")
   best = max(types, key=lambda t: PRIORITY.get(t, 0))
   fixed_before[name] = types
   fixed_after[name] = best

print(f"\n{'Name':<25} {'修复前':<30} {'→ 修复后':<15}")
print("-"*75)
for name, before in sorted(fixed_before.items(), key=lambda x:-len(x[1]))[:40]:
   after = fixed_after[name]
   if after == "disease":
       continue
   bstr = ",".join(sorted(before))
   print(f"{name:<25} {bstr:<30} → {after:<15}")

resolve=sum(1 for n,t in fixed_after.items() if t!="disease")
print(f"\n冲突总数: {len(rows)}")
print(f"其中可修复(非disease优先): {resolve}")
print(f"保留disease(无更高优先级): {len(rows)-resolve}")

# === PHASE C: Disease Type Audit ===
print("\n"+"="*70)
print("PHASE C: Disease 类型质量审计")
print("="*70)

total_d=s.query(MedicalConcept).filter(MedicalConcept.type=="disease").count()
print(f"\ntype=disease 总数: {total_d}")

cats=collections.Counter()
samples={"CORE_DISEASE":[],"SUBTYPE":[],"PATHOLOGY_PROCESS":[],"GENERAL_CONCEPT":[],"UNKNOWN":[]}
for c in s.query(MedicalConcept).filter(MedicalConcept.type=="disease").all():
   cls=classify(c.name)
   cats[cls]+=1
   if len(samples[cls])<5:
       samples[cls].append(c.name)

with_chunk=0
for c in s.query(MedicalConcept).filter(MedicalConcept.type=="disease").all():
   d=s.query(Disease).filter(Disease.name==c.name).first()
   if d:
       cd=s.query(ChunkDisease).filter(ChunkDisease.disease_id==d.id).first()
       if cd:
           with_chunk+=1

print(f"\n分类结果:")
print(f"{'分类':<20} {'数量':>8} {'占比':>6}")
print("-"*35)
for k in ["CORE_DISEASE","SUBTYPE","PATHOLOGY_PROCESS","GENERAL_CONCEPT","UNKNOWN"]:
   pct=cats[k]/total_d*100
   print(f"{k:<20} {cats[k]:>8} {pct:>5.1f}%")
   if samples[k]:
       print(f"{'':20} 例: {', '.join(samples[k][:3])}")

print(f"\n有ChunkDisease关联(教材出现): {with_chunk} ({with_chunk/total_d*100:.1f}%)")
print(f"无ChunkDisease关联(教材未出现): {total_d-with_chunk} ({(total_d-with_chunk)/total_d*100:.1f}%)")

# === PHASE D: Repair Plan ===
print("\n"+"="*70)
print("PHASE D: 修复方案")
print("="*70)
print("""
┌─────────────────────────────────────────────────────────────┐
│ 方案一：Trie 构建修复                                         │
├─────────────────────────────────────────────────────────────┤
│ 问题: _add_to_trie 中同名不同类型时后者覆盖前者                    │
│ 修复: 在 _add_to_trie 中引入优先级判断                          │
│       若 node.concept 已存在且优先级低于新概念 → 不覆盖          │
│       若 node.concept 不存在 → 正常添加                        │
│ 影响: CT→disease 修复为 CT→modality                          │
│       导管→disease 修复为 导管→modality                       │
│       {resolve} 个冲突术语自动修复                             │
├─────────────────────────────────────────────────────────────┤
│ 方案二：MedicalConcept 类型修复                                 │
├─────────────────────────────────────────────────────────────┤
│ phase_3_before: 修复冲突术语为非disease类型的优先级类型           │
│ 需在重建脚本 phase_1_build 的 V2 识别之前执行                   │
│ 执行: for each conflict: UPDATE type = best_priority_type     │
│ 影响: {resolve} 条 MedicalConcept 记录的类型被修正              │
├─────────────────────────────────────────────────────────────┤
│ 方案三：DiseaseV2 重建前必须执行的步骤                            │
├─────────────────────────────────────────────────────────────┤
│ 1. 修复 Trie (方案一) — 修改 _add_to_trie 方法                 │
│ 2. 清理 MedicalConcept 类型 (方案二) — 修正冲突条目              │
│ 3. 重新加载 V2 识别器 — 从已修复的 MedicalConcept 重建 Trie      │
│ 4. 重新执行 build_knowledge_base.py — 干净的 DiseaseV2          │
│ 5. 单独对 DiseaseV2 执行 system_name 回填                      │
└─────────────────────────────────────────────────────────────┘""")

print(f"\n总计: type=disease={total_d}, 冲突={len(rows)}, 可修复={resolve}, 教材出现={with_chunk}")
s.close()
