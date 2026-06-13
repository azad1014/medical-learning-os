# AGENTS.md

## 项目名称

医学影像学第二大脑（Medical Imaging Second Brain）

---

## 项目目标

本项目用于构建个人医学知识库系统。

目标用户：

* 临床医学本科生
* 医学生期末考试复习
* 医学考研
* 执业医师考试

系统必须能够从教材和课程资料中自动构建知识库。

支持：

* PDF教材
* PPT导出PDF
* 讲义PDF
* 扫描版PDF

核心能力：

* 教材解析
* OCR识别
* 医学知识提取
* RAG检索问答
* 疾病数据库
* 闪卡生成
* 模拟试题生成
* 知识图谱

---

## 语言要求

所有内容使用中文：

* UI界面
* 日志
* 错误提示
* 闪卡
* 模拟试题
* 问答结果
* 数据库字段说明

禁止英文界面。

代码内部变量允许英文。

---

## 开发原则

禁止：

* Mock数据
* Fake数据
* Placeholder内容
* 硬编码疾病
* 硬编码闪卡
* 硬编码试题

所有数据必须来自用户上传资料。

---

## 技术栈

Python 3.12

前端：

Streamlit

数据库：

SQLite

ORM：

SQLAlchemy

向量数据库：

ChromaDB

PDF解析：

PyMuPDF
pdfplumber

OCR：

PaddleOCR

Embedding：

text-embedding-3-large

知识图谱：

NetworkX

导出：

CSV
JSON
Excel

日志：

loguru

配置：

pydantic-settings

---

﻿# ==========================================
# DeepSeek与多模型架构增强规范
# ==========================================

## LLM架构要求

系统必须采用 Provider Pattern。

禁止业务代码直接调用任何厂商SDK。

必须实现统一抽象层。

架构：

BaseLLMProvider

↓

DeepSeekProvider

OpenAIProvider

OllamaProvider

所有业务模块只能调用：

llm_service.generate()

不得直接调用：

* openai sdk
* deepseek sdk
* ollama sdk

这样未来更换模型无需修改业务逻辑。

---

## 默认模型配置

默认模型供应商：

DeepSeek

默认模型：

deepseek-v4-flash

复杂推理任务：

deepseek-v4-pro

系统启动后默认使用：

deepseek-v4-flash

用户可在设置页面切换：

* DeepSeek
* OpenAI
* Ollama

---

## 配置文件

新增：

config/model_config.yaml

示例：

provider: deepseek

chat_model: deepseek-v4-flash

reasoning_model: deepseek-v4-pro

embedding_provider: local

embedding_model: bge-m3

temperature: 0.2

top_p: 0.95

max_tokens: 8192

所有模型配置统一从配置文件读取。

禁止硬编码。

---

## Embedding要求

禁止Embedding依赖OpenAI。

默认Embedding：

BAAI/bge-m3

支持：

* 本地Embedding
* API Embedding

推荐：

bge-m3

原因：

* 中文效果优秀
* 医学术语表现良好
* 本地部署方便
* 免费

向量数据库：

ChromaDB

---

## 本地模型支持

必须支持：

Ollama

推荐模型：

qwen3:14b

qwen3:32b

deepseek-r1

deepseek-v3

用户可切换：

远程API模式

本地模型模式

---

## Prompt管理系统

禁止将Prompt硬编码在Python代码中。

新增目录：

src/prompts/

包含：

disease_extraction.txt

flashcard_generation.txt

exam_generation.txt

rag_answer.txt

knowledge_graph.txt

memory_trick.txt

所有Prompt必须文件化管理。

支持热更新。

---

## 医学考试强化模式

新增：

Phase 6.5

考试强化模式

目标：

自动识别高频考点疾病。

例如：

肺癌

肺结核

肺炎

肺栓塞

脑梗死

脑出血

肝癌

胰腺癌

系统自动提高：

闪卡数量

模拟题数量

复习权重

普通疾病：

5~10张闪卡

高频疾病：

15~20张闪卡

高频疾病：

20题以上

---

## 教材质量评估器

新增：

Phase 4.5

教材质量分析模块

功能：

统计教材覆盖情况。

检查：

1. 已识别疾病数量

2. 各系统覆盖率

3. 缺失CT表现疾病

4. 缺失MRI表现疾病

5. 缺失鉴别诊断疾病

6. 闪卡不足疾病

7. 试题不足疾病

输出：

coverage_report.html

coverage_report.json

study_priority_report.html

自动生成：

考试重点排行榜

高频疾病排行榜

建议复习顺序

---

## 医学生学习模式

新增学习模式：

期末考试模式

考研西综模式

执业医师模式

自定义模式

不同模式影响：

* 闪卡数量
* 出题策略
* 高频考点权重
* 复习优先级

---

## RAG回答规范

医学问题回答时必须返回：

教材原文

教材页码

所属章节

疾病名称

AI总结

考试考点

易错点

记忆口诀（可选）

禁止仅返回AI总结。

---

## 数据安全

所有教材仅保存在本地。

禁止自动上传教材内容到第三方平台。

用户必须能够选择：

仅本地模式

API增强模式

默认提示用户当前模式。

---

## 最终目标

该项目不是普通知识库。

最终目标：

构建可持续扩展的医学第二大脑。

支持：

医学影像学

诊断学

病理学

内科学

外科学

妇产科学

儿科学

药理学

未来新增学科无需修改核心架构。

---


## 项目目录

medical_second_brain/

uploads/

database/

vector_db/

exports/

flashcards/

exams/

knowledge_graph/

logs/

config/
src/

ingest/

ocr/

chunking/

extraction/

embeddings/

rag/

flashcards/

exams/

graph/

database/

ui/

tests/

app.py

requirements.txt

README.md

AGENTS.md

---

## 开发流程

严格按照阶段开发。

完成一个阶段后：

1. 编写测试
2. 运行测试
3. 修复错误
4. 更新文档

测试通过后进入下一阶段。

禁止跳阶段。

---

# Phase 1

PDF导入系统

目标：

上传教材并解析内容。

要求：

支持：

* 普通PDF
* 扫描PDF
* 大文件PDF（80MB以上）

功能：

* 自动提取文本
* 自动OCR
* 自动统计页数
* 自动统计字数
* 自动保存原始文本

必须写入数据库。

---

# Phase 2

医学智能分块

切块优先级：

章节

↓

系统

↓

疾病

↓

段落

禁止仅按固定长度切块。

目标：

一个Chunk尽量只对应一个疾病。

每个Chunk保存：

* PDF来源
* 章节
* 系统
* 疾病
* 页码

---

# Phase 3

医学知识提取

每个疾病必须提取：

* 疾病名称
* 定义
* 病理基础
* 检查技术
* X线表现
* CT表现
* MRI表现
* 增强特点
* 典型征象
* 鉴别诊断
* 高频考点

结果写入数据库。

禁止仅保存在内存。

---

# Phase 4

向量数据库

为Chunk建立Embedding。

存入ChromaDB。

必须保存：

* disease
* system
* chapter
* page
* source_pdf

支持：

* 新增教材
* 增量更新
* 相似度检索

---

# Phase 5

RAG问答

用户提问：

例如：

肺癌典型CT表现是什么？

必须执行：

1. 检索教材
2. 返回教材原文
3. 返回页码
4. 返回章节
5. 生成答案
6. 生成考试重点

禁止无依据回答。

---

# Phase 6

闪卡系统

根据教材自动生成。

闪卡类型：

疾病 → 表现

表现 → 疾病

检查技术

鉴别诊断

高频考点

每个疾病：

5~10张

保存到数据库。

支持导出Anki。

---

# Phase 7

考试系统

自动生成：

* 单选题
* 多选题
* 简答题
* 病例分析题
* 影像描述题

题目来源必须可追溯。

记录来源页码。

---

# Phase 8

知识图谱

关系：

系统

→ 疾病

→ 检查技术

→ 征象

→ 影像特征

支持可视化。

---

## 支持学科扩展

架构必须支持未来新增：

* 诊断学
* 病理学
* 内科学
* 外科学
* 妇产科学
* 儿科学
* 药理学

禁止写死为医学影像学。

---

## 数据持久化

以下数据必须永久保存：

* PDF
* Chunk
* 向量
* 疾病库
* 闪卡
* 试题
* 知识图谱

系统重启后不得丢失。

---

## 数据库状态页面

必须提供：

* PDF数量
* 疾病数量
* Chunk数量
* 向量数量
* 闪卡数量
* 试题数量
* 最后更新时间

---

## 医学验收标准

随机检查：

肺癌

肺结核

肺炎

脑梗死

脑出血

肝癌

肾癌

必须包含：

* 定义
* 检查技术
* X线表现
* CT表现
* MRI表现
* 鉴别诊断
* 高频考点

每个疾病：

闪卡 ≥ 5

试题 ≥ 5

否则视为失败。

---

## 最终验收标准

上传教材后：

搜索"肺癌"

系统必须能够：

1. 检索教材
2. 显示教材原文
3. 显示页码
4. 显示章节
5. 生成总结
6. 生成闪卡
7. 生成试题
8. 写入数据库

全部完成才视为项目成功。

禁止仅实现前端界面。

禁止空壳项目。
