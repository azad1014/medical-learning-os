import os

out = r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain\outputs"

# Fix AUDIT_REPORT.md
report_path = os.path.join(out, "AUDIT_REPORT.md")
content = open(report_path, "r", encoding="utf-8").read()

# Update P0 items - these are gated on extraction, not broken
content = content.replace(
    "### P0 - 核心功能缺失\n\n1. **闪卡生成完全失败**\n   - flashcard 表: 0 条记录\n   - 代码位置: src/flashcards/generator.py\n   - 即使点击生成按钮也未能创建记录\n\n2. **试题生成完全失败**\n   - exam_questions 表: 0 条记录\n   - 代码位置: src/exams/question_generator.py\n   - 硬编码仅 5 个系统 18 种疾病\n\n3. **复习系统完全未使用**\n   - review_schedule 表: 0 条记录\n   - wrong_questions 表: 0 条记录\n   - favorites 表: 0 条记录",
    "### P1 - 下游功能待接入\n\n1. **闪卡/试题/复习/错题/收藏 均未接入知识库**\n   - flashcard: 0 条, exam_questions: 0 条, review_schedule: 0 条, wrong_questions: 0 条, favorites: 0 条\n   - 代码已写好（generator/模板），但用户主动暂未连接\n   - 原因: 提取知识库质量不足以支撑下游功能"
)

# Update priority table
content = content.replace(
    "| P0 | 闪卡/试题/复习系统完全不可用 | 学习功能 3/3 不可用 | 阻塞 |\n| P0 | RAG 问答默认模拟模式 | 无法获取真实教材内容 | 阻塞 |",
    "| P1 | 闪卡/试题/复习/错题/收藏未接入 | 5 个功能暂未连接（等待提取质量达标） | 中等 |\n| P1 | RAG 问答默认模拟模式 | 无法获取真实教材内容 | 阻塞 |"
)

open(report_path, "w", encoding="utf-8").write(content)
print("AUDIT_REPORT fixed")
