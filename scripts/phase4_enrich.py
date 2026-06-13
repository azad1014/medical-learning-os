import sys
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from src.database.models import Disease as OldDisease, ChunkDisease, Chunk
from src.extraction.disease_cleaner import _ORGAN_TO_SYSTEM, _SYSTEM_KEYWORDS, _ORGAN_KEYWORDS
from sqlalchemy import text
s = get_session()

# Load DiseaseV2
rows = s.execute(text("SELECT name, source_chunk_ids FROM disease_v2")).fetchall()
total = len(rows)
print(f"DiseaseV2 total: {total}")

copied = 0
inferred = 0
skipped = 0

for r in rows:
    name = r[0]
    cids = r[1] or ""
    sys_name = ""
    org_name = ""
    
    # Priority 1-3: Try old Disease table
    old = s.query(OldDisease).filter(OldDisease.name == name).first()
    # Priority 1: name-based organ->system mapping
    for organ, system in _ORGAN_TO_SYSTEM.items():
        if organ in name:
            sys_name = system
            break
    if not sys_name:
        for system, keywords in _SYSTEM_KEYWORDS.items():
            for kw in keywords:
                if kw in name:
                    sys_name = system
                    break
            if sys_name: break
    # Priority 2: organ keywords
    for organ, keywords in _ORGAN_KEYWORDS.items():
        if any(kw in name for kw in keywords):
            org_name = organ
            break
    # Priority 3: old table as fallback
    if old and (not sys_name or not org_name):
        if not sys_name and old.system_name:
            sys_name = old.system_name
        if not org_name and old.organ_name:
            org_name = old.organ_name
    

    
    # Update DiseaseV2
    if sys_name or org_name:
        s.execute(text(f"UPDATE disease_v2 SET system_name='{sys_name}', organ_name='{org_name}' WHERE name='{name}'"))
        if old and old.system_name:
            copied += 1
        else:
            inferred += 1
    else:
        skipped += 1

s.commit()

# Verify results
with_sys = s.execute(text("SELECT COUNT(*) FROM disease_v2 WHERE system_name IS NOT NULL AND system_name != ''")).scalar()
with_org = s.execute(text("SELECT COUNT(*) FROM disease_v2 WHERE organ_name IS NOT NULL AND organ_name != ''")).scalar()
print(f"\nResults:")
print(f"  Copied from old table: {copied}")
print(f"  Name-based inferred: {inferred}")
print(f"  Skipped (no match): {skipped}")
print(f"  With system_name: {with_sys}/{total} ({with_sys/total*100:.1f}%)")
print(f"  With organ_name:  {with_org}/{total} ({with_org/total*100:.1f}%)")

# Verification samples
print(f"\nVerification samples:")
tests = ["肺癌","肺炎","肝癌","胰腺炎","脑膜瘤","脑梗死","乳腺癌","肾结石","骨折","肺结核"]
for name in tests:
    r2 = s.execute(text(f"SELECT system_name, organ_name FROM disease_v2 WHERE name='{name}'")).first()
    if r2:
        print(f"  {name:<10} → sys={r2[0] or '-'} organ={r2[1] or '-'}")

s.close()
