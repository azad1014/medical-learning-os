"""复习页面"""
from __future__ import annotations
import streamlit as st
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.review.review_service import ReviewService, QUALITY_NAMES
from src.ui.components import page_header

def render():
    page_header("🔄 间隔重复复习", "基于SM-2算法的智能复习")
    settings.ensure_dirs();init_db();session=get_session()
    try:
        t1,t2,t3,t4=st.tabs(["\U0001f504 今日复习","\U0001f4c5 计划","\U0001f4e5 导入","\U0001f4ca 统计"])
        with t1:
            due=ReviewService.get_due(session);s=ReviewService.get_stats(session)
            st.metric("今日待复习",s["due"])
            if not due:st.info("暂无")
            else:
                if "ri" not in st.session_state:st.session_state.ri=0
                idx=st.session_state.ri
                if idx>=len(due):st.session_state.ri=0;idx=0;st.rerun()
                item=due[idx];st.progress((idx+1)/len(due),text=f"{idx+1}/{len(due)}")
                with st.container(border=True):
                    st.markdown(f"### {item.front or item.title}")
                    if "sa" not in st.session_state:st.session_state.sa=False
                    if st.button("显示答案",use_container_width=True) or st.session_state.sa:
                        st.session_state.sa=True;st.success(f"### {item.back or ''}")
                        st.caption(f"间隔:{item.interval}天 | 易度:{item.easiness_factor}")
                        c=st.columns(4)
                        for i,n in enumerate(QUALITY_NAMES):
                            if c[i].button(n,key=f"q_{n}_{item.id}",use_container_width=True):
                                ReviewService.review(session,item.id,n)
                                st.session_state.sa=False;st.session_state.ri=idx+1;st.rerun()
        with t2:
            for p in ReviewService.get_plan(session,14):
                st.metric("今天" if p["is_today"] else p["date"],f"{p['count']}个")
        with t3:
            a,b,c=st.columns(3)
            if a.button("导入闪卡",use_container_width=True):ReviewService.import_fc(session);st.rerun()
            if b.button("导入错题",use_container_width=True):ReviewService.import_wq(session);st.rerun()
            if c.button("导入收藏",use_container_width=True):ReviewService.import_fav(session);st.rerun()
        with t4:
            s=ReviewService.get_stats(session)
            if s["total"]:st.metric("总项目",s["total"]);st.metric("待复习",s["due"]);st.metric("今日已复习",s["reviewed_today"]);st.metric("正确率",f"{s['accuracy']}%")
            else:st.info("无数据")
    finally:session.close()
