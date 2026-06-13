"""PDF 在线阅读器 + 标注系统"""
from __future__ import annotations
import io, json, time, re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
import fitz  # PyMuPDF
from loguru import logger
from src.database.models import Highlight

HIGHLIGHT_COLORS = {
    "yellow": (255, 255, 0, 120),
    "red": (255, 0, 0, 90),
    "blue": (30, 120, 255, 90),
    "green": (0, 200, 0, 90),
}
COLOR_NAMES = list(HIGHLIGHT_COLORS.keys())

class PDFReaderService:
    @staticmethod
    def render_page(filepath: str | Path, page_num: int, dpi: int = 150, annotations: Optional[list] = None) -> bytes:
        doc = fitz.open(filepath)
        try:
            page = doc.load_page(max(0, page_num - 1))
            pix = page.get_pixmap(dpi=dpi)
            img_bytes = pix.tobytes("png")
            if annotations:
                from PIL import Image, ImageDraw
                img = Image.open(io.BytesIO(img_bytes))
                draw = ImageDraw.Draw(img, "RGBA")
                scale = pix.width / max(page.rect.width, 1)
                for ann in annotations:
                    if ann.x0 is not None and ann.y0 is not None:
                        color = HIGHLIGHT_COLORS.get(ann.highlight_color, (255, 255, 0, 120))
                        x0, y0 = int(ann.x0 * scale), int(ann.y0 * scale)
                        x1, y1 = int(ann.x1 * scale), int(ann.y1 * scale)
                        draw.rectangle([x0, y0, x1, y1], fill=color)
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                img_bytes = buf.getvalue()
            return img_bytes
        finally:
            doc.close()

    @staticmethod
    def get_page_count(filepath: str | Path) -> int:
        doc = fitz.open(filepath)
        try: return doc.page_count
        finally: doc.close()

    @staticmethod
    def find_text_position(filepath: str | Path, page_num: int, text: str) -> list[dict]:
        doc = fitz.open(filepath)
        try:
            page = doc.load_page(max(0, page_num - 1))
            rects = page.search_for(text)
            return [{"x0": r.x0, "y0": r.y0, "x1": r.x1, "y1": r.y1} for r in rects]
        finally:
            doc.close()

    @staticmethod
    def add_annotation(session, pdf_id: int, page: int, selected_text: str, color: str, note: str = "", tags: str = "", filepath: Optional[str] = None) -> Highlight:
        x0 = y0 = x1 = y1 = None
        if filepath:
            positions = PDFReaderService.find_text_position(filepath, page, selected_text)
            if positions:
                p = positions[0]
                x0, y0, x1, y1 = p["x0"], p["y0"], p["x1"], p["y1"]
        ann = Highlight(pdf_document_id=pdf_id, page=page, selected_text=selected_text, highlight_color=color, x0=x0, y0=y0, x1=x1, y1=y1, note=note, tags=tags)
        session.add(ann); session.commit()
        logger.info(f"Annotation added: page={page}, color={color}")
        return ann

    @staticmethod
    def get_annotations(session, pdf_id: int, page: Optional[int] = None) -> list[Highlight]:
        q = session.query(Highlight).filter(Highlight.pdf_document_id == pdf_id)
        if page is not None: q = q.filter(Highlight.page == page)
        return q.order_by(Highlight.created_time.desc()).all()

    @staticmethod
    def delete_annotation(session, annotation_id: int) -> bool:
        ann = session.query(Highlight).filter(Highlight.highlight_id == annotation_id).first()
        if ann: session.delete(ann); session.commit(); return True
        return False

    @staticmethod
    def search_annotations(session, pdf_id: int, query: str) -> list[Highlight]:
        from sqlalchemy import or_
        like = f"%{query}%"
        return session.query(Highlight).filter(Highlight.pdf_document_id == pdf_id).filter(
            or_(Highlight.selected_text.like(like), Highlight.note.like(like), Highlight.tags.like(like))
        ).order_by(Highlight.created_time.desc()).all()

    @staticmethod
    def get_annotation_stats(session, pdf_id: int) -> dict:
        anns = session.query(Highlight).filter(Highlight.pdf_document_id == pdf_id).all()
        return {"total": len(anns), "by_color": {c: sum(1 for a in anns if a.highlight_color == c) for c in COLOR_NAMES}, "pages": len(set(a.page for a in anns))}
