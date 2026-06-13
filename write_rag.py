import pathlib, ast
content = r'''"""RAG AI问答 - 搜索 + DeepSeek AI补充"""
from __future__ import annotations
import streamlit as st
from src.config.settings import settings
from src.database.connection import get_session, init_db
from src.extraction.disease_extractor import search_disease_knowledge
from src.llm.service import LLMService
from src.ui.components import page_header

def render():
    page_header("AI问答", "基于教材知识库 + DeepSeek智能补充")
    settings.ensure_dirs(); init_db()
    session = get_session()
    kw = st.text_input("输入医学问题", placeholder="例如: 肺癌的CT表现是什么")
    if kw:
        results = search_disease_knowledge(session, kw, limit=10)
        if not results:
            st.info("未找到相关知识")
            if settings.deepseek_api_key:
                try:
                    llm = LLMService()
                    ans = llm.generate("请回答医学问题: " + kw + "\n请用中文给出专业回答。如果不确定，请说明。")
                    st.markdown("### \U0001f916 DeepSeek AI回答")
                    st.write(ans)
                    st.caption("\u26a0\ufe0f 以上回答由AI生成，请结合教材进行判断")
                except Exception as e:
                    st.error("AI回答失败: " + str(e)[:100])
        else:
            st.success("找到 " + str(len(results)) + " 条相关知识")
            ctx = ""
            for item in results:
                d = item["disease"]
                ctx += "疾病: " + d.name + "\n"
                if d.definition: ctx += "定义: " + d.definition[:300] + "\n"
                if d.ct_findings: ctx += "CT: " + d.ct_findings[:200] + "\n"
                if d.mri_findings: ctx += "MRI: " + d.mri_findings[:200] + "\n\n"
            st.markdown("### \U0001f4d6 教材知识")
            st.markdown(ctx[:2000])
            if settings.deepseek_api_key:
                try:
                    llm = LLMService()
                    prompt = "你是一位医学影像学专家。基于以下教材知识回答用户的问题。\n教材知识:\n" + ctx[:2000] + "\n用户问题: " + kw + "\n请用中文给出专业准确回答。"
                    ans = llm.generate(prompt)
                    st.markdown("### \U0001f916 DeepSeek AI回答")
                    st.write(ans)
                    st.caption("\u26a0\ufe0f 回答基于教材知识库，请结合临床判断")
                except Exception as e:
                    st.error("AI回答失败: " + str(e)[:100])
            for item in results:
                d = item["disease"]
                fields = ", ".join(item["matched_fields"])
                with st.expander(d.name + " (" + fields + ")"):
                    if d.definition: st.write(d.definition[:300])
                    if d.ct_findings: st.write("CT: " + d.ct_findings[:200])
                    if d.mri_findings: st.write("MRI: " + d.mri_findings[:200])
    session.close()
'''
pathlib.Path("src/ui/pages/rag.py").write_text(content, encoding="utf-8")
ast.parse(content)
print("rag.py: Written OK")
