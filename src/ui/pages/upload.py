"""PDF教材上传与解析页面"""

from __future__ import annotations

import shutil
from pathlib import Path

import streamlit as st
from loguru import logger

from src.config.settings import settings
from src.database.connection import get_session
from src.database.models import PDFDocument
from src.ingest.pdf_ingestor import PDFIngestor
from src.ui.components import page_header



def render():
    page_header("📄 教材导入系统", "上传并导入医学教材PDF")
    st.markdown("上传PDF教材文件，系统将自动提取文本、统计页数字数并保存到知识库。")

    # 初始化数据库
    ingestor = PDFIngestor(upload_dir=settings.upload_dir)

    # ── 上传区域 ──────────────────────────────
    uploaded_files = st.file_uploader(
        "选择PDF文件（支持多选）",
        type="pdf",
        accept_multiple_files=True,
        help="支持普通PDF、扫描PDF（需配合OCR）、大文件PDF",
    )

    if uploaded_files:
        # 显示处理进度
        progress_bar = st.progress(0, text="准备处理...")
        status_placeholder = st.empty()
        results_container = st.container()

        with results_container:
            results_summary = []

            for idx, uploaded_file in enumerate(uploaded_files):
                status_placeholder.info(f"正在处理 ({idx + 1}/{len(uploaded_files)}): {uploaded_file.name}")

                # 保存上传文件到本地
                save_path = settings.upload_dir / uploaded_file.name
                with open(save_path, "wb") as f:
                    shutil.copyfileobj(uploaded_file, f)

                # 解析PDF
                session = get_session()
                try:
                    result, doc = ingestor.process_and_save(
                        filepath=save_path,
                        session=session,
                        book_name=uploaded_file.name.rsplit(".", 1)[0],
                    )

                    # 返回解析结果
                    if result.success and doc:
                        results_summary.append({
                            "文件名": result.filename,
                            "页数": result.page_count,
                            "字数": result.word_count,
                            "文件大小(MB)": round(Path(result.filepath).stat().st_size / (1024 * 1024), 2),
                            "作者": result.author or "—",
                            "教材名称": result.book_name or "—",
                            "状态": "✅ 导入成功",
                        })
                    else:
                        results_summary.append({
                            "文件名": uploaded_file.name,
                            "页数": "—",
                            "字数": "—",
                            "文件大小(MB)": "—",
                            "作者": "—",
                            "教材名称": "—",
                            "状态": f"❌ {result.error_message}",
                        })
                except Exception as e:
                    logger.error(f"处理文件失败 [{uploaded_file.name}]: {e}")
                    results_summary.append({
                        "文件名": uploaded_file.name,
                        "页数": "—",
                        "字数": "—",
                        "文件大小(MB)": "—",
                        "作者": "—",
                        "教材名称": "—",
                        "状态": f"❌ 处理异常: {e}",
                    })
                finally:
                    session.close()

                # 更新进度
                progress_bar.progress((idx + 1) / len(uploaded_files), text=f"已完成 {idx + 1}/{len(uploaded_files)}")

            # 显示结果表格
            if results_summary:
                st.subheader("📊 处理结果汇总")
                st.dataframe(results_summary, use_container_width=True, hide_index=True)

                success_count = sum(1 for r in results_summary if "✅" in r["状态"])
                fail_count = sum(1 for r in results_summary if "❌" in r["状态"])
                st.success(f"处理完成：成功 {success_count} 个，失败 {fail_count} 个")

            progress_bar.empty()
            status_placeholder.empty()

    # ── 已导入教材列表 ──────────────────────────
    st.divider()
    st.subheader("📚 已导入教材")

    session = get_session()
    try:
        documents = session.query(PDFDocument).order_by(PDFDocument.upload_time.desc()).all()

        if not documents:
            st.info("尚未导入任何教材，请上传PDF文件。")
        else:
            # 转成可读格式
            data = []
            for doc in documents:
                data.append({
                    "ID": doc.id,
                    "教材名称": doc.book_name or doc.filename,
                    "文件名": doc.filename,
                    "页数": doc.page_count,
                    "字数": doc.word_count,
                    "作者": doc.author or "—",
                    "上传时间": doc.upload_time.strftime("%Y-%m-%d %H:%M"),
                })

            col1, col2, col3, col4, col5 = st.columns(5)
            col1.metric("📁 教材总数", len(documents))
            col2.metric("📄 总页数", sum(d.page_count for d in documents))
            col3.metric("📝 总字数", sum(d.word_count for d in documents))
            col4.metric("🕐 最新上传", documents[0].upload_time.strftime("%m-%d %H:%M"))
            if len(documents) > 1:
                col5.metric("📦 总文件大小", "—")  # 后面可以加

            st.dataframe(data, use_container_width=True, hide_index=True)

    finally:
        session.close()
