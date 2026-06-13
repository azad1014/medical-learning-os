"""PDFIngestor 单元测试"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from src.ingest.pdf_ingestor import PDFIngestor, _count_words


@pytest.fixture
def sample_pdf() -> Path:
    """生成一个简单的测试PDF文件"""
    import fitz
    tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmp.close()
    doc = fitz.open()
    try:
        page1 = doc.new_page()
        page1.insert_text((50, 50), "医学影像学教材", fontsize=16, fontname="china-s")
        page1.insert_text((50, 80), "第一章：总论", fontsize=14, fontname="china-s")
        page1.insert_text((50, 120), "肺癌是常见的恶性肿瘤之一。", fontsize=12, fontname="china-s")
        page1.insert_text((50, 150), "CT表现：肿块分叶状，有毛刺征。", fontsize=12, fontname="china-s")
        page1.insert_text((50, 180), "English medical term: pulmonary nodule", fontsize=12, fontname="china-s")

        page2 = doc.new_page()
        page2.insert_text((50, 50), "第二章：呼吸系统", fontsize=16, fontname="china-s")
        page2.insert_text((50, 90), "肺结核CT表现：卫星灶、钙化。", fontsize=12, fontname="china-s")
        page2.insert_text((50, 120), "MRI shows T1 hypointense and T2 hyperintense.", fontsize=12, fontname="china-s")

        doc.save(tmp.name)
    finally:
        doc.close()
    return Path(tmp.name)


@pytest.fixture
def ingestor() -> PDFIngestor:
    return PDFIngestor(upload_dir=Path(tempfile.mkdtemp()))


class TestCountWords:
    """字数统计测试"""

    def test_chinese_only(self):
        assert _count_words("医学影像学") == 5

    def test_english_only(self):
        assert _count_words("hello world") == 2

    def test_mixed(self):
        # 中文: 肺(1)+癌(1)+表(1)+现(1)=4, 英文: CT(1)+pulmonary(1)+nodule(1)=3, 合计=7
        assert _count_words("肺癌 CT表现 pulmonary nodule") == 7

    def test_empty(self):
        assert _count_words("") == 0

    def test_numbers_and_punctuation(self):
        assert _count_words("测试123！") == 2  # 只有2个中文字


class TestFileHash:
    """文件哈希测试"""

    def test_hash_consistency(self, sample_pdf: Path):
        h1 = PDFIngestor.compute_file_hash(sample_pdf)
        h2 = PDFIngestor.compute_file_hash(sample_pdf)
        assert h1 == h2
        assert len(h1) == 32

    def test_hash_changes_with_content(self, sample_pdf: Path):
        h1 = PDFIngestor.compute_file_hash(sample_pdf)
        with open(sample_pdf, "ab") as f:
            f.write(b"extra data")
        h2 = PDFIngestor.compute_file_hash(sample_pdf)
        assert h1 != h2


class TestPDFParsing:
    """PDF解析测试"""

    def test_extract_text_pymupdf(self, sample_pdf: Path):
        text, pages = PDFIngestor.extract_text_pymupdf(sample_pdf)
        assert pages == 2
        assert "医学影像学教材" in text
        assert "第一章" in text
        assert "第二章" in text
        assert "pulmonary nodule" in text

    def test_extract_text_pdfplumber(self, sample_pdf: Path):
        text = PDFIngestor.extract_text_pdfplumber(sample_pdf)
        assert "医学影像学教材" in text or "医学影像学" in text

    def test_extract_metadata(self, sample_pdf: Path):
        metadata = PDFIngestor.extract_metadata(sample_pdf)
        assert "page_count" in metadata
        assert "file_size_bytes" in metadata
        assert metadata["page_count"] == 2


class TestProcess:
    """完整处理流程测试"""

    def test_process_success(self, ingestor: PDFIngestor, sample_pdf: Path):
        result = ingestor.process(sample_pdf)
        assert result.success
        assert result.page_count == 2
        assert result.word_count > 0
        assert "medical" in result.text_content or "医学" in result.text_content
        assert result.file_hash
        assert len(result.file_hash) == 32
        assert "page_count" in result.metadata

    def test_process_unsupported_format(self, ingestor: PDFIngestor):
        tmp = tempfile.NamedTemporaryFile(suffix=".txt", delete=False)
        tmp.write(b"not a pdf")
        tmp.close()
        result = ingestor.process(Path(tmp.name))
        assert not result.success
        assert "不支持的文件格式" in result.error_message

    def test_process_nonexistent_file(self, ingestor: PDFIngestor):
        result = ingestor.process(Path("nonexistent.pdf"))
        assert not result.success

    def test_process_large_pdf_handling(self, ingestor: PDFIngestor):
        """测试大文件的处理（生成一个较大的PDF）"""
        import fitz
        tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        tmp.close()
        doc = fitz.open()
        try:
            for i in range(100):
                page = doc.new_page()
                page.insert_text((50, 50), f"第{i+1}页测试内容 肺癌CT表现 pulmonary nodule", fontsize=12, fontname="china-s")
            doc.save(tmp.name)
        finally:
            doc.close()
        result = ingestor.process(Path(tmp.name))
        assert result.success
        assert result.page_count == 100
        assert result.word_count > 0
        assert result.processing_time_ms > 0


class TestDuplicateDetection:
    """文件去重测试"""

    def test_is_duplicate_detection(self, ingestor: PDFIngestor, sample_pdf: Path):
        file_hash = ingestor.compute_file_hash(sample_pdf)
        assert len(file_hash) == 32
        # 复制文件应该得到相同哈希
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(open(sample_pdf, "rb").read())
            copy_path = Path(tmp.name)
        copy_hash = ingestor.compute_file_hash(copy_path)
        assert file_hash == copy_hash
