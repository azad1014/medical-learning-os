import pathlib, ast
p = pathlib.Path("src/ui/pages/flashcards.py")
lines = p.read_text(encoding="utf-8").splitlines()

# 1) Add module-level state vars after imports
for i, l in enumerate(lines):
    if l.startswith("from __future__ import"):
        lines.insert(i+1, '_study_state = {}')
        lines.insert(i+2, '_prev_sys = ""')
        break

# 2) Find and replace study mode section
start = None; end = None
for i, l in enumerate(lines):
    if l.strip() == "with tab2:":
        start = i
    if start is not None and i > start and l.strip() == "with tab3:":
        end = i
        break

if start is not None and end is not None:
    new_study = [
        '    with tab2:',
        '        ss2 = st.selectbox("\u9009\u62e9\u7cfb\u7edf", sys_list, key="fc_l_sys")',
        '        sql = "SELECT fc.* FROM flashcards fc JOIN disease_v2 v ON fc.disease_id=v.id"',
        '        if ss2 != "\u5168\u90e8":',
        '            all_c = session.execute(text(sql + " WHERE v.system_name=:s"), {"s": ss2}).fetchall()',
        '        else:',
        '            all_c = session.execute(text(sql)).fetchall()',
        '        if not all_c: st.info("\u6682\u65e0\u95ea\u5361")',
        '        else:',
        '            global _prev_sys, _study_state',
        '            if ss2 != _prev_sys:',
        '                _study_state[ss2] = {"idx":0,"sb":False,"sc":0,"sw":0}; _prev_sys = ss2',
        '            state = _study_state.get(ss2, {"idx":0,"sb":False,"sc":0,"sw":0})',
        '            if state["idx"] >= len(all_c): state["idx"] = 0',
        '            card = all_c[state["idx"]]',
        '            st.progress((state["idx"]+1)/len(all_c))',
        '            st.caption(str(state["idx"]+1)+"/"+str(len(all_c))+" | \u638c\u63e1 "+str(state["sc"])+" | \u9700\u590d\u4e60 "+str(state["sw"]))',
        '            st.markdown("### " + card.front)',
        '            if not state["sb"]:',
        '                cl,cc,cr = st.columns([1,2,1])',
        '                with cl:',
        '                    if st.button("\u25c0 \u4e0a\u4e00\u5f20", key="fc_pf", use_container_width=True):',
        '                        if state["idx"] > 0: state["idx"] -= 1; _study_state[ss2]=state; st.rerun()',
        '                with cc:',
        '                    if st.button("\u7ffb\u724c", type="primary", key="fc_flip"): state["sb"]=True; _study_state[ss2]=state; st.rerun()',
        '                with cr:',
        '                    if st.button("\u4e0b\u4e00\u5f20 \u25b6", key="fc_nf", use_container_width=True):',
        '                        if state["idx"] < len(all_c)-1: state["idx"] += 1; _study_state[ss2]=state; st.rerun()',
        '            else:',
        '                st.info(card.back)',
        '                cl,cc,cr = st.columns([1,2,1])',
        '                with cl:',
        '                    if st.button("\u25c0 \u4e0a\u4e00\u5f20", key="fc_prev", use_container_width=True):',
        '                        if state["idx"] > 0: state["idx"] -= 1; state["sb"]=False; _study_state[ss2]=state; st.rerun()',
        '                with cc:',
        '                    if st.button("\u274c \u4e0d\u4f1a", key="fc_a", use_container_width=True): _update_rev(session, card.disease_id, 0); state["sw"]+=1; state["idx"]+=1; state["sb"]=False; _study_state[ss2]=state; st.rerun()',
        '                    if st.button("\u26a0\ufe0f \u6a21\u7cca", key="fc_h", use_container_width=True): _update_rev(session, card.disease_id, 2); state["sw"]+=1; state["idx"]+=1; state["sb"]=False; _study_state[ss2]=state; st.rerun()',
        '                    if st.button("\u2705 \u638c\u63e1", key="fc_g", use_container_width=True): _update_rev(session, card.disease_id, 3); state["sc"]+=1; state["idx"]+=1; state["sb"]=False; _study_state[ss2]=state; st.rerun()',
        '                with cr:',
        '                    if st.button("\u4e0b\u4e00\u5f20 \u25b6", key="fc_next", use_container_width=True):',
        '                        if state["idx"] < len(all_c)-1: state["idx"] += 1; state["sb"]=False; _study_state[ss2]=state; st.rerun()',
        '            if state["idx"] >= len(all_c):',
        '                st.balloons()',
        '                st.success("\u672c\u8f6e\u5b66\u4e60\u5b8c\u6210\uff01\u638c\u63e1 "+str(state["sc"])+"/"+str(state["sc"]+state["sw"]))',
        '                if st.button("\u518d\u6765\u4e00\u8f6e", key="fc_r"):',
        '                    _study_state[ss2] = {"idx":0,"sb":False,"sc":0,"sw":0}; st.rerun()',
    ]
    lines[start:end] = new_study
    p.write_text("\n".join(lines), encoding="utf-8")
    ast.parse("\n".join(lines))
    print("Study mode: rewritten with module-level state")
else:
    print(f"Boundaries: start={start}, end={end}")
