"""PDF教材导入器

支持普通PDF、扫描PDF（需OCR模块）、大文件PDF。
Phase 1 实现普通PDF的文本提取与元数据解析。
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import fitz  # PyMuPDF
import pdfplumber

from loguru import logger


# 中文字符 + 英文单词的正则
_CHINESE_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]")
_ENGLISH_WORD_RE = re.compile(r"[a-zA-Z]+")


def _count_words(text: str) -> int:
    """统计文本字数：中文按字符数，英文按单词数"""
    chinese_chars = len(_CHINESE_RE.findall(text))
    english_words = len(_ENGLISH_WORD_RE.findall(text))
    return chinese_chars + english_words


@dataclass
class PDFProcessResult:
    """PDF处理结果"""
    filename: str
    filepath: str
    file_hash: str
    page_count: int
    word_count: int
    text_content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    book_name: str = ""
    author: str = ""
    success: bool = True
    error_message: str = ""
    processing_time_ms: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


class PDFIngestor:
    """PDF教材导入器核心类"""

    SUPPORTED_EXTENSIONS = {".pdf"}

    def __init__(self, upload_dir: Optional[Path] = None):
        self._upload_dir = upload_dir or Path("uploads")
        self._upload_dir.mkdir(parents=True, exist_ok=True)

    # ── 文件去重 ──────────────────────────────────

    @staticmethod
    def compute_file_hash(filepath: str | Path, chunk_size: int = 65536) -> str:
        """计算文件MD5哈希，用于去重"""
        hasher = hashlib.md5()
        with open(filepath, "rb") as f:
            while chunk := f.read(chunk_size):
                hasher.update(chunk)
        return hasher.hexdigest()

    # ── PDF 文本提取 ──────────────────────────────

    @staticmethod
    def extract_text_pymupdf(filepath: str | Path) -> tuple[str, int]:
        """使用 PyMuPDF 提取文本和页数"""
        text_parts: list[str] = []
        page_count = 0
        doc = fitz.open(filepath)
        try:
            page_count = doc.page_count
            for page_num in range(page_count):
                page = doc.load_page(page_num)
                page_text = page.get_text("text")
                if page_text and page_text.strip():
                    text_parts.append(page_text)
        finally:
            doc.close()
        return "\n".join(text_parts), page_count

    @staticmethod
    def extract_text_pdfplumber(filepath: str | Path) -> str:
        """使用 pdfplumber 提取文本（作为PyMuPDF的补充）"""
        text_parts: list[str] = []
        with pdfplumber.open(filepath) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text and page_text.strip():
                    text_parts.append(page_text)
        return "\n".join(text_parts)

    # ── PDF 元数据提取 ────────────────────────────

    @staticmethod
    def extract_text_by_page(filepath: str | Path) -> list[tuple[int, str]]:
        """按页提取文本，返回 [(页号, 文本), ...]

        用于分块系统需要页面级细粒度信息。
        """
        pages: list[tuple[int, str]] = []
        doc = fitz.open(filepath)
        try:
            for page_num in range(doc.page_count):
                page = doc.load_page(page_num)
                page_text = page.get_text("text")
                pages.append((page_num + 1, page_text.strip() if page_text else ""))
        finally:
            doc.close()
        return pages


    @staticmethod
    def extract_metadata(filepath: str | Path) -> dict[str, Any]:
        """提取PDF元数据"""
        metadata: dict[str, Any] = {}
        doc = fitz.open(filepath)
        try:
            raw = doc.metadata
            if raw:
                metadata = {
                    "title": raw.get("title", ""),
                    "author": raw.get("author", ""),
                    "subject": raw.get("subject", ""),
                    "keywords": raw.get("keywords", ""),
                    "producer": raw.get("producer", ""),
                    "creator": raw.get("creator", ""),
                    "format": raw.get("format", ""),
                    "page_count": doc.page_count,
                    "file_size_bytes": Path(filepath).stat().st_size,
                }
                # 过滤空值
                metadata = {k: v for k, v in metadata.items() if v}
        finally:
            doc.close()
        return metadata

    # ── 完整处理流程 ──────────────────────────────

    def process(self, filepath: str | Path, book_name: str = "") -> PDFProcessResult:
        """完整处理一个PDF文件：提取文本、统计、元数据"""
        import time

        start_time = time.time()
        filepath = Path(filepath)
        result = PDFProcessResult(
            filename=filepath.name,
            filepath=str(filepath.absolute()),
            file_hash="",
            page_count=0,
            word_count=0,
            text_content="",
        )

        # 文件后缀检查
        if filepath.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
            result.success = False
            result.error_message = f"不支持的文件格式: {filepath.suffix}"
            result.processing_time_ms = (time.time() - start_time) * 1000
            return result

        try:
            # 1. 计算哈希
            result.file_hash = self.compute_file_hash(filepath)

            # 2. 提取文本 + 页数（PyMuPDF）
            text_content, page_count = self.extract_text_pymupdf(filepath)

            # 3. 如果PyMuPDF提取为空，尝试pdfplumber
            if not text_content.strip():
                logger.warning(f"PyMuPDF提取为空，尝试pdfplumber: {filepath.name}")
                text_content = self.extract_text_pdfplumber(filepath)

            result.text_content = text_content
            result.page_count = page_count

            # 4. 字数统计
            result.word_count = _count_words(text_content)

            # 5. 元数据
            metadata = self.extract_metadata(filepath)
            result.metadata = metadata
            result.book_name = book_name or metadata.get("title", "")
            result.author = metadata.get("author", "")

            result.success = True

        except Exception as e:
            logger.error(f"PDF处理失败 [{filepath.name}]: {e}")
            result.success = False
            result.error_message = str(e)

        result.processing_time_ms = (time.time() - start_time) * 1000
        return result

    @staticmethod
    def is_duplicate(file_hash: str, session) -> bool:
        """检查文件是否已导入（通过哈希去重）"""
        from src.database.models import PDFDocument
        from sqlalchemy import select

        stmt = select(PDFDocument).where(PDFDocument.file_hash == file_hash).limit(1)
        return session.execute(stmt).scalar_one_or_none() is not None

    def save_to_db(self, result: PDFProcessResult, session) -> "PDFDocument":
        """将处理结果保存到数据库"""
        from src.database.models import PDFDocument

        doc = PDFDocument(
            filename=result.filename,
            filepath=result.filepath,
            file_hash=result.file_hash,
            page_count=result.page_count,
            word_count=result.word_count,
            upload_time=datetime.now(),
            book_name=result.book_name or result.filename,
            author=result.author,
            metadata_json=json.dumps(result.metadata, ensure_ascii=False) if result.metadata else None,
        )
        session.add(doc)
        session.commit()
        logger.info(f"已保存到数据库: {result.filename} (ID={doc.id})")
        return doc

    def process_and_save(
        self, filepath: str | Path, session, book_name: str = ""
    ) -> tuple[PDFProcessResult, Optional["PDFDocument"]]:
        """处理PDF并保存到数据库的快捷方法"""
        result = self.process(filepath, book_name=book_name)
        if not result.success:
            return result, None

        # 去重检查
        if self.is_duplicate(result.file_hash, session):
            logger.warning(f"文件已存在，跳过: {result.filename}")
            result.success = False
            result.error_message = "文件已导入，请勿重复上传"
            return result, None

        doc = self.save_to_db(result, session)
        return result, doc
