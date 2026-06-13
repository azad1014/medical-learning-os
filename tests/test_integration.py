"""Phase 1 集成测试

测试PDF上传 → 解析 → 数据库保存的完整流程。
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select, inspect

from src.config.settings import Settings
from src.database.connection import get_session, init_db
from src.database.models import PDFDocument
from src.ingest.pdf_ingestor import PDFIngestor


@pytest.fixture
def test_settings():
    """使用临时目录的配置"""
    tmpdir = Path(tempfile.mkdtemp())
    s = Settings()
    s.upload_dir = tmpdir / "uploads"
    s.database_dir = tmpdir / "database"
    s.upload_dir.mkdir(parents=True, exist_ok=True)
    s.database_dir.mkdir(parents=True, exist_ok=True)
    return s


@pytest.fixture
def test_db(test_settings):
    """创建独立测试数据库"""
    db_path = test_settings.database_dir / "test.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    test_engine = create_engine(db_url, connect_args={"check_same_thread": False})
    init_db(test_engine)
    return test_engine


@pytest.fixture
def sample_pdf() -> Path:
    """生成测试PDF"""
    import fitz
    tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmp.close()
    doc = fitz.open()
    try:
        page = doc.new_page()
        page.insert_text((50, 50), "医学影像学——呼吸系统", fontsize=16, fontname="china-s")
        page.insert_text((50, 90), "肺癌CT表现：分叶状肿块，有毛刺征。", fontsize=12, fontname="china-s")
        page.insert_text((50, 120), "肺结核：卫星灶、钙化。", fontsize=12, fontname="china-s")
        page.insert_text((50, 150), "MRI: T1WI low signal, T2WI high signal.", fontsize=12, fontname="china-s")
        doc.save(tmp.name)
    finally:
        doc.close()
    return Path(tmp.name)


class TestIntegration:
    """端到端集成测试"""

    def test_full_pipeline(self, sample_pdf: Path, test_db):
        """完整流程：处理PDF → 保存数据库 → 查询验证"""
        ingestor = PDFIngestor(upload_dir=sample_pdf.parent)
        session = get_session(test_db)

        try:
            result, doc = ingestor.process_and_save(sample_pdf, session, book_name="呼吸系统教材")

            assert result.success
            assert result.page_count > 0
            assert result.word_count > 0
            assert "肺癌" in result.text_content

            assert doc is not None
            assert doc.id > 0
            assert doc.filename == sample_pdf.name
            assert doc.page_count > 0
            assert doc.word_count > 0
            assert doc.book_name == "呼吸系统教材"

            stmt = select(PDFDocument).where(PDFDocument.id == doc.id)
            saved = session.execute(stmt).scalar_one()
            assert saved.filename == doc.filename
            assert saved.page_count == doc.page_count
            assert saved.word_count == doc.word_count
        finally:
            session.close()

    def test_duplicate_prevention(self, sample_pdf: Path, test_db):
        """重复文件上传检查"""
        ingestor = PDFIngestor(upload_dir=sample_pdf.parent)
        session = get_session(test_db)

        try:
            result1, doc1 = ingestor.process_and_save(sample_pdf, session)
            assert result1.success
            assert doc1 is not None

            result2, doc2 = ingestor.process_and_save(sample_pdf, session)
            assert not result2.success
            assert "文件已导入" in result2.error_message
            assert doc2 is None
        finally:
            session.close()

    def test_multiple_files(self, test_db):
        """多文件上传测试"""
        import fitz
        ingestor = PDFIngestor(upload_dir=Path(tempfile.mkdtemp()))
        session = get_session(test_db)

        try:
            pdf_files = []
            for i in range(3):
                tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
                tmp.close()
                doc = fitz.open()
                page = doc.new_page()
                page.insert_text((50, 50), f"第{i+1}本教材 测试内容", fontsize=14, fontname="china-s")
                doc.save(tmp.name)
                doc.close()
                pdf_files.append(Path(tmp.name))

            for pdf in pdf_files:
                result, doc = ingestor.process_and_save(pdf, session)
                assert result.success
                assert doc is not None

            count = session.query(PDFDocument).count()
            assert count == 3
        finally:
            session.close()

    def test_database_schema(self, test_db):
        """数据库表结构验证"""
        session = get_session(test_db)
        try:
            inspector = inspect(session.bind)
            tables = inspector.get_table_names()
            assert "pdf_documents" in tables

            columns = {col["name"]: col["type"] for col in inspector.get_columns("pdf_documents")}
            assert "id" in columns
            assert "filename" in columns
            assert "file_hash" in columns
            assert "page_count" in columns
            assert "word_count" in columns
            assert "upload_time" in columns
            assert "book_name" in columns
        finally:
            session.close()
