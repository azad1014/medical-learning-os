"""疾病级摘要生成服务

将同一疾病的所有关联 Chunk 文本聚合后，调用一次 LLM 生成完整知识。
替代旧的「每 Chunk 调用 AI」模式，改为「每疾病调用一次 AI」。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from src.database.models import Disease, DiseaseFeature, ExamPoint, ImagingSign, Chunk, ChunkDisease
from src.llm.service import LLMService


@dataclass
class DiseaseSummary:
    """疾病摘要 — 结构化知识的统一数据容器
    
    所有字段与 Disease 表 + 子表一一对应，是 LLM 输出的标准格式。
    """
    disease_name: str
    definition: str = ""
    pathology: str = ""
    image_techniques: str = ""
    imaging_signs: list[dict] = field(default_factory=list)
    xray_findings: str = ""
    ct_findings: str = ""
    mri_findings: str = ""
    enhancement_features: str = ""
    differential_diagnosis: str = ""
    high_freq_points: str = ""

    def to_dict(self) -> dict[str, Any]:
        """转为 dict，兼容旧 _save_to_db 的 data 结构"""
        return asdict(self)

    @property
    def has_content(self) -> bool:
        """是否有实际提取内容（非空）"""
        fields = [
            self.definition, self.pathology, self.image_techniques,
            self.xray_findings, self.ct_findings, self.mri_findings,
            self.enhancement_features, self.differential_diagnosis,
            self.high_freq_points,
        ]
        return any(f and f not in ("None", "text not extracted", "") for f in fields)


# ── 空值过滤列表（LLM 有时返回的占位符） ──
_EMPTY_VALUES = {"None", "text not extracted", "文本未提取", "文本未提及", "", "?", "?????"}


def _is_valid_value(val: Any) -> bool:
    """检查字段值是否非空且有效"""
    if val is None:
        return False
    s = str(val).strip()
    return s not in _EMPTY_VALUES


def _normalize_value(val: Any) -> str:
    """规范化字段值：列表转字符串，去除空值占位符"""
    if val is None:
        return ""
    if isinstance(val, list):
        val = "\n".join(str(v) for v in val if v)
    s = str(val).strip()
    return s if s not in _EMPTY_VALUES else ""


class DiseaseSummaryGenerator:
    """疾病摘要生成器
    
    核心职责：将同一疾病的所有关联 Chunk 文本聚合 → 一次 LLM 调用 → 结构化 DiseaseSummary。
    
    用法:
        generator = DiseaseSummaryGenerator(llm_service)
        summary = generator.generate("肺炎", chunk_texts)
        generator.save_to_db(summary, session)
    """
    
    _PROMPT_FILENAME = "disease_extraction.txt"
    
    # Disease 主表的文本字段列表
    _TEXT_FIELDS = [
        "definition", "pathology", "image_techniques",
        "xray_findings", "ct_findings", "mri_findings",
        "enhancement_features", "differential_diagnosis", "high_freq_points",
    ]
    
    # 模态映射：DiseaseSummary 字段 → DiseaseFeature.modality
    _MODALITY_MAP = {
        "xray_findings": "X-ray",
        "ct_findings": "CT",
        "mri_findings": "MRI",
        "enhancement_features": "Enhanced",
    }

    def __init__(
        self,
        llm_service: LLMService,
        prompt_dir: Optional[Path] = None,
    ):
        self._llm = llm_service
        self._prompt_template = self._load_prompt(prompt_dir)
        self._system_prompt = "你是一名医学影像学专家，请严格按JSON格式输出。"
    
    # ── Prompt 加载 ──────────────────────────────────
    
    def _load_prompt(self, prompt_dir: Optional[Path] = None) -> str:
        """从 prompt 文件加载模板"""
        if prompt_dir is None:
            prompt_dir = Path(__file__).resolve().parent.parent / "prompts"
        prompt_file = prompt_dir / self._PROMPT_FILENAME
        
        if not prompt_file.exists():
            logger.warning(f"Prompt 文件不存在: {prompt_file}，使用默认 prompt")
            return (
                "从以下教材文本中提取该疾病的医学知识。\n"
                "文本：{chunk_text}\n\n"
                "输出 JSON：disease_name, definition, pathology, image_techniques, "
                "xray_findings, ct_findings, mri_findings, enhancement_features, "
                "imaging_signs (name+description), differential_diagnosis, high_freq_points\n"
                "只输出 JSON。"
            )
        
        return prompt_file.read_text(encoding="utf-8")
    
    # ── 核心生成 ─────────────────────────────────────
    
    def generate(
        self,
        disease_name: str,
        chunk_texts: list[str],
    ) -> DiseaseSummary:
        """为单个疾病生成摘要
        
        将同一疾病的所有 Chunk 文本聚合 → 一次 LLM 调用 → 返回 DiseaseSummary。
        
        Args:
            disease_name: 疾病名称
            chunk_texts: 该疾病关联的所有 Chunk 的 text_content 列表
        
        Returns:
            DiseaseSummary 对象
        """
        start_time = time.time()
        
        # 1. 合并所有 Chunk 文本（限 60k 字符，与旧逻辑一致）
        combined = "\n\n".join(chunk_texts) if chunk_texts else ""
        if len(combined) > 60000:
            combined = combined[:60000]
        
        if not combined.strip():
            logger.warning(f"疾病 [{disease_name}] 的 Chunk 文本为空，返回空摘要")
            return DiseaseSummary(disease_name=disease_name)
        
        # 2. 构建 prompt
        prompt = self._prompt_template.replace("{chunk_text}", combined)
        
        # 3. 调用 LLM
        try:
            data = self._llm.extract_structured(
                prompt=prompt,
                system_prompt=self._system_prompt,
                temperature=0.1,
            )
            
            # 确保 disease_name 存在
            if not data.get("disease_name"):
                data["disease_name"] = disease_name
            
            # 4. 解析为 DiseaseSummary
            summary = self._parse_llm_response(data, disease_name)
            
            elapsed = (time.time() - start_time) * 1000
            logger.info(f"疾病摘要生成完成 [{disease_name}]: {elapsed:.0f}ms, "
                        f"{sum(1 for f in self._TEXT_FIELDS if _is_valid_value(getattr(summary, f, '')))} 个字段有内容")
            return summary
            
        except Exception as e:
            elapsed = (time.time() - start_time) * 1000
            logger.error(f"疾病摘要生成失败 [{disease_name}]: {e} ({elapsed:.0f}ms)")
            return DiseaseSummary(disease_name=disease_name)
    
    def generate_from_span(
        self,
        span,
    ) -> DiseaseSummary:
        """从 KnowledgeSpan 生成疾病摘要
        
        Args:
            span: KnowledgeSpan 对象（包含已聚合的章节连续文本）
        
        Returns:
            DiseaseSummary 对象
        """
        return self.generate(span.disease_name, [span.content])
    
    def _parse_llm_response(self, data: dict, disease_name: str) -> DiseaseSummary:
        """将 LLM 返回的 dict 解析为 DiseaseSummary"""
        # 文本字段
        kwargs: dict[str, Any] = {"disease_name": data.get("disease_name", disease_name)}
        for field in self._TEXT_FIELDS:
            val = data.get(field)
            kwargs[field] = _normalize_value(val)
        
        # imaging_signs 特殊处理
        signs = data.get("imaging_signs", [])
        if isinstance(signs, list):
            valid_signs = []
            for s in signs:
                if isinstance(s, dict) and s.get("name", "").strip():
                    valid_signs.append({
                        "name": s["name"].strip(),
                        "description": s.get("description", "").strip(),
                    })
            kwargs["imaging_signs"] = valid_signs
        
        return DiseaseSummary(**kwargs)
    
    # ── 批量生成 ─────────────────────────────────────
    
    def generate_batch(
        self,
        disease_chunks_map: dict[str, list[str]],
        max_chunks_per_disease: int = 30,
    ) -> list[DiseaseSummary]:
        """为多个疾病批量生成摘要
        
        Args:
            disease_chunks_map: {disease_name: [chunk_text, ...]}
            max_chunks_per_disease: 每个疾病最多使用的 Chunk 数
        
        Returns:
            DiseaseSummary 列表（顺序与输入一致）
        """
        results: list[DiseaseSummary] = []
        names = sorted(disease_chunks_map.keys())
        
        for i, name in enumerate(names):
            texts = disease_chunks_map[name][:max_chunks_per_disease]
            summary = self.generate(name, texts)
            results.append(summary)
        
        logger.info(f"批量生成完成: {len(results)} 个疾病摘要")
        return results
    
    def generate_batch_grouped(
        self,
        disease_chunks_map: dict[str, list[str]],
        group_size: int = 5,
        max_chunks_per_disease: int = 10,
        progress_callback=None,
    ) -> list[DiseaseSummary]:
        """分组批量生成——多个疾病合并一次 prompt
        
        每 group_size 个疾病组成一个 prompt，调用一次 LLM，
        大幅减少 API 调用次数。默认为 5 个疾病/次。
        """
        items = list(disease_chunks_map.items())
        results: list[DiseaseSummary] = []
        total_groups = (len(items) + group_size - 1) // group_size
        
        for g_idx in range(0, len(items), group_size):
            batch = items[g_idx:g_idx + group_size]
            group_num = g_idx // group_size + 1
            
            if progress_callback:
                names = ", ".join(n for n, _ in batch[:3])
                progress_callback(f"Group {group_num}/{total_groups}: {names}...", g_idx / len(items))
            
            prompt = self._system_prompt + "\n\n"
            prompt += f"以下是{len(batch)}个疾病的相关教材文本，请为每个疾病提取完整的结构化医学知识。\n\n"
            
            for j, (name, texts) in enumerate(batch):
                combined = "\n\n".join(texts[:max_chunks_per_disease])
                if len(combined) > 20000:
                    combined = combined[:20000]
                prompt += f"--- 疾病{j + 1}: {name} ---\n{combined}\n\n"
            
            prompt += (
                f"请为以上{len(batch)}个疾病分别输出JSON格式的医学知识。\n"
                '输出格式为JSON数组，每个元素包含: disease_name, definition, pathology, '
                "xray_findings, ct_findings, mri_findings, enhancement_features, "
                "differential_diagnosis, high_freq_points, imaging_signs\n"
                "只输出JSON数组，不要其他文字。"
            )
            
            try:
                data = self._llm.extract_structured(
                    prompt=prompt, system_prompt="",
                    temperature=0.1,
                )
                
                if isinstance(data, dict) and "disease_name" in data:
                    data = [data]
                
                if isinstance(data, list):
                    for item in data:
                        nm = item.get("disease_name", "")
                        if nm:
                            results.append(self._parse_llm_response(item, nm))
            except Exception as e:
                logger.error(f"Group {group_num} failed ({e}), falling back to individual...")
                for name, texts in batch:
                    try:
                        s = self.generate(name, texts[:30])
                        results.append(s)
                    except:
                        results.append(DiseaseSummary(disease_name=name))
        
        logger.info(f"分组批量生成完成: {len(results)} 个摘要 ({total_groups} 次 AI 调用)")
        return results
    
    # ── 持久化 ──────────────────────────────────────
    
    def save_to_db(self, summary: DiseaseSummary, session) -> Disease:
        """将 DiseaseSummary 保存到数据库
        
        写入 Disease 主表 + DiseaseFeature / ImagingSign / ExamPoint 子表。
        兼容旧数据：已有疾病记录会被更新而非覆盖清空（upsert 语义）。
        
        Args:
            summary: DiseaseSummary 对象
            session: DB session
        
        Returns:
            Disease 记录
        """
        if not summary.disease_name.strip():
            raise ValueError("疾病名称为空")
        
        # 1. 查找或创建 Disease 记录
        disease = session.query(Disease).filter(
            Disease.name == summary.disease_name
        ).first()
        
        if not disease:
            disease = Disease(name=summary.disease_name)
            session.add(disease)
            session.flush()
            logger.debug(f"创建新 Disease 记录: {summary.disease_name}")
        
        # 2. 更新 Disease 主表文本字段
        updated = False
        for field in self._TEXT_FIELDS:
            val = getattr(summary, field, "")
            if val:
                setattr(disease, field, val)
                updated = True
        
        if updated:
            disease.updated_time = datetime.now()
            session.flush()
        
        # 3. 更新子表：DiseaseFeature（影像学表现按模态拆分）
        if any(getattr(summary, f, "") for f in self._MODALITY_MAP):
            session.query(DiseaseFeature).filter(
                DiseaseFeature.disease_id == disease.id
            ).delete()
            for field, modality in self._MODALITY_MAP.items():
                val = getattr(summary, field, "")
                if val:
                    session.add(DiseaseFeature(
                        disease_id=disease.id,
                        modality=modality,
                        description=val,
                    ))
        
        # 4. 更新子表：ImagingSign
        if summary.imaging_signs:
            session.query(ImagingSign).filter(
                ImagingSign.disease_id == disease.id
            ).delete()
            for sign in summary.imaging_signs:
                if sign.get("name", "").strip():
                    session.add(ImagingSign(
                        disease_id=disease.id,
                        name=sign["name"].strip(),
                        description=sign.get("description", "").strip(),
                    ))
        
        # 5. 更新子表：ExamPoint
        hf = summary.high_freq_points
        if hf:
            session.query(ExamPoint).filter(
                ExamPoint.disease_id == disease.id
            ).delete()
            session.add(ExamPoint(
                disease_id=disease.id,
                content=hf,
                point_type="高频考点",
            ))
        
        # 6. 同步 source_chunk_ids 从 ChunkDisease 表
        chunk_links = session.query(ChunkDisease.chunk_id).filter(
            ChunkDisease.disease_id == disease.id
        ).all()
        if chunk_links:
            chunk_ids = sorted(set(r[0] for r in chunk_links))
            disease.source_chunk_ids = ",".join(str(cid) for cid in chunk_ids)
            session.flush()
            logger.debug(f"Synced source_chunk_ids for [{summary.disease_name}]: {len(chunk_ids)} chunks")
        
        # 6. 提交
        session.commit()
        logger.info(f"DiseaseSummary 已保存 [{summary.disease_name}], "
                    f"子表: {len(summary.imaging_signs)} 个征象, "
                    f"{'有' if hf else '无'}高频考点")
        return disease
    
    def save_batch_to_db(
        self,
        summaries: list[DiseaseSummary],
        session,
        commit_every: int = 25,
    ) -> int:
        """批量保存 DiseaseSummary
        
        每 commit_every 个摘要 commit 一次，减少事务开销。
        
        Returns:
            成功保存数量
        """
        count = 0
        for i, summary in enumerate(summaries):
            try:
                self.save_to_db(summary, session)
                count += 1
            except Exception as e:
                logger.error(f"保存失败 [{summary.disease_name}]: {e}")
                session.rollback()
            
            # 批量提交
            if (i + 1) % commit_every == 0:
                session.commit()
        
        # 最后一批
        session.commit()
        logger.info(f"批量保存完成: {count}/{len(summaries)} 个疾病摘要已持久化")
        return count
    
    # ── V2.2: 字段完整性检查与批量补全 ──────────────
    
    _EMPTY_VALS = {"None", "text not extracted", "文本未提取", "文本未提及", "", "?", "?????"}
    
    @classmethod
    def is_field_empty(cls, val) -> bool:
        if val is None:
            return True
        s = str(val).strip()
        return s in cls._EMPTY_VALS
    
    @classmethod
    def find_incomplete_diseases(
        cls, session, filter_noise: bool = True
    ) -> list[Disease]:
        query = session.query(Disease)
        if filter_noise and hasattr(Disease, "is_noise"):
            query = query.filter(Disease.is_noise == False)
        all_diseases = query.all()
        incomplete = []
        for d in all_diseases:
            all_empty = True
            for field in cls._TEXT_FIELDS:
                if not cls.is_field_empty(getattr(d, field, "")):
                    all_empty = False
                    break
            if all_empty:
                incomplete.append(d)
        return incomplete
    
    def backfill_missing_summaries(
        self, session, limit: Optional[int] = None, progress_callback=None, concurrency: int = 1,
    ) -> dict:
        diseases = self.find_incomplete_diseases(session)
        if limit:
            diseases = diseases[:limit]
        stats = {"total": len(diseases), "processed": 0, "succeeded": 0, "failed": 0, "skipped": 0, "details": []}
        # Prepare tasks first (disease name + chunk texts)
        tasks = []
        for disease in diseases:
            name = disease.name
            links = session.query(ChunkDisease).filter(ChunkDisease.disease_id == disease.id).all()
            if not links:
                stats["skipped"] += 1
                continue
            chunk_ids = [l.chunk_id for l in links]
            chunks = session.query(Chunk).filter(Chunk.id.in_(chunk_ids)).all()
            chunk_texts = [c.text_content for c in chunks if c.text_content and c.text_content.strip()]
            if not chunk_texts:
                stats["skipped"] += 1
                continue
            tasks.append((name, chunk_texts[:30]))
        
        stats["total"] = len(tasks) + stats["skipped"]
        
        if concurrency <= 1 or len(tasks) <= 1:
            # Sequential
            for i, (name, chunk_texts) in enumerate(tasks):
                if progress_callback:
                    progress_callback(f"正在处理 {i+1}/{len(tasks)}: {name}", (i+1)/len(tasks))
                try:
                    summary = self.generate(name, chunk_texts)
                    stats["processed"] += 1
                    if summary.has_content:
                        self.save_to_db(summary, session)
                        stats["succeeded"] += 1
                    else:
                        stats["skipped"] += 1
                except Exception as e:
                    logger.error(f"DiseaseSummary backfill failed [{name}]: {e}")
                    stats["failed"] += 1
        else:
            # Concurrent
            from concurrent.futures import ThreadPoolExecutor, as_completed
            from src.llm.deepseek import DeepSeekProvider
            from src.config.settings import settings
            
            def _worker(name, chunk_texts):
                _llm = LLMService(provider=DeepSeekProvider(api_key=settings.deepseek_api_key))
                _gen = DiseaseSummaryGenerator(llm_service=_llm)
                return _gen.generate(name, chunk_texts)
            
            _done = 0
            with ThreadPoolExecutor(max_workers=concurrency) as executor:
                fut_map = {executor.submit(_worker, name, cts): (name, i) for i, (name, cts) in enumerate(tasks)}
                for fut in as_completed(fut_map):
                    name, _ = fut_map[fut]
                    try:
                        summary = fut.result()
                        stats["processed"] += 1
                        if summary.has_content:
                            self.save_to_db(summary, session)
                            stats["succeeded"] += 1
                        else:
                            stats["skipped"] += 1
                    except Exception as e:
                        logger.error(f"DiseaseSummary backfill failed [{name}]: {e}")
                        stats["failed"] += 1
                    _done += 1
                    if progress_callback:
                        progress_callback(f"正在处理 {_done}/{len(tasks)}: {name}", _done/len(tasks))
                stats["failed"] += 1
        logger.info(f"DiseaseSummary backfill: {stats['succeeded']} succ, {stats['skipped']} skip, {stats['failed']} fail, total {stats['total']}")
        return stats
    
    @classmethod
    def generate_completeness_report(cls, session, stats: Optional[dict] = None) -> str:
        total = session.query(Disease).count()
        noise = session.query(Disease).filter(Disease.is_noise == True).count() if hasattr(Disease, "is_noise") else 0
        clean = total - noise
        lines = ["# DiseaseSummary 完整性报告", f"**生成时间:** {datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
                  "## 总览", "| 指标 | 数值 |", "|------|------|", f"| 总疾病数 | {total} |",
                  f"| 清洁（is_noise=False） | {clean} |", f"| 噪声 | {noise} |", ""]
        lines.append("## 字段完整性")
        lines.append("| 字段 | 已填充 | 填充率 |")
        lines.append("|------|--------|--------|")
        for field in cls._TEXT_FIELDS:
            col = getattr(Disease, field)
            cnt = session.query(Disease).filter(Disease.is_noise == False, col.isnot(None), col != "").count() if hasattr(Disease, "is_noise") else 0
            pct = f"{cnt * 100 // clean}%" if clean else "0%"
            lines.append(f"| {field} | {cnt} | {pct} |")
        lines.append("")
        if stats:
            lines.append("## 本次生成结果")
            lines.append("| 指标 | 数值 |")
            lines.append("|------|------|")
            lines.append(f"| 目标处理 | {stats['total']} |")
            lines.append(f"| 成功 | {stats['succeeded']} |")
            lines.append(f"| 跳过 | {stats['skipped']} |")
            lines.append(f"| 失败 | {stats['failed']} |")
            lines.append("")
        lines.append("---")
        lines.append("*报告由 DiseaseSummaryGenerator 自动生成*")
        return "\n".join(lines)
