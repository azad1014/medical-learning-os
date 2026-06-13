
'''闪卡系统 - 浏览/学习/导出'''
from __future__ import annotations
import streamlit as st
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.database.disease_repository import DiseaseRepository
from src.database.models import FlashCard
from src.database.models import Disease as OldDisease
from src.flashcards.exporter import FlashCardExporter
from src.ui.state_persistence import save_state, load_state
from src.ui.components import page_header
from sqlalchemy import func, text
from collections import defaultdict


def _update_rev(session, disease_id, quality):
    from datetime import datetime, timezone, timedelta
    from fsrs import Card as FSRSCard, Rating, Scheduler, State as FState
    from src.database.models import ReviewSchedule
    import json
    item = session.query(ReviewSchedule).filter(
        ReviewSchedule.source_item_type == "disease",
        ReviewSchedule.source_item_id == disease_id
    ).first()
    if not item:
        card = FSRSCard()
        item = ReviewSchedule(source_item_type="disease", source_item_id=disease_id,
            front=str(disease_id), back="", easiness_factor=2.5, interval=0, repetition_count=0)
        session.add(item); session.flush()
    else:
        row = session.execute(text("SELECT fsrs_data FROM review_schedule WHERE id=:i"), {"i": item.id}).first()
        fs = row[0] if row else None
        if fs:
            d = json.loads(fs)
            for k, v in list(d.items()):
                if k in ("due", "last_review") and v:
                    d[k] = datetime.fromisoformat(v)
                elif k == "state" and v is not None:
                    d[k] = FState(v)
            card = FSRSCard(**d)
        else:
            card = FSRSCard()
    rating_map = {0: Rating.Again, 2: Rating.Hard, 3: Rating.Good}
    now = datetime.now(timezone.utc)
    card, _ = Scheduler().review_card(card, rating_map.get(quality, Rating.Good), now)
    sd = {}
    for k, v in card.__dict__.items():
        if hasattr(v, "value"):
            sd[k] = v.value
        elif hasattr(v, "isoformat"):
            sd[k] = v.isoformat()
        elif v is None:
            sd[k] = None
        else:
            sd[k] = v
    session.execute(text("UPDATE review_schedule SET fsrs_data=:d WHERE id=:i"),
        {"d": json.dumps(sd, ensure_ascii=False), "i": item.id})
    item.interval = max(1, round(card.stability)) if card.stability else 1
    item.last_review_time = datetime.now()
    item.next_review_time = datetime.now() + timedelta(days=item.interval)
    session.commit()


def render():
    page_header("闪卡系统", "浏览 | 翻牌学习 | 自评")
    settings.ensure_dirs(); init_db()
    session = get_session()

    v2_rows = session.execute(text("SELECT id, name FROM disease_v2")).fetchall()
    oid_by_name = {r[1]: r[0] for r in v2_rows}

    sys_rows = session.execute(text("SELECT DISTINCT system_name FROM disease_v2 WHERE system_name!='' ORDER BY 1")).fetchall()
    sys_list = ["全部"] + [r[0] for r in sys_rows]

    repo = DiseaseRepository(session)

    tab1, tab2, tab3 = st.tabs(["浏览管理", "学习模式", "导出"])

    with tab1:
        fc_counts = {}
        for oid, cnt in session.query(FlashCard.disease_id, func.count(FlashCard.id)).group_by(FlashCard.disease_id).all():
            fc_counts[oid] = cnt
        v2d = repo.search("", 2000)
        fc_list = [(d, fc_counts.get(oid_by_name.get(d.name, 0), 0)) for d in v2d
                   if oid_by_name.get(d.name) and fc_counts.get(oid_by_name[d.name], 0) > 0]
        tree = defaultdict(lambda: defaultdict(list))
        for d, cnt in fc_list:
            sn = d.system_name or "未分类"
            on = d.organ_name or "其他"
            tree[sn][on].append((d, cnt))
        total_cards = sum(cnt for _, cnt in fc_list)
        st.success("共 " + str(total_cards) + " 张闪卡")
        for sys_name in sorted(tree.keys()):
            orgs = tree[sys_name]
            sys_total = sum(cnt for ol in orgs.values() for _, cnt in ol)
            with st.expander("**" + sys_name + "** (" + str(sys_total) + "张)"):
                for org_name in sorted(orgs.keys()):
                    st.markdown("###### " + org_name)
                    for d, cnt in orgs[org_name]:
                        oid = oid_by_name.get(d.name)
                        with st.expander(d.name + " (" + str(cnt) + "张)"):
                            for c in session.query(FlashCard).filter(FlashCard.disease_id == oid).order_by(FlashCard.card_type).all():
                                col_a, col_b, col_del = st.columns([1, 1, 0.15])
                                col_a.markdown("**" + c.front + "**")
                                col_b.markdown(c.back)
                                if col_del.button("删除", key="fcd_" + str(c.id)):
                                    session.delete(c)
                                    session.commit()
                                    st.rerun()

    with tab2:
        if "learn_sys" not in st.session_state:
            saved_fc = load_state(session, "fc_state")
            if saved_fc:
                fs = saved_fc.get("system", "")
                if fs in sys_list:
                    st.session_state.learn_sys = fs
        sel_sys = st.selectbox("选择系统", sys_list, key="learn_sys")
        st.query_params["fc_sys"] = sel_sys

        cache_key = "_fcc_" + sel_sys
        if cache_key not in st.session_state:
            sql = ("SELECT fc.id, fc.disease_id, fc.front, fc.back, fc.card_type "
                   "FROM flashcards fc JOIN disease_v2 v ON fc.disease_id=v.id")
            params = {}
            if sel_sys != "全部":
                sql += " WHERE v.system_name=:s"
                params["s"] = sel_sys
            sql += " ORDER BY v.system_name, v.organ_name, v.name"
            card_rows = session.execute(text(sql), params).fetchall()
            st.session_state[cache_key] = card_rows
            saved_fc = load_state(session, "fc_state", {})
            fc_qi = saved_fc.get("idx", 0) if saved_fc else 0
            st.session_state[cache_key + "_i"] = fc_qi if fc_qi < len(card_rows) else 0
            st.session_state[cache_key + "_s"] = False
        else:
            card_rows = st.session_state[cache_key]

        total = len(card_rows)
        idx = st.session_state[cache_key + "_i"]
        show = st.session_state[cache_key + "_s"]

        if idx >= total and total > 0:
            idx = total - 1
            st.session_state[cache_key + "_i"] = idx
        st.query_params["fc_qi"] = str(idx)
        save_state(session, "fc_state", {"system": sel_sys, "idx": idx})

        # 从 review_schedule 查已复习的卡片数（持久化）
        done = 0
        try:
            if sel_sys == "全部":
                done = session.execute(text(
                    "SELECT COUNT(DISTINCT source_item_id) FROM review_schedule WHERE source_item_type='disease'"
                )).scalar() or 0
            else:
                done = session.execute(text(
                    "SELECT COUNT(DISTINCT rs.source_item_id) FROM review_schedule rs "
                    "JOIN disease_v2 v ON rs.source_item_id=v.id "
                    "WHERE rs.source_item_type='disease' AND v.system_name=:s"
                ), {"s": sel_sys}).scalar() or 0
        except:
            done = 0

        st.markdown("**进度**: " + str(done) + "/" + str(total) +
                    "  完成率 " + str(round(done * 100 / total, 1) if total else 0) + "%")

        if total == 0:
            st.info("当前筛选条件下没有闪卡，请先生成闪卡")
        else:
            row = card_rows[idx]
            row_id, disease_id, front, back, ctype = row

            st.markdown("---")
            # 单次生成完整卡片 HTML（避免 unclosed tag 问题）
            card_html = "<div style='background:#f8f9fa;border-radius:12px;padding:28px 24px;text-align:center;box-shadow:0 2px 10px rgba(0,0,0,0.08);min-height:200px;display:flex;flex-direction:column;justify-content:center'>"
            card_html += "<p style='font-size:20px;margin:0;color:#222;font-weight:600'>" + front + "</p>"
            if show:
                card_html += "<hr style='margin:16px 0'>"
                card_html += "<p style='font-size:16px;color:#444;line-height:1.6'>" + back + "</p>"
            card_html += "</div>"
            st.markdown(card_html, unsafe_allow_html=True)

            if show:
                st.markdown("---")
                c1, c2, c3, c4 = st.columns(4)
                with c1:
                    if st.button("不会", key="la", use_container_width=True):
                        _update_rev(session, disease_id, 0)
                        if idx < total - 1:
                            st.session_state[cache_key + "_i"] = idx + 1
                            st.session_state[cache_key + "_s"] = False
                        st.rerun()
                with c2:
                    if st.button("模糊", key="lh", use_container_width=True):
                        _update_rev(session, disease_id, 2)
                        if idx < total - 1:
                            st.session_state[cache_key + "_i"] = idx + 1
                            st.session_state[cache_key + "_s"] = False
                        st.rerun()
                with c3:
                    if st.button("记住", key="lg", use_container_width=True):
                        _update_rev(session, disease_id, 3)
                        if idx < total - 1:
                            st.session_state[cache_key + "_i"] = idx + 1
                            st.session_state[cache_key + "_s"] = False
                        st.rerun()
                with c4:
                    if st.button("跳过", key="ls", use_container_width=True):
                        if idx < total - 1:
                            st.session_state[cache_key + "_i"] = idx + 1
                            st.session_state[cache_key + "_s"] = False
                        st.rerun()
            else:
                if st.button("显示答案", use_container_width=True):
                    st.session_state[cache_key + "_s"] = True
                    st.rerun()

            st.markdown("---")
            col_p, col_m, col_n = st.columns([1, 2, 1])
            with col_p:
                if st.button("上一张", disabled=(idx == 0), use_container_width=True):
                    st.session_state[cache_key + "_i"] = max(0, idx - 1)
                    st.session_state[cache_key + "_s"] = False
                    st.rerun()
            with col_m:
                s = str(idx + 1) + " / " + str(total)
                st.markdown("<div style='text-align:center;font-size:16px'>" + s + "</div>", unsafe_allow_html=True)
            with col_n:
                if st.button("下一张", disabled=(idx >= total - 1), use_container_width=True):
                    st.session_state[cache_key + "_i"] = min(total - 1, idx + 1)
                    st.session_state[cache_key + "_s"] = False
                    st.rerun()
            jump = st.number_input("跳转", 1, total, idx + 1, key="learn_jump", label_visibility="collapsed")
            if jump != idx + 1:
                st.session_state[cache_key + "_i"] = jump - 1
                st.session_state[cache_key + "_s"] = False
                st.rerun()

    with tab3:
        st.info("导出功能开发中")
