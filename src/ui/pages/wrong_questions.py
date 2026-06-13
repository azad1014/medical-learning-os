"""错题本页面"""
from __future__ import annotations
import streamlit as st
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.wrong.wrong_questions_service import WrongQuestionService, WRONG_SOURCES
from src.database.models import WrongQuestion
from src.ui.components import page_header

def render():
    page_header("❌ 智能错题本", "记录模拟考试、章节测试中的错题")
    settings.ensure_dirs(); init_db(); session = get_session()
    try:
        tab1,tab2,tab3 = st.tabs(["❌ 错题列表","🔍 搜索","📊 统计"])
        with tab1:
            s = WrongQuestionService.get_stats(session)
            a,b,c = st.columns(3); a.metric("总错题",s["total"]); b.metric("错误次数",s["total_wrong"]); c.metric("未复习",s["unreviewed"])
            src_f = st.selectbox("来源",["全部"]+WRONG_SOURCES)
            ws = WrongQuestionService.get_all(session,src=src_f if src_f!="全部" else None)
            if not ws: st.info("没有错题记录")
            for w in ws[:30]:
                with st.container(border=True):
                    st.markdown(f"**{w.question_text}** *({w.question_source})*")
                    ca,cb = st.columns(2); ca.error(f"❌ {w.user_answer or ''}"); cb.success(f"✅ {w.correct_answer}")
                    st.caption(f"错误{w.wrong_count}次 | 疾病:{w.disease or '-'}")
                    c1,c2,c3 = st.columns(3)
                    if c1.button("🃏 生成闪卡",key=f"fc_{w.question_id}",use_container_width=True): WrongQuestionService.gen_flashcard(session,w.question_id); st.success("已生成"); st.rerun()
                    if c2.button("⭐ 收藏",key=f"fav_{w.question_id}",use_container_width=True): WrongQuestionService.add_to_fav(session,w.question_id); st.success("已收藏"); st.rerun()
                    if c3.button("✅ 已复习",key=f"rev_{w.question_id}",use_container_width=True): WrongQuestionService.review(session,w.question_id,ok=True); st.rerun()
        with tab2:
            q = st.text_input("搜索",placeholder="搜索题目/疾病")
            if q:
                for w in WrongQuestionService.search(session,q)[:20]:
                    with st.container(border=True): st.markdown(f"**{w.question_text}**"); st.caption(f"正确:{w.correct_answer}")
        with tab3:
            if s["total"]>0:
                for w in s["most_wrong"]: st.markdown(f"- {w.question_text[:40]} (错误{w.wrong_count}次)")
            else: st.info("无数据")
    finally: session.close()
