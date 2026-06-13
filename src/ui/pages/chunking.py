"""教材分块结果展示页面"""

from __future__ import annotations

import random

import streamlit as st
from loguru import logger

from src.chunking.chunker import MedicalChunker
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.database.models import Chunk, PDFDocument
from src.ingest.pdf_ingestor import PDFIngestor
from src.ui.components import page_header



def render():
    page_header("🧩 教材分块系统", "对教材进行智能分块处理")
    st.markdown("对已导入的教材进行智能分块，按 章节 → 系统 → 疾病 → 段落 的层级识别。")

    settings.ensure_dirs()
    init_db()
    session = get_session()

    try:
        documents = session.query(PDFDocument).order_by(PDFDocument.upload_time.desc()).all()

        if not documents:
            st.info("尚未导入任何教材，请先在「教材导入」页面上传PDF文件。")
            return

        # 显示已有PDF
        with st.expander("📚 已导入教材", expanded=True):
            pdf_data = []
            for doc in documents:
                chunk_count = session.query(Chunk).filter(
                    Chunk.pdf_document_id == doc.id
                ).count()
                pdf_data.append({
                    "ID": doc.id,
                    "教材名称": doc.book_name or doc.filename,
                    "页数": doc.page_count,
                    "字数": doc.word_count,
                    "已有Chunk": chunk_count,
                })
            st.dataframe(pdf_data, use_container_width=True, hide_index=True)

        # 选择PDF进行分块
        selected_ids = st.multiselect(
            "选择需要分块的教材（可多选）",
            options=[d.id for d in documents],
            format_func=lambda x: f"{next((d.book_name or d.filename for d in documents if d.id == x), '')} (ID={x})",
        )

        if selected_ids and st.button("🚀 开始智能分块", type="primary"):
            progress_bar = st.progress(0, text="准备分块...")

            for idx, doc_id in enumerate(selected_ids):
                doc = session.query(PDFDocument).filter(PDFDocument.id == doc_id).first()
                if not doc:
                    continue

                progress_bar.progress(
                    (idx) / len(selected_ids),
                    text=f"正在处理: {doc.book_name or doc.filename}",
                )

                # 清除旧chunk
                session.query(Chunk).filter(Chunk.pdf_document_id == doc_id).delete()
                session.commit()

                # 提取按页文本
                per_page_text = PDFIngestor.extract_text_by_page(doc.filepath)

                # 分块
                chunker = MedicalChunker()
                result = chunker.chunk_pdf_document(
                    per_page_text=per_page_text,
                    doc_id=doc_id,
                    session=session,
                    chunk_prefix=f"doc_{doc_id}",
                )

                # 展示结果
                st.success(
                    f"✅ {doc.book_name or doc.filename}: "
                    f"生成 {result.total_chunks} 个Chunk, "
                    f"平均 {result.avg_word_count:.0f} 字, "
                    f"识别 {len(result.detected_diseases)} 种疾病, "
                    f"层级: {', '.join(result.levels_used)}"
                )

            progress_bar.progress(1.0, text="分块完成")
            progress_bar.empty()

            # 重新查询数据库以刷新
            st.rerun()

        # ── 显示已有分块结果 ──────────────────────────
        st.divider()

        all_chunks = session.query(Chunk).order_by(Chunk.id.desc()).all()

        if not all_chunks:
            st.info("选择上方教材并点击「开始智能分块」来查看结果。")
            return

        # 统计信息
        col1, col2, col3 = st.columns(3)
        col1.metric("🧩 Chunk 总数", len(all_chunks))
        avg_words = sum(c.word_count for c in all_chunks) / len(all_chunks) if all_chunks else 0
        col2.metric("📝 平均长度", f"{avg_words:.0f} 字")

        # 所有检测到的疾病
        all_diseases = list(set(
            c.disease for c in all_chunks if c.disease
        ))
        col3.metric("🦠 识别疾病", len(all_diseases))

        # 疾病识别结果
        if all_diseases:
            st.subheader("🦠 已识别疾病列表")
            cols = st.columns(4)
            for i, disease in enumerate(sorted(all_diseases)):
                cols[i % 4].markdown(f"- {disease}")

        # 随机展示5个Chunk

        display_chunks = random.sample(all_chunks, min(5, len(all_chunks)))
        for chunk in display_chunks:
            doc_name = chunk.pdf_document.book_name if chunk.pdf_document else f"文档 {chunk.pdf_document_id}"
            with st.container(border=True):
                col_a, col_b = st.columns([1, 3])
                col_a.markdown(f"**Chunk ID**\n\n{chunk.chunk_id}")
                col_b.markdown(f"**来源**: {doc_name} | **页数**: {chunk.page_start}-{chunk.page_end}")

                meta = []
                if chunk.chapter:
                    meta.append(f"📖 章节: {chunk.chapter}")
                if chunk.system:
                    meta.append(f"🫁 系统: {chunk.system}")
                if chunk.disease:
                    meta.append(f"🦠 疾病: {chunk.disease}")
                meta.append(f"📝 字数: {chunk.word_count}")
                st.caption(" | ".join(meta))

                # 显示文本摘要
                text_preview = chunk.text_content[:300] if chunk.text_content else ""
                if text_preview:
                    st.text_area("内容预览", text_preview, height=80, label_visibility="collapsed")

    finally:
        session.close()
