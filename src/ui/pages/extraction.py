
"""疾病知识库页面"""
from __future__ import annotations
from datetime import datetime
import streamlit as st
from loguru import logger
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.database.models import Chunk, Disease, DiseaseFeature, ExamPoint, ImagingSign, ChunkDisease
from src.extraction.disease_extractor import DiseaseExtractionService, create_mock_data, clean_disease_data, search_disease_knowledge
from sqlalchemy import text
from src.database.disease_repository import DiseaseRepository
from src.ui.components import page_header, stat_bar, tag, detail_section, system_organ_tag, resource_bar

def render():
    page_header("疾病知识库", "浏览/搜索/提取疾病知识")
    settings.ensure_dirs(); init_db()
    session = get_session()
    tab1, tab2 = st.tabs(["疾病浏览", "知识搜索"])

    with tab1:
        total = session.execute(text("SELECT count(1) FROM disease_v2")).scalar()
        core = session.execute(text("SELECT count(1) FROM disease_v2 WHERE level='CORE'")).scalar()
        sys_c = session.execute(text("SELECT count(distinct system_name) FROM disease_v2 WHERE system_name!=''")).scalar()
        org_c = session.execute(text("SELECT count(distinct organ_name) FROM disease_v2 WHERE organ_name!=''")).scalar()
        stat_bar([{"icon":"疾病","value":str(total),"label":"疾病库"},{"icon":"核心","value":str(core),"label":"核心"},{"icon":"系统","value":str(sys_c),"label":"系统"},{"icon":"器官","value":str(org_c),"label":"器官"}])
        kw = st.text_input("搜索", placeholder="按疾病名称搜索...", label_visibility="collapsed").strip().lower()
        repo = DiseaseRepository(session)
        all_d = repo.search("", 2000)
        filtered = [d for d in all_d if kw in d.name.lower()] if kw else all_d
        st.caption(str(len(filtered))+"/"+str(len(all_d))+"个疾病")
        from collections import defaultdict
        tree = defaultdict(lambda: defaultdict(list))
        for d in filtered:
            tree[d.system_name or "未分类"][d.organ_name or "其他"].append(d)
        for sn in sorted(tree.keys()):
            orgs = tree[sn]; sc = sum(len(ds) for ds in orgs.values())
            with st.expander("**"+sn+"** ("+str(sc)+"个疾病)"):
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
                            if st.button("🗑 查看详情", key="det_"+d.name): st.session_state._sel = d.name
        if st.session_state.get("_sel"):
            disease = repo.get_disease_knowledge(st.session_state._sel)
            if disease:
                st.divider(); st.markdown("### "+disease.name, unsafe_allow_html=True)
                detail_section("定义", disease.definition); detail_section("病理", disease.pathology)
                detail_section("CT表现", disease.ct_findings); detail_section("MRI表现", disease.mri_findings)
                detail_section("X线表现", disease.xray_findings); detail_section("鉴别诊断", disease.differential_diagnosis)
                detail_section("高频考点", disease.high_freq_points)
                if st.button("关闭详情"): st.session_state._sel = None; st.rerun()

    with tab2:
        kww = st.text_input("搜索知识", placeholder="搜索疾病名称、定义、CT...", label_visibility="collapsed").strip()
        if kww:
            results = search_disease_knowledge(session, kww, limit=30)
            if not results:
                st.info("未找到结果")
            else:
                st.success("找到 "+str(len(results))+" 条结果")
                for item in results:
                    d = item["disease"]
                    fields = ", ".join(item["matched_fields"])
                    with st.expander("**"+d.name+"** ("+fields+")"):
                        detail_section("定义", d.definition)
                        detail_section("CT", d.ct_findings)
                        detail_section("MRI", d.mri_findings)

    session.close()
