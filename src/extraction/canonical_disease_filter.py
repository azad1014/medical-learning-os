"""经典疾病筛选器（V2.15）

规则打分：内容完整度 + Chunk 关联 + 名称质量 + 分类信息
零 AI 调用，零成本。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from loguru import logger
from sqlalchemy import func

from src.database.models import Disease, CanonicalDisease, ChunkDisease

_EMPTY_VALS = {"None", "text not extracted", "", "?", "?????"}

_SUMMARY_FIELDS = [
    "definition", "pathology", "image_techniques",
    "xray_findings", "ct_findings", "mri_findings",
    "enhancement_features", "differential_diagnosis", "high_freq_points",
]


class CanonicalDiseaseFilter:
    """经典疾病筛选器"""
    
    def __init__(self, session):
        self.session = session
    
    @staticmethod
    def score_disease(disease, chunk_count: int = 0) -> float:
        score = 0.0
        # 1. 内容完整度 (0-0.4)
        filled = 0
        for f in _SUMMARY_FIELDS:
            v = getattr(disease, f, "") or ""
            if v.strip() not in _EMPTY_VALS:
                filled += 1
        score += (filled / len(_SUMMARY_FIELDS)) * 0.4
        
        # 2. Chunk 关联强度 (0-0.2)
        score += min(chunk_count / 20, 0.2)
        
        # 3. 名称质量 (0-0.15)
        if 2 <= len(disease.name) <= 6:
            score += 0.08
        if disease.name.endswith(("癌", "瘤", "炎", "病", "症", "征")):
            score += 0.07
        
        # 4. 系统/器官分类 (0-0.1)
        if disease.system_name: score += 0.05
        if disease.organ_name: score += 0.05
        
        # 5. 别名 (0-0.05)
        if disease.aliases: score += 0.05
        
        # 6. 基础分 (0.05)
        score += 0.05
        return round(min(score, 1.0), 2)
    
    def filter_all(self, threshold: float = 0.7) -> dict:
        diseases = self.session.query(Disease).filter(
            Disease.is_noise == False
        ).all()
        
        stats = {"total": len(diseases), "core": 0, "secondary": 0, "scores": {}}
        
        for d in diseases:
            cnt = self.session.query(ChunkDisease).filter(
                ChunkDisease.disease_id == d.id
            ).count()
            score = self.score_disease(d, cnt)
            is_core = score >= threshold
            
            # 确保 canonical_diseases 表有记录
            existing = self.session.query(CanonicalDisease).filter(
                CanonicalDisease.disease_id == d.id
            ).first()
            
            if existing:
                existing.score = score
                existing.name = d.name
                if is_core and existing.core_level != 0:
                    existing.is_core = True
                    existing.core_level = 0
            else:
                self.session.add(CanonicalDisease(
                    disease_id=d.id, name=d.name,
                    score=score, is_core=is_core, core_level=0 if is_core else 2,
                    aliases=getattr(d, "aliases", None),
                ))
            
            if is_core: stats["core"] += 1
            else: stats["secondary"] += 1
            
            # 统计
            bucket = int(score * 10)
            stats["scores"][bucket] = stats["scores"].get(bucket, 0) + 1
        
        self.session.commit()
        logger.info(f"筛选完成: 核心{stats['core']}, 次级{stats['secondary']}")
        return stats
    
    def ai_score_batch(self, llm_service, batch_size: int = 50) -> dict:
        """使用 DeepSeek 批量评分，补充规则评分"""
        from src.database.models import CanonicalDisease
        
        candidates = self.session.query(CanonicalDisease).filter(
            CanonicalDisease.is_core == False
        ).order_by(CanonicalDisease.score.desc()).all()
        
        stats = {"total": len(candidates), "promoted": 0, "api_calls": 0,
                 "total_score_change": 0.0}
        
        for i in range(0, len(candidates), batch_size):
            batch = candidates[i:i + batch_size]
            names = [c.name for c in batch]
            group_num = i // batch_size + 1
            total_groups = (len(candidates) + batch_size - 1) // batch_size
            logger.info(f"AI评分批次 {group_num}/{total_groups} ({len(batch)} 条)...")
            
            prompt = (
                "你是一名医学教育专家。请评估以下疾病对临床医学本科生的学习价值。\n\n"
                "评分标准：\n"
                "- 1.0: 经典核心疾病，必须掌握\n"
                "- 0.7-0.9: 重要疾病，需重点学习\n"
                "- 0.4-0.6: 一般疾病，了解即可\n"
                "- 0.0-0.3: 非典型/罕见/非疾病术语，不需掌握\n\n"
                + "\n".join(f"{j+1}. {n}" for j, n in enumerate(names)) + "\n\n"
                '对每个疾病输出JSON: {"index":序号, "score":0.0-1.0, "is_valid_medical_term":true/false}\n'
                "以JSON数组格式输出。"
            )
            
            try:
                data = llm_service.extract_structured(prompt=prompt, temperature=0.1)
                if isinstance(data, dict) and "index" in data:
                    data = [data]
                if isinstance(data, list):
                    for item in data:
                        idx = item.get("index", 0) - 1
                        if 0 <= idx < len(batch):
                            ai_score = float(item.get("score", 0))
                            is_valid = item.get("is_valid_medical_term", False)
                            old_score = batch[idx].score
                            if is_valid and ai_score >= 0.7 and not batch[idx].is_core:
                                batch[idx].is_core = True
                                batch[idx].core_level = 1
                                stats["promoted"] += 1
                            combined = old_score * 0.3 + ai_score * 0.7
                            batch[idx].score = round(combined, 2)
                            stats["total_score_change"] += abs(combined - old_score)
                stats["api_calls"] += 1
            except Exception as e:
                logger.error(f"AI评分批次 {group_num} 失败: {e}")
        
        self.session.commit()
        core_after = self.session.query(CanonicalDisease).filter(
            CanonicalDisease.is_core == True
        ).count()
        stats["core_after"] = core_after
        logger.info(f"AI评分完成: {stats}")
        return stats
    
    def generate_report(self) -> str:
        total = self.session.query(CanonicalDisease).count()
        core = self.session.query(CanonicalDisease).filter(
            CanonicalDisease.is_core == True
        ).count()
        sec = total - core
        
        top = self.session.query(CanonicalDisease).filter(
            CanonicalDisease.is_core == True
        ).order_by(CanonicalDisease.score.desc()).limit(20).all()
        
        lines = [
            "# CANONICAL_DISEASE_REPORT.md",
            f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "",
            "## 筛选统计",
            f"| 指标 | 数值 |",
            f"|------|------|",
            f"| 总疾病数 | {total} |",
            f"| 核心（score ≥ 0.7） | {core} |",
            f"| 次级（score < 0.7） | {sec} |",
            f"| 核心占比 | {core*100//total if total else 0}% |",
            "",
            "## TOP 20 核心疾病",
            "| 疾病 | 分数 |",
            "|------|------|",
        ]
        for c in top:
            d = self.session.query(Disease).get(c.disease_id)
            breakdown = ""
            if d:
                filled = sum(1 for f in _SUMMARY_FIELDS
                            if (getattr(d, f, "") or "").strip() not in _EMPTY_VALS)
                breakdown = f"字段{filled}/9"
            lines.append(f"| {c.name} | {c.score} |")
        
        lines.append("")
        lines.append("## 筛选规则")
        lines.append("- 内容完整度 (0-0.4): Summary 字段填充比例")
        lines.append("- Chunk 关联 (0-0.2): 关联 Chunk 数量")
        lines.append("- 名称质量 (0-0.15): 长度/后缀规则")
        lines.append("- 系统/器官 (0-0.1): 是否有分类信息")
        lines.append("- 别名 (0-0.05): 是否有别名记录")
        lines.append("- 基础分 (0.05)")
        lines.append("")
        lines.append("---")
        lines.append("*报告由 CanonicalDiseaseFilter 自动生成*")
        
        return "\n".join(lines)
