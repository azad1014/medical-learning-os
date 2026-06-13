"""系统树导航（V2.3）"""
 
from __future__ import annotations
 
import streamlit as st
from loguru import logger
 
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.database.models import Disease, System
from src.extraction.system_tree_service import SystemTreeService
from src.ui.components import page_header

 
 
def render():
    page_header("🌳 系统解剖树", "按系统/器官组织的疾病知识树")
    st.markdown("\u533b\u5b66\u7cfb\u7edf \u2192 \u5668\u5b98 \u2192 \u75be\u75c5 \u2192 \u77e5\u8bc6\u6458\u8981")
 
    settings.ensure_dirs()
    init_db()
    session = get_session()
 
    try:
        # 1. 自动迁移 schema
        SystemTreeService.migrate_schema(session)
 
        # 2. 如果系统表为空，自动填充
        if session.query(System).count() == 0:
            with st.spinner("\u6b63\u5728\u6784\u5efa\u7cfb\u7edf\u6811..."):
                stats = SystemTreeService.populate_from_diseases(session)
                st.success(f"\u7cfb\u7edf\u6811\u6784\u5efa\u5b8c\u6210\uff1a{stats['systems_created']} \u4e2a\u7cfb\u7edf, {stats['organs_created']} \u4e2a\u5668\u5b98, {stats['diseases_linked']} \u4e2a\u75be\u75c5\u5df2\u5173\u8054")
 
        # 3. 统计信息
        stats = SystemTreeService.get_tree_stats(session)
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("\u7cfb\u7edf", stats["systems"])
        col2.metric("\u5668\u5b98", stats["organs"])
        col3.metric("\u5df2\u5173\u8054\u75be\u75c5", stats["diseases_linked"])
        col4.metric("\u672a\u5f52\u7c7b", stats["diseases_orphan"])
 
        # 4. 构建树
        tree = SystemTreeService.build_tree(session)
 
        if not tree:
            st.info("\u6682\u65e0\u7cfb\u7edf\u6811\u6570\u636e\uff0c\u8bf7\u5148\u5bfc\u5165\u6559\u6750\u5e76\u8fd0\u884c\u75be\u75c5\u63d0\u53d6\u3002")
            return
 
        # 5. 导航 + 详情
        st.divider()
 
        nav_col, detail_col = st.columns([1, 2])
 
        with nav_col:
            st.subheader("\u5bfc\u822a")
            sys_names = [s["name"] for s in tree]
            selected_sys = st.selectbox("\u7cfb\u7edf", sys_names, label_visibility="collapsed")
 
            # \u627e\u5230\u9009\u4e2d\u7cfb\u7edf
            sys_data = next((s for s in tree if s["name"] == selected_sys), None)
            if sys_data and sys_data["organs"]:
                org_names = [o["name"] for o in sys_data["organs"]]
                selected_org = st.selectbox("\u5668\u5b98", org_names, label_visibility="collapsed")
                org_data = next((o for o in sys_data["organs"] if o["name"] == selected_org), None)
 
                if org_data and org_data["diseases"]:
                    disease_names = [d["name"] for d in org_data["diseases"]]
                    selected_disease = st.selectbox("\u75be\u75c5", disease_names, label_visibility="collapsed")
                    disease_data = next((d for d in org_data["diseases"] if d["name"] == selected_disease), None)
                else:
                    disease_data = None
            else:
                disease_data = None
 
        with detail_col:
            if disease_data:
                detail = SystemTreeService.get_disease_detail(session, disease_data["id"])
                if detail:
                    st.subheader(f"{detail['name']}")
 
                    # \u5c5e\u6027\u6807\u7b7e
                    tags = []
                    if detail["system_name"]:
                        tags.append(f"\U0001f489 \u7cfb\u7edf: {detail['system_name']}")
                    if detail["organ_name"]:
                        tags.append(f"\U0001fac4 \u5668\u5b98: {detail['organ_name']}")
                    if detail["clean_status"]:
                        tags.append(('✅ ' if detail['clean_status'] == 'clean' else '❌ ') + detail['clean_status'])
                    if tags:
                        st.caption(" | ".join(tags))
 
                    # Summary \u5b57\u6bb5
                    fields_map = {
                        "\u5b9a\u4e49": detail.get("definition", ""),
                        "\u75c5\u7406\u57fa\u7840": detail.get("pathology", ""),
                        "X \u7ebf\u8868\u73b0": detail.get("xray_findings", ""),
                        "CT \u8868\u73b0": detail.get("ct_findings", ""),
                        "MRI \u8868\u73b0": detail.get("mri_findings", ""),
                        "\u589e\u5f3a\u7279\u5f81": detail.get("enhancement_features", ""),
                        "\u9274\u522b\u8bca\u65ad": detail.get("differential_diagnosis", ""),
                        "\u9ad8\u9891\u8003\u70b9": detail.get("high_freq_points", ""),
                    }
 
                    has_any = False
                    for label, content in fields_map.items():
                        if content and content not in ("None", "text not extracted", ""):
                            has_any = True
                            with st.container(border=True):
                                st.markdown(f"**{label}**")
                                st.write(content)
 
                    if not has_any:
                        st.info("\u6682\u65e0\u5b8c\u6574\u77e5\u8bc6\u5185\u5bb9\uff0c\u8bf7\u5148\u8fd0\u884c\u75be\u75c5\u63d0\u53d6\u3002")
 
            else:
                st.info("\u8bf7\u5728\u5de6\u4fa7\u5bfc\u822a\u4e2d\u9009\u62e9\u75be\u75c5\u3002")
 
    finally:
        session.close()
