"""PDF 在线阅读器页面"""
from __future__ import annotations
import streamlit as st
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.database.models import PDFDocument, Highlight
from src.reader.pdf_reader import PDFReaderService, COLOR_NAMES
from src.ui.components import page_header


def render():
    page_header("📖 PDF 教材阅读器", "在线阅读医学教材")
    st.markdown("\u652f\u6301\u9ad8\u4eae\u6807\u8bb0\u3001\u7b14\u8bb0\u3001\u6807\u7b7e\u3002\u6240\u6709\u6807\u8bb0\u6c38\u4e45\u4fdd\u5b58\u3002")
    settings.ensure_dirs(); init_db()
    session = get_session()
    try:
        docs = session.query(PDFDocument).order_by(PDFDocument.upload_time.desc()).all()
        if not docs: st.info("\u8fd8\u6ca1\u6709\u5bfc\u5165\u6559\u6750\uff0c\u8bf7\u5148\u5728\u300c\u6559\u6750\u5bfc\u5165\u300d\u9875\u9762\u4e0a\u4f20PDF\u6587\u4ef6\u3002"); return
        doc_names = {d.id: d.book_name or d.filename for d in docs}
        sel_id = st.sidebar.selectbox("\u9009\u62e9\u6559\u6750", list(doc_names.keys()), format_func=lambda x: doc_names[x])
        doc = session.query(PDFDocument).filter(PDFDocument.id == sel_id).first()
        if not doc: return
        total_pages = doc.page_count or PDFReaderService.get_page_count(doc.filepath)
        if "page" not in st.session_state: st.session_state.page = 1
        if st.session_state.page > total_pages: st.session_state.page = 1
        page = st.session_state.page
        col1, col2, col3, col4 = st.sidebar.columns([1,1,2,1])
        if col1.button("\u25c0", use_container_width=True): st.session_state.page = max(1, page-1); st.rerun()
        if col2.button("\u25b6", use_container_width=True): st.session_state.page = min(total_pages, page+1); st.rerun()
        page_input = col3.number_input("", min_value=1, max_value=total_pages, value=page, label_visibility="collapsed")
        if page_input != page: st.session_state.page = page_input; st.rerun()
        col4.caption(f"/ {total_pages}")
        annotations = PDFReaderService.get_annotations(session, doc.id, page=page)
        with st.container(border=True):
            try:
                img_bytes = PDFReaderService.render_page(doc.filepath, page, dpi=120, annotations=annotations)
                st.image(img_bytes, use_container_width=True)
            except Exception as e: st.error(f"\u9875\u9762\u52a0\u8f7d\u5931\u8d25: {e}")
        st.sidebar.divider()
        st.sidebar.markdown("### \u6dfb\u52a0\u6807\u8bb0")
        sel_text = st.sidebar.text_input("\u9009\u4e2d\u6587\u672c", placeholder="\u8f93\u5165\u8981\u9ad8\u4eae\u7684\u6587\u672c")
        sel_color = st.sidebar.radio("\u9ad8\u4eae\u989c\u8272", COLOR_NAMES, horizontal=True, format_func=lambda x: f"\U0001f7e1 {x}" if x=="yellow" else f"\U0001f534 {x}" if x=="red" else f"\U0001f535 {x}" if x=="blue" else f"\U0001f7e2 {x}")
        note_text = st.sidebar.text_area("\u7b14\u8bb0", placeholder="\u5f85\u8003\u2026")
        tag_text = st.sidebar.text_input("\u6807\u7b7e", placeholder="\u91cd\u70b9,\u8003\u70b9")
        if st.sidebar.button("\u2714 \u6dfb\u52a0\u6807\u8bb0", type="primary", use_container_width=True):
            if sel_text:
                PDFReaderService.add_annotation(session, doc.id, page, sel_text, sel_color, note=note_text, tags=tag_text, filepath=doc.filepath)
                st.sidebar.success("\u6807\u8bb0\u5df2\u6dfb\u52a0"); st.rerun()
        st.sidebar.divider()
        st.sidebar.markdown("### \u5f53\u524d\u9875\u6807\u8bb0")
        page_anns = PDFReaderService.get_annotations(session, doc.id, page=page)
        if not page_anns: st.sidebar.caption("\u65e0")
        else:
            for ann in page_anns:
                c = ann.highlight_color
                icon = {"yellow":"\U0001f7e1","red":"\U0001f534","blue":"\U0001f535","green":"\U0001f7e2"}.get(c,"\U000026ab")
                st.sidebar.caption(f"{icon} {ann.selected_text[:30]}{'..' if len(ann.selected_text)>30 else ''}")
                if ann.note: st.sidebar.caption(f"\u2712 {ann.note[:40]}", help=ann.note)
                if st.sidebar.button(f"\u2716 \u5220\u9664", key=f"del_{ann.id}", use_container_width=True):
                    PDFReaderService.delete_annotation(session, ann.id); st.rerun()
        st.sidebar.divider()
        st.sidebar.markdown("### \u641c\u7d22\u6807\u8bb0")
        search_q = st.sidebar.text_input("\u641c\u7d22", placeholder="\u641c\u7d22\u6587\u672c/\u7b14\u8bb0")
        if search_q:
            results = PDFReaderService.search_annotations(session, doc.id, search_q)
            if results:
                for r in results[:5]:
                    st.sidebar.caption(f"\u7b2c{r.page}\u9875: {r.selected_text[:20]}")
            else: st.sidebar.caption("\u65e0\u7ed3\u679c")
    finally: session.close()
