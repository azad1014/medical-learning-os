"""
V2.1 DiseaseSummary 重建
对标准化后的 Disease 表，聚合关联 Chunk 后调用 AI 生成完整 SUMMARY。
用法: D:\python.exe scripts\rebuild_summaries.py --limit 5 --concurrency 3
"""
import sys, os, time
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
os.chdir("C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import init_db, get_session
from src.database.models import Disease, ChunkDisease, Chunk, CanonicalDisease
from src.extraction.disease_summary_generator import DiseaseSummaryGenerator
from src.llm.service import LLMService
from src.llm.deepseek import DeepSeekProvider
from src.config.settings import settings
from loguru import logger
from datetime import datetime
from pathlib import Path
from sqlalchemy import or_
import argparse

REPORT_DIR = Path("reports")
REPORT_DIR.mkdir(exist_ok=True)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--concurrency", type=int, default=3)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    
    init_db()
    session = get_session()
    
    total = session.query(Disease).filter(Disease.is_noise == False).count()
    with_chunks = session.query(Disease).filter(
        Disease.is_noise == False,
        Disease.id.in_(session.query(ChunkDisease.disease_id)),
    ).count()
    has_content = session.query(Disease).filter(Disease.is_noise == False, Disease.definition.isnot(None), Disease.definition != "").count()
    logger.info(f"清洁: {total}, 有Chunk关联: {with_chunks}, 有内容: {has_content}")
    
    # 查找无内容但有 chunk 关联的疾病
    diseases = session.query(Disease).filter(
        Disease.is_noise == False,
        Disease.id.in_(session.query(ChunkDisease.disease_id)),
        or_(Disease.definition.is_(None), Disease.definition == ""),
    ).all()
    
    if args.limit:
        diseases = diseases[:args.limit]
    
    if not diseases:
        logger.info("无需处理")
        session.close(); return
    
    logger.info(f"待处理: {len(diseases)} 条")
    
    if args.dry_run:
        logger.info("Dry-run 模式")
        session.close(); return
    
    chunks_map = {c.id: c.text_content or "" for c in session.query(Chunk).all()}
    disease_chunks = {}
    for d in diseases:
        links = session.query(ChunkDisease).filter(ChunkDisease.disease_id == d.id).all()
        texts = [chunks_map.get(l.chunk_id, "") for l in links if chunks_map.get(l.chunk_id, "").strip()]
        if texts:
            disease_chunks[d.name] = texts
    
    logger.info(f"可生成: {len(disease_chunks)} 条")
    
    llm = LLMService(provider=DeepSeekProvider(api_key=settings.deepseek_api_key))
    generator = DiseaseSummaryGenerator(llm_service=llm)
    
    t0 = time.time()
    summaries = generator.generate_batch_grouped(disease_chunks, group_size=5)
    saved = generator.save_batch_to_db(summaries, session)
    elapsed = time.time() - t0
    
    # 日志
    log = [f"# DISEASESUMMARY_REBUILD_LOG.md", f"生成: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
           f"耗时: {elapsed:.0f}s", "", "| ID | 名称 | 字段 | 状态 |",
           "|---|------|------|------|"]
    for s in summaries:
        fields = sum(1 for f in DiseaseSummaryGenerator._TEXT_FIELDS if getattr(s, f, ""))
        log.append(f"| {disease_chunks.get(s.disease_name, [''])[:1]} | {s.disease_name} | {fields}/9 | {'OK' if s.has_content else 'SKIP'} |")
    (REPORT_DIR / "DISEASESUMMARY_REBUILD_LOG.md").write_text("\n".join(log), encoding="utf-8")
    
    # 统计
    report = DiseaseSummaryGenerator.generate_completeness_report(session, {
        "total": len(disease_chunks), "succeeded": saved,
        "skipped": len(disease_chunks) - saved, "failed": 0,
    })
    (REPORT_DIR / "DISEASESUMMARY_STATS.md").write_text(report, encoding="utf-8")
    
    logger.info(f"完成: {saved}/{len(disease_chunks)} 已保存 ({elapsed:.0f}s)")
    session.close()

if __name__ == "__main__":
    main()
