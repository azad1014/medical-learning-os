"""RAG 医学问答服务

流程：问题 → 向量检索 → 教材引用 → DeepSeek生成 → 考试重点 → 记忆技巧
"""

from __future__ import annotations

import time
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from src.embeddings.vector_store import VectorStoreService
from src.llm.service import LLMService


@dataclass
class RAGReference:
    """教材引用"""
    text: str = ""
    page_start: int = 0
    page_end: int = 0
    chapter: str = ""
    disease: str = ""
    similarity: float = 0.0
    source_pdf: str = ""


@dataclass
class RAGAnswer:
    """RAG 问答结果"""
    question: str = ""
    summary: str = ""
    references: list[RAGReference] = field(default_factory=list)
    exam_points: list[str] = field(default_factory=list)
    error_prone_points: list[str] = field(default_factory=list)
    memory_tips: list[str] = field(default_factory=list)
    processing_time_ms: float = 0.0
    total_tokens: int = 0
    success: bool = False
    error_message: str = ""


class RAGService:
    """RAG 问答服务"""

    SECTION_HEADERS = [
        "AI总结", "教材引用", "考试重点", "易错点", "记忆技巧",
    ]

    def __init__(
        self,
        vector_store: VectorStoreService,
        llm_service: LLMService,
        prompt_dir: Optional[Path] = None,
    ):
        self._vector_store = vector_store
        self._llm = llm_service
        self._prompt = self._load_prompt(prompt_dir)
        self._system_prompt = (
            "你是一名医学影像学考试辅导专家。请基于提供的教材内容回答问题，"
            "使用中文，每一点都要引用教材出处。"
        )

    @staticmethod
    def _load_prompt(prompt_dir: Optional[Path] = None) -> str:
        if prompt_dir is None:
            prompt_dir = Path(__file__).resolve().parent.parent / "prompts"
        prompt_file = prompt_dir / "rag_answer.txt"
        if not prompt_file.exists():
            return (
                "基于以下教材内容回答问题。\n\n教材：{context}\n\n问题：{question}\n\n"
                "输出：AI总结、教材引用（含页码章节）、考试重点、易错点、记忆技巧"
            )
        return prompt_file.read_text(encoding="utf-8")

    # ── 核心问答 ────────────────────────────────────

    def answer(self, question: str, k: int = 5) -> RAGAnswer:
        """回答问题

        1. 向量检索相关 Chunk
        2. 构建上下文
        3. LLM 生成答案
        4. 解析结构化结果
        """
        start_time = time.time()
        result = RAGAnswer(question=question)

        try:
            # 1. 检索
            search_result = self._vector_store.search(question, k=k)
            if search_result.total_results == 0:
                result.success = False
                result.error_message = "未在教材中找到相关信息"
                result.processing_time_ms = (time.time() - start_time) * 1000
                return result

            # 2. 构建带引用的上下文
            context_parts: list[str] = []
            for i, chunk in enumerate(search_result.chunks):
                meta = chunk.get("metadata", {})
                ref = RAGReference(
                    text=chunk.get("text", "")[:500],
                    page_start=meta.get("page_start", 0),
                    page_end=meta.get("page_end", 0),
                    chapter=meta.get("chapter", ""),
                    disease=meta.get("disease", ""),
                    similarity=chunk.get("distance", 0),
                    source_pdf=meta.get("source_pdf", ""),
                )
                result.references.append(ref)

                context_parts.append(
                    f"[来源 {i+1}] "
                    f"教材：{ref.source_pdf} | "
                    f"章节：{ref.chapter} | "
                    f"疾病：{ref.disease} | "
                    f"页码：第{ref.page_start}-{ref.page_end}页 | "
                    f"相似度：{1 - ref.similarity:.2f}\n"
                    f"内容：{chunk.get('text', '')[:800]}"
                )

            context = "\n\n---\n\n".join(context_parts)

            # 3. 构建并发送 Prompt
            prompt = self._prompt.replace("{context}", context).replace("{question}", question)
            response = self._llm.generate(
                prompt=prompt,
                system_prompt=self._system_prompt,
                temperature=0.1,
                max_tokens=4096,
            )

            # 4. 解析 LLM 响应
            self._parse_response(response, result)

            result.success = True
            result.total_tokens = self._llm._provider.count_tokens(response) if self._llm._provider else 0

        except Exception as e:
            logger.error(f"RAG 回答失败: {e}")
            result.success = False
            result.error_message = str(e)

        result.processing_time_ms = (time.time() - start_time) * 1000
        return result

    # ── 响应解析 ────────────────────────────────────

    def _parse_response(self, response: str, result: RAGAnswer) -> None:
        """解析 LLM 的结构化回复"""
        current_section = ""

        for line in response.split("\n"):
            line_stripped = line.strip()

            # 检测章节标题
            for header in self.SECTION_HEADERS:
                if header in line_stripped and ("#" in line_stripped or line_stripped.startswith(header) or "**" in line_stripped):
                    current_section = header
                    break

            # 根据当前章节收集内容
            if current_section == "AI总结":
                if line_stripped and not line_stripped.startswith("#") and not line_stripped.startswith("**") and "AI总结" not in line_stripped:
                    result.summary += line_stripped + "\n"

            elif current_section == "考试重点":
                if line_stripped and (line_stripped.startswith("-") or line_stripped.startswith("*") or line_stripped[0].isdigit()):
                    cleaned = line_stripped.lstrip("-* 1234567890. ")
                    if cleaned:
                        result.exam_points.append(cleaned)

            elif current_section == "易错点":
                if line_stripped and (line_stripped.startswith("-") or line_stripped.startswith("*") or line_stripped[0].isdigit()):
                    cleaned = line_stripped.lstrip("-* 1234567890. ")
                    if cleaned:
                        result.error_prone_points.append(cleaned)

            elif current_section == "记忆技巧":
                if line_stripped and (line_stripped.startswith("-") or line_stripped.startswith("*")):
                    result.memory_tips.append(line_stripped.lstrip("-* "))

        if not result.summary:
            result.summary = response[:500]

    # ── 预设测试问题 ───────────────────────────────

    @staticmethod
    def get_test_questions() -> list[str]:
        """获取预设测试问题"""
        return [
            "肺癌典型CT表现是什么？",
            "脑梗死MRI特点是什么？",
            "肺结核的X线表现有哪些？",
        ]

    @staticmethod
    def get_mock_answer(question: str) -> RAGAnswer:
        """生成模拟回答（离线测试/展示用）"""
        from src.database.models import Disease

        disease_map = {
            "肺癌": "肺癌",
            "脑梗死": "脑梗死",
            "肺结核": "肺结核",
        }

        # 提取疾病关键词
        disease = "肺癌"
        for key in disease_map:
            if key in question:
                disease = key
                break

        mock_data = {
            "肺癌": {
                "summary": "肺癌典型CT表现为分叶状肿块，边缘可见毛刺征、胸膜凹陷征。增强扫描呈不均匀强化，坏死区无强化。",
                "points": [
                    "分叶征是肺癌的重要特征",
                    "毛刺征提示恶性肿瘤",
                    "胸膜凹陷征常见于周围型肺癌",
                    "增强扫描有助于鉴别良恶性",
                ],
                "errors": [
                    "分叶征≠分叶状肺炎，前者边缘更清晰",
                    "毛刺征也可见于部分炎性病变，需结合临床",
                ],
                "tips": ["肺CA口诀：分叶毛刺胸膜凹，增强不均血管集"],
                "references": [RAGReference(
                    text="CT表现：分叶状肿块，边缘毛刺征、胸膜凹陷征。增强后不均匀强化。",
                    page_start=15, page_end=16,
                    chapter="呼吸系统", disease="肺癌",
                    similarity=0.92, source_pdf="医学影像学教材",
                )],
            },
            "脑梗死": {
                "summary": "脑梗死MRI表现为DWI高信号、ADC低信号。T1WI呈低信号，T2WI/FLAIR呈高信号。增强扫描2-3周可出现脑回样强化。",
                "points": [
                    "DWI在发病30分钟后即可显示高信号",
                    "ADC低信号提示细胞毒性水肿",
                    "超急性期CT可无阳性发现",
                ],
                "errors": ["DWI高信号≠总是脑梗死，需排除其他DWI高信号病变"],
                "tips": ["脑梗死MRI口诀：DWI高ADC低，T1低T2高，2-3周脑回强"],
                "references": [RAGReference(
                    text="DWI：发病30分钟后即可显示高信号，ADC呈低信号。T1WI低信号，T2WI/FLAIR高信号。",
                    page_start=45, page_end=46,
                    chapter="神经系统", disease="脑梗死",
                    similarity=0.88, source_pdf="医学影像学教材",
                )],
            },
            "肺结核": {
                "summary": "肺结核X线表现多样：渗出性病灶、增殖性病灶、纤维化、钙化、空洞形成。好发于上叶尖后段和下叶背段。",
                "points": [
                    "好发部位：上叶尖后段、下叶背段",
                    "多种病灶共存是肺结核特点",
                    "空洞壁较薄，内壁光滑",
                ],
                "errors": ["肺结核空洞≠癌性空洞，前者壁薄光滑，后者壁厚不规则"],
                "tips": ["肺结核X线：尖后段多发，渗出增殖钙化空"],
                "references": [RAGReference(
                    text="X线表现：渗出、增殖、纤维化、钙化多种病灶共存，好发于上叶尖后段。",
                    page_start=20, page_end=22,
                    chapter="呼吸系统", disease="肺结核",
                    similarity=0.85, source_pdf="医学影像学教材",
                )],
            },
        }

        data = mock_data.get(disease, mock_data["肺癌"])
        return RAGAnswer(
            question=question,
            summary=data["summary"],
            references=data["references"],
            exam_points=data["points"],
            error_prone_points=data["errors"],
            memory_tips=data["tips"],
            success=True,
            processing_time_ms=1200,
        )
