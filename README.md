# 医学影像学第二大脑 🧠

Medical Imaging Second Brain — 个人医学知识库系统。

## 功能

- 教材导入 — 上传PDF教材，自动提取文本、统计信息
- 智能分块 — 按章节/系统/疾病层级切分
- 医学知识提取 — 提取疾病定义、影像表现、鉴别诊断
- RAG问答 — 基于教材原文的智能问答
- 闪卡系统 — 自动生成Anki闪卡
- 考试系统 — 自动生成模拟试题
- 知识图谱 — 可视化疾病关系网络

## 快速开始

```bash
pip install -r requirements.txt
streamlit run app.py
```

## 技术栈

| 组件 | 技术 |
|------|------|
| 前端 | Streamlit |
| 数据库 | SQLite + SQLAlchemy |
| 向量库 | ChromaDB |
| PDF解析 | PyMuPDF + pdfplumber |
| OCR | PaddleOCR |
| LLM | DeepSeek (v4-flash / v4-pro) |
| 知识图谱 | NetworkX |

## 开发阶段

1. PDF导入系统
2. 医学智能分块
3. 医学知识提取
4. 向量数据库
5. RAG问答
6. 闪卡系统
7. 考试系统
8. 知识图谱

详情见 [AGENTS.md](./AGENTS.md)。

## 目录结构

```
app.py                 主入口
config/                配置文件
src/                   源代码
  ingest/              PDF导入
  database/            数据库
  ui/                  前端页面
tests/                 测试
uploads/               上传文件
database/              SQLite数据
logs/                  日志
```
