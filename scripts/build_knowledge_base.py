import importlib.util
import sys, json, time, argparse, re, pathlib
from datetime import datetime
from collections import Counter, defaultdict

sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")

from src.database.connection import init_db, get_session
from src.database.models import Chunk, ChunkDisease, Disease, MedicalConcept, System, Organ, Base
from sqlalchemy import MetaData, Table, Column, Integer, String, Text, DateTime, text, inspect as sa_inspect
import pathlib
from src.extraction.medical_entity_recognizer_v2 import MedicalEntityRecognizerV2
from src.extraction.entity_pipeline import EntityNormalizer
from src.extraction.system_tree_service import SystemTreeService
from loguru import logger

REPORT_DIR = pathlib.Path("reports")
REPORT_DIR.mkdir(exist_ok=True)

# 确认疾病后缀
DISEASE_SUFFIXES = frozenset({"癌","瘤","症","病","肿","炎","骨折","梗死","栓塞","狭窄","畸形","综合征"})

# 污染特征词
POLLUTION_PREFIXES = frozenset({"包括","表现","特征","部分","可见","显示","信号","密度","回声","强化","低密度","高密度","中等","明显","典型","主要","约占"})
POLLUTION_EXACT = frozenset({"CT","MRI","X线","DR","超声","PET","DSA","症状","体征","并发症","病变","影像","表现","信号","密度","回声","强化","导管","钙化","纤维化"})

def is_real_disease(name):
    """判断是否为真实疾病名"""
    if not name or len(name) < 2: return False
    if name in POLLUTION_EXACT: return False
    if any(name.startswith(p) for p in POLLUTION_PREFIXES): return False
    if any(name.endswith(s) for s in DISEASE_SUFFIXES): return True
    # 含器官名且长度合理
    organs = {"肺","肝","肾","胃","肠","脑","心","骨","胆","胰","脾","乳","宫","卵","前"}
    if any(o in name for o in organs) and len(name) <= 12:
        return True
    return False


def phase_0_audit(session, rec):
    """审计 V2 识别器污染"""
    print("\n=== Phase 0: NER Audit ===")
    results = []
    all_chunks = session.query(Chunk).all()
    disease_matched = Counter()
    all_matched = Counter()
    pollutions = []

    for chunk in all_chunks:
        text = chunk.text_content or ""
        if not text.strip():
            continue
        entities = rec.recognize(text)
        for e in entities:
            key = (e["normalized"], e["type"])
            all_matched[e["type"]] += 1
            if e["type"] == "disease":
                disease_matched[e["normalized"]] += 1
                name = e["normalized"]
                if not is_real_disease(name):
                    pollutions.append({"name": name, "type": e["type"], "count": 1})

    pollution_summary = Counter()
    for p in pollutions:
        pollution_summary[p["name"]] += 1

    print(f"  All entities matched: {sum(all_matched.values())}")
    print(f"  Disease entities: {sum(disease_matched.values())}")
    print(f"  Unique disease names: {len(disease_matched)}")
    print(f"  Suspected pollutions: {len(pollution_summary)}")
    print()
    print(f"{'| Pollution Term':<25} | {'Count':>8} | {'Example':<30} |")
    print(f"{'-'*25}-+-{'-'*8}-+-{'-'*30}-")
    for name, cnt in pollution_summary.most_common(30):
        print(f"| {name:<23} | {cnt:>8} |")

    # 写出审计报告
    report = []
    report.append("# NER Audit Report")
    report.append(f"Generated: {datetime.now()}")
    report.append("")
    report.append(f"| Metric | Value |")
    report.append(f"|---|---|")
    report.append(f"| All entities matched | {sum(all_matched.values())} |")
    report.append(f"| Disease entities | {sum(disease_matched.values())} |")
    report.append(f"| Unique disease names | {len(disease_matched)} |")
    report.append(f"| Suspected pollutions | {len(pollution_summary)} |")
    report.append(f"| Chunks scanned | {len(all_chunks)} |")
    report.append("")
    report.append("## Top 30 pollution terms")
    report.append(f"| Term | Count |")
    report.append(f"|---|---|")
    for name, cnt in pollution_summary.most_common(30):
        report.append(f"| {name} | {cnt} |")
    report.append("")
    report_path = REPORT_DIR / "NER_AUDIT_REPORT.md"
    report_path.write_text("\n".join(report), encoding="utf-8")
    print(f"  Report: {report_path}")

    return {
        "total_entities": sum(all_matched.values()),
        "disease_entities": sum(disease_matched.values()),
        "unique_diseases": len(disease_matched),
        "pollution_count": len(pollution_summary),
        "by_type": dict(all_matched),
    }


def create_tables(session):
    engine = session.get_bind()
    session.execute(text("DROP TABLE IF EXISTS disease_v2"))
    session.execute(text("DROP TABLE IF EXISTS entity_v2"))
    metadata = MetaData()
    disease_v2 = Table("disease_v2", metadata,
        Column("id", Integer, primary_key=True, autoincrement=True),
        Column("name", String(500), nullable=False, index=True),
        Column("canonical_name", String(500), nullable=True),
        Column("system_name", String(200), nullable=True),
        Column("organ_name", String(200), nullable=True),
        Column("source", String(100), default="chunk"),
        Column("source_chunk_ids", Text, nullable=True),
        Column("chunk_count", Integer, default=0),
        Column("status", String(20), default="verified"),
        Column("created_time", DateTime, default=datetime.now),
        Column("updated_time", DateTime, default=datetime.now, onupdate=datetime.now),
    )
    entity_v2 = Table("entity_v2", metadata,
        Column("id", Integer, primary_key=True, autoincrement=True),
        Column("name", String(500), nullable=False, index=True),
        Column("entity_type", String(50), nullable=False, index=True),
        Column("canonical_name", String(500), nullable=True),
        Column("source", String(100), default="chunk"),
        Column("source_chunk_ids", Text, nullable=True),
        Column("chunk_count", Integer, default=0),
        Column("created_time", DateTime, default=datetime.now),
        Column("updated_time", DateTime, default=datetime.now, onupdate=datetime.now),
    )
    metadata.create_all(engine)
    return disease_v2, entity_v2


def phase_1_build(session, engine, rec):
    """Phase 1: 构建 DiseaseV2 + EntityV2"""
    from sqlalchemy import inspect as sa_inspect
    print("\n=== Phase 1: Build DiseaseV2 + EntityV2 ===")
    
    DiseaseV2, EntityV2 = create_tables(session)
    
    # 清空表（幂等操作）
    session.execute(DiseaseV2.delete())
    session.execute(EntityV2.delete())
    session.commit()
    
    # 加载同义映射
    EntityNormalizer.load_synonym_map(session)
    logger.info("Synonym map loaded")
    
    # 扫描所有 Chunk
    all_chunks = session.query(Chunk).all()
    entity_map = {}
    for chunk in all_chunks:
        text = chunk.text_content or ""
        if not text.strip():
            continue
        entities = rec.recognize(text)
        for e in entities:
            key = (e["normalized"], e["type"])
            if key not in entity_map:
                entity_map[key] = {
                    "name": e["normalized"],
                    "type": e["type"],
                    "chunk_ids": set(),
                    "confidence": e.get("confidence", 0.5),
                }
            entity_map[key]["chunk_ids"].add(chunk.id)
    
    logger.info(f"Found {len(entity_map)} unique entity-key pairs in {len(all_chunks)} chunks")
    
    # 分类写入 DiseaseV2 / EntityV2
    disease_count = 0
    entity_count = 0
    filtered_pollution = 0
    
    for key, info in sorted(entity_map.items(), key=lambda x: -len(x[1]["chunk_ids"])):
        name = info["name"]
        etype = info["type"]
        cids = sorted(info["chunk_ids"])
        cids_str = ",".join(str(c) for c in cids[:500])
        canonical = EntityNormalizer.normalize_name(name)
        
        if etype == "disease":
            if not is_real_disease(name):
                filtered_pollution += 1
                continue
            session.execute(DiseaseV2.insert().values(
                name=name,
                canonical_name=canonical,
                source="chunk",
                source_chunk_ids=cids_str,
                chunk_count=len(cids),
                status="verified",
                created_time=datetime.now(),
                updated_time=datetime.now(),
            ))
            disease_count += 1
        else:
            session.execute(EntityV2.insert().values(
                name=name,
                entity_type=etype,
                canonical_name=canonical,
                source="chunk",
                source_chunk_ids=cids_str,
                chunk_count=len(cids),
                created_time=datetime.now(),
                updated_time=datetime.now(),
            ))
            entity_count += 1
    
    session.commit()
    
    print(f"  DiseaseV2: {disease_count}")
    print(f"  EntityV2:  {entity_count}")
    print(f"  Filtered (pollution): {filtered_pollution}")
    
    # 写入审计报告
    report = []
    report.append("# Phase 1: Build DiseaseV2 + EntityV2 Report")
    report.append(f"Generated: {datetime.now()}")
    report.append("")
    report.append(f"| Metric | Value |")
    report.append(f"|---|---|")
    report.append(f"| DiseaseV2 | {disease_count} |")
    report.append(f"| EntityV2 | {entity_count} |")
    report.append(f"| Filtered pollution | {filtered_pollution} |")
    report.append(f"| Chunks scanned | {len(all_chunks)} |")
    report.append("")
    report_path = REPORT_DIR / "BUILD_DV2_REPORT.md"
    report_path.write_text("\n".join(report), encoding="utf-8")
    print(f"  Report: {report_path}")
    
    return {"disease_v2": disease_count, "entity_v2": entity_count, "filtered": filtered_pollution}


def phase_2_backfill(session):
    """Phase 2: 孤儿疾病 System/Organ 回填"""
    print("\n=== Phase 2: Orphan Backfill ===")
    from src.extraction.disease_cleaner import _SYSTEM_KEYWORDS, _ORGAN_KEYWORDS
    
    orphans = session.query(Disease).filter(
        Disease.is_noise == False,
        Disease.system_id.is_(None),
    ).count()
    print(f"  Orphans before backfill: {orphans}")
    
    stats = SystemTreeService.populate_from_diseases(session)
    tree = SystemTreeService.build_tree(session)
    linked = session.query(Disease).filter(Disease.is_noise == False, Disease.system_id.isnot(None)).count()
    print(f"  Linked after backfill: {linked}")
    print(f"  Systems: {len(tree)}")
    for sys_node in tree:
        print(f"    {sys_node['name']}: {sys_node['disease_count']} diseases")
    
    report = []
    report.append("# Phase 2: Orphan Backfill Report")
    report.append(f"Generated: {datetime.now()}")
    report.append("")
    report.append(f"| Metric | Value |")
    report.append(f"|---|---|")
    report.append(f"| Orphans before | {orphans} |")
    report.append(f"| Linked after | {linked} |")
    report.append(f"| Systems | {len(tree)} |")
    report.append("")
    report.append("## System Tree")
    for sys_node in tree:
        report.append(f"- {sys_node['name']}: {sys_node['disease_count']} diseases")
    report.append("")
    report_path = REPORT_DIR / "BACKFILL_REPORT.md"
    report_path.write_text("\n".join(report), encoding="utf-8")
    print(f"  Report: {report_path}")
    
    return {"orphans_before": orphans, "linked_after": linked, "systems": len(tree)}


def phase_3_report(session, stats):
    """Phase 3: 综合审计报告"""
    print("\n=== Phase 3: Audit Summary ===")
    
    old_disease = session.query(Disease).count()
    # DiseaseV2 and EntityV2 are not SQLAlchemy models, need raw SQL
    
    report = []
    report.append("# Core Knowledge Base Audit Report")
    report.append(f"Generated: {datetime.now()}")
    report.append("")
    report.append("## Overview")
    report.append(f"| Metric | Value |")
    report.append(f"|---|---|")
    report.append(f"| Old Disease table | {old_disease} |")
    report.append(f"| DiseaseV2 (clean cores) | {stats.get('disease_v2', 0)} |")
    report.append(f"| EntityV2 (non-disease) | {stats.get('entity_v2', 0)} |")
    report.append(f"| Pollution filtered | {stats.get('filtered', 0)} |")
    report.append(f"| NER total entities | {stats.get('total_entities', 0)} |")
    report.append(f"| NER disease entities | {stats.get('disease_entities', 0)} |")
    report.append(f"| NER unique diseases | {stats.get('unique_diseases', 0)} |")
    report.append(f"| Orphans before backfill | {stats.get('orphans_before', 0)} |")
    report.append(f"| Linked after backfill | {stats.get('linked_after', 0)} |")
    report.append(f"| Systems | {stats.get('systems', 0)} |")
    report.append("")
    report_path = REPORT_DIR / "CORE_KB_AUDIT.md"
    report_path.write_text("\n".join(report), encoding="utf-8")
    print(f"  Report: {report_path}")
    print(f"  DiseaseV2: {stats.get('disease_v2', 0)}")
    print(f"  EntityV2: {stats.get('entity_v2', 0)}")
    print(f"  Filtered pollution: {stats.get('filtered', 0)}")
    print()
    print("Done.")


def run(phases=None):
    tick = time.time()
    init_db()
    session = get_session()
    engine = session.get_bind()
    rec = MedicalEntityRecognizerV2(session)
    metadata = MetaData()
    
    stats = {}
    
    for p in (phases or ["audit", "build", "backfill", "report"]):
        if p == "audit":
            stats.update(phase_0_audit(session, rec))
        elif p == "build":
            stats.update(phase_1_build(session, engine, rec))
        elif p == "backfill":
            # Tree service needs schema first
            SystemTreeService.migrate_schema(session)
            stats.update(phase_2_backfill(session))
        elif p == "report":
            phase_3_report(session, stats)
    
    elapsed = time.time() - tick
    print(f"\nTotal: {elapsed:.1f}s")
    session.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build clean core knowledge base")
    parser.add_argument("--phases", nargs="*", default=None,
        help="audit build backfill report")
    parser.add_argument("--skip", nargs="*", default=[],
        help="Phases to skip")
    args = parser.parse_args()
    phases = args.phases
    if phases and args.skip:
        phases = [p for p in phases if p not in args.skip]
    run(phases)
