import sys, re
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from src.database.models import Disease as OldDisease, Chunk
from src.extraction.entity_pipeline import EntityNormalizer
from sqlalchemy import text

s = get_session()
EntityNormalizer.load_synonym_map(s)
EMPTY = {"None","text not extracted","文本未提取","文本未提及","?","?????"}
FIELDS = ["definition","pathology","image_techniques","xray_findings","ct_findings",
          "mri_findings","enhancement_features","differential_diagnosis","high_freq_points"]

# Phase 1: Audit
print("="*70)
print("Phase 1: 知识覆盖审计")
print("="*70)
total = s.execute(text("SELECT COUNT(*) FROM disease_v2")).scalar()
print(f"DiseaseV2 总数: {total}")
for f in FIELDS:
    c = s.execute(text(f"SELECT COUNT(*) FROM disease_v2 WHERE {f} IS NOT NULL AND {f} != ''")).scalar()
    print(f"  {f:<25} {c:>4}/{total} ({c/total*100:.1f}%)")

# Phase 2: Backfill from old table (using normalized name matching)
print("\n"+"="*70)
print("Phase 2: 知识补全（旧表）")
print("="*70)
old_entries = s.query(OldDisease).filter(OldDisease.definition.isnot(None), OldDisease.definition != "").all()
old_norm = {}
for o in old_entries:
    if o.definition and o.definition.strip() not in EMPTY:
        norm = EntityNormalizer.normalize_name(o.name)
        old_norm[norm] = o
print(f"Old entries with definition: {len(old_entries)}")
print(f"Unique normalized names: {len(old_norm)}")

dv2 = s.execute(text("SELECT name, canonical_name FROM disease_v2")).fetchall()
matched = 0
for name, can in dv2:
    norm = can or EntityNormalizer.normalize_name(name)
    if norm in old_norm:
        old = old_norm[norm]
        updates = {}
        for f in FIELDS:
            v = getattr(old, f, None) or ""
            vs = str(v).strip()
            if vs in EMPTY: vs = ""
            if vs: updates[f] = vs.replace("'","''")
        if updates:
            sc = ",".join(f"{k}='{v}'" for k,v in updates.items())
            s.execute(text(f"UPDATE disease_v2 SET {sc} WHERE name='{name.replace(chr(39),chr(39)+chr(39))}'"))
            matched += 1
s.commit()
print(f"Backfilled via normalization: {matched}")

# Phase 3: Quality - filter placeholders
print("\n"+"="*70)
print("Phase 3: 质量清理")
print("="*70)
for f in FIELDS:
    r = s.execute(text(f"UPDATE disease_v2 SET {f}='' WHERE {f} IN ('None','text not extracted','文本未提取','文本未提及','?','?????')"))
s.commit()
cleaned = r.rowcount if hasattr(r,'rowcount') else 0
print(f"Placeholders cleaned")

# Phase 3b: Mark CATEGORY entries - zero out their fields
CORE_SFX = {"癌","瘤","肿","炎","症","病","骨折","梗死","栓塞","狭窄","畸形","综合征"}
SUB_SFX = ("细胞癌","腺癌","鳞癌","肉瘤","淋巴瘤","母细胞瘤","细胞瘤","纤维瘤","脂肪瘤")
PATH_KW = ("坏死","增生","化生","变性","纤维化","钙化","水肿","出血","感染","硬化")
ORGANS = {"肺","肝","肾","胃","肠","脑","心","骨","胆","胰","脾","乳","宫","卵","脊","胸","腹","睾","甲"}
def cls(name):
    if any(name.endswith(s) for s in SUB_SFX): return "SUBTYPE"
    if any(k in name for k in PATH_KW) and len(name)<=12: return "PATHOLOGY"
    if any(o in name for o in ORGANS) and any(name.endswith(s) for s in CORE_SFX): return "CORE"
    return "CATEGORY"
cat_cleared = 0
rows2 = s.execute(text("SELECT name FROM disease_v2")).fetchall()
for r in rows2:
    if cls(r[0]) == "CATEGORY":
        for f in FIELDS:
            s.execute(text(f"UPDATE disease_v2 SET {f}='' WHERE name='{r[0].replace(chr(39),chr(39)+chr(39))}'"))
        cat_cleared += 1
s.commit()
print(f"CATEGORY entries cleared (zeroed fields): {cat_cleared}")

# Audit after Phase 2+3
print(f"\nAfter backfill + cleanup:")
for f in FIELDS:
    c = s.execute(text(f"SELECT COUNT(*) FROM disease_v2 WHERE {f} IS NOT NULL AND {f} != ''")).scalar()
    print(f"  {f:<25} {c:>4}/{total} ({c/total*100:.1f}%)")

s.close()
