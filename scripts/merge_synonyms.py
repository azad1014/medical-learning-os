#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V2.3 同义疾病合并脚本

将 Disease 表中按 EntityNormalizer.normalize_name 分组后，
同义的多个疾病合并为一条记录，归并 ChunkDisease 关联。
仅合并，不删除源数据（标记为 noise），可回滚。
"""

import sys, json, time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")

from src.database.connection import init_db, get_session
from src.database.models import Disease, ChunkDisease
from src.extraction.entity_pipeline import EntityNormalizer
from loguru import logger

REPORT_DIR = Path("reports")
REPORT_DIR.mkdir(exist_ok=True)


def backup(session) -> str:
    path = REPORT_DIR / f"disease_merge_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    diseases = session.query(Disease).all()
    data = [{"id": d.id, "name": d.name, "is_noise": d.is_noise, "canonical": d.name} for d in diseases]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return str(path)


def main():
    init_db()
    session = get_session()
    
    # Step 0: Load normalizer
    EntityNormalizer.load_synonym_map(session)
    logger.info("Synonym map loaded")
    
    # Step 1: Group diseases by normalized name
    diseases = session.query(Disease).filter(Disease.is_noise == False).all()
    groups = defaultdict(list)
    for d in diseases:
        norm = EntityNormalizer.normalize_name(d.name)
        groups[norm].append(d)
    
    # Step 2: Process groups with > 1 entry
    stats = {"total": len(diseases), "merged": 0, "skipped": 0, "errors": []}
    merge_log = []
    
    for canonical_name, group in sorted(groups.items()):
        if len(group) <= 1:
            continue
        
        # Pick the longest/most complete entry as primary
        group.sort(key=lambda d: -len(d.definition or ""))
        primary = group[0]
        duplicates = group[1:]
        
        # Log the merge
        merge_log.append({
            "canonical": canonical_name,
            "primary_id": primary.id,
            "primary_name": primary.name,
            "merged_ids": [d.id for d in duplicates],
            "merged_names": [d.name for d in duplicates],
        })
        
        for dup in duplicates:
            try:
                # Move ChunkDisease links to primary
                links = session.query(ChunkDisease).filter(ChunkDisease.disease_id == dup.id).all()
                existing_primary_chunks = set(
                    r[0] for r in session.query(ChunkDisease.chunk_id)
                    .filter(ChunkDisease.disease_id == primary.id).all()
                )
                moved = 0
                for link in links:
                    if link.chunk_id not in existing_primary_chunks:
                        link.disease_id = primary.id
                        link.disease_name = primary.name
                        moved += 1
                
                if moved > 0:
                    session.flush()
                
                # Mark duplicate as noise (don't delete)
                dup.is_noise = True
                dup.clean_status = "merged"
                dup.clean_notes = json.dumps({
                    "merged_into": primary.name,
                    "merged_into_id": primary.id,
                    "canonical": canonical_name,
                }, ensure_ascii=False)
                
                stats["merged"] += 1
                
            except Exception as e:
                stats["errors"].append(f"[{dup.name} -> {primary.name}]: {e}")
    
    session.commit()
    
    # Step 3: Report
    print()
    print("=" * 60)
    print("  Merge Synonyms Report")
    print("=" * 60)
    print()
    print(f"  Total diseases:      {stats['total']}")
    print(f"  Merged (duplicates): {stats['merged']}")
    print(f"  Errors:              {len(stats['errors'])}")
    print()
    
    for item in merge_log[:30]:
        print(f"  {item['canonical']}")
        print(f"    Primary: [{item['primary_id']}] {item['primary_name']}")
        for nid, nname in zip(item['merged_ids'], item['merged_names']):
            print(f"    Merged:  [{nid}] {nname}")
        print()
    
    # Save report
    report_path = REPORT_DIR / "MERGE_SYNONYMS_REPORT.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# Merge Synonyms Report\n\n")
        f.write(f"Generated: {datetime.now()}\n\n")
        f.write(f"| Metric | Value |\n|---|---|\n")
        f.write(f"| Total diseases | {stats['total']} |\n")
        f.write(f"| Merged (duplicates) | {stats['merged']} |\n")
        f.write(f"| Unique post-merge | {stats['total'] - stats['merged']} |\n\n")
        for item in merge_log:
            f.write(f"## {item['canonical']}\n")
            f.write(f"- Primary: [{item['primary_id']}] {item['primary_name']}\n")
            for nid, nname in zip(item['merged_ids'], item['merged_names']):
                f.write(f"- Merged: [{nid}] {nname}\n")
            f.write("\n")
    
    print(f"Report: {report_path}")
    print(f"Backup: {backup(session)}")
    
    session.close()


if __name__ == "__main__":
    main()
