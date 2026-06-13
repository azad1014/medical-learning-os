"""候选疾病识别聚合服务（V2.0）

从所有 Chunk 中识别候选疾病，聚合 Chunk 映射，过滤噪声。
是 DiseaseSummaryGenerator 的上游输入源。
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Optional

from loguru import logger

from src.database.models import Chunk, ChunkDisease


@dataclass
class DiseaseCandidate:
    """候选疾病聚合结果"""
    disease_name: str
    chunk_ids: list[int] = field(default_factory=list)
    frequency: int = 0
    source_chapters: list[str] = field(default_factory=list)


class DiseaseCandidateService:
    """候选疾病识别聚合服务
    
    职责：
    1. 从 Chunk 中识别候选疾病名称（基于 chunk.disease 字段）
    2. 过滤噪声（与 DiseaseCleaner 规则一致）
    3. 聚合 Chunk 映射：disease → chunk_ids / frequency / chapters
    4. 为 DiseaseSummaryGenerator 提供标准化输入
    """
    
    @staticmethod
    def is_noise_name(name: str) -> bool:
        """已废弃：V2 模式已通过 type=disease 过滤噪声，始终返回 False。"""
        return False
    
    def recognize_from_chunks(
        self,
        session,
        pdf_document_id: Optional[int] = None,
        filter_noise: bool = True,
        min_frequency: int = 1,
        use_v2: bool = True,
    ) -> list[DiseaseCandidate]:
        """从 Chunk 中识别候选疾病
        
        1. 查询 Chunk（可过滤 pdf_document_id）
        2. 使用 MedicalEntityRecognizerV2 扫描 chunk.text_content
        3. 仅接受 type=disease 的实体
        4. 聚合：chunk_ids / frequency / source_chapters
        
        Args:
            session: DB session
            pdf_document_id: 可选，只识别某本教材
            filter_noise: 保留参数，在 V2 模式下无效
            min_frequency: 最低出现次数（默认 1 即全部保留）
            use_v2: 默认 True，使用 V2 词典识别
        
        Returns:
            按 frequency 降序排列的 DiseaseCandidate 列表
        """
        if use_v2:
            return self._recognize_v2(session, pdf_document_id, min_frequency)
        # 1. 查询 Chunk
        query = session.query(Chunk)
        if pdf_document_id is not None:
            query = query.filter(Chunk.pdf_document_id == pdf_document_id)
        all_chunks = query.all()
        
        if not all_chunks:
            logger.warning("没有可用的 Chunk，无法识别候选疾病")
            return []
        
        # 2. 从 chunk.disease 字段解析
        raw_map: dict[str, dict] = {}
        for chunk in all_chunks:
            if not chunk.disease or not chunk.disease.strip():
                continue
            for name in chunk.disease.split(","):
                name = name.strip()
                if len(name) < 2:
                    continue
                if filter_noise and self.is_noise_name(name):
                    continue
                if name not in raw_map:
                    raw_map[name] = {"chunk_ids": set(), "chapters": set()}
                raw_map[name]["chunk_ids"].add(chunk.id)
                if chunk.chapter:
                    raw_map[name]["chapters"].add(chunk.chapter)
        
        # 3. 构建 DiseaseCandidate 列表
        candidates = []
        for name, data in raw_map.items():
            freq = len(data["chunk_ids"])
            if freq < min_frequency:
                continue
            candidates.append(DiseaseCandidate(
                disease_name=name,
                chunk_ids=sorted(data["chunk_ids"]),
                frequency=freq,
                source_chapters=sorted(data["chapters"]),
            ))
        
        # 4. 按 frequency 降序排列
        candidates.sort(key=lambda c: c.frequency, reverse=True)
        
        logger.info(f"候选疾病识别完成: {len(candidates)} 个（共 {len(all_chunks)} Chunk, "
                    f"{'过滤噪声' if filter_noise else '含噪声'}）")
        return candidates
    
    @staticmethod
    def build_chunk_texts_map(
        candidates: list[DiseaseCandidate],
        chunks: list[Chunk],
    ) -> dict[str, list[str]]:
        """将 DiseaseCandidate 列表转为 {disease_name: [chunk_text]} 字典
        
        供 DiseaseSummaryGenerator.generate_batch() 直接使用。
        """
        chunk_map = {c.id: c for c in chunks}
        result: dict[str, list[str]] = {}
        for cand in candidates:
            texts = [
                chunk_map[cid].text_content
                for cid in cand.chunk_ids
                if cid in chunk_map and chunk_map[cid].text_content
            ]
            if texts:
                result[cand.disease_name] = texts
        return result
    
    @staticmethod
    def count_candidates(
        candidates: list[DiseaseCandidate],
        session = None,
    ) -> dict:
        """统计候选疾病信息，用于 UI 展示"""
        stats = {
            "total": len(candidates),
            "avg_frequency": 0.0,
            "with_chapters": 0,
            "by_frequency": Counter(),
        }
        if not candidates:
            return stats
        total_freq = sum(c.frequency for c in candidates)
        stats["avg_frequency"] = round(total_freq / len(candidates), 1)
        stats["with_chapters"] = sum(1 for c in candidates if c.source_chapters)
        for c in candidates:
            bucket = "1" if c.frequency == 1 else "2-3" if c.frequency <= 3 else "4-10" if c.frequency <= 10 else "10+"
            stats["by_frequency"][bucket] += 1
        return stats
    
    @staticmethod
    def get_noise_names(session = None) -> list[str]:
        """已废弃：V2 模式无需噪声检测，返回空列表。"""
        return []
    
    @staticmethod
    def preview_noise_chunks(session) -> list[dict]:
        """已废弃：V2 模式无噪声概念，返回空列表。"""
        return []

    def _recognize_v2(
        self,
        session,
        pdf_document_id = None,
        min_frequency = 1,
    ):
        from src.extraction.medical_entity_recognizer_v2 import MedicalEntityRecognizerV2
        recognizer = MedicalEntityRecognizerV2(session)
        query = session.query(Chunk)
        if pdf_document_id is not None:
            query = query.filter(Chunk.pdf_document_id == pdf_document_id)
        all_chunks = query.all()
        if not all_chunks:
            logger.warning("没有可用的 Chunk")
            return []
        raw_map = {}
        for chunk in all_chunks:
            text = chunk.text_content or ""
            if not text.strip():
                continue
            entities = recognizer.recognize(text, types=["disease"])
            for e in entities:
                name = e["normalized"]
                if name not in raw_map:
                    raw_map[name] = {"chunk_ids": set(), "chapters": set()}
                raw_map[name]["chunk_ids"].add(chunk.id)
                if chunk.chapter:
                    raw_map[name]["chapters"].add(chunk.chapter)
        candidates = []
        for name, data in raw_map.items():
            freq = len(data["chunk_ids"])
            if freq < min_frequency:
                continue
            candidates.append(DiseaseCandidate(
                disease_name=name,
                chunk_ids=sorted(data["chunk_ids"]),
                frequency=freq,
                source_chapters=sorted(data["chapters"]),
            ))
        candidates.sort(key=lambda c: c.frequency, reverse=True)
        logger.info(f"V2 候选识别: {len(candidates)} 个（来自 {len(all_chunks)} Chunk）")
        return candidates
