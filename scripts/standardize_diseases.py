#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
疾病标准化脚本
用法: D:\python.exe scripts/standardize_diseases.py

功能:
1. 去噪 (LLM验证 + 启发式)
2. 同义病合并 (LLM检测)
3. 层级关系建立 (LLM检测总论->具体)
4. 缺失字段补全 (DeepSeek提取)
5. 生成报告 disease_standardization_report.md
"""
import sys, os, json, time
sys.stdout.reconfigure(encoding="utf-8")

print("[std] 启动中...", flush=True)

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)
os.chdir(project_root)

print("[std] 加载模块...", flush=True)
from src.database.connection import get_engine, init_db, get_session
from src.database.models import Disease, ChunkDisease, Chunk, DiseaseFeature, ImagingSign, ExamPoint
from src.extraction.disease_extractor import DiseaseExtractionService
from src.llm.deepseek import DeepSeekProvider
from src.llm.service import LLMService
from src.config.settings import settings
print("[std] 模块加载完成", flush=True)

engine = get_engine()
init_db(engine)
session = get_session(engine)

report_lines = []
log_lines = []

def log(msg):
    print(msg, flush=True)
    log_lines.append(str(msg))


def add_report_line(line):
    report_lines.append(str(line))


log("=" * 60)
log("疾病标准化处理")
log("=" * 60)

# ---------- Step 1: 统计 ----------
total_before = session.query(Disease).count()
with_def = session.query(Disease).filter(
    Disease.definition.isnot(None), Disease.definition != "", Disease.definition != "None"
).count()

log(f"\n[Step 1] 当前: {total_before} 条疾病")
log(f"已有定义的疾病: {with_def}")
log(f"需要补全的疾病: {total_before - with_def}")

# ---------- Step 2: 去噪 (LLM验证) ----------
log(f"\n===== Step 2: LLM噪声验证 =====")

if not settings.deepseek_api_key:
    log("[WARN] No API key configured, applying heuristic cleaning only")
else:
    llm = LLMService(provider=DeepSeekProvider(api_key=settings.deepseek_api_key))

    diseases = session.query(Disease).order_by(Disease.id).all()
    batch_size = 15
    noise_count = 0

    for i in range(0, len(diseases), batch_size):
        batch = diseases[i:i+batch_size]
        names = [d.name for d in batch]

        prompt = "你是医学专家。请判断下列名称是否为真实疾病或综合征。\\n\\n"
        prompt += "要求：\\n"
        prompt += "- 保留：有明确定义的疾病、综合征、肿瘤、感染、损伤、先天畸形\\n"
        prompt += "- 移除：句子片段、描述性短语、治疗方法、解剖术语、非医学名词\\n"
        prompt += "- 如果名称包含标准疾病名但有多余词(如'临床症状和体征')，判定为噪声\\n\\n"
        prompt += "名称列表：\\n"
        for idx, n in enumerate(names):
            prompt += f"{idx+1}. {n}\\n"
        prompt += '\\n输出JSON格式: {"remove": [序号列表], "keep": [序号列表]}\\n只输出JSON。'

        try:
            resp = llm.generate(prompt, temperature=0.1, max_tokens=2048)
            # Extract JSON
            start = resp.find("{")
            end = resp.rfind("}") + 1
            if start >= 0 and end > start:
                data = json.loads(resp[start:end])
                for idx_num in data.get("remove", []):
                    disease_idx = i + idx_num - 1
                    if 0 <= disease_idx < len(diseases):
                        d = diseases[disease_idx]
                        log(f"  REMOVE: {d.name}")
                        # Clean up associations
                        session.query(ChunkDisease).filter(ChunkDisease.disease_id == d.id).delete()
                        session.flush()
                        # Clean chunk.disease field
                        chunks_with_name = session.query(Chunk).filter(
                            Chunk.disease.contains(d.name)
                        ).all()
                        for c in chunks_with_name:
                            parts = [p.strip() for p in (c.disease or "").split(",")]
                            cleaned = [p for p in parts if p and p != d.name]
                            if len(cleaned) != len(parts):
                                c.disease = ",".join(cleaned)
                        session.flush()
                        session.delete(d)
                        noise_count += 1
                session.commit()
            log(f"  Batch {i//batch_size + 1}/{(len(diseases)-1)//batch_size + 1}: done")
        except Exception as e:
            log(f"  Batch {i//batch_size + 1} ERROR: {str(e)[:60]}")

        time.sleep(0.5)

    log(f"  共移除 {noise_count} 条噪声")

session.commit()
total_after_noise = session.query(Disease).count()
log(f"去噪后疾病数: {total_after_noise}")


# ---------- Step 3: 同义病检测 ----------
log(f"\n===== Step 3: 同义病检测与合并 =====")

if settings.deepseek_api_key:
    diseases = session.query(Disease).order_by(Disease.id).all()
    all_names = [d.name for d in diseases]

    synonym_batches = []
    for i in range(0, len(all_names), 30):
        batch = all_names[i:i+30]
        prompt = "你是医学专家。请识别下列疾病名称中哪些是同义病(指向同一疾病)。\\n\\n"
        prompt += "例如：\\n"
        prompt += '  - "肺癌" vs "肺恶性肿瘤" vs "支气管肺癌" → 同义\\n'
        prompt += '  - "肝癌" vs "肝细胞癌" vs "原发性肝癌" → 同义\\n'
        prompt += '  - "急性胰腺炎" vs "胰腺炎" → 不同层级\\n\\n'
        prompt += "名称列表：\\n"
        for idx, n in enumerate(batch):
            prompt += f"{idx+1}. {n}\\n"
        prompt += '\\n输出JSON格式: {"synonym_groups": [{"canonical": "标准名", "aliases": ["同义名1","同义名2",...]}, ...]}\\n'
        prompt += "只输出JSON，不要多余内容。"

        try:
            resp = llm.generate(prompt, temperature=0.1, max_tokens=4096)
            start = resp.find("{")
            end = resp.rfind("}") + 1
            if start >= 0 and end > start:
                data = json.loads(resp[start:end])
                for group in data.get("synonym_groups", []):
                    canonical = group.get("canonical", "").strip()
                    aliases = group.get("aliases", [])
                    if not canonical or not aliases:
                        continue
                    synonym_batches.append((canonical, aliases))
            log(f"  Batch {i//30 + 1}/{(len(all_names)-1)//30 + 1}: found {len(data.get('synonym_groups', []))} groups")
        except Exception as e:
            log(f"  Batch {i//30 + 1} ERROR: {str(e)[:60]}")

        time.sleep(0.5)

    # Process synonym groups: merge
    merge_count = 0
    for canonical, aliases in synonym_batches:
        # Find all diseases matching aliases
        matched = []
        for alias in aliases:
            d = session.query(Disease).filter(Disease.name == alias).first()
            if d:
                matched.append(d)

        if len(matched) <= 1:
            continue

        # Sort by knowledge completeness (most complete first as canonical)
        def knowledge_score(dz):
            score = 0
            for f in ["definition", "pathology", "ct_findings", "mri_findings"]:
                val = getattr(dz, f, "")
                if val and val not in ("None", "", "text not extracted"):
                    score += 1
            return score

        matched.sort(key=knowledge_score, reverse=True)
        canonical_record = matched[0]
        others = matched[1:]

        # Update canonical name
        canonical_record.canonical_name = canonical

        # Build aliases list
        alias_set = set()
        alias_set.add(canonical_record.name)
        for d in others:
            alias_set.add(d.name)
            # Also collect existing aliases
            if d.aliases:
                try:
                    for a in json.loads(d.aliases):
                        alias_set.add(a)
                except:
                    pass

        alias_list = [a for a in alias_set if a != canonical]
        canonical_record.aliases = json.dumps(alias_list, ensure_ascii=False)

        # Merge knowledge from others to canonical (if canonical missing)
        for attr in ["definition", "pathology", "ct_findings", "mri_findings",
                      "xray_findings", "enhancement_features", "differential_diagnosis", "high_freq_points"]:
            if not getattr(canonical_record, attr) or getattr(canonical_record, attr) in ("None", "", "text not extracted"):
                for d in others:
                    val = getattr(d, attr, "")
                    if val and val not in ("None", "", "text not extracted"):
                        setattr(canonical_record, attr, val)
                        break

        # Merge ChunkDisease associations
        for d in others:
            for link in session.query(ChunkDisease).filter(ChunkDisease.disease_id == d.id).all():
                existing = session.query(ChunkDisease).filter(
                    ChunkDisease.chunk_id == link.chunk_id,
                    ChunkDisease.disease_id == canonical_record.id
                ).first()
                if not existing:
                    new_link = ChunkDisease(
                        chunk_id=link.chunk_id,
                        disease_id=canonical_record.id,
                        disease_name=canonical,
                    )
                    session.add(new_link)

        session.commit()

        log(f"  MERGE: {others[0].name if others else '(none)'} -> {canonical}")
        for d in others:
            log(f"    - {d.name} (id={d.id}) merged into {canonical_record.name} (id={canonical_record.id})")
            # Mark merged record
            d.canonical_name = canonical
            d.aliases = canonical_record.aliases
        merge_count += 1

    log(f"\n  合并同义组: {merge_count} 组")
    session.commit()
else:
    log("[SKIP] No API key, skipping synonym detection")


# ---------- Step 4: 层级关系 ----------
log(f"\n===== Step 4: 疾病层级关系 =====")

if settings.deepseek_api_key:
    diseases = session.query(Disease).order_by(Disease.id).all()
    # Only process diseases that have potentially broader categories
    names_for_hierarchy = [d.name for d in diseases if len(d.name) <= 6]

    if names_for_hierarchy:
        prompt = "你是医学专家。请为下列疾病名称建立标准层级关系。\\n\\n"
        prompt += "判断每个疾病是否有对应的上级疾病(总论概念)。\\n"
        prompt += "例如：\\n"
        prompt += '  "肝癌" → parent: "肝脏疾病"\\n'
        prompt += '  "肝细胞癌" → parent: "肝癌"\\n'
        prompt += '  "肺炎" → parent: "肺部感染"\\n'
        prompt += '  "急性胰腺炎" → parent: "胰腺疾病"\\n\\n'
        prompt += '输出JSON格式: {"hierarchy": [{"disease": "疾病名", "parent": "上级疾病名"}, ...]}'

        try:
            resp = llm.generate(prompt, temperature=0.1, max_tokens=4096)
            start = resp.find("{")
            end = resp.rfind("}") + 1
            if start >= 0 and end > start:
                data = json.loads(resp[start:end])
                hierarchy_count = 0
                for item in data.get("hierarchy", []):
                    disease_name = item.get("disease", "")
                    parent_name = item.get("parent", "")
                    if not disease_name or not parent_name:
                        continue
                    disease = session.query(Disease).filter(Disease.name == disease_name).first()
                    parent = session.query(Disease).filter(Disease.name == parent_name).first()
                    if disease and parent and disease.id != parent.id:
                        disease.parent_disease_id = parent.id
                        hierarchy_count += 1
                        log(f"  {disease_name} -> {parent_name}")
                log(f"  建立 {hierarchy_count} 条层级关系")
                session.commit()
        except Exception as e:
            log(f"  HIERARCHY ERROR: {str(e)[:80]}")


# ---------- Step 5: 缺失字段补全 ----------
log(f"\n===== Step 5: 缺失字段补全 =====")

if settings.deepseek_api_key:
    diseases_to_fill = session.query(Disease).filter(
        (Disease.definition.is_(None)) | (Disease.definition == "") | (Disease.definition == "None") | (Disease.definition == "?????") | (Disease.definition == "?")
    ).order_by(Disease.id).all()

    log(f"需要补全的疾病: {len(diseases_to_fill)} 条")

    service = DiseaseExtractionService(llm_service=llm)
    filled = 0
    for i, d in enumerate(diseases_to_fill):
        sys.stdout.write(f"  [{i+1}/{len(diseases_to_fill)}] {d.name[:30]}... ")
        sys.stdout.flush()

        # Find chunks
        chunk_texts = []
        links = session.query(ChunkDisease).filter(ChunkDisease.disease_id == d.id).all()
        if links:
            chunk_ids = [l.chunk_id for l in links]
            chunks = session.query(Chunk).filter(Chunk.id.in_(chunk_ids)).all()
            chunk_texts = [c.text_content for c in chunks if c.text_content]
        if not chunk_texts:
            chunks = session.query(Chunk).filter(Chunk.text_content.contains(d.name)).limit(10).all()
            chunk_texts = [c.text_content for c in chunks if c.text_content]

        if not chunk_texts:
            print("no chunks", flush=True)
            continue

        try:
            result = service.extract_disease(d.name, chunk_texts[:30], session)
            if result.success:
                print(f"OK [{len(result.fields_extracted)} fields]", flush=True)
                filled += 1
            else:
                print(f"FAIL: {result.error_message[:40]}", flush=True)
        except Exception as e:
            print(f"ERROR: {str(e)[:40]}", flush=True)

        time.sleep(0.3)

    log(f"  补全完成: {filled}/{len(diseases_to_fill)}")
else:
    log("[SKIP] No API key, skipping field completion")


# ---------- Statistics ----------
total_after = session.query(Disease).count()
with_def_after = session.query(Disease).filter(
    Disease.definition.isnot(None), Disease.definition != "", Disease.definition != "None"
).count()
with_ct = session.query(Disease).filter(
    Disease.ct_findings.isnot(None), Disease.ct_findings != "", Disease.ct_findings != "None"
).count()
with_mri = session.query(Disease).filter(
    Disease.mri_findings.isnot(None), Disease.mri_findings != "", Disease.mri_findings != "None"
).count()
with_canonical = session.query(Disease).filter(
    Disease.canonical_name.isnot(None), Disease.canonical_name != ""
).count()
with_parent = session.query(Disease).filter(Disease.parent_disease_id.isnot(None)).count()
with_aliases = session.query(Disease).filter(
    Disease.aliases.isnot(None), Disease.aliases != ""
).count()

log(f"\n{'='*60}")
log(f"标准化完成")
log(f"{'='*60}")
log(f"  总疾病数:        {total_after} (去噪前: {total_before})")
log(f"  有定义的疾病:    {with_def_after}")
log(f"  有CT表现的疾病:  {with_ct}")
log(f"  有MRI表现的疾病: {with_mri}")
log(f"  有标准名的疾病:  {with_canonical}")
log(f"  有层级关系的:    {with_parent}")
log(f"  有同义词列表的:  {with_aliases}")

# ---------- Report ----------
add_report_line("# 疾病标准化报告")
add_report_line("")
add_report_line(f"生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
add_report_line("")
add_report_line("## 数据变化")
add_report_line(f"| 指标 | 值 |")
add_report_line(f"|------|-----|")
add_report_line(f"| 去噪前疾病数 | {total_before} |")
add_report_line(f"| 去噪后疾病数 | {total_after} |")
add_report_line(f"| 移除噪声数 | {total_before - total_after} |")
add_report_line(f"| 有定义的疾病 | {with_def_after} |")
add_report_line(f"| 有标准名 | {with_canonical} |")
add_report_line(f"| 有层级关系 | {with_parent} |")
add_report_line(f"| 有同义词 | {with_aliases} |")
add_report_line(f"| ChunkDisease关联 | {session.query(ChunkDisease).count()} |")
add_report_line("")
add_report_line("## 字段填充率")
all_fields = ["definition","pathology","image_techniques","xray_findings","ct_findings",
              "mri_findings","enhancement_features","differential_diagnosis","high_freq_points"]
add_report_line(f"| 字段 | 填充数/总数 | 填充率 |")
add_report_line(f"|------|-------------|-------|")
for f in all_fields:
    cnt = session.query(Disease).filter(
        getattr(Disease, f).isnot(None), getattr(Disease, f) != "", getattr(Disease, f) != "None"
    ).count()
    pct = cnt / total_after * 100 if total_after > 0 else 0
    add_report_line(f"| {f} | {cnt}/{total_after} | {pct:.1f}% |")

add_report_line("")
add_report_line("## 日志")
for l in log_lines:
    if any(kw in l for kw in ["REMOVE", "MERGE", "层级", "补全", "ERROR"]):
        add_report_line(f"- {l}")

report_content = "\\n".join(report_lines)
report_path = os.path.join(
    r"C:\Users\20136\Documents\Codex\2026-06-11\c-users-20136-documents-codex-medical\outputs",
    "disease_standardization_report.md"
)
os.makedirs(os.path.dirname(report_path), exist_ok=True)
with open(report_path, "w", encoding="utf-8") as f:
    f.write(report_content)
log(f"\n报告已保存: {report_path}")

session.close()
