import sys, collections
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text
s = get_session()

CORE_SFX = {"癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征"}
SUB_SFX = ("细胞癌","腺癌","鳞癌","肉瘤","淋巴瘤","母细胞瘤","细胞瘤","纤维瘤","脂肪瘤")
PATH_KW = ("坏死","增生","化生","变性","纤维化","钙化","水肿","出血","感染","硬化")
ORGANS = {"肺","肝","肾","胃","肠","脑","心","骨","胆","胰","脾","乳","宫","卵","前","脊","胸","腹"}

def classify(name):
    n=name.strip()
    # SUBTYPE: ends with specific subtype suffix
    if any(n.endswith(s) for s in SUB_SFX):
        return "SUBTYPE"
    # PATHOLOGY: contains pathology keywords AND short/descriptive
    if any(k in n for k in PATH_KW) and len(n) <= 12:
        return "PATHOLOGY"
    # CORE: has organ AND suffix
    if any(o in n for o in ORGANS) and any(n.endswith(s) for s in CORE_SFX):
        return "CORE"
    # CORE: has organ only (like "心脏","肝脏")
    if any(o in n for o in ORGANS) and len(n) <= 6:
        return "CORE"
    # CATEGORY: suffix but no organ
    if any(n.endswith(s) for s in CORE_SFX):
        return "CATEGORY"
    # Fallback
    if len(n) <= 4:
        return "CATEGORY"
    return "CORE"

total=0; counts=collections.Counter()
rows=s.execute(text("SELECT name FROM disease_v2")).fetchall()
for r in rows:
    c=classify(r[0]); counts[c]+=1; total+=1

print("="*60)
print("DiseaseV2 分类质量报告")
print("="*60)
print(f"\n{'分类':<12} {'数量':>6} {'占比':>6}")
print("-"*25)
for k in ["CORE","SUBTYPE","PATHOLOGY","CATEGORY"]:
    pct=counts[k]/total*100
    print(f"{k:<12} {counts[k]:>6} {pct:>5.1f}%")
print(f"{'总':<12} {total:>6} 100%")

# Random 60 samples with classification
print(f"\n随机抽样 60 条:")
print(f"{'名称':<25} {'分类':<10} {'合理性':<8}")
print("-"*50)
rows2=s.execute(text("SELECT name FROM disease_v2 ORDER BY RANDOM() LIMIT 60")).fetchall()
correct=0; questionable=[]
for r in rows2:
    c=classify(r[0])
    reasonable=True
    # Check if classification makes sense
    if c=="CORE" and not any(o in r[0] for o in ORGANS):
        reasonable=False; questionable.append(r[0])
    if c=="CATEGORY" and any(o in r[0] for o in ORGANS):
        reasonable=False; questionable.append(r[0])
    print(f"{r[0]:<25} {c:<10} {'✓' if reasonable else '?'}")
    if reasonable: correct+=1

print(f"\n抽样正确率: {correct}/{len(rows2)} ({correct/len(rows2)*100:.1f}%)")

# Analyze CATEGORY entries
print(f"\n--- CATEGORY 详细分析 ---")
cat_entries=[r[0] for r in rows if classify(r[0])=="CATEGORY"]
print(f"CATEGORY 总数: {len(cat_entries)}")
for n in sorted(cat_entries)[:40]:
    print(f"  {n}")
print(f"  ...共{len(cat_entries)}条")

s.close()
