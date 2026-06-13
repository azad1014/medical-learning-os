"""Phase 0: Build Core Knowledge Base
Creates DiseaseV2 (clean diseases) + EntityV2 (learning entities)
from MedicalConcept, preserving ChunkDisease associations.
"""
import sys, time
from datetime import datetime
from pathlib import Path
from collections import Counter
from sqlalchemy import MetaData, Table, Column, Integer, String, Text, Float, DateTime, create_engine

sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")

from src.database.connection import init_db, get_session
from src.database.models import MedicalConcept, ChunkDisease, Chunk
from loguru import logger

# ── 1. Table Definitions ──────────────────────────

def create_tables(engine):
    metadata = MetaData()
    
    DiseaseV2 = Table(
        "disease_v2", metadata,
        Column("id", Integer, primary_key=True, autoincrement=True),
        Column("name", String(500), nullable=False, index=True),
        Column("concept_id", Integer, nullable=True),
        Column("entity_type", String(50), default="disease"),
        Column("confidence", Float, default=0.5),
        Column("status", String(20), default="pending"),
        Column("source_chunk_count", Integer, default=0),
        Column("source_chunk_ids", Text, nullable=True),
        Column("definition", Text, nullable=True),
        Column("pathology", Text, nullable=True),
        Column("imaging_findings", Text, nullable=True),
        Column("differential_diagnosis", Text, nullable=True),
        Column("high_yield_points", Text, nullable=True),
        Column("created_time", DateTime, default=datetime.now),
        Column("updated_time", DateTime, default=datetime.now),
    )
    
    EntityV2 = Table(
        "entity_v2", metadata,
        Column("id", Integer, primary_key=True, autoincrement=True),
        Column("name", String(500), nullable=False, index=True),
        Column("concept_id", Integer, nullable=True),
        Column("entity_type", String(50), nullable=False, index=True),
        Column("source_chunk_count", Integer, default=0),
        Column("source_chunk_ids", Text, nullable=True),
        Column("created_time", DateTime, default=datetime.now),
        Column("updated_time", DateTime, default=datetime.now),
    )
    
    metadata.create_all(engine)
    return DiseaseV2, EntityV2


# ── 2. Garbage Filter (same as controlled_backfill) ──

GARBAGE_ASCII = {"CT", "MRI", "T1WI", "T2WI", "DWI", "CTA", "MRA"}

def is_real_disease(name):
    """Check if name is a real disease (not garbage)"""
    if not name or len(name) < 2:
        return False
    if name in GARBAGE_ASCII:
        return False
    # Prefix-based
    prefixes = ["\u4f34","\u4ee5","\u4ee3","\u6240","\u4e3a","\u5982","\u6b64","\u5404",
                "\u56e0","\u5373","\u5c5e","\u6216","\u662f","\u53ef","\u5176","\u8be5","\u800c"]
    if any(name.startswith(p) for p in prefixes):
        return False
    # Procedure/treatment suffixes
    proc = ["\u68c0\u67e5","\u6cbb\u7597","\u624b\u672f","\u8bca\u65ad","\u7597\u6cd5"]
    if any(name.endswith(s) for s in proc):
        return False
    # Imaging term substrings
    img = ["\u4fe1\u53f7","\u5bc6\u5ea6","\u56de\u58f0","\u5f3a\u5316","\u9020\u5f71",
           "\u5e73\u626b","\u589e\u5f3a","\u75c5\u53d8","\u5f71\u50cf","\u60a3\u8005"]
    if any(k in name for k in img):
        return False
    # General garbage terms (non-disease general medical terms)
   general = ["显示", "疾病", "坏死", "症状", "导管", "破坏", "侵犯",
              "消失", "移位", "术后", "外伤", "转移", "损伤", "增生",
              "心脏", "缩小", "畸形", "受累", "特征", "脂肪", "累及",
               "临床症", "肿瘤", "感染", "骨折",
               "形态", "并发症", "斑片", "增宽", "体积", "介入放射学"]
   if any(k in name for k in general):
        return False
    # General concepts (exact match)
    concepts = {"\u51cf\u5c11","\u53d7\u538b","\u6d3b\u52a8","\u62cd\u7247","\u8303\u56f4",
                "\u7a0b\u5ea6","\u6b63\u5e38","\u5f02\u5e38"}
    if name in concepts:
        return False
    return True

# ── 3. Entity Type Mapping ────────────────────────

ENTITY_TYPE_MAP = {
    "modality": "modality",
    "imaging_sign": "imaging_sign",
    "symptom": "concept",
    "anatomy": "concept",
}

# ── 4. Main ───────────────────────────────────────

def main():
    init_db()
    session = get_session()
    engine = session.get_bind()
    
    # Create tables
    DiseaseV2, EntityV2 = create_tables(engine)
    logger.info("Tables created: disease_v2, entity_v2")
    
    # Clear existing data for idempotency
    session.execute(DiseaseV2.delete())
    session.execute(EntityV2.delete())
    session.commit()
    logger.info("Cleared existing data")
    
    # Load MedicalConcept
    concepts = session.query(MedicalConcept).all()
    logger.info(f"MedicalConcept loaded: {len(concepts)}")
    
    # Build chunk count map (disease_name -> chunk_ids)
    logger.info("Building ChunkDisease map...")
    chunk_map = {}
    for cd in session.query(ChunkDisease).all():
        name = cd.disease_name
        if name not in chunk_map:
            chunk_map[name] = {"ids": [], "count": 0}
        chunk_map[name]["ids"].append(str(cd.chunk_id))
        chunk_map[name]["count"] += 1
    
    logger.info(f"ChunkDisease names: {len(chunk_map)}")
    
    # ├── DiseaseV2 entries (type=disease + not garbage)
    # ├── EntityV2 entries (modality/imaging_sign/symptom/anatomy)
    # └── Log garbage (type=disease but is garbage)
    
    disease_count = 0
    entity_counts = Counter()
    garbage_diseases = []
    missed_no_chunk = 0
    
    for c in concepts:
        name = c.name or ""
        ctype = c.type or ""
        cid = c.id
        
        if not name or len(name) < 2:
            continue
        
        # Get chunk info
        chunk_info = chunk_map.get(name, {"ids": [], "count": 0})
        chunk_ids_str = ",".join(chunk_info["ids"]) if chunk_info["ids"] else None
        chunk_count = chunk_info["count"]
        
        if ctype == "disease":
            if is_real_disease(name):
                # -> DiseaseV2
                session.execute(DiseaseV2.insert().values(
                    name=name,
                    concept_id=cid,
                    entity_type="disease",
                    confidence=c.confidence or 0.5,
                    status="pending",
                    source_chunk_count=chunk_count,
                    source_chunk_ids=chunk_ids_str,
                    created_time=datetime.now(),
                    updated_time=datetime.now(),
                ))
                disease_count += 1
                if chunk_count == 0:
                    missed_no_chunk += 1
            else:
                garbage_diseases.append(name)
        elif ctype in ENTITY_TYPE_MAP:
            etype = ENTITY_TYPE_MAP[ctype]
            # -> EntityV2
            session.execute(EntityV2.insert().values(
                name=name,
                concept_id=cid,
                entity_type=etype,
                source_chunk_count=chunk_count,
                source_chunk_ids=chunk_ids_str,
                created_time=datetime.now(),
                updated_time=datetime.now(),
            ))
            entity_counts[etype] += 1
    
    session.commit()

    # ── 5. Report ─────────────────────────────────
    
    total_disease_in_mc = sum(1 for c in concepts if c.type == "disease")
    total_entity_in_mc = sum(1 for c in concepts if c.type in ENTITY_TYPE_MAP)
    
    print()
    print("=" * 60)
    print("  Core Knowledge Base Build Report")
    print("=" * 60)
    print()
    P = chr(124)
    print(f"{P} Metric {P} Value {P}")
    print(f"{P}---{P}---{P}")
    print(f"{P} MedicalConcept total {P} {len(concepts)} {P}")
    print(f"{P} MedicalConcept disease {P} {total_disease_in_mc} {P}")
    print(f"{P}   -> DiseaseV2 (clean) {P} {disease_count} ({disease_count/total_disease_in_mc*100:.1f}%) {P}")
    print(f"{P}   -> Garbage filtered {P} {len(garbage_diseases)} ({len(garbage_diseases)/total_disease_in_mc*100:.1f}%) {P}")
    print(f"{P} MedicalConcept entities {P} {total_entity_in_mc} {P}")
    for etype, cnt in sorted(entity_counts.items()):
        print(f"{P}   - EntityV2: {etype} {P} {cnt} {P}")
    print(f"{P}---{P}---{P}")
    print(f"{P} DiseaseV2 total {P} {disease_count} {P}")
    print(f"{P} DiseaseV2 with chunks {P} {disease_count - missed_no_chunk} ({((disease_count-missed_no_chunk)/disease_count*100 if disease_count else 0):.1f}%) {P}")
    print(f"{P} DiseaseV2 no chunks {P} {missed_no_chunk} {P}")
    print(f"{P} EntityV2 total {P} {sum(entity_counts.values())} {P}")
    
    # Sample garbage
    print()
    print(f"--- Sample garbage ({min(20, len(garbage_diseases))} shown) ---")
    for g in sorted(garbage_diseases)[:20]:
        print(f"  {g}")
    
    print()
    print(f"--- Risks ---")
    print(f"  1. DiseaseV2 relies on MedicalConcept type=disease classification")
    print(f"  2. Some real diseases not in MedicalConcept will be missed")
    print(f"  3. ~{missed_no_chunk} clean diseases have no ChunkDisease (no textbook context)")
    print(f"  4. EntityV2 only includes modality/imaging_sign/symptom/anatomy types")
    print(f"  5. ChunkDisease mapping is by exact name match")
    print()
    PIPE = chr(124)
    print(f"--- Summary ---")
    print(f"{PIPE} Table {PIPE} Count {PIPE} Source {PIPE} Next Step {PIPE}")
    print(f"{PIPE}---{PIPE}---{PIPE}---{PIPE}---{PIPE}")
    print(f"{PIPE} DiseaseV2 {PIPE} {disease_count} {PIPE} MedicalConcept.disease {PIPE} Summary backfill {PIPE}")
    print(f"{PIPE} EntityV2 {PIPE} {sum(entity_counts.values())} {PIPE} MC other types {PIPE} Flashcard/Tagging {PIPE}")
    print(f"{PIPE} Filtered garbage {PIPE} {len(garbage_diseases)} {PIPE} MC.disease filtered {PIPE} Delete or archive {PIPE}")
    
    session.close()


if __name__ == "__main__":
    main()
