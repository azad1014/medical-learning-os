"""医学影像学第二大脑 - 主入口"""

import streamlit as st

st.set_page_config(page_title="医学影像学第二大脑", page_icon="🏥", layout="wide")

from src.config.settings import settings
from src.database.connection import init_db
from src.ui.pages import upload, chunking, extraction, vector_db, rag, flashcards, exam_mode, exam_questions, knowledge_graph, pdf_reader, favorites, wrong_questions, review, system_tree, home
from src.ui.components import apply_global_css

# ── 初始化 ──────────────────────────────────
settings.ensure_dirs()
init_db()
apply_global_css()

# ── 侧边栏导航 ──────────────────────────────
st.sidebar.markdown("""
<div style="padding:16px 12px 4px;border-bottom:1px solid rgba(255,255,255,0.08);margin-bottom:8px;">
    <div style="font-size:1.1rem;font-weight:700;color:#FFFFFF;letter-spacing:0.5px;">🧠 第二大脑</div>
    <div style="font-size:0.7rem;color:rgba(255,255,255,0.35);margin-top:2px;">Medical Imaging AI OS</div>
</div>
""", unsafe_allow_html=True)

if st.sidebar.button("🏠 首页", key="nav_home", use_container_width=True):
    st.session_state._page = "🏠 首页"
    st.rerun()

NAV_GROUPS = [
    ("🎯 学习", [
        "📖 教材导入",
        "🩹 疾病知识库",
        "🎃 闪卡",
    ]),
    ("✍️ 练习", [
        "📝 试题",
        "📚 考试模式",
        "❌ 错题本",
        "🔄 复习",
    ]),
    ("🔍 检索", [
        "🤖 AI 问答",
        "🕸️ 知识图谱",
        "📖 阅读器",
    ]),
    ("⚙️ 系统", [
        "📄 数据管理",
        "🗄️ 向量数据库",
        "🌳 系统树",
        "⭐ 收藏夹",
    ]),
]

_all_pages = ["🏠 首页"]
for gname, items in NAV_GROUPS:
    for item in items:
        _all_pages.append(item)
if "_page" not in st.session_state:
    st.session_state._page = "🏠 首页"

for gname, items in NAV_GROUPS:
    st.sidebar.markdown(f'<div class="nav-group-title">{gname}</div>', unsafe_allow_html=True)
    for item in items:
        is_active = st.session_state._page == item
        btn_style = "background:rgba(255,255,255,0.12);border-left:3px solid #2E86AB;" if is_active else ""
        if st.sidebar.button(item, key=f"nav_{item}", use_container_width=True):
            st.session_state._page = item
            st.rerun()

st.sidebar.markdown("---")
st.sidebar.caption(f"工作目录: {settings.project_root.name}")

page = st.session_state._page

# ── 页面路由 ──────────────────────────────
if page == "🏠 首页":
    home.render()
elif page == "📖 教材导入":
    upload.render()
    chunking.render()
elif page == "🩹 疾病知识库":
    extraction.render()
elif page == "🎃 闪卡":
    flashcards.render()
elif page == "📝 试题":
    exam_questions.render()
elif page == "📚 考试模式":
    exam_mode.render()
elif page == "❌ 错题本":
    wrong_questions.render()
elif page == "🔄 复习":
    review.render()
elif page == "🤖 AI 问答":
    rag.render()
elif page == "🕸️ 知识图谱":
    knowledge_graph.render()
elif page == "📖 阅读器":
    pdf_reader.render()
elif page == "📄 数据管理":
    chunking.render()
elif page == "🗄️ 向量数据库":
    vector_db.render()
elif page == "🌳 系统树":
    system_tree.render()
elif page == "⭐ 收藏夹":
    favorites.render()