import pathlib, ast

# ─── Extract cache for speed ───
fc = """V2_rows = session.execute(text("SELECT id, name FROM disease_v2")).fetchall()
oid_by_name = {r[1]: r[0] for r in V2_rows}
fc_counts = {}
for oid,cnt in session.query(FlashCard.disease_id,func.count(FlashCard.id)).group_by(FlashCard.disease_id).all():
    fc_counts[oid] = cnt
"""
fc_cached = """if "oid_cache" not in st.session_state:
    rows = session.execute(text("SELECT id, name FROM disease_v2")).fetchall()
    st.session_state.oid_cache = {r[1]: r[0] for r in rows}
if "fc_cache" not in st.session_state:
    fc_tmp = {}
    for o,c in session.query(FlashCard.disease_id,func.count(FlashCard.id)).group_by(FlashCard.disease_id).all():
        fc_tmp[o] = c
    st.session_state.fc_cache = fc_tmp
oid_by_name = st.session_state.oid_cache
fc_counts = st.session_state.fc_cache
"""

# Apply to flashcards.py
fcp = pathlib.Path("src/ui/pages/flashcards.py")
fcc = fcp.read_text(encoding="utf-8")
fcc = fcc.replace(fc, fc_cached)
fcp.write_text(fcc, encoding="utf-8"); ast.parse(fcc)
print("flashcards.py: cached lookups")

# ─── extraction.py Tab1 hierarchical ───
exp = pathlib.Path("src/ui/pages/extraction.py")
exc = exp.read_text(encoding="utf-8")
old_t1 = '''    with tab1:
        total = session.execute(text("SELECT count(1) FROM disease_v2")).scalar()
        core = session.execute(text("SELECT count(1) FROM disease_v2 WHERE level='CORE'")).scalar()
        sys_c = session.execute(text("SELECT count(distinct system_name) FROM disease_v2 WHERE system_name!=''")).scalar()
        org_c = session.execute(text("SELECT count(distinct organ_name) FROM disease_v2 WHERE organ_name!=''")).scalar()
        stat_bar([{"icon":"\u75be\u75c5","value":str(total),"label":"\u75be\u75c5\u5e93"},{"icon":"\u6838\u5fc3","value":str(core),"label":"\u6838\u5fc3"},{"icon":"\u7cfb\u7edf","value":str(sys_c),"label":"\u7cfb\u7edf"},{"icon":"\u5668\u5b98","value":str(org_c),"label":"\u5668\u5b98"}])

        kw = st.text_input("\u641c\u7d22", placeholder="\u6309\u75be\u75c5\u540d\u79f0\u641c\u7d22...", label_visibility="collapsed").strip().lower()
        repo = DiseaseRepository(session)
        all_d = repo.search("", 2000)
        filtered = [d for d in all_d if kw in d.name.lower()] if kw else all_d
        st.caption("\u663e\u793a "+str(len(filtered))+"/"+str(len(all_d))+" \u4e2a\u75be\u75c5")

        for d in filtered[:50]:
            lvl = d.level or "CATEGORY"
            with st.container(border=True):
                ca, cb = st.columns([4, 1])
                with ca:
                    st.markdown("**"+d.name+"** "+tag(d.name, lvl), unsafe_allow_html=True)
                    if d.system_name or d.organ_name:
                        st.markdown("<small>"+d.system_name+("\u2192"+d.organ_name if d.organ_name else "")+"</small>", unsafe_allow_html=True)
                    if d.definition and d.definition not in ("None","","text not extracted"):
                        st.caption(d.definition[:120]+("..." if len(d.definition)>120 else ""))
                with cb:
                    if st.button("\u8be6\u60c5", key="det_"+d.name): st.session_state._sel = d.name

        if st.session_state.get("_sel"):
            disease = repo.get_disease_knowledge(st.session_state._sel)
            if disease:
                st.divider()
                st.markdown("### "+disease.name, unsafe_allow_html=True)
                detail_section("\u5b9a\u4e49", disease.definition)
                detail_section("\u75c5\u7406", disease.pathology)
                detail_section("CT\u8868\u73b0", disease.ct_findings)
                detail_section("MRI\u8868\u73b0", disease.mri_findings)
                detail_section("X\u7ebf\u8868\u73b0", disease.xray_findings)
                detail_section("\u9274\u522b\u8bca\u65ad", disease.differential_diagnosis)
                detail_section("\u9ad8\u9891\u8003\u70b9", disease.high_freq_points)
                if st.button("\u5173\u95ed\u8be6\u60c5"): st.session_state._sel = None; st.rerun()'''

new_t1 = '''    with tab1:
        total = session.execute(text("SELECT count(1) FROM disease_v2")).scalar()
        core = session.execute(text("SELECT count(1) FROM disease_v2 WHERE level='CORE'")).scalar()
        sys_c = session.execute(text("SELECT count(distinct system_name) FROM disease_v2 WHERE system_name!=''")).scalar()
        org_c = session.execute(text("SELECT count(distinct organ_name) FROM disease_v2 WHERE organ_name!=''")).scalar()
        stat_bar([{"icon":"\u75be\u75c5","value":str(total),"label":"\u75be\u75c5\u5e93"},{"icon":"\u6838\u5fc3","value":str(core),"label":"\u6838\u5fc3"},{"icon":"\u7cfb\u7edf","value":str(sys_c),"label":"\u7cfb\u7edf"},{"icon":"\u5668\u5b98","value":str(org_c),"label":"\u5668\u5b98"}])
        kw = st.text_input("\u641c\u7d22", placeholder="\u6309\u75be\u75c5\u540d\u79f0\u641c\u7d22...", label_visibility="collapsed").strip().lower()
        repo = DiseaseRepository(session)
        all_d = repo.search("", 2000)
        filtered = [d for d in all_d if kw in d.name.lower()] if kw else all_d
        st.caption(str(len(filtered))+"/"+str(len(all_d))+"\u4e2a\u75be\u75c5")
        from collections import defaultdict
        tree = defaultdict(lambda: defaultdict(list))
        for d in filtered:
            tree[d.system_name or "\u672a\u5206\u7c7b"][d.organ_name or "\u5176\u4ed6"].append(d)
        for sn in sorted(tree.keys()):
            orgs = tree[sn]; sc = sum(len(ds) for ds in orgs.values())
            with st.expander("**"+sn+"** ("+str(sc)+"\u4e2a\u75be\u75c5)"):
                for on in sorted(orgs.keys()):
                    ds = orgs[on]
                    st.markdown("###### "+on+" ("+str(len(ds))+")")
                    for d in ds[:30]:
                        lvl = d.level or "CATEGORY"
                        with st.expander(d.name+" "+tag(d.name, lvl)):
                            if d.definition and d.definition not in ("None","","text not extracted"):
                                st.write(d.definition[:300])
                            if d.ct_findings: st.write("CT: "+d.ct_findings[:200])
                            if d.mri_findings: st.write("MRI: "+d.mri_findings[:200])
                            if st.button("\U0001f5d1 \u67e5\u770b\u8be6\u60c5", key="det_"+d.name): st.session_state._sel = d.name
        if st.session_state.get("_sel"):
            disease = repo.get_disease_knowledge(st.session_state._sel)
            if disease:
                st.divider(); st.markdown("### "+disease.name, unsafe_allow_html=True)
                detail_section("\u5b9a\u4e49", disease.definition); detail_section("\u75c5\u7406", disease.pathology)
                detail_section("CT\u8868\u73b0", disease.ct_findings); detail_section("MRI\u8868\u73b0", disease.mri_findings)
                detail_section("X\u7ebf\u8868\u73b0", disease.xray_findings); detail_section("\u9274\u522b\u8bca\u65ad", disease.differential_diagnosis)
                detail_section("\u9ad8\u9891\u8003\u70b9", disease.high_freq_points)
                if st.button("\u5173\u95ed\u8be6\u60c5"): st.session_state._sel = None; st.rerun()'''

exc = exc.replace(old_t1, new_t1)
exp.write_text(exc, encoding="utf-8"); ast.parse(exc)
print("extraction.py: hierarchical Tab1")

# ─── exam_questions.py pagination ───
eqp = pathlib.Path("src/ui/pages/exam_questions.py")
eqc = eqp.read_text(encoding="utf-8")
old_eq_t1 = '''        qs = s.query(ExamQuestion).order_by(ExamQuestion.id.desc()).all()
        from collections import defaultdict
        by_sys = defaultdict(list)
        for q in qs:
            by_sys[q.system or "\u672a\u5206\u7c7b"].append(q)
        st.success("\u5171 " + str(len(qs)) + " \u9053\u8bd5\u9898")
        for sys_name in sorted(by_sys.keys()):
            questions = by_sys[sys_name]
            with st.expander("**"+sys_name+"** ("+str(len(questions))+"\u9898)"):
                for q in questions:'''
new_eq_t1 = '''        qs = s.query(ExamQuestion).order_by(ExamQuestion.id.desc()).all()
        st.success("\u5171 " + str(len(qs)) + " \u9053\u8bd5\u9898")
        pp = 50; pg = st.session_state.get("epg", 0)
        start = pg * pp; end = min(start + pp, len(qs))
        for q in qs[start:end]:'''
eqc = eqc.replace(old_eq_t1, new_eq_t1)
# Add pagination controls before session.close
old_close = "    s.close()"
new_close = '''    ca,cb = st.columns(2)
    if ca.button("\u4e0a\u4e00\u9875", disabled=(st.session_state.get("epg",0)==0)):
        st.session_state.epg = st.session_state.get("epg",0) - 1; st.rerun()
    if cb.button("\u4e0b\u4e00\u9875", disabled=(end>=len(qs))):
        st.session_state.epg = st.session_state.get("epg",0) + 1; st.rerun()
    st.caption("\u7b2c "+str(pg+1)+"/"+str(max(1,(len(qs)-1)//pp+1))+" \u9875")
    s.close()'''
eqc = eqc.replace(old_close, new_close)
eqp.write_text(eqc, encoding="utf-8"); ast.parse(eqc)
print("exam_questions.py: pagination added")

# ─── rag.py DeepSeek integration ───
rag_p = pathlib.Path("src/ui/pages/rag.py")
new_rag = '''"""RAG AI\u95ee\u7b54 - \u641c\u7d22 + DeepSeek AI\u8865\u5145"""
from __future__ import annotations
import streamlit as st
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.extraction.disease_extractor import search_disease_knowledge
from src.llm.service import LLMService
from src.ui.components import page_header

def render():
    page_header("AI\u95ee\u7b54", "\u57fa\u4e8e\u6559\u6750\u77e5\u8bc6\u5e93 + DeepSeek\u667a\u80fd\u8865\u5145")
    settings.ensure_dirs(); init_db()
    session = get_session()
    kw = st.text_input("\u8f93\u5165\u533b\u5b66\u95ee\u9898", placeholder="\u4f8b\u5982: \u80ba\u764c\u7684CT\u8868\u73b0\u662f\u4ec0\u4e48")
    if kw:
        results = search_disease_knowledge(session, kw, limit=10)
        if not results:
            st.info("\u672a\u627e\u5230\u76f8\u5173\u77e5\u8bc6")
            if settings.deepseek_api_key:
                try:
                    llm = LLMService()
                    ans = llm.generate("\u8bf7\u56de\u7b54\u533b\u5b66\u95ee\u9898: "+kw+"\n\u8bf7\u7528\u4e2d\u6587\u7ed9\u51fa\u4e13\u4e1a\u56de\u7b54\u3002\u5982\u679c\u4e0d\u786e\u5b9a\uff0c\u8bf7\u8bf4\u660e\u3002")
                    st.markdown("### \U0001f916 DeepSeek AI\u56de\u7b54")
                    st.write(ans)
                    st.caption("\u26a0\ufe0f \u4ee5\u4e0a\u56de\u7b54\u7531AI\u751f\u6210\uff0c\u8bf7\u7ed3\u5408\u6559\u6750\u8fdb\u884c\u5224\u65ad")
                except Exception as e:
                    st.error("AI\u56de\u7b54\u5931\u8d25: "+str(e)[:100])
        else:
            st.success("\u627e\u5230 "+str(len(results))+" \u6761\u76f8\u5173\u77e5\u8bc6")
            ctx = ""
            for item in results:
                d = item["disease"]
                ctx += "\u75be\u75c5: "+d.name+"\n"
                if d.definition: ctx += "\u5b9a\u4e49: "+d.definition[:300]+"\n"
                if d.ct_findings: ctx += "CT: "+d.ct_findings[:200]+"\n"
                if d.mri_findings: ctx += "MRI: "+d.mri_findings[:200]+"\n\n"
            st.markdown("### \U0001f4d6 \u6559\u6750\u77e5\u8bc6")
            st.markdown(ctx[:2000])
            if settings.deepseek_api_key:
                try:
                    llm = LLMService()
                    prompt = "\u4f60\u662f\u533b\u5b66\u5f71\u50cf\u5b66\u4e13\u5bb6\u3002\u57fa\u4e8e\u4ee5\u4e0b\u6559\u6750\u77e5\u8bc6\u56de\u7b54\u7528\u6237\u95ee\u9898\u3002\n\u6559\u6750\u77e5\u8bc6:\n"+ctx[:2000]+"\n\u7528\u6237\u95ee\u9898: "+kw+"\n\u8bf7\u7528\u4e2d\u6587\u7ed9\u51fa\u4e13\u4e1a\u51c6\u786e\u56de\u7b54\u3002"
                    ans = llm.generate(prompt)
                    st.markdown("### \U0001f916 DeepSeek AI\u56de\u7b54")
                    st.write(ans)
                    st.caption("\u26a0\ufe0f \u56de\u7b54\u57fa\u4e8e\u6559\u6750\u77e5\u8bc6\u5e93\uff0c\u8bf7\u7ed3\u5408\u4e34\u5e8a\u5224\u65ad")
                except Exception as e:
                    st.error("AI\u56de\u7b54\u5931\u8d25: "+str(e)[:100])
            for item in results:
                d = item["disease"]
                fields = ", ".join(item["matched_fields"])
                with st.expander(d.name+" ("+fields+")"):
                    if d.definition: st.write(d.definition[:300])
                    if d.ct_findings: st.write("CT: "+d.ct_findings[:200])
                    if d.mri_findings: st.write("MRI: "+d.mri_findings[:200])
    session.close()
'''
rag_p.write_text(new_rag, encoding="utf-8"); ast.parse(new_rag)
print("rag.py: DeepSeek integrated")

print("All fixes applied")
for p in [fcp, exp, eqp, rag_p]:
    ast.parse(p.read_text(encoding="utf-8"))
print("All syntax OK")
print("Ready to restart")
