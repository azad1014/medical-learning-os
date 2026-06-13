import sys; sys.path.insert(0,".")

content = r"""首页仪表盘"""
import streamlit as st
from src.database.connection import get_session
from src.ui.components import page_header
from sqlalchemy import text


def _nav(page):
    st.session_state._page = page
    st.rerun()


def render():
    page_header("医学学习系统", "Dashboard")
    s = get_session()

    # Stats
    d_cnt = s.execute(text("SELECT COUNT(*) FROM disease_v2 WHERE status='verified'")).scalar() or 0
    f_cnt = s.execute(text("SELECT COUNT(*) FROM flashcards")).scalar() or 0
    q_cnt = s.execute(text("SELECT COUNT(*) FROM exam_questions")).scalar() or 0
    r_cnt = s.execute(text("SELECT COUNT(*) FROM review_schedule WHERE next_review_time <= datetime('now')")).scalar() or 0

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(f"""<div style="background:#E8F4F8;border-radius:10px;padding:16px;text-align:center">
            <div style="font-size:28px;font-weight:700;color:#2E86AB">{d_cnt}</div>
            <div style="font-size:13px;color:#555">疾病</div></div>""", unsafe_allow_html=True)
    with col2:
        st.markdown(f"""<div style="background:#FFF3E0;border-radius:10px;padding:16px;text-align:center">
            <div style="font-size:28px;font-weight:700;color:#E67E22">{f_cnt}</div>
            <div style="font-size:13px;color:#555">闪卡</div></div>""", unsafe_allow_html=True)
    with col3:
        st.markdown(f"""<div style="background:#E8F5E9;border-radius:10px;padding:16px;text-align:center">
            <div style="font-size:28px;font-weight:700;color:#27AE60">{q_cnt}</div>
            <div style="font-size:13px;color:#555">试题</div></div>""", unsafe_allow_html=True)
    with col4:
        st.markdown(f"""<div style="background:#FFF0F0;border-radius:10px;padding:16px;text-align:center">
            <div style="font-size:28px;font-weight:700;color:#E74C3C">{r_cnt}</div>
            <div style="font-size:13px;color:#555">待复习</div></div>""", unsafe_allow_html=True)

    st.markdown("---")

    # System breakdown
    st.markdown("### 系统分布")
    sys_rows = s.execute(text("SELECT system_name, COUNT(*) as cnt FROM disease_v2 WHERE system_name!='' AND system_name IS NOT NULL AND status='verified' GROUP BY system_name ORDER BY cnt DESC")).fetchall()
    cols = st.columns(3)
    max_cnt = max((r[1] for r in sys_rows), default=1)
    for i, (sys_name, cnt) in enumerate(sys_rows):
        pct = cnt / max_cnt * 100
        bar_color = ["#2E86AB", "#27AE60", "#E67E22", "#E74C3C", "#8E44AD", "#2980B9", "#1ABC9C"][i % 7]
        col_idx = i % 3
        with cols[col_idx]:
            bar = f"""<div style="margin:4px 0;display:flex;align-items:center">
                <span style="width:80px;font-size:12px;white-space:nowrap;overflow:hidden">{sys_name}</span>
                <div style="flex:1;height:16px;background:#eee;border-radius:8px;margin:0 6px">
                    <div style="width:{pct}%;height:100%;background:{bar_color};border-radius:8px"></div>
                </div>
                <span style="font-size:12px;color:#666;min-width:30px;text-align:right">{cnt}</span>
            </div>"""
            st.markdown(bar, unsafe_allow_html=True)

    st.markdown("---")

    # Quick navigation cards
    st.markdown("### 快速入口")
    nav_items = [
        ("闪卡学习", "🎃 闪卡", "翻牌记忆训练", "#E8F4F8", "#2E86AB"),
        ("试题练习", "📝 试题", "单题训练与考试", "#FFF3E0", "#E67E22"),
        ("考试模拟", "📚 考试模式", "限时模拟考试", "#E8F5E9", "#27AE60"),
        ("循环复习", "🔄 复习", "间隔重复复习", "#FFF0F0", "#E74C3C"),
        ("AI 问答", "🤖 AI 问答", "智能知识检索", "#F3E5F5", "#8E44AD"),
        ("知识图谱", "🕸️ 知识图谱", "疾病关系网络", "#E0F7FA", "#00838F"),
    ]
    row1, row2 = st.columns(3), st.columns(3)
    for idx, (label, page, desc, bg, color) in enumerate(nav_items):
        col = (row1 if idx < 3 else row2)[idx % 3]
        with col:
            if st.button(f"  {label}", key=f"home_{page}", use_container_width=True):
                _nav(page)
                st.rerun()
            st.caption(desc)

    s.close()
"""
open("src/ui/pages/home.py","w",encoding="utf-8").write(content)
print("Created home.py")
