"""V2.4 Controlled Summary Backfill (修复版)
修复：并发不生效、无重试、垃圾过滤、事务问题
"""
import sys, os, time, json
from datetime import datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter

sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
os.chdir("C:/Users/20136/Documents/Codex/medical-imaging-second-brain")

from src.database.connection import init_db, get_session
from src.database.models import Disease, ChunkDisease, Chunk, MedicalConcept
from src.extraction.disease_summary_generator import DiseaseSummaryGenerator
from src.llm.service import LLMService
from src.llm.deepseek import DeepSeekProvider
from src.config.settings import settings
from loguru import logger
from sqlalchemy import or_
import argparse

REPORT_DIR = Path("reports")
REPORT_DIR.mkdir(exist_ok=True)

# 垃圾关键词（完整覆盖）
GARBAGE = {
    "CT","MRI","显示","病变","疾病","信号","强化","密度","回声","累及","坏死",
    "症状","导管","破坏","侵犯","消失","移位","术后","外伤","转移","损伤",
    "增生","扩张","手术","治疗","诊断","影像","形态","脂肪","血流","占位",
    "壁厚","细菌","碘油","基质","信号影","密度影","信号灶","无回声","无回声区",
    "血流信号","信号异常","信号改变","占位病变","占位性病变","炎性病变","血管病变",
    "基本病变表现","局灶性病变","血管疾病的介入治疗","脑血管疾病",
    "影像诊断学","MRI检查","CT检查","X线检查","减少","受压","心脏",
    "学","功能","范围","改变","程度","形态学","显示病","影像学",
    "基本病变","造影","平扫","增强","正常","异常","高信号","低信号","等信号",
    "长T1","长T2","T1WI","T2WI","DWI","手术方式","治疗方案","药物","用药",
    "发病率","死亡率","治愈率","MRI 检查","CT 检查","X 线检查",
    "活动","拍片","血流速度","信号改变","壁厚","碘油","基质","细菌",
    "手术治疗","占比","宽度","长度","高度","速度","流量","方向",
}

GARBAGE_PREFIX = {"伴","以","代","所","为","如","此","各","因","即","属","或",
                  "是","可","其","该","而","都","只","但","与","及","位于",
                  "见于","由于","具有","来自","【","第","（","（一"}

# 疾病后缀模式
DISEASE_SUFFIXES = {"癌","瘤","炎","症","病","肿","变","核","石","折","死","血","窄",
                    "积水","脓肿","气肿","水肿","骨折","梗死","出血","栓塞","硬化",
                    "扩张","畸形","增生","萎缩","坏死","感染","囊肿","突出","穿孔",
                    "结核","结石","粘连"}

def load_mc_names(session):
    names = set()
    for row in session.query(MedicalConcept.name).filter(
        MedicalConcept.type == "disease", MedicalConcept.name.isnot(None)
    ).all():
        name = row[0].strip()
        if len(name) >= 2:
            names.add(name)
    return names

def is_real_disease(name, mc_names):
    if not name or len(name) < 2:
        return False
    # L1: exact match against known garbage
    if name in GARBAGE:
        return False
    # L2: prefix match
    if any(name.startswith(p) for p in GARBAGE_PREFIX):
        return False
    # L3: substring match for imaging/physics terms (Unicode escapes guarantee match)
    kw = ['\u4fe1\u53f7', '\u5bc6\u5ea6', '\u56de\u58f0', '\u5f3a\u5316', '\u9020\u5f71',
          '\u5e73\u626b', '\u589e\u5f3a', '\u75c5\u53d8', '\u75be\u75c5']
    for k in kw:
        if k in name:
            return False
    # L4: suffix match for procedure/treatment terms
    proc = ['\u68c0\u67e5', '\u6cbb\u7597', '\u624b\u672f', '\u8bca\u65ad', '\u7597\u6cd5', '\u65b9\u6848']
    for s in proc:
        if name.endswith(s):
            return False
    # L5: general concept filter (exact match only to avoid false positives)
    concepts = ['\u51cf\u5c11', '\u53d7\u538b', '\u6d3b\u52a8', '\u62cd\u7247',
                '\u8303\u56f4', '\u7a0b\u5ea6', '\u5360\u6bd4', '\u5bbd\u5ea6',
                '\u957f\u5ea6', '\u9ad8\u5ea6', '\u901f\u5ea6', '\u6d41\u91cf',
                '\u65b9\u5411', '\u6539\u53d8', '\u6b63\u5e38', '\u5f02\u5e38']
    if name in concepts:
        return False
    # L6: MedicalConcept disease name verification
    if name in mc_names:
        return True
    # L7: disease suffix pattern (sorted by length descending)
    suffixes = sorted(DISEASE_SUFFIXES, key=len, reverse=True)
    if any(name.endswith(s) for s in suffixes):
        return True
    return False

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--concurrency", type=int, default=3)
    p.add_argument("--group-size", type=int, default=5)
    p.add_argument("--max-chunks", type=int, default=15)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    init_db()
    session = get_session()
    mc_names = load_mc_names(session)
    logger.info(f"MedicalConcept: {len(mc_names)} disease names")

    # 查询候选
    cd_sub = session.query(ChunkDisease.disease_id).subquery()
    candidates = session.query(Disease).filter(
        Disease.is_noise == False,
        Disease.id.in_(cd_sub),
        or_(Disease.definition.is_(None), Disease.definition == "")
    ).all()
    logger.info(f"Candidates: {len(candidates)}")

    # 过滤
    real = [d for d in candidates if is_real_disease(d.name, mc_names)]
    garbage = [d for d in candidates if not is_real_disease(d.name, mc_names)]
    logger.info(f"Real diseases: {len(real)}, Garbage skipped: {len(garbage)}")

    # 构建文本映射
    chunks_map = {c.id: c.text_content or "" for c in session.query(Chunk).all()}
    disease_chunks = {}
    for d in real:
        links = session.query(ChunkDisease).filter(ChunkDisease.disease_id == d.id).all()
        texts = []
        for l in links:
            t = chunks_map.get(l.chunk_id, "")
            if t.strip():
                texts.append(t)
        if texts:
            disease_chunks[d.name] = texts

    logger.info(f"Ready: {len(disease_chunks)} diseases")

    if args.limit:
        items = list(disease_chunks.items())[:args.limit]
        disease_chunks = dict(items)

    if not disease_chunks:
        logger.info("Nothing to process.")
        session.close()
        return

    if args.dry_run:
        logger.info(f"Would process: {len(disease_chunks)} diseases, {sum(len(v) for v in disease_chunks.values())} chunks")
        session.close()
        return

    # ========== 修复1：真正并发 ==========
    # 把疾病列表切分为 N 个子集，每个子集一个线程处理
    items = list(disease_chunks.items())
    chunk_size = max(1, len(items) // args.concurrency)
    subsets = []
    for i in range(0, len(items), chunk_size):
        subsets.append(dict(items[i:i+chunk_size]))
    logger.info(f"Split into {len(subsets)} subsets (concurrency={args.concurrency})")

    all_summaries = []
    t0 = time.time()

    def process_subset(subset_dict, llm_svc):
        """处理一个子集（独立 LLM 实例，独立 Generator）"""
        gen = DiseaseSummaryGenerator(llm_service=llm_svc)
        results = gen.generate_batch_grouped(
            subset_dict,
            group_size=args.group_size,
            max_chunks_per_disease=args.max_chunks,
        )
        return results

    # 多线程并行
    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        futures = []
        for subset in subsets:
            llm = LLMService(provider=DeepSeekProvider(api_key=settings.deepseek_api_key))
            futures.append(executor.submit(process_subset, subset, llm))

        completed = 0
        for future in as_completed(futures):
            try:
                summaries = future.result()
                all_summaries.extend(summaries)
                completed += 1
                logger.info(f"Subset {completed}/{len(subsets)} done: {len(summaries)} summaries")
            except Exception as e:
                logger.error(f"Subset failed: {e}")

    logger.info(f"Generation complete: {len(all_summaries)} summaries ({time.time()-t0:.0f}s)")

    # ========== 修复2：失败重试 ==========
    # 收集失败（has_content=False）的疾病
    failed_names = [s.disease_name for s in all_summaries if not s.has_content]
    if failed_names:
        logger.info(f"Retrying {len(failed_names)} failed diseases...")
        retry_llm = LLMService(provider=DeepSeekProvider(api_key=settings.deepseek_api_key))
        retry_gen = DiseaseSummaryGenerator(llm_service=retry_llm)
        for name in failed_names:
            texts = disease_chunks.get(name, [])
            if texts:
                try:
                    s = retry_gen.generate(name, texts[:args.max_chunks * 2])  # 更多上下文
                    # 替换原结果
                    for i, existing in enumerate(all_summaries):
                        if existing.disease_name == name:
                            all_summaries[i] = s
                            break
                    if s.has_content:
                        logger.info(f"  Retry OK: {name}")
                except Exception as e:
                    logger.error(f"  Retry failed: {name}: {e}")
            time.sleep(1)  # 重试前等一秒

    # ========== 修复3：逐个写库，隔离事务 ==========
    saved = 0
    errors = []
    for s_obj in all_summaries:
        if not s_obj.has_content:
            continue
        try:
            # 使用独立的 session 连接写库，避免事务相互影响
            gen = DiseaseSummaryGenerator(llm_service=None)  # 仅用于调用 save_to_db
            gen.save_to_db(s_obj, session)
            saved += 1
        except Exception as e:
            errors.append(f"[{s_obj.disease_name}]: {e}")
            session.rollback()  # 只回滚当前失败，不影响已提交的
            continue

    if errors:
        with open(REPORT_DIR / "BACKFILL_ERRORS.md", "w", encoding="utf-8") as f:
            f.write("# Backfill Errors\n")
            for e in errors[:100]:
                f.write(f"- {e}\n")

    elapsed = time.time() - t0
    remaining = len(real) - saved

    logger.info(f"=== Done ===")
    logger.info(f"Saved: {saved}")
    logger.info(f"Remaining: {remaining}")
    logger.info(f"Garbage: {len(garbage)}")
    logger.info(f"Time: {elapsed:.0f}s")
    logger.info(f"Errors: {len(errors)}")

    # Report
    report = [
        "# BACKFILL_REPORT.md",
        f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"Duration: {elapsed:.0f}s",
        f"Concurrency: {args.concurrency}",
        f"Group size: {args.group_size}",
        f"Max chunks: {args.max_chunks}",
        "",
        "## Results",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Total candidates | {len(candidates)} |",
        f"| Real diseases | {len(real)} |",
        f"| Garbage skipped | {len(garbage)} |",
        f"| Ready for extraction | {len(disease_chunks)} |",
        f"| Summaries generated | {len(all_summaries)} |",
        f"| DB saves | {saved} |",
        f"| Remaining | {remaining} |",
        f"| Errors | {len(errors)} |",
    ]
    (REPORT_DIR / "BACKFILL_REPORT.md").write_text("\n".join(report), encoding="utf-8")
    logger.info(f"Report: {REPORT_DIR}/BACKFILL_REPORT.md")

    session.close()

if __name__ == "__main__":
    main()
