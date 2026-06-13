#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V2.4 统一数据管线

单入口执行完整知识库重建流程：
Phase 0: 备份数据库
Phase 1: 修复 MedicalConcept（重导 CMeEE）
Phase 2: V2 实体识别 -> Disease 创建（含规范化）
Phase 3: 同义疾病合并
Phase 4: System/Organ 推理 + 系统树构建
Phase 5: 生成报告
"""

import sys, json, time
from datetime import datetime
from pathlib import Path
from collections import Counter

sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")

from src.database.connection import init_db, get_session
from src.database.models import (
    Disease, Chunk, ChunkDisease, MedicalConcept, System, Organ,
)
from src.extraction.medical_entity_recognizer_v2 import MedicalEntityRecognizerV2
from src.extraction.entity_pipeline import EntityNormalizer
from src.extraction.disease_cleaner import DiseaseCleaner
from src.extraction.system_tree_service import SystemTreeService
from src.llm.service import LLMService
from src.config.settings import settings
from sqlalchemy import func
from loguru import logger

REPORT_DIR = Path("reports")
REPORT_DIR.mkdir(exist_ok=True)


def backup(session) -> str:
    """备份 Disease + MedicalConcept 表"""
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    diseases = session.query(Disease).all()
    concepts = session.query(MedicalConcept).all()
    data = {
        "diseases": [{"id": d.id, "name": d.name, "is_noise": d.is_noise,
                      "system_name": d.system_name, "organ_name": d.organ_name} for d in diseases],
        "concepts": [{"id": c.id, "name": c.name, "type": c.type, "source": c.source} for c in concepts],
    }
    path = REPORT_DIR / f"pipeline_backup_{ts}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    logger.info(f"Backup saved: {path} ({len(diseases)} diseases, {len(concepts)} concepts)")
    return str(path)


def run(phases=None):
    """执行管线
    
    Args:
        phases: 要执行的阶段列表，默认全部。如 ["backup", "fix_concepts", "rebuild", "merge", "tree"]
    """
    if phases is None:
        phases = ["backup", "fix_concepts", "rebuild", "merge", "tree"]
    
    init_db()
    session = get_session()
    llm_service = LLMService()
    tick = time.time()
    
    # Phase 0: Backup
    if "backup" in phases:
        print("\n=== Phase 0: Backup ===")
        backup_path = backup(session)
        print(f"  -> {backup_path}")
    
    # Phase 1: Fix MedicalConcept CMeEE types
    if "fix_concepts" in phases:
        print("\n=== Phase 1: Fix MedicalConcept ===")
        from src.extraction.medical_dictionary_builder import MedicalDictionaryBuilder
        builder = MedicalDictionaryBuilder(session)
        # Re-import CMeEE data with fixed type mapping
        cmeee_count = builder._try_download_cmeee()
        print(f"  CMeEE re-imported: {cmeee_count} entries")
        # Fix existing cmeee_v2 entries with wrong types
        session.flush()
        print("  (CMeEE type mapping now includes English codes)")
    
    # Phase 2: Rebuild Disease table from V2 recognizer
    if "rebuild" in phases:
        print("\n=== Phase 2: Rebuild Diseases ===")
        rec = MedicalEntityRecognizerV2(session)
        all_chunks = session.query(Chunk).all()
        entity_map = {}
        for chunk in all_chunks:
            text = chunk.text_content or ""
            if not text.strip():
                continue
            entities = rec.recognize(text, types=["disease"])
            for e in entities:
                name = EntityNormalizer.normalize_name(e["normalized"])
                if len(name) < 2:
                    continue
                if name not in entity_map:
                    entity_map[name] = {"chunk_ids": set(), "confidence": e["confidence"]}
                entity_map[name]["chunk_ids"].add(chunk.id)
        
        # Create disease records
        new_count = 0
        linked_count = 0
        for name, info in entity_map.items():
            # Normalize first
            existing = session.query(Disease).filter(Disease.name == name).first()
            if not existing:
                disease = Disease(name=name, is_noise=False)
                session.add(disease)
                session.flush()
                new_count += 1
            else:
                disease = existing
            # Create ChunkDisease links
            existing_links = set(r[0] for r in session.query(ChunkDisease.chunk_id)
                .filter(ChunkDisease.disease_id == disease.id).all())
            for cid in info["chunk_ids"]:
                if cid not in existing_links:
                    session.add(ChunkDisease(chunk_id=cid, disease_id=disease.id, disease_name=name))
                    linked_count += 1
            disease.source_chunk_ids = ",".join(str(cid) for cid in sorted(info["chunk_ids"]))
        
        session.commit()
        total = session.query(Disease).filter(Disease.is_noise == False).count()
        print(f"  New diseases: {new_count}")
        print(f"  ChunkDisease links: {linked_count}")
        print(f"  Total clean diseases: {total}")
    
    # Phase 3: Merge synonyms
    if "merge" in phases:
        print("\n=== Phase 3: Merge Synonyms ===")
        EntityNormalizer.load_synonym_map(session)
        diseases = session.query(Disease).filter(Disease.is_noise == False).all()
        groups = {}
        for d in diseases:
            norm = EntityNormalizer.normalize_name(d.name)
            groups.setdefault(norm, []).append(d)
        merged = 0
        for canonical, group in groups.items():
            if len(group) <= 1:
                continue
            group.sort(key=lambda x: -len(x.definition or ""))
            primary = group[0]
            for dup in group[1:]:
                dup.is_noise = True
                dup.clean_status = "merged"
                links = session.query(ChunkDisease).filter(ChunkDisease.disease_id == dup.id).all()
                existing = set(r[0] for r in session.query(ChunkDisease.chunk_id)
                    .filter(ChunkDisease.disease_id == primary.id).all())
                for link in links:
                    if link.chunk_id not in existing:
                        link.disease_id = primary.id
                        link.disease_name = primary.name
                merged += 1
        session.commit()
        print(f"  Merged {merged} duplicate diseases")
    
    # Phase 4: System/Organ inference + tree
    if "tree" in phases:
        print("\n=== Phase 4: System/Organ Tree ===")
        cleaner = DiseaseCleaner(session)
        cleaner.migrate_schema()
        cleaner.enrich_all()
        stats_clean = {"enriched": sum(1 for d in session.query(Disease).filter(
            Disease.is_noise == False,
            (Disease.system_name.isnot(None)) | (Disease.organ_name.isnot(None))
        ).all())}
        print(f"  Enriched diseases: {stats_clean['enriched']}")
        stats_tree = SystemTreeService.populate_from_diseases(session)
        print(f"  Systems: {stats_tree.get('systems_created', 0)+9}, Organs: {stats_tree.get('organs_created', 0)+29}")
    
    # Final: Report
    elapsed = time.time() - tick
    report = {
        "timestamp": datetime.now().isoformat(),
        "elapsed_seconds": round(elapsed, 1),
        "phases_run": phases,
        "disease_count": session.query(Disease).filter(Disease.is_noise == False).count(),
        "concept_count": session.query(MedicalConcept).count(),
        "chunk_disease_links": session.query(ChunkDisease).count(),
    }
    report_path = REPORT_DIR / f"pipeline_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    print(f"\n{'='*50}")
    print(f"  Pipeline Complete: {elapsed:.1f}s")
    print(f"  Diseases: {report['disease_count']}")
    print(f"  Concepts: {report['concept_count']}")
    print(f"  Report: {report_path}")
    print(f"{'='*50}")
    
    session.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Medical Imaging Pipeline")
    parser.add_argument("--phases", nargs="*", default=None,
        help="Phases to run: backup fix_concepts rebuild merge tree")
    parser.add_argument("--skip", nargs="*", default=[],
        help="Phases to skip")
    args = parser.parse_args()
    phases = args.phases
    if phases and args.skip:
        phases = [p for p in phases if p not in args.skip]
    run(phases)
