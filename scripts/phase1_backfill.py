import sys
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from src.database.models import Disease as OldDisease
from sqlalchemy import text

s = get_session()
EMPTY = {"None","text not extracted","文本未提取","文本未提及","?","?????"}

CORE_SFX = {"癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征"}
SUB_SFX = ("细胞癌","腺癌","鳞癌","肉瘤","淋巴瘤","母细胞瘤","细胞瘤","纤维瘤","脂肪瘤")
PATH_KW = ("坏死","增生","化生","变性","纤维化","钙化","水肿","出血","感染","硬化")
ORGANS = {"肺","肝","肾","胃","肠","脑","心","骨","胆","胰","脾","乳","宫","卵","脊","胸","腹","睾","甲"}

FIELDS = ["definition","pathology","image_techniques","xray_findings","ct_findings",
          "mri_findings","enhancement_features","differential_diagnosis","high_freq_points"]

def classify(name):
    if any(name.endswith(s) for s in SUB_SFX): return "SUBTYPE"
    if any(k in name for k in PATH_KW) and len(name)<=12: return "PATHOLOGY"
    if any(o in name for o in ORGANS) and any(name.endswith(s) for s in CORE_SFX): return "CORE"
    if any(name.endswith(s) for s in CORE_SFX): return "CATEGORY"
    return "CATEGORY"

rows = s.execute(text("SELECT name FROM disease_v2")).fetchall()
copied = 0; skipped = 0; core_count = 0

for r in rows:
    name = r[0]
    cls = classify(name)
    if cls not in ("CORE","SUBTYPE","PATHOLOGY"):
        skipped += 1
        continue
    core_count += 1
    old = s.query(OldDisease).filter(OldDisease.name == name).first()
    if not old:
        continue
    updates = {}
    for f in FIELDS:
        val = getattr(old, f, None) or ""
        val_str = str(val).strip()
        if val_str in EMPTY:
            val_str = ""
        if val_str:
            updates[f] = val_str.replace("'","''")
    if updates:
        set_clause = ", ".join(f"{k}='{v}'" for k,v in updates.items())
        s.execute(text(f"UPDATE disease_v2 SET {set_clause} WHERE name='{name.replace(chr(39),chr(39)+chr(39))}'"))
        copied += 1

s.commit()

# Verify
total = s.execute(text("SELECT COUNT(*) FROM disease_v2")).scalar()
filled = s.execute(text("SELECT COUNT(*) FROM disease_v2 WHERE definition IS NOT NULL AND definition != ''")).scalar()
print("Phase 1 backfill complete")
print(f"Total DiseaseV2: {total}")
print(f"CORE/SUBTYPE/PATHOLOGY: {core_count}")
print(f"Backfilled (had old data): {copied}")
print(f"Skipped (CATEGORY/TEXT): {skipped}")
print(f"With definition: {filled}/{total} ({filled/total*100:.1f}%)")

# Sample 50 core diseases
print("\nSample 50 CORE/SUBTYPE/PATHOLOGY:")
core = s.execute(text(f"SELECT name,definition FROM disease_v2 WHERE name IN (SELECT name FROM disease_v2 ORDER BY RANDOM() LIMIT 50)")).fetchall()
ok = 0
for n, d in core:
    has = bool(d and d.strip())
    print(f"  {'[OK]' if has else '[--]'} {n}")
    if has: ok += 1
print(f"\nField fill rate: {ok}/{len(core)} ({ok/len(core)*100:.1f}%)")
s.close()
