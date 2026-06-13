"""向量数据库页面"""

from __future__ import annotations

import streamlit as st
from loguru import logger

from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.database.models import Chunk
from src.embeddings.embedding_service import EmbeddingService
from src.embeddings.vector_store import VectorStoreService
from src.ui.components import page_header



def render():
    page_header("🗄️ 向量数据库", "管理知识向量库")
    st.markdown("基于 ChromaDB + BGE-M3 的语义检索系统。")

    settings.ensure_dirs()
    init_db()

    tab1, tab2, tab3 = st.tabs(["📊 概览", "🔍 语义检索", "⚙️ 管理"])

    embedding_service = EmbeddingService()
    vector_store = VectorStoreService(embedding_service=embedding_service)

    # ── Tab 1: 概览 ──────────────────────────
    with tab1:
        st.subheader("📊 向量库状态")

        try:
            stats = vector_store.get_stats()
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("🧩 向量总数", stats.total_vectors)
            col2.metric("💾 数据库大小", f"{stats.db_size_mb:.2f} MB")
            col3.metric("🤖 Embedding 模型", stats.embedding_model.split("/")[-1])
            col4.metric("📐 向量维度", stats.embedding_dimension)

            st.caption(f"存储路径: {stats.db_path}")

            # 模型状态
            model_available = EmbeddingService.is_model_available()
            if model_available:
                st.success("✅ sentence-transformers 已安装，BGE-M3 模型可用")
            else:
                st.warning(
                    "⚠️ sentence-transformers 未安装。安装后才能使用 Embedding 功能。"
                )

        except Exception as e:
            st.error(f"无法获取向量库状态: {e}")

    # ── Tab 2: 语义检索 ──────────────────────────
    with tab2:
        st.subheader("🔍 语义检索测试")
        st.markdown("输入查询文本，检索最相关的 Chunk。")

        query = st.text_input(
            "查询内容",
            placeholder="例：肺癌典型CT表现是什么？",
            key="vector_search_query",
        )

        col_k, _ = st.columns([1, 3])
        k = col_k.number_input("返回结果数", min_value=1, max_value=50, value=5)

        if query and st.button("🔍 检索", type="primary"):
            if not EmbeddingService.is_model_available():
                st.error("sentence-transformers 未安装，无法执行检索。")
            else:
                with st.spinner("正在检索..."):
                    try:
                        result = vector_store.search(query, k=k)
                        if result.total_results == 0:
                            st.info("未找到相关结果。请先添加向量。")
                        else:
                            st.success(f"检索到 {result.total_results} 个结果 ({result.search_time_ms:.0f}ms)")
                            for i, chunk in enumerate(result.chunks):
                                meta = chunk.get("metadata", {})
                                with st.container(border=True):
                                    st.markdown(f"**结果 {i + 1}** (距离: {chunk.get('distance', 0):.4f})")
                                    if meta.get("source_pdf"):
                                        st.caption(
                                            f"📄 {meta.get('source_pdf')} | "
                                            f"📖 {meta.get('chapter', '')} | "
                                            f"🦠 {meta.get('disease', '')} | "
                                            f"📄 第 {meta.get('page_start', '')}-{meta.get('page_end', '')}页"
                                        )
                                    text = chunk.get("text", "")
                                    st.text_area("内容", text[:500], height=100, label_visibility="collapsed")

                    except Exception as e:
                        st.error(f"检索失败: {e}")

        st.divider()
        st.subheader("📄 随机样本")

        if st.button("🎲 获取随机 Chunk"):
            try:
                result = vector_store.search_random(k=5)
                if result.total_results == 0:
                    st.info("向量库为空，请先添加数据。")
                else:
                    for i, chunk in enumerate(result.chunks):
                        meta = chunk.get("metadata", {})
                        with st.container(border=True):
                            st.markdown(f"**样本 {i + 1}** (ID: {chunk.get('id', '')})")
                            if meta:
                                meta_text = " | ".join(
                                    f"{k}: {v}" for k, v in meta.items() if v
                                )
                                st.caption(meta_text)
                            text = chunk.get("text", "")
                            if text:
                                st.text_area("", text[:300], height=80, label_visibility="collapsed")

            except Exception as e:
                st.error(f"获取随机样本失败: {e}")

    # ── Tab 3: 管理 ──────────────────────────
    with tab3:
        st.subheader("⚙️ 向量库管理")

        col_a, col_b = st.columns(2)

        with col_a:
            if st.button("🚀 从数据库重建索引", type="primary", use_container_width=True):
                if not EmbeddingService.is_model_available():
                    st.error("sentence-transformers 未安装，无法生成 Embedding。")
                else:
                    with st.spinner("正在建立索引（可能需要较长时间）..."):
                        try:
                            session = get_session()
                            try:
                                count = vector_store.rebuild(session)
                                st.success(f"✅ 重建完成！已添加 {count} 个向量。")
                            finally:
                                session.close()
                        except Exception as e:
                            st.error(f"重建失败: {e}")

        with col_b:
            if st.button("🗑️ 清空向量库", use_container_width=True):
                with st.spinner("正在清空..."):
                    try:
                        vector_store.reset()
                        st.success("✅ 向量库已清空。")
                    except Exception as e:
                        st.error(f"清空失败: {e}")

        st.divider()

        # 增量添加
        st.subheader("📥 增量添加新 Chunk")
        if st.button("添加未索引的 Chunk", use_container_width=True):
            if not EmbeddingService.is_model_available():
                st.error("sentence-transformers 未安装。")
            else:
                with st.spinner("正在添加..."):
                    try:
                        session = get_session()
                        try:
                            existing_ids = set()
                            if vector_store.count() > 0:
                                resp = vector_store.collection.get(limit=10000)
                                existing_ids = set(resp["ids"]) if resp.get("ids") else set()

                            all_chunks = session.query(Chunk).all()
                            new_count = 0
                            for chunk in all_chunks:
                                cid = f"chunk_{chunk.id}"
                                if cid not in existing_ids:
                                    vector_store.add_chunk_from_db(chunk)
                                    new_count += 1

                            st.success(f"✅ 新增 {new_count} 个向量，共 {vector_store.count()} 个。")
                        finally:
                            session.close()
                    except Exception as e:
                        st.error(f"增量添加失败: {e}")
