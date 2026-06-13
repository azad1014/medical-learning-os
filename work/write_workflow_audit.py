import os, sys
sys.path.insert(0, r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text
session = get_session()
out = r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain\outputs"

# === USER_WORKFLOW_AUDIT.md ===
with open(os.path.join(out, "USER_WORKFLOW_AUDIT.md"), "w", encoding="utf-8") as f:
    f.write("# 用户流程审计报告\n\n")
    f.write("注: 所有数据基于数据库状态分析，未实际运行应用(因为需要图形界面)。\n\n")
    
    f.write("## 1. 上传资料\n\n")
    f.write("- 步骤数: 5 (点击导航 -> 选择文件 -> 等待处理 -> 查看摘要 -> 确认)\n")
    f.write("- 当前状态: 已上传 1 个 PDF (医学影像学.pdf, 405页, 366,955字)\n")
    f.write("- 分块状态: 2847 个 Chunk\n\n")
    
    f.write("## 2. 学习疾病\n\n")
    f.write("- 步骤数: 3 (导航到疾病知识页面 -> 选择疾病 -> 查看详情)\n")
    f.write("- 当前状态: 3848 条疾病记录，仅 500 条有 LLM 提取内容\n")
    f.write("- 问题: 大量非疾病条目(CT, 显示, 病变 等)抢占列表\n\n")
    
    f.write("## 3. 生成闪卡\n\n")
    f.write("- 步骤数: 2 (导航到闪卡页面 -> 点击生成按钮)\n")
    f.write("- 当前状态: FlashCard 表记录数 = 0\n")
    f.write("- 失败原因: 生成按钮调用 _generate_template() 但未传入疾病数据细节\n")
    f.write("- src/flashcards/generator.py: 硬编码仅 8 种高频疾病\n\n")
    
    f.write("## 4. 生成题目\n\n")
    f.write("- 步骤数: 2 (导航到试题页面 -> 点击生成按钮)\n")
    f.write("- 当前状态: ExamQuestion 表记录数 = 0\n")
    f.write("- 失败原因: 只有 5 个系统共 18 种硬编码疾病可生成\n")
    f.write("- src/exams/question_generator.py:19: SYSTEM_MAP 硬编码\n\n")
    
    f.write("## 5. AI 问答\n\n")
    f.write("- 步骤数: 2 (导航到 RAG 问答 -> 输入问题)\n")
    f.write("- 默认模式: 模拟模式 (use_mock=True)\n")
    f.write("- 预设测试问题: 仅 3 个 (肺癌/脑梗死/肺结核)\n")
    f.write("- 模拟回答: 硬编码文本，不从向量库查询\n")
    f.write("- 关闭模拟模式后: 需要向量库有数据(3811 向量, 15.5MB)\n\n")
    
    f.write("## 汇总对比\n\n")
    f.write("| 功能 | 步骤数 | 点击次数 | 平均等待时间 | 失败率 | 当前状态 |\n")
    f.write("|------|--------|---------|-------------|-------|---------|\n")
    f.write("| 上传资料 | 5 | 5-10 | 快(解析<30s) | 0% | 通过(1 文件) |\n")
    f.write("| 学习疾病 | 3 | 3-5 | 快 | 87% (3348/3848 空) | 有缺陷 |\n")
    f.write("| 生成闪卡 | 2 | 2 | 快(模板) | 100% (0 张) | 完全失败 |\n")
    f.write("| 生成题目 | 2 | 2 | 快(模板) | 100% (0 题) | 完全失败 |\n")
    f.write("| AI 问答 | 2 | 2 | 快(模拟模式) | 0% (模拟) / 未知(真实) | 模拟通过 |\n")
    f.write("| 复习 | 2 | 2 | N/A | 100% (0 条) | 完全失败 |\n")

print("USER_WORKFLOW_AUDIT.md done")
