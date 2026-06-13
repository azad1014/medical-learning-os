# AI 管线审计报告

## 模型调用

### 配置的模型
- 供应商: DeepSeek
- 聊天模型: deepseek-v4-flash
- 推理模型: deepseek-v4-pro (配置中存在但代码中未使用)
- Embedding 模型: BAAI/bge-m3 (local, sentence-transformers)

### 证据
- src/config/settings.py:30: deepseek_chat_model = "deepseek-v4-flash"
- config/model_config.yaml:10: chat_model: deepseek-v4-flash
- src/embeddings/embedding_service.py:42: 默认模型 BAAI/bge-m3

## 调用频率
无法确定。日志目录 (logs/) 为空，无任何 API 调用日志。

## Token 消耗
无法确定。代码中只有 token 计数估算 (src/llm/deepseek.py:100)，未记录实际用量。

## 平均响应时间
无法确定。无日志记录。

## 错误率
无法确定。无日志记录。

## 超时率
无法确定。无日志记录。

## AI 调用点清单

| 调用点 | 位置 | 触发方式 | 模型 | 有无日志 |
|--------|------|---------|------|---------|
| 疾病提取(旧引擎) | disease_extractor.py:108 | 按钮点击 | deepseek-v4-flash | 无 |
| 疾病提取(新引擎) | disease_summary_generator.py:100 | 按钮点击 | deepseek-v4-flash | 无 |
| 疾病批量补全 | disease_summary_generator.py:195 | 按钮点击 | deepseek-v4-flash | 无 |
| AI 验证 | entity_pipeline.py:167 | 管线执行 | deepseek-v4-flash | 无 |
| AI 评分 | canonical_disease_filter.py:103 | 按钮点击 | deepseek-v4-flash | 无 |
| RAG 问答 | rag_service.py:63 | 用户输入(默认模拟) | deepseek-v4-flash | 无 |
| 试题生成 | question_generator.py:53 | 按钮点击(从未调用) | deepseek-v4-flash | 无 |
| 闪卡生成 | flashcard_generator.py:52 | 按钮点击(从未调用) | deepseek-v4-flash | 无 |

## 关键问题

1. 无 API 调用日志: 无法审计实际调用次数、Token 消耗、响应时间
2. 无错误记录: 无法了解 API 失败率和原因
3. 无超时处理: 300 秒超时无重试机制
4. 无 Token 计数: count_tokens() 方法为粗略估算
5. RAG 默认模拟模式: 实际向量搜索+LLM 生成路径未经充分测试
