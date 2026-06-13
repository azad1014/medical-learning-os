from __future__ import annotations

from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, JSON, Boolean, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class PDFDocument(Base):
    """Uploaded PDF textbook record"""

    __tablename__ = "pdf_documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String(500), nullable=False)
    filepath = Column(String(1000), nullable=False)
    file_hash = Column(String(64), nullable=False, index=True)
    page_count = Column(Integer, default=0)
    word_count = Column(Integer, default=0)
    upload_time = Column(DateTime, default=datetime.now, nullable=False)
    book_name = Column(String(500), nullable=True)
    author = Column(String(500), nullable=True)
    metadata_json = Column(Text, nullable=True)

    chunks = relationship("Chunk", back_populates="pdf_document", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<PDFDocument(id={self.id}, filename={self.filename!r}, pages={self.page_count})>"


class Chunk(Base):
    """Textbook chunk record"""

    __tablename__ = "chunks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    pdf_document_id = Column(Integer, ForeignKey("pdf_documents.id"), nullable=False, index=True)
    chunk_id = Column(String(100), nullable=False)
    chapter = Column(String(500), nullable=True)
    system = Column(String(200), nullable=True)
    disease = Column(String(500), nullable=True)
    page_start = Column(Integer, default=0)
    page_end = Column(Integer, default=0)
    text_content = Column(Text, nullable=True)
    word_count = Column(Integer, default=0)
    created_time = Column(DateTime, default=datetime.now, nullable=False)

    pdf_document = relationship("PDFDocument", back_populates="chunks")

    def __repr__(self) -> str:
        return f"<Chunk(id={self.id}, chunk_id={self.chunk_id!r}, disease={self.disease!r})>"


class ChunkDisease(Base):
    """Many-to-many association between Chunks and Diseases"""

    __tablename__ = "chunk_disease"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chunk_id = Column(Integer, ForeignKey("chunks.id"), nullable=False, index=True)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=False, index=True)
    disease_name = Column(String(500), nullable=False)
    created_time = Column(DateTime, default=datetime.now, nullable=False)

    chunk = relationship("Chunk", backref="disease_links")
    disease = relationship("Disease", backref="chunk_links")

    def __repr__(self) -> str:
        return f"<ChunkDisease(chunk_id={self.chunk_id}, disease_id={self.disease_id}, name={self.disease_name!r})>"


class System(Base):
    """医学系统"""
    __tablename__ = "systems"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False, unique=True)
    created_time = Column(DateTime, default=datetime.now, nullable=False)
    organs = relationship("Organ", back_populates="system", cascade="all, delete-orphan")
 
    def __repr__(self):
        return f"<System(id={self.id}, name={self.name!r})>"
 
 
class Organ(Base):
    """医学器官"""
    __tablename__ = "organs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    system_id = Column(Integer, ForeignKey("systems.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    created_time = Column(DateTime, default=datetime.now, nullable=False)
    system = relationship("System", back_populates="organs")
    __table_args__ = (UniqueConstraint("system_id", "name"),)
 
    def __repr__(self):
        return f"<Organ(id={self.id}, system_id={self.system_id}, name={self.name!r})>"
 
 
class Disease(Base):
    """Disease knowledge base"""

    __tablename__ = "diseases"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(500), nullable=False, index=True)
    definition = Column(Text, nullable=True)
    pathology = Column(Text, nullable=True)
    image_techniques = Column(Text, nullable=True)
    xray_findings = Column(Text, nullable=True)
    ct_findings = Column(Text, nullable=True)
    mri_findings = Column(Text, nullable=True)
    enhancement_features = Column(Text, nullable=True)
    differential_diagnosis = Column(Text, nullable=True)
    high_freq_points = Column(Text, nullable=True)
    source_chunk_ids = Column(Text, nullable=True)
    canonical_name = Column(String(500), nullable=True)
    aliases = Column(Text, nullable=True)
    parent_disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=True, index=True)
    parent = relationship("Disease", remote_side="Disease.id", backref="children", foreign_keys=[parent_disease_id])
    disease_level = Column(String(20), nullable=True)
    hierarchy_path = Column(Text, nullable=True)
    created_time = Column(DateTime, default=datetime.now, nullable=False)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now, nullable=False)
    # 疾病清洗（V2.1）
    is_noise = Column("is_noise", Boolean, default=False, nullable=False)
    clean_status = Column("clean_status", String(20), default="pending")
    clean_notes = Column("clean_notes", Text, nullable=True)
    discipline = Column("discipline", String(100), nullable=True)
    system_name = Column("system_name", String(200), nullable=True)
    organ_name = Column("organ_name", String(200), nullable=True)
    cleaned_at = Column("cleaned_at", DateTime, nullable=True)

    def __repr__(self) -> str:
        return f"<Disease(id={self.id}, name={self.name!r})>"

    # 系统树（V2.3）
    system_id = Column(Integer, ForeignKey("systems.id"), nullable=True, index=True)
    organ_id = Column(Integer, ForeignKey("organs.id"), nullable=True, index=True)
    system_ref = relationship("System", backref="diseases")
    organ_ref = relationship("Organ", backref="diseases")
 

class DiseaseFeature(Base):
    """Disease imaging features by modality"""

    __tablename__ = "disease_features"

    id = Column(Integer, primary_key=True, autoincrement=True)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=False, index=True)
    modality = Column(String(50), nullable=False)
    description = Column(Text, nullable=True)
    created_time = Column(DateTime, default=datetime.now, nullable=False)

    disease = relationship("Disease", backref="features")

    def __repr__(self) -> str:
        return f"<DiseaseFeature(disease_id={self.disease_id}, modality={self.modality!r})>"


class ImagingSign(Base):
    """Imaging sign"""

    __tablename__ = "imaging_signs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=False, index=True)
    name = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    modality = Column(String(50), nullable=True)
    created_time = Column(DateTime, default=datetime.now, nullable=False)

    disease = relationship("Disease", backref="signs")

    def __repr__(self) -> str:
        return f"<ImagingSign(id={self.id}, name={self.name!r})>"


class ExamPoint(Base):
    """High-frequency exam point"""

    __tablename__ = "exam_points"

    id = Column(Integer, primary_key=True, autoincrement=True)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    point_type = Column(String(100), nullable=True)
    created_time = Column(DateTime, default=datetime.now, nullable=False)

    disease = relationship("Disease", backref="exam_points")

    def __repr__(self) -> str:
        return f"<ExamPoint(id={self.id}, disease_id={self.disease_id})>"


class FlashCard(Base):
    """Anki flashcard"""

    __tablename__ = "flashcards"

    id = Column(Integer, primary_key=True, autoincrement=True)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=False, index=True)
    card_type = Column(String(50), nullable=False)
    front = Column(Text, nullable=False)
    back = Column(Text, nullable=False)
    tags = Column(String(500), nullable=True)
    created_time = Column(DateTime, default=datetime.now, nullable=False)

    disease = relationship("Disease", backref="flashcards")

    def __repr__(self) -> str:
        return f"<FlashCard(id={self.id}, type={self.card_type!r})>"


class ExamQuestion(Base):
    """Exam question"""

    __tablename__ = "exam_questions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    question_type = Column(String(50), nullable=False)
    question_text = Column(Text, nullable=False)
    options = Column(Text, nullable=True)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, nullable=True)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=True, index=True)
    chapter = Column(String(500), nullable=True)
    system = Column(String(200), nullable=True)
    source_pdf = Column(String(500), nullable=True)
    page_number = Column(Integer, nullable=True)
    difficulty = Column(String(20), nullable=True)
    created_time = Column(DateTime, default=datetime.now, nullable=False)

    disease = relationship("Disease", backref="exam_questions")

    def __repr__(self) -> str:
        return f"<ExamQuestion(id={self.id}, type={self.question_type!r})>"


class Highlight(Base):
    """PDF text highlight/annotation"""

    __tablename__ = "highlight"

    highlight_id = Column(Integer, primary_key=True, autoincrement=True)
    pdf_document_id = Column(Integer, ForeignKey("pdf_documents.id"), nullable=False, index=True)
    page = Column(Integer, nullable=False)
    selected_text = Column(Text, nullable=False)
    highlight_color = Column(String(20), nullable=False)
    x0 = Column(Float, nullable=True)
    y0 = Column(Float, nullable=True)
    x1 = Column(Float, nullable=True)
    y1 = Column(Float, nullable=True)
    note = Column(Text, nullable=True)
    tags = Column(String(500), nullable=True)
    created_time = Column(DateTime, default=datetime.now, nullable=False)

    pdf_document = relationship("PDFDocument", backref="highlights")

    def __repr__(self) -> str:
        return f"<Highlight(id={self.highlight_id}, page={self.page}, color={self.highlight_color!r})>"


class Favorite(Base):
    """Favorites"""

    __tablename__ = "favorites"

    favorite_id = Column(Integer, primary_key=True, autoincrement=True)
    favorite_type = Column(String(50), nullable=False)
    title = Column(String(500), nullable=False)
    content = Column(Text, nullable=True)
    source_pdf = Column(String(500), nullable=True)
    page = Column(Integer, nullable=True)
    disease = Column(String(200), nullable=True)
    tag = Column(String(100), nullable=False, default="必考")
    created_time = Column(DateTime, default=datetime.now, nullable=False)

    def __repr__(self) -> str:
        return f"<Favorite(id={self.favorite_id}, type={self.favorite_type!r})>"


class WrongQuestion(Base):
    """Wrong question notebook"""

    __tablename__ = "wrong_questions"

    question_id = Column(Integer, primary_key=True, autoincrement=True)
    question_text = Column(Text, nullable=False)
    user_answer = Column(Text, nullable=True)
    correct_answer = Column(Text, nullable=False)
    wrong_count = Column(Integer, default=0)
    correct_count = Column(Integer, default=0)
    last_review_time = Column(DateTime, nullable=True)
    source_pdf = Column(String(500), nullable=True)
    page = Column(Integer, nullable=True)
    chapter = Column(String(500), nullable=True)
    disease = Column(String(200), nullable=True)
    question_source = Column(String(50), nullable=True)
    created_time = Column(DateTime, default=datetime.now, nullable=False)

    def __repr__(self) -> str:
        return f"<WrongQuestion(id={self.question_id}, wrong={self.wrong_count})>"


class ReviewSchedule(Base):
    """Spaced repetition review schedule"""

    __tablename__ = "review_schedule"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_item_type = Column(String(50), nullable=False)
    source_item_id = Column(Integer, nullable=False)
    title = Column(String(500), nullable=True)
    front = Column(Text, nullable=True)
    back = Column(Text, nullable=True)
    last_review_time = Column(DateTime, nullable=True)
    next_review_time = Column(DateTime, nullable=True)
    interval = Column(Integer, default=0)
    easiness_factor = Column(Float, default=2.5)
    repetition_count = Column(Integer, default=0)
    total_correct = Column(Integer, default=0)
    total_wrong = Column(Integer, default=0)
    created_time = Column(DateTime, default=datetime.now, nullable=False)
    fsrs_data = Column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<ReviewSchedule(id={self.id}, type={self.source_item_type!r}, interval={self.interval})>"
    is_noise = Column(Boolean, default=False, nullable=False)
    clean_status = Column(String(20), default="pending")
    clean_notes = Column(Text, nullable=True)
    discipline = Column(String(100), nullable=True)
    system_name = Column(String(200), nullable=True)
    organ_name = Column(String(200), nullable=True)
    cleaned_at = Column(DateTime, nullable=True)


class MedicalConcept(Base):
    """医学术语词典条目"""
    __tablename__ = "medical_concepts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(500), nullable=False, index=True)
    normalized_name = Column(String(500), nullable=True, index=True)
    type = Column(String(50), nullable=False, index=True)
    aliases = Column(Text, nullable=True)
    source = Column(String(100), nullable=True)
    source_ref = Column(Text, nullable=True)
    confidence = Column(Float, default=0.5)
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)
 
 
class CanonicalDisease(Base):
    """经典疾病筛选结果"""
    __tablename__ = "canonical_diseases"
    id = Column(Integer, primary_key=True, autoincrement=True)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=False, index=True)
    name = Column(String(500), nullable=False)
    aliases = Column(Text, nullable=True)
    score = Column(Float, default=0.0)
    is_core = Column(Boolean, default=False)
    core_level = Column(Integer, default=2)  # 0=最核心(规则272), 1=一级(AI新增), 2=次级
    source_chunk_ids = Column(Text, nullable=True)
    # 冗余存储，便于快速读取
    type = Column(String(50), default="disease")
    created_time = Column(DateTime, default=datetime.now)
    updated_time = Column(DateTime, default=datetime.now, onupdate=datetime.now)
    disease = relationship("Disease", backref="canonical_entry")
    
    def __repr__(self):
        return f"<CanonicalDisease(id={self.id}, name={self.name!r}, score={self.score})>"
    __table_args__ = (UniqueConstraint("name", "type", name="uq_concept_name_type"),)

    def __repr__(self):
        return f"<MedicalConcept(id={self.id}, name={self.name!r}, type={self.type!r})>"
