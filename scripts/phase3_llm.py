# Phase 3: LLM 知识补全
# 注意：此脚本需要在有网络权限的环境下运行
# D:\python.exe scripts\phase3_llm.py

import sys, json, time
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from src.llm.service import LLMService
from sqlalchemy import text

s = get_session()
llm = LLMService()

# Find entries still missing definition
rows = s.execute(text("""
    SELECT name, system_name, organ_name 
    FROM disease_v2 
    WHERE (definition IS NULL OR definition = '')
    AND system_name IS NOT NULL AND system_name != ''
    
""")).fetchall()

prompt_tpl = """你是医学影像学教材编写专家。
请为以下疾病生成标准结构化医学知识。

疾病名称：<name}
所属系统：{system}
所属器官：{organ}

输出 JSON（仅输出 JSON，不要其他文字）：
{
  "definition": "疾病定义（100-200字，来自教材）",
  "pathology": "病理基础（100-150字）",
  "ct_findings": "CT表现（50-100字）",
  "mri_findings": "MRI表现（50-100字，如果适用）",
  "xray_findings": "X线表现（50-100字，如果适用）",
  "high_freq_points": "高频考点（列出3-5个要点）"
}

注意：如果不确定某字段，请输出空字符串""，不要使用占位符。"""

success = 0; fail = 0
for r in rows:
    name, sys_n, org_n = r[0], r[1] or "", r[2] or ""
    prompt = prompt_tpl.replace("{name}", name).replace("{system}", sys_n).replace("{organ}", org_n)
    try:
        data = llm.extract_structured(prompt=prompt, temperature=0.1)
        if isinstance(data, dict):
            fields = {}
            for f in ["definition","pathology","ct_findings","mri_findings","xray_findings","high_freq_points"]:
                v = data.get(f, "")
                if v and str(v).strip() not in ("None","文本未提及","文本未提取"):
                    fields[f] = str(v).strip().replace("'","''")
            if fields:
                sc = ",".join(f"'{k}'='{v}'" for k,v in fields.items())
                s.execute(text(f"UPDATE disease_v2 SET {sc} WHERE name='{name.replace(chr(39),chr(39)+chr(39))}'"))
                success += 1
        
    except Exception as e:
        fail += 1

s.commit()
print(f"LLM generation: {success} success, {fail} fail")
s.close()
