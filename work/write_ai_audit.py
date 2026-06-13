import os, sys
sys.path.insert(0, r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain")
from src.database.connection import get_session
from sqlalchemy import text
session = get_session()
out = r"C:\Users\20136\Documents\Codex\medical-imaging-second-brain\outputs"

# === AI_PIPELINE_AUDIT.md ===
with open(os.path.join(out, "AI_PIPELINE_AUDIT.md"), "w", encoding="utf-8") as f:
    f.write("# AI 管线审计报告\n\n")
    f.write("## 模型调用\n\n")
    f.write("### 配置的模型\n")
    f.write("- 供应商: DeepSeek\n")
    f.write("- 聊天模型: deepseek-v4-flash\n")
    f.write("- 推理模型: deepseek-v4-pro (配置中存在但代码中未使用)\n")
    f.write("- Embedding 模型: BAAI/bge-m3 (local, sentence-transformers)\n\n")
    
    f.write("### 证据\n")
    f.write("- src/config/settings.py:30: deepseek_chat_model = \"deepseek-v4-flash\"\n")
    f.write("- config/model_config.yaml:10: chat_model: deepseek-v4-flash\n")
    f.write("- src/embeddings/embedding_service.py:42: 默认模型 BAAI/bge-m3\n\n")
    
    f.write("## 调用频率\n")
    f.write("无法确定。日志目录 (logs/) 为空，无任何 API 调用日志。\n\n")
    f.write("## Token 消耗\n")
    f.write("无法确定。代码中只有 token 计数估算 (src/llm/deepseek.py:100)，未记录实际用量。\n\n")
    f.write("## 平均响应时间\n")
    f.write("无法确定。无日志记录。\n\n")
    f.write("## 错误率\n")
    f.write("无法确定。无日志记录。\n\n")
    f.write("## 超时率\n")
    f.write("无法确定。无日志记录。\n\n")
    f.write("## AI 调用点清单\n\n")
    f.write("| 调用点 | 位置 | 触发方式 | 模型 | 有无日志 |\n")
    f.write("|--------|------|---------|------|---------|\n")
    f.write("| 疾病提取(旧引擎) | disease_extractor.py:108 | 按钮点击 | deepseek-v4-flash | 无 |\n")
    f.write("| 疾病提取(新引擎) | disease_summary_generator.py:100 | 按钮点击 | deepseek-v4-flash | 无 |\n")
    f.write("| 疾病批量补全 | disease_summary_generator.py:195 | 按钮点击 | deepseek-v4-flash | 无 |\n")
    f.write("| AI 验证 | entity_pipeline.py:167 | 管线执行 | deepseek-v4-flash | 无 |\n")
    f.write("| AI 评分 | canonical_disease_filter.py:103 | 按钮点击 | deepseek-v4-flash | 无 |\n")
    f.write("| RAG 问答 | rag_service.py:63 | 用户输入(默认模拟) | deepseek-v4-flash | 无 |\n")
    f.write("| 试题生成 | question_generator.py:53 | 按钮点击(从未调用) | deepseek-v4-flash | 无 |\n")
    f.write("| 闪卡生成 | flashcard_generator.py:52 | 按钮点击(从未调用) | deepseek-v4-flash | 无 |\n\n")
    
    f.write("## 关键问题\n\n")
    f.write("1. 无 API 调用日志: 无法审计实际调用次数、Token 消耗、响应时间\n")
    f.write("2. 无错误记录: 无法了解 API 失败率和原因\n")
    f.write("3. 无超时处理: 300 秒超时无重试机制\n")
    f.write("4. 无 Token 计数: count_tokens() 方法为粗略估算\n")
    f.write("5. RAG 默认模拟模式: 实际向量搜索+LLM 生成路径未经充分测试\n")

print("AI_PIPELINE_AUDIT.md done")
