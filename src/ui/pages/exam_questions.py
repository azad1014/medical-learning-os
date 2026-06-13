"""试题系统 - 题库/练习/清除"""
from __future__ import annotations
import streamlit as st, json
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.database.models import ExamQuestion, WrongQuestion
from src.ui.state_persistence import save_state, load_state
from src.ui.components import page_header
from sqlalchemy import text


def render():
    page_header("试题系统", "题库 | 单题练习 | 清除")
    settings.ensure_dirs(); init_db()
    s = get_session()
    tab1, tab2 = st.tabs(["题库浏览", "练习模式"])
    sys_list = ["全部"] + [r[0] for r in s.execute(text("SELECT DISTINCT system FROM exam_questions ORDER BY 1")).fetchall()]

    with tab1:
        qs = s.query(ExamQuestion).order_by(ExamQuestion.id.desc()).all()
        st.success("共 " + str(len(qs)) + " 道试题")
        pp = 50; pg = st.session_state.get("epg", 0)
        start = pg * pp; end = min(start + pp, len(qs))
        for q in qs[start:end]:
            opts = json.loads(q.options) if q.options else {}
            with st.expander("[" + q.question_type + "] " + q.question_text[:60]):
                if opts:
                    for k, v in opts.items(): st.markdown(k + ". " + v)
                st.markdown("答案: " + q.correct_answer)
                if q.explanation: st.caption(q.explanation[:200])
                st.caption("diseaseV2.id: " + str(q.disease_id))
                if st.button("删除", key="eqd_" + str(q.id)): s.delete(q); s.commit(); st.rerun()

    with tab2:
        sf2 = st.selectbox("选择系统", sys_list, key="eq_prac")
        qs2 = s.query(ExamQuestion).order_by(ExamQuestion.id.desc()).all()
        if sf2 != "全部": qs2 = [q for q in qs2 if q.system == sf2]
        if not qs2:
            st.info("暂无试题")
        else:
            if "qi" not in st.session_state:
                try:
                    saved = load_state(s, "exam_progress")
                    if saved:
                        qi = saved.get("qi", 0)
                        qc = saved.get("qc", 0)
                        qw = saved.get("qw", 0)
                    else:
                        qi = 0; qc = 0; qw = 0
                    st.session_state.qi = qi if qi < len(qs2) else 0
                    st.session_state.qshow = False
                    st.session_state.qc = qc
                    st.session_state.qw = qw
                except:
                    st.session_state.qi = 0; st.session_state.qshow = False
                    st.session_state.qc = 0; st.session_state.qw = 0

            if st.session_state.qi >= len(qs2): st.session_state.qi = 0
            q = qs2[st.session_state.qi]
            st.query_params["eq_qi"] = str(st.session_state.qi)
            st.progress((st.session_state.qi + 1) / len(qs2))
            st.caption(str(st.session_state.qi + 1) + "/" + str(len(qs2))
                       + " | 正确 " + str(st.session_state.qc)
                       + " | 错误 " + str(st.session_state.qw))
            st.markdown("**" + q.question_text + "**")
            opts2 = json.loads(q.options) if q.options else {}
            if opts2:
                sel = st.radio("选择答案", list(opts2.keys()),
                               format_func=lambda x: x + ". " + opts2.get(x, ""), key="eq_ans")
                if st.button("提交答案", key="eq_sub"):
                    st.session_state.qshow = True
                    if sel == q.correct_answer:
                        st.success("回答正确！"); st.session_state.qc += 1
                    else:
                        st.error("正确答案: " + q.correct_answer); st.session_state.qw += 1
                    # 保存答题记录到 WrongQuestion（用于进度持久化）
                    try:
                        s.add(WrongQuestion(
                            question_text=q.question_text,
                            correct_answer=q.correct_answer,
                            user_answer=sel,
                            question_source="practice",
                            disease=str(q.disease_id)
                        ))
                        s.commit()
                    except:
                        pass
                    if q.explanation: st.info(q.explanation)
                    st.caption("diseaseV2.id: " + str(q.disease_id))

            ca, cb, cc = st.columns(3)
            if ca.button("上一题"):
                st.session_state.qi = max(0, st.session_state.qi - 1)
                st.session_state.qshow = False; st.rerun()
            if cb.button("随机一题"):
                import random
                st.session_state.qi = random.randint(0, len(qs2) - 1)
                st.session_state.qshow = False; st.rerun()
            if st.session_state.qi != load_state(s, "exam_progress", {}).get("qi"):
                save_state(s, "exam_progress", eval(str({"qi": st.session_state.qi, "qc": st.session_state.qc, "qw": st.session_state.qw, "system": sf2})))
            # Always save in case qc/qw changed
            save_state(s, "exam_progress", {"qi": st.session_state.qi, "qc": st.session_state.qc, "qw": st.session_state.qw, "system": sf2})
            if cc.button("下一题"):
                st.session_state.qi = min(len(qs2) - 1, st.session_state.qi + 1)
                st.session_state.qshow = False; st.rerun()

    ca, cb = st.columns(2)
    if ca.button("上一页", disabled=(st.session_state.get("epg", 0) == 0)):
        st.session_state.epg = st.session_state.get("epg", 0) - 1; st.rerun()
    if cb.button("下一页", disabled=(end >= len(qs))):
        st.session_state.epg = st.session_state.get("epg", 0) + 1; st.rerun()
    st.caption("第 " + str(pg + 1) + "/" + str(max(1, (len(qs) - 1) // pp + 1)) + " 页")
    s.close()
