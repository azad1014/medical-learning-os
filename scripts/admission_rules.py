import sys, collections
from datetime import datetime
from pathlib import Path
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from src.database.models import Disease, ChunkDisease, MedicalConcept
from src.extraction.entity_pipeline import EntityNormalizer
from sqlalchemy import text

s = get_session()
EntityNormalizer.load_synonym_map(s)

CORE_SFX = ("癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征")
SUBTYPE_SFX = ("细胞癌","腺癌","鳞癌","肉瘤","淋巴瘤","母细胞瘤")
PATH_KW = ("坏死","增生","化生","变性","纤维化","钙化","水肿","出血","感染")
POLLUTION_PREFIXES = ("包括","表现","特征","部分","可见","显示","信号","密度","回声","强化","低密度","高密度","中等","明显","典型","主要","约占")
POLLUTION_EXACT = {"CT","MRI","X线","DR","超声","PET","DSA","症状","体征","并发症","病变","影像","信号","密度","回声","强化","导管","钙化","纤维化"}
ORGANS = {"肺","肝","肾","胃","肠","脑","心","骨","胆","胰","脾","乳","宫","卵","前"}

def is_real_disease(name):
    n=name.strip()
    if not n or len(n)<2: return False
    if n in POLLUTION_EXACT: return False
    if any(n.startswith(p) for p in POLLUTION_PREFIXES): return False
    if any(n.endswith(s) for s in CORE_SFX): return True
    if any(o in n for o in ORGANS) and len(n)<=12: return True
    return False

def classify(name):
    n=name.strip()
    if any(n.endswith(s) for s in SUBTYPE_SFX) and len(n)>=4: return "SUBTYPE"
    if any(k in n for k in PATH_KW) and len(n)<=10: return "PATHOLOGY_PROCESS"
    if any(n.endswith(s) for s in CORE_SFX) and len(n)>=2: return "CORE"
    if len(n)<=4 or any(n.startswith(p) for p in POLLUTION_PREFIXES): return "GENERAL"
    return "UNKNOWN"

def is_subtype(name):
    return any(name.endswith(s) for s in SUBTYPE_SFX) and len(name)>=4

print("="*70)
print("DiseaseV2 准入规则审计报告")
print("="*70)

# Load textbook disease names (from old Disease table with ChunkDisease links)
old_ids = set()
for r in s.query(ChunkDisease.disease_id).distinct().all():
    old_ids.add(r[0])
textbook_names = set()
for d in s.query(Disease).filter(Disease.id.in_(old_ids)).all():
    if is_real_disease(d.name):
        textbook_names.add(d.name)
print(f"\n教材疾病参考集: {len(textbook_names)} 条")

# Load DiseaseV2
dv2 = s.execute(text("SELECT name, canonical_name, source_chunk_ids FROM disease_v2")).fetchall()
dv2_names=[r[0] for r in dv2]
print(f"DiseaseV2 总数: {len(dv2_names)}")

# Phase A: Source audit
print("\n"+"="*70)
print("PHASE A: DiseaseV2 来源审计")
print("="*70)

src_direct=[]; src_synonym=[]; src_subtype=[]; src_none=[]

for r in dv2:
    name, can, cids = r[0], r[1] or "", r[2] or ""
    # 1. Direct textbook match
    if name in textbook_names:
        src_direct.append(name)
        continue
    if cids and is_real_disease(name):
        src_direct.append(name)
        continue
    # 2. Synonym of textbook
    if can and can != name and can in textbook_names:
        src_synonym.append(name)
        continue
    # 3. Subtype
    if is_subtype(name):
        base = name
        for sfx in SUBTYPE_SFX:
            if name.endswith(sfx):
                base = name[:-len(sfx)]+"癌"
                break
        if base in textbook_names:
            src_subtype.append(name)
            continue
    # 4. No basis
    src_none.append(name)

print(f"\n{'来源':<25} {'数量':>6} {'占比':>6}")
print("-"*40)
for cat, lst in [("教材直接出现",src_direct),("同义词映射",src_synonym),("亚型推导",src_subtype),("无教材依据",src_none)]:
    print(f"{cat:<25} {len(lst):>6} {len(lst)/max(len(dv2_names),1)*100:>5.1f}%")
    for n in lst[:5]:
        print(f"  → {n}")
    if len(lst)>5: print(f"  ... 共 {len(lst)} 条")

# Phase B: Admission rules simulation
print("\n"+"="*70)
print("PHASE B: 准入规则模拟")
print("="*70)

retained=[]; rejected=[]; pending=[]
for name in dv2_names:
    can = EntityNormalizer.normalize_name(name)
    cls = classify(name)
    # Rule 1: textbook direct
    if name in textbook_names or name in src_direct:
        retained.append(name)
        continue
    # Rule 2: synonym
    if can and can != name and can in textbook_names:
        retained.append(name)
        continue
    # Rule 3: subtype
    if name in src_subtype:
        retained.append(name)
        continue
    # Rule 4: GENERAL → reject
    if cls == "GENERAL":
        rejected.append(name)
        continue
    # Rule 5: PATHOLOGY → reject
    if cls == "PATHOLOGY_PROCESS":
        rejected.append(name)
        continue
    # Rule 6: UNKNOWN → pending
    if cls == "UNKNOWN":
        pending.append(name)
        continue
    # CORE without textbook basis → pending
    pending.append(name)

print(f"\n{'决策':<15} {'数量':>6} {'占比':>6}")
print("-"*30)
for cat, lst in [("保留",retained),("拒绝",rejected),("待审核",pending)]:
    print(f"{cat:<15} {len(lst):>6} {len(lst)/max(len(dv2_names),1)*100:>5.1f}%")

# Phase C: Top 100 rejected
print("\n"+"="*70)
print("PHASE C: TOP 100 应拒绝实体")
print("="*70)
print(f"\n{'#':>4} {'名称':<30} {'分类':<18} {'拒绝原因'}")
print("-"*85)
for i, name in enumerate(rejected[:100], 1):
    cls = classify(name)
    reason = "GENERAL概念" if cls=="GENERAL" else "病理过程" if cls=="PATHOLOGY_PROCESS" else "无教材依据"
    print(f"{i:>4} {name:<30} {cls:<18} {reason}")

# Phase D: Rebuild plan
print("\n"+"="*70)
print("PHASE D: 重建方案")
print("="*70)
print(f"""
┌──────────────────────────────────────────────────────────────┐
│ DiseaseV2 最终准入规则                                        │
├──────────────────────────────────────────────────────────────┤
│ Rule 1: 教材Chunk中出现 → 准入 (is_real_disease + cids非空)    │
│ Rule 2: 教材疾病同义词 → 准入 (normalize_name匹配)              │
│ Rule 3: 教材疾病亚型 → 准入 (SUBTYPE + 基病在教材集)            │
│ Rule 4: GENERAL_CONCEPT → 拒绝                                │
│ Rule 5: PATHOLOGY_PROCESS → 拒绝                              │
│ Rule 6: UNKNOWN → 人工审核池                                  │
├──────────────────────────────────────────────────────────────┤
│ 预计保留: {len(retained)} ({len(retained)/max(len(dv2_names),1)*100:.1f}%)        │
│ 预计剔除: {len(rejected)} ({len(rejected)/max(len(dv2_names),1)*100:.1f}%)        │
│ 待审核:   {len(pending)} ({len(pending)/max(len(dv2_names),1)*100:.1f}%)          │
├──────────────────────────────────────────────────────────────┤
│ 风险分析:                                                     │
│ 1. CORE且is_real_disease但无教材依据 → 可能误杀真实疾病           │
│ 2. 2字疾病(肺癌/肺炎)被classify误判为GENERAL → 应修复classify    │
│ 3. 待审核池过大 → 需人工抽样                                       │
├──────────────────────────────────────────────────────────────┤
│ 推荐下一步:                                                   │
│ 1. 修复 classify() 对2字疾病的支持                              │
│ 2. 对 pending 池手动抽样50条确认分类质量                          │
│ 3. 执行重建: scripts/build_knowledge_base.py                   │
└──────────────────────────────────────────────────────────────┘""")
print(f"\n总计: DiseaseV2={len(dv2_names)}, 保留={len(retained)}, 拒绝={len(rejected)}, 待审核={len(pending)}")
s.close()
