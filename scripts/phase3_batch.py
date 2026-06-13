import sys, json
sys.path.insert(0, "C:/Users/20136/Documents/Codex/medical-imaging-second-brain")
from src.database.connection import get_session
from src.llm.service import LLMService
from sqlalchemy import text

s = get_session()
llm = LLMService()

rows = s.execute(text("SELECT name, system_name, organ_name FROM disease_v2 WHERE (definition IS NULL OR definition='') AND system_name IS NOT NULL AND system_name != ''")).fetchall()
print(f"待补: {len(rows)}")

BATCH = 5
success = 0
fail = 0
i = 0
while i < len(rows):
    batch = rows[i:i+BATCH]
    parts = []
    for r in batch:
        nm = r[0]
        sys_n = r[1] or ""
        org_n = r[2] or ""
        parts.append("%d. %s (系统:%s 器官:%s)" % (len(parts)+1, nm, sys_n, org_n))
    
    prompt = "你是医学影像学教材编写专家。请为以下疾病生成结构化医学知识。\n"
    prompt += "\n".join(parts)
    prompt += "\n\n输出JSON数组：[{\"disease_name\":\"\",\"definition\":\"\",\"pathology\":\"\",\"ct_findings\":\"\",\"mri_findings\":\"\",\"xray_findings\":\"\",\"high_freq_points\":\"\"}] 仅输出JSON数组。注意：不确定的字段用空字符串。"
    
    try:
        data = llm.extract_structured(prompt=prompt, temperature=0.1)
        items = data if isinstance(data, list) else [data]
        for item in items:
            dn = item.get("disease_name", "")
            if not dn: continue
            fields = {}
            for f in ["definition","pathology","ct_findings","mri_findings","xray_findings","high_freq_points"]:
                v = item.get(f, "")
                if v and str(v).strip() not in ("None","文本未提及","文本未提取"):
                    fields[f] = str(v).strip().replace("'","''")
            if fields:
                sc = ",".join("%s='%s'" % (k, v) for k, v in fields.items())
                safe_name = dn.replace("'", "''")
                s.execute(text("UPDATE disease_v2 SET %s WHERE name='%s'" % (sc, safe_name)))
                success += 1
    except Exception as e:
        fail += len(batch)
    i += BATCH

s.commit()
print("完成: %d success, %d fail" % (success, fail))
s.close()
