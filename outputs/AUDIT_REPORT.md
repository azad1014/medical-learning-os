# 医学学习平台 - 最终审计报告

## 已验证事实

### 架构
- 前端: Streamlit 单页应用，14 个侧边栏路由页面
- 后端: Python 3.11 + SQLAlchemy ORM + SQLite 数据库
- AI 模型: DeepSeek v4 Flash (deepseek-v4-flash)
- 向量存储: ChromaDB + BGE-M3 1024维嵌入
- Embedding 模型: BAAI/bge-m3 (sentence-transformers)，本地运行
- PDF 解析: PyMuPDF + pdfplumber (OCR 未实现)

### 数据库状态
| 表名 | 记录数 |
|------|--------|
| pdf_documents | 1 |
| chunks | 2847 |
| chunk_disease | 16439 |
| diseases | 3848 |
| disease_features | 2013 |
| imaging_signs | 653 |
| exam_points | 496 |
| flashcards | 0 |
| exam_questions | 0 |
| review_schedule | 0 |
| medical_concepts | 71474 |
| canonical_diseases | 3811 |
| systems | 9 |
| organs | 29 |
| wrong_questions | 0 |
| favorites | 0 |
| highlight | 1 |

### 疾病提取质量
- 3848 个疾病记录中仅 500 个有 LLM 提取的有效内容(13.0%)
- 定义字段填充: 500/3848 (13.0%)
- CT 表现字段填充: 498/3848 (12.9%)
- 鉴别诊断字段填充: 499/3848 (13.0%)
- 高频考点字段填充: 498/3848 (12.9%)
- 来源追踪字段(source_chunk_ids): 3848/3848 为空(0%)
- 标准名(canonical_name): 3848/3848 为空(0%)
- 别名(aliases): 3848/3848 为空(0%)

### 噪声情况
- is_noise=1 (已标记噪声): 37 条
- is_noise=0 (标记清洁): 3793 条，但其中包含大量非疾病名
- chunk.disease 前 20 名中包含 20 个非疾病术语(CT, 显示, 病变, 信号等)
- 原因: DiseaseDetector 正则匹配到了教材中的影像学术语

### 功能可用性
- PDF 上传与解析: 可用 (1 个文件成功)
- 文本分块: 可用 (2847 chunks)
- 疾病提取与展示: 部分可用 (内容填充率极低)
- 向量化: 可用 (15.5MB ChromaDB)
- RAG 问答: 仅模拟模式可用
- 闪卡生成: 不可用 (0 张闪卡)
- 试题生成: 不可用 (0 道试题)
- 错题本: 不可用 (0 条记录)
- 复习系统: 不可用 (0 条排期)
- OCR 解析: 未实现
- AI 调用日志: 不存在

## 未验证事项

1. DeepSeek API 实际调用频率和 Token 消耗: 日志缺失
2. DeepSeek API 错误率和超时率: 日志缺失
3. DeepSeek API 平均响应时间: 日志缺失
4. 向量检索的语义检索准确率: 未进行测试
5. LLM 提取内容的医学准确率: 缺少专家审核
6. OCR 对扫描 PDF 的效果: 未实现, 无法测试
7. 知识图谱页面的可视化效果: 未实际运行查看
8. 应用在各浏览器/设备上的兼容性: 依赖 Streamlit
9. 系统在实际使用时的内存/CPU 消耗: 未测试

## 风险点

### P1 - 下游功能待接入

1. **闪卡/试题/复习/错题/收藏 均未接入知识库**
   - flashcard: 0 条, exam_questions: 0 条, review_schedule: 0 条, wrong_questions: 0 条, favorites: 0 条
   - 代码已写好（generator/模板），但用户主动暂未连接
   - 原因: 提取知识库质量不足以支撑下游功能

### P1 - 数据质量问题

4. **3848 个疾病记录中 87% 内容为空**
   - 3348 个疾病所有内容字段为空或 "文本未提及"
   - source/chunks/database/models.py Disease 表

5. **LLM 提取"文本未提及"作为有效内容保存**
   - 代码位置: src/prompts/disease_extraction.txt 第 5 行
   - 影响: 字段看似有值实际无信息量
   - 数量: 大量疾病记录

6. **疾病名中包含大量非疾病术语**
   - chunk.disease 前 20 名全部为影像学术语(CT, 显示, 病变等)
   - 代码位置: src/chunking/detectors.py _FIXED_DISEASE_PATTERNS

7. **疾病标准化缺失**
   - 标准名: 0/3848
   - 别名: 0/3848
   - 来源追踪: 0/3848

### P2 - 监控与运维

8. **无 API 调用日志**
   - logs/ 目录为空
   - loguru 已导入但未配置 API 日志

9. **无 API 重试机制**
   - src/llm/deepseek.py generate_with_messages 无 try-catch 重试

10. **RAG 问答默认模拟模式**
   - src/rag/rag_service.py:30 (get_mock_answer)
   - 用户不会收到真实向量检索结果

11. **试题模板仅为占位符**
   - 生成的答案为"详见教材。"
   - 多选选项全部为 A/B/C/D 固定值

## 优先级排序

| 优先级 | 问题 | 影响范围 | 严重程度 |
|--------|------|---------|---------|
| P1 | 闪卡/试题/复习/错题/收藏未接入 | 5 个功能暂未连接（等待提取质量达标） | 中等 |
| P1 | RAG 问答默认模拟模式 | 无法获取真实教材内容 | 阻塞 |
| P1 | 疾病提取内容填充率仅 13% | 3848 条记录基本无效 | 严重 |
| P1 | 疾病名中包含大量非疾病术语 | 知识库质量严重受损 | 严重 |
| P1 | "文本未提及" 作为有效字段值 | 数据无法区分空与有值 | 严重 |
| P1 | 疾病标准化缺失 | 无法去重、合并、别名搜索 | 严重 |
| P2 | 无 API 调用日志 | 无法审计和调优 | 中等 |
| P2 | 无 API 重试机制 | API 故障时体验中断 | 中等 |
| P2 | OCR 未实现 | 扫描 PDF 无法处理 | 低 |
| P2 | 试题模板仅为占位符 | 生成内容无意义 | 低 |
