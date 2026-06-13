# -*- coding: utf-8 -*-
"""Knowledge Span Builder

Aggregates related chunks into coherent knowledge spans.
A knowledge span represents a contiguous block of textbook content
about a specific disease, preserving original chapter structure.

Input:  Chunks (from MedicalChunker) + Disease names (from MedicalEntityRecognizerV2)
Output: KnowledgeSpan list (coherent text blocks with chapter context)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from loguru import logger

from src.database.models import Chunk, Disease


@dataclass
class KnowledgeSpan:
    """Coherent knowledge block for a disease"""
    disease_name: str = ""
    disease_id: int = 0
    span_index: int = 0
    chunk_ids: list[int] = field(default_factory=list)
    chapter: str = ""
    section: str = ""
    page_start: int = 0
    page_end: int = 0
    content: str = ""
    word_count: int = 0
    source: str = "dictionary"


class KnowledgeSpanBuilder:
    """Build coherent knowledge spans from related chunks.

    Aggregation rules (priority order):
    1. Same chapter path -> single span (strongest signal)
    2. Same disease title -> span group membership
    3. source_chunk_ids continue -> chunks belong to same disease
    4. Chunk continuity -> adjacent pages merged into one span
    """

    MAX_CONTENT_CHARS = 60000
    ADJACENT_PAGE_GAP = 3

    @staticmethod
    def build_spans_from_disease(
        session,
        disease_id: int,
        disease_name: str,
        chunks: list[Chunk],
    ) -> list[KnowledgeSpan]:
        """Build spans for one disease from its associated chunks."""
        if not chunks:
            return []

        sorted_chunks = sorted(
            chunks,
            key=lambda c: (c.chapter or "", c.system or "", c.page_start or 0, c.id)
        )

        groups: list[list[Chunk]] = []
        current: list[Chunk] = []

        for chunk in sorted_chunks:
            if not current:
                current.append(chunk)
                continue

            prev = current[-1]
            same_chapter = (chunk.chapter or "") == (prev.chapter or "")
            same_system = (chunk.system or "") == (prev.system or "")
            page_gap = abs((chunk.page_start or 0) - (prev.page_end or 0))
            is_adjacent = page_gap <= KnowledgeSpanBuilder.ADJACENT_PAGE_GAP

            if same_chapter and same_system and is_adjacent:
                current.append(chunk)
            else:
                groups.append(current)
                current = [chunk]

        if current:
            groups.append(current)

        spans = []
        for idx, group in enumerate(groups):
            span = KnowledgeSpanBuilder._build_span(disease_id, disease_name, idx, group)
            spans.append(span)

        spans = KnowledgeSpanBuilder._merge_adjacent_spans(spans)

        for idx, span in enumerate(spans):
            span.span_index = idx

        logger.info(
            f"[KnowledgeSpan] Disease [{disease_name}]: "
            f"{len(chunks)} chunks, {len(spans)} spans, "
            f"avg {sum(s.word_count for s in spans)//max(len(spans),1)} chars/span"
        )

        return spans

    @staticmethod
    def _build_span(disease_id, disease_name, idx, chunks):
        """Build a single span from a chunk group."""
        if not chunks:
            return KnowledgeSpan(disease_name=disease_name, disease_id=disease_id, span_index=idx)

        texts = [c.text_content or "" for c in chunks if c.text_content]
        content = "\n\n".join(texts)

        if len(content) > KnowledgeSpanBuilder.MAX_CONTENT_CHARS:
            content = content[:KnowledgeSpanBuilder.MAX_CONTENT_CHARS]

        first, last = chunks[0], chunks[-1]

        return KnowledgeSpan(
            disease_name=disease_name,
            disease_id=disease_id,
            span_index=idx,
            chunk_ids=[c.id for c in chunks],
            chapter=first.chapter or "",
            section=first.system or "",
            page_start=first.page_start or 0,
            page_end=last.page_end or 0,
            content=content,
            word_count=len(content),
            source="dictionary",
        )

    @staticmethod
    def _merge_adjacent_spans(spans):
        """Merge spans in the same chapter that are close enough."""
        if len(spans) <= 1:
            return spans

        merged = [spans[0]]
        for span in spans[1:]:
            prev = merged[-1]
            can_merge = (
                prev.chapter == span.chapter
                and prev.section == span.section
                and len(prev.content) + len(span.content) < KnowledgeSpanBuilder.MAX_CONTENT_CHARS
            )
            if can_merge:
                merged[-1] = KnowledgeSpan(
                    disease_name=prev.disease_name,
                    disease_id=prev.disease_id,
                    span_index=prev.span_index,
                    chunk_ids=prev.chunk_ids + span.chunk_ids,
                    chapter=prev.chapter,
                    section=prev.section,
                    page_start=prev.page_start,
                    page_end=span.page_end,
                    content=prev.content + "\n\n" + span.content,
                    word_count=len(prev.content) + 2 + len(span.content),
                    source=prev.source,
                )
            else:
                merged.append(span)
        return merged

    @staticmethod
    def build_all_spans(session, pdf_document_id=None):
        """Build spans for all diseases."""
        from src.extraction.medical_entity_recognizer_v2 import MedicalEntityRecognizerV2

        recognizer = MedicalEntityRecognizerV2(session)

        query = session.query(Chunk)
        if pdf_document_id is not None:
            query = query.filter(Chunk.pdf_document_id == pdf_document_id)
        all_chunks = query.all()

        if not all_chunks:
            logger.warning("[KnowledgeSpan] No chunks available")
            return {}

        disease_chunks_map = {}
        for chunk in all_chunks:
            text = chunk.text_content or ""
            if not text.strip():
                continue
            entities = recognizer.recognize(text, types=["disease"])
            for e in entities:
                name = e["normalized"]
                if len(name) < 2:
                    continue
                if name not in disease_chunks_map:
                    disease_chunks_map[name] = []
                disease_chunks_map[name].append(chunk)

        result = {}
        total_spans = 0

        for disease_name, chunks in disease_chunks_map.items():
            disease = session.query(Disease).filter(Disease.name == disease_name).first()
            disease_id = disease.id if disease else 0
            spans = KnowledgeSpanBuilder.build_spans_from_disease(session, disease_id, disease_name, chunks)
            result[disease_name] = spans
            total_spans += len(spans)

        avg_spans = total_spans / max(len(result), 1)
        total_words = sum(sum(s.word_count for s in spans) for spans in result.values())
        avg_words = total_words / max(len(result), 1)

        logger.info(
            f"[KnowledgeSpan] Build complete: "
            f"{len(result)} diseases, {total_spans} spans, "
            f"{avg_spans:.1f} spans/disease, {avg_words:.0f} chars/disease"
        )

        return result

    @staticmethod
    def generate_stats_report(disease_spans):
        """Generate a stats report for debugging."""
        lines = ["# KnowledgeSpan ????", ""]
        lines.append("## ??")
        lines.append(f"| ?? | ?? |")
        lines.append(f"|------|------|")
        lines.append(f"| ???? | {len(disease_spans)} |")

        span_counts = [len(spans) for spans in disease_spans.values()]
        lines.append(f"| Span ?? | {sum(span_counts)} |")
        lines.append(f"| ?? Span/?? | {sum(span_counts)/max(len(disease_spans),1):.1f} |")

        multi = sum(1 for c in span_counts if c > 1)
        lines.append(f"| ? Span ?? | {multi} |")

        span_lengths = [s.word_count for spans in disease_spans.values() for s in spans]
        if span_lengths:
            avg_len = sum(span_lengths) / len(span_lengths)
            lines.append(f"| ?? Span ?? | {avg_len:.0f} ?? |")
            lines.append(f"| ?? Span | {max(span_lengths):,} ?? |")
            lines.append(f"| ?? Span | {min(span_lengths):,} ?? |")

        return "\n".join(lines)
