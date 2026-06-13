"""医学教材智能分块引擎

从教材文本中按 章节 → 系统 → 段落 的优先级
自动识别边界并生成语义Chunk。
疾病识别已迁移至 MedicalEntityRecognizerV2。

禁止仅按固定长度切块。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from src.chunking.detectors import (
    ChapterDetector,
    DetectedBoundary,
    SystemDetector,
)
from src.database.models import Chunk


@dataclass
class ChunkResult:
    """分块结果"""
    chunks: list[dict[str, Any]] = field(default_factory=list)
    total_chunks: int = 0
    avg_word_count: float = 0.0
    processing_time_ms: float = 0.0
    levels_used: list[str] = field(default_factory=list)


class MedicalChunker:
    """医学教材智能分块器"""

    MIN_CHUNK_WORDS = 50       # 最小chunk字数（低于此值尝试合并）
    MAX_CHUNK_WORDS = 3000     # 最大chunk字数（超过此值拆分）
    PARAGRAPH_SPLIT = 5        # 段落fallback时每N行一个chunk

    def __init__(self):
        self._chapter_detector = ChapterDetector()
        self._system_detector = SystemDetector()

    # ── 页面文本预处理 ──────────────────────────────────

    @staticmethod
    def _build_text_lines(
        per_page_text: list[tuple[int, str]],
    ) -> tuple[list[str], list[int]]:
        """将按页分组的文本展平为行列表，同时跟踪页码"""
        text_lines: list[str] = []
        page_numbers: list[int] = []

        for page_num, page_text in per_page_text:
            for line in page_text.split("\n"):
                stripped = line.strip()
                if stripped:
                    text_lines.append(stripped)
                    page_numbers.append(page_num)

        return text_lines, page_numbers

    # ── 边界合并 ───────────────────────────────────────

    def _build_chunks_from_boundaries(
        self,
        text_lines: list[str],
        page_numbers: list[int],
        boundaries: list[DetectedBoundary],
        doc_id: int,
        chunk_prefix: str = "doc",
    ) -> list[dict[str, Any]]:
        """根据检测到的边界构建Chunk列表"""
        if not boundaries:
            # 没有任何边界时fallback到段落分块
            return self._fallback_paragraph_chunks(
                text_lines, page_numbers, doc_id, chunk_prefix
            )

        chunks: list[dict[str, Any]] = []
        total_lines = len(text_lines)

        for i, boundary in enumerate(boundaries):
            # 当前边界起始行
            start_line = boundary.line_index

            # 下一个边界行（或文件末尾）
            if i + 1 < len(boundaries):
                end_line = boundaries[i + 1].line_index
            else:
                end_line = total_lines

            # 提取chunk文本
            chunk_lines = text_lines[start_line:end_line]
            chunk_text = "\n".join(chunk_lines)
            chunk_page_start = page_numbers[start_line] if start_line < len(page_numbers) else 0
            chunk_page_end = page_numbers[min(end_line - 1, len(page_numbers) - 1)] if end_line > 0 else 0
            word_count = sum(len(l) for l in chunk_lines if any(c >= "\u4e00" for c in l))

            # 跳过过小的chunk
            if word_count < self.MIN_CHUNK_WORDS and i > 0:
                # 合并到上一个chunk
                if chunks:
                    prev = chunks[-1]
                    prev["text_content"] += "\n" + chunk_text
                    prev["page_end"] = chunk_page_end
                    prev["word_count"] += word_count
                continue

            # 确定疾病归属
            disease = ""

            chunks.append({
                "chunk_id": f"{chunk_prefix}_chunk_{len(chunks) + 1}",
                "pdf_document_id": doc_id,
                "chapter": boundary.label if boundary.level == "chapter" else "",
                "system": boundary.label if boundary.level == "system" else "",
                "disease": disease,
                "page_start": chunk_page_start,
                "page_end": chunk_page_end,
                "text_content": chunk_text,
                "word_count": word_count,
            })

        return chunks

    # ── 段落级 Fallback ─────────────────────────────────

    def _fallback_paragraph_chunks(
        self,
        text_lines: list[str],
        page_numbers: list[int],
        doc_id: int,
        chunk_prefix: str = "doc",
    ) -> list[dict[str, Any]]:
        """当无法识别任何结构时，按段落分块"""
        chunks: list[dict[str, Any]] = []

        for i in range(0, len(text_lines), self.PARAGRAPH_SPLIT):
            end = min(i + self.PARAGRAPH_SPLIT, len(text_lines))
            chunk_lines = text_lines[i:end]
            chunk_text = "\n".join(chunk_lines)
            word_count = sum(len(l) for l in chunk_lines if any(c >= "\u4e00" for c in l))

            disease = ""

            chunks.append({
                "chunk_id": f"{chunk_prefix}_para_{len(chunks) + 1}",
                "pdf_document_id": doc_id,
                "chapter": "",
                "system": "",
                "disease": disease,
                "page_start": page_numbers[i] if i < len(page_numbers) else 0,
                "page_end": page_numbers[end - 1] if end > 0 else 0,
                "text_content": chunk_text,
                "word_count": word_count,
            })

        return chunks

    # ── 分层分块主流程 ─────────────────────────────────

    def chunk_text(
        self,
        per_page_text: list[tuple[int, str]],
        doc_id: int,
        chunk_prefix: str = "doc",
    ) -> ChunkResult:
        """对教材文本进行智能分块

        Args:
            per_page_text: [(page_num, text), ...] 每页文本
            doc_id: PDFDocument的ID
            chunk_prefix: 分块编号前缀

        Returns:
            ChunkResult 包含分块结果和统计信息
        """
        start_time = time.time()
        result = ChunkResult()

        # 1. 构建文本行
        text_lines, page_numbers = self._build_text_lines(per_page_text)

        if not text_lines:
            logger.warning("文本为空，无法分块")
            result.processing_time_ms = (time.time() - start_time) * 1000
            return result

        # 2. 分层检测边界（按优先级：章节 → 系统）
        chapter_bounds = self._chapter_detector.detect(text_lines)
        logger.info(f"检测到 {len(chapter_bounds)} 个章节边界")

        if chapter_bounds:
            result.levels_used.append("chapter")
            all_bounds: list[DetectedBoundary] = []
            for i, ch_boundary in enumerate(chapter_bounds):
                # 确定章节范围
                ch_start = ch_boundary.line_index
                ch_end = (
                    chapter_bounds[i + 1].line_index
                    if i + 1 < len(chapter_bounds)
                    else len(text_lines)
                )
                ch_text_lines = text_lines[ch_start:ch_end]

                # 检测系统
                sys_bounds = self._system_detector.detect(ch_text_lines)

                if sys_bounds:
                    # 系统边界相对于ch_start偏移
                    adjusted_sys = [
                        DetectedBoundary(
                            line_index=b.line_index + ch_start,
                            level="system",
                            label=b.label,
                        )
                        for b in sys_bounds
                    ]
                    all_bounds.extend(adjusted_sys)
                else:
                    # 章节内无系统，以章节为边界
                    all_bounds.append(ch_boundary)

            chunks = self._build_chunks_from_boundaries(
                text_lines, page_numbers, all_bounds, doc_id, chunk_prefix
            )

        else:
            # 3. 无章节：直接检测系统
            sys_bounds = self._system_detector.detect(text_lines)
            if sys_bounds:
                result.levels_used.append("system")
                all_bounds = list(sys_bounds)
                chunks = self._build_chunks_from_boundaries(
                    text_lines, page_numbers, all_bounds, doc_id, chunk_prefix
                )
            else:
                # 4. 什么结构都检测不到：段落级fallback
                result.levels_used.append("paragraph")
                chunks = self._fallback_paragraph_chunks(
                    text_lines, page_numbers, doc_id, chunk_prefix
                )

        # 5. 填充结果
        result.chunks = chunks
        result.total_chunks = len(chunks)
        result.avg_word_count = (
            sum(c["word_count"] for c in chunks) / len(chunks) if chunks else 0
        )
        result.processing_time_ms = (time.time() - start_time) * 1000

        logger.info(
            f"分块完成: {result.total_chunks}个chunk, "
            f"平均{result.avg_word_count:.0f}字, "
            f"层级: {', '.join(result.levels_used)}, "
            f"耗时{result.processing_time_ms:.0f}ms"
        )

        return result

    # ── 数据库操作 ─────────────────────────────────────

    @staticmethod
    def save_chunks_to_db(
        chunks_result: ChunkResult, session
    ) -> list[Chunk]:
        """将分块结果保存到数据库"""
        db_chunks: list[Chunk] = []

        for chunk_data in chunks_result.chunks:
            db_chunk = Chunk(
                pdf_document_id=chunk_data["pdf_document_id"],
                chunk_id=chunk_data["chunk_id"],
                chapter=chunk_data["chapter"],
                system=chunk_data["system"],
                disease=chunk_data["disease"],
                page_start=chunk_data["page_start"],
                page_end=chunk_data["page_end"],
                text_content=chunk_data["text_content"],
                word_count=chunk_data["word_count"],
                created_time=datetime.now(),
            )
            session.add(db_chunk)
            db_chunks.append(db_chunk)

        session.commit()
        logger.info(f"已保存 {len(db_chunks)} 个Chunk到数据库")
        return db_chunks

    # ── 快捷方法 ───────────────────────────────────────

    def chunk_pdf_document(
        self,
        per_page_text: list[tuple[int, str]],
        doc_id: int,
        session,
        chunk_prefix: str = "doc",
    ) -> ChunkResult:
        """处理和保存的快捷方法"""
        result = self.chunk_text(per_page_text, doc_id, chunk_prefix)
        if result.chunks:
            self.save_chunks_to_db(result, session)
        return result
