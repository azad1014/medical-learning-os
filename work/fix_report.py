import os
out = r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain\outputs"
report_path = os.path.join(out, "GPT_READABLE_AUDIT.md")
content = open(report_path, "r", encoding="utf-8").read()
old_line = "Top 30 chunk.disease values include 0 non-disease terms"
new_line = "Top 30 chunk_disease values include many non-disease imaging terms (CT: 768, 显示: 558, 病变: 457, etc. - see table above)"
content = content.replace(old_line, new_line)
open(report_path, "w", encoding="utf-8").write(content)
print("Fixed")
