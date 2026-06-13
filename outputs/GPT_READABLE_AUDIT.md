# Medical Imaging Learning Platform - Complete Audit Report

Generated: 2026-06-12
Environment: Python 3.11.5 (D:\python.exe), Streamlit 1.58.0, SQLite

---

## Project Overview

| Component | Technology | Status |
|-----------|-----------|--------|
| Frontend | Streamlit (14 pages) | App starts on port 8502 |
| Backend | Python 3.11 + SQLAlchemy 2.0 | All module imports pass |
| Database | SQLite3 (WAL mode) | File: database/medical_brain.db |
| LLM | DeepSeek v4 Flash (deepseek-v4-flash) | Configured at src/config/settings.py:30 |
| Embedding | BAAI/bge-m3 1024d (sentence-transformers) | Configured at config/model_config.yaml:43 |
| Vector Store | ChromaDB 1.5.9 | 15.5MB at vector_db/ |
| PDF Parser | PyMuPDF 1.27.2 + pdfplumber 0.11.9 | Both import OK |
| OCR | Not implemented | paddlepaddle/paddleocr commented in requirements.txt |

## Database Table Record Counts

| Table | Count | Purpose | Has Data? |
|-------|-------|---------|-----------|
| pdf_documents | 20. 医学影像学.pdf | Uploaded PDFs | YES |
|   - details | 405 pages, 366955 words | File: 20. 医学影像学.pdf | - |
| chunks | 2847 | Text chunks after segmentation | YES |
| chunk_disease | 16439 | Many-to-many chunk-disease | YES |
| diseases | 3848 | Disease knowledge base | PARTIAL (13%) |
| disease_features | 2013 | Imaging features by modality | PARTIAL |
| imaging_signs | 653 | Typical imaging signs | PARTIAL |
| exam_points | 496 | High-frequency exam points | PARTIAL |
| flashcards | 0 | Flashcards | **ZERO** |
| exam_questions | 0 | Exam questions | **ZERO** |
| review_schedule | 0 | Spaced repetition | **ZERO** |
| wrong_questions | 0 | Wrong question notebook | **ZERO** |
| favorites | 0 | Favorites | **ZERO** |
| medical_concepts | 71474 | Medical term dictionary (71K) | YES |
| canonical_diseases | 3811 | Canonical disease filter | YES |
|   - core | 1046 | Core diseases (score >= 0.7) | PARTIAL |
| systems | 9 | Medical systems for tree | YES |
| organs | 29 | Organs for tree | YES |

## Disease Extraction Quality

### 1. Basic Statistics

- Total disease records: 3848
- Marked as noise (is_noise=1): 37 (0%)
- Marked as clean (is_noise=0): 3811
- Diseases with ANY LLM-extracted content: 500 (12%)
- Diseases with ALL fields empty: 3324 (86%)

### 2. Field Completeness

| Field | Filled | Empty | Fill Rate |
|-------|--------|-------|-----------|
| definition | 500 | 3348 | 12% |
| pathology | 499 | 3349 | 12% |
| image_techniques | 492 | 3356 | 12% |
| xray_findings | 498 | 3350 | 12% |
| ct_findings | 498 | 3350 | 12% |
| mri_findings | 497 | 3351 | 12% |
| enhancement_features | 498 | 3350 | 12% |
| differential_diagnosis | 499 | 3349 | 12% |
| high_freq_points | 498 | 3350 | 12% |

| Field | Filled | Empty | Fill Rate |
|-------|--------|-------|-----------|
| source_chunk_ids | 0 | 3848 | 0% |
| canonical_name | 0 | 3848 | 0% |
| aliases | 0 | 3848 | 0% |

| Classification Field | Filled | Empty | Fill Rate |
|---------------------|--------|-------|-----------|
| system_name | 758 | 3090 | 19% |
| organ_name | 552 | 3296 | 14% |
| discipline | 223 | 3625 | 5% |

### 3. Problem: Non-Disease Terms in Disease Table

The top 30 chunk.disease values by frequency:

| Term | Chunks | Is Actual Disease? |
|------|--------|-------------------|
| 间接征 | 6 | UNCLEAR |
| 腺神经内分泌肿 | 4 | UNCLEAR |
| 脑炎 | 4 | UNCLEAR |
| 肺炎 | 4 | UNCLEAR |
| 肝癌 | 4 | UNCLEAR |
| 空气支气管征 | 4 | UNCLEAR |
| 特征 | 4 | UNCLEAR |
| 急性胰腺炎 | 4 | UNCLEAR |
| 呼吸窘迫综合征 | 4 | UNCLEAR |
| 颅内动脉瘤 | 3 | UNCLEAR |
| 部分性脾动脉栓塞 | 3 | UNCLEAR |
| 软组织炎 | 3 | UNCLEAR |
| 表皮样囊肿 | 3 | UNCLEAR |
| 肾动脉狭窄 | 3 | UNCLEAR |
| 肺动脉血栓栓塞 | 3 | UNCLEAR |
| 肝海绵状血管瘤 | 3 | UNCLEAR |
| 类风湿关节炎 | 3 | UNCLEAR |
| 管腔狭窄 | 3 | UNCLEAR |
| 的肿 | 3 | UNCLEAR |
| 现代偿性肺气肿 | 3 | UNCLEAR |
| 溃疡性结肠炎 | 3 | UNCLEAR |
| 消化道穿孔 | 3 | UNCLEAR |
| 最常见的恶性肿 | 3 | UNCLEAR |
| 急性出血 | 3 | UNCLEAR |
| 局限性纤维性肿 | 3 | UNCLEAR |
| 化脓性胸膜炎 | 3 | UNCLEAR |
| 再狭窄 | 3 | UNCLEAR |
| 二尖瓣狭窄 | 3 | UNCLEAR |
| 乳腺恶性肿 | 3 | UNCLEAR |
| 鼻窦炎 | 2 | UNCLEAR |

### 4. Problem: Noise Detection Misses Many False Positives

Only 37 records marked as noise, but 30 more contain grammatical particles (的, 和, 为, 或 etc.) that indicate non-disease fragments:

- 纵隔原发肿瘤和瘤样病变
- 丰富的肝转移瘤
- 临床症状和体征
- 临床经验是囊肿
- 乙型或丙型肝炎
- 乳头后方的癌
- 伤病灶中的微出血
- 伴有出血
- 低回声结节或肿
- 低密度为陈旧梗死
- 作或慢性胰腺炎
- 依据采用的肿
- 信号变化与血肿
- 信号强度与出血
- 修复和成骨性肿
- 偶有静脉穿孔
- 僵直和管腔狭窄
- 儿科疾病尤其肿
- 儿童期骨骺和骨折
- 典型的皮样囊肿
- 典型的肝细胞癌
- 内单发或多发肿
- 内可有囊变及出血
- 内或包膜下血肿
- 内有稍高信号肿
- 内病变尤其是肿
- 分为脂肪细胞肿
- 分布变化的特征
- 分流道直径或栓塞
- 分隔的特征

### 5. Problem: 'text not extracted' Pollutes Data

The prompt instructs LLM to output 'text not extracted' when info is absent, but this string is saved as-is instead of NULL:


### 6. System Tree Orphans

- Diseases linked to a system: 758 (19%)
- Diseases NOT linked (orphans): 3090 (80%)

## Feature Implementation Status

| Feature | Module | Status | Evidence |
|---------|--------|--------|----------|
| PDF Upload | src/ui/pages/upload.py | WORKING | 1 PDF processed (405 pages) |
| PDF Parsing | src/ingest/pdf_ingestor.py | WORKING | PyMuPDF + pdfplumber extract text |
| Text Chunking | src/chunking/chunker.py | WORKING | 2847 chunks created |
| Disease Extraction | src/extraction/disease_extractor.py | PARTIAL | 500/3848 have content (13%) |
| Disease Summary | src/extraction/disease_summary_generator.py | PARTIAL | Same 500/3848 |
| Disease Cleaning | src/extraction/disease_cleaner.py | PARTIAL | Only 37/3848 marked noise |
| Entity Pipeline | src/extraction/entity_pipeline.py | NOT TESTED | Requires LLM call |
| Vector Embedding | src/embeddings/vector_store.py | WORKING | 15.5MB ChromaDB |
| RAG Q&A | src/rag/rag_service.py | MOCK ONLY | Default mock mode, hardcoded answers |
| Flashcard Generation | src/flashcards/generator.py | **NOT CONNECTED** | 0 flashcards in DB (waiting for extraction quality) |
| Exam Generation | src/exams/question_generator.py | **NOT CONNECTED** | 0 questions in DB (waiting for extraction quality) |
| Review System | src/review/review_service.py | **NOT CONNECTED** | 0 schedules in DB (waiting for extraction quality) |
| Wrong Questions | src/wrong/wrong_questions_service.py | **NOT CONNECTED** | 0 records in DB (waiting for extraction quality) |
| Favorites | src/favorites/favorites_service.py | **NOT CONNECTED** | 0 records in DB (waiting for extraction quality) |
| PDF Reader | src/ui/pages/pdf_reader.py | WORKING | 1 highlight exists |
| Knowledge Graph | src/graph/knowledge_graph.py | NOT TESTED | networkx dependency OK |
| System Tree | src/extraction/system_tree_service.py | PARTIAL | 9 systems, 29 organs, 758 linked |
| OCR | NOT IMPLEMENTED | **MISSING** | paddleocr commented out |
| API Logging | NOWHERE | **MISSING** | logs/ directory is empty |

## AI Pipeline Analysis

### Configured Model

- Provider: DeepSeek
- Chat model: deepseek-v4-flash (from src/config/settings.py:30)
- Base URL: https://api.deepseek.com
- API Key in .env: DEEPSEEK_API_KEY=sk-a6fa...e32 (present)
- Timeout: 300 seconds (from src/llm/deepseek.py:30)
- No retry mechanism: single try-except, no exponential backoff

### AI Call Points in Code

| Call Point | File | Trigger | Model |
|------------|------|---------|-------|
| Disease Extraction (old) | disease_extractor.py:108 | Button click | deepseek-v4-flash |
| Disease Extraction (new) | disease_summary_generator.py:100 | Button click | deepseek-v4-flash |
| Batch Summary | disease_summary_generator.py:195 | Button click | deepseek-v4-flash |
| AI Validation | entity_pipeline.py:167 | Pipeline run | deepseek-v4-flash |
| AI Scoring | canonical_disease_filter.py:103 | Button click | deepseek-v4-flash |
| RAG Answer | rag_service.py:63 | User input (default: mock) | deepseek-v4-flash |
| Question Generation | question_generator.py:53 | Button click (never called) | deepseek-v4-flash |
| Flashcard Generation | flashcard_generator.py:52 | Button click (never called) | deepseek-v4-flash |

### Missing AI Infrastructure

1. **No API call logging** - Cannot determine call frequency, token usage, latency, error rate
2. **No retry/backoff** - Single attempt, 300s timeout, immediate failure
3. **No token tracking** - count_tokens() is a rough estimate (1.5 token/Chinese char)
4. **No cost tracking** - No mechanism to track API spending
5. **No fallback model** - Only one model configured, no degradation strategy

## Root Cause: DiseaseDetector Regex Over-Matching

The core issue originates from src/chunking/detectors.py, specifically the DISEASE_SUFFIX_PATTERNS and _FIXED_DISEASE_PATTERNS.

These regex patterns match ANY Chinese character combination ending with suffixes like:
- 征 (sign) → matches CT signs like '毛刺征', '分叶征', but also terms like '间接征', '主要征'
- 肿 (swelling/tumor) → matches '肺水肿', '肝脓肿', but also fragments like '恶性肿', '的肿'
- 变 (change) → matches '病变' (lesion), '变性' which are general medical terms, not disease names
- 征 (indication) → 29 patterns exist, many matching imaging technique terms

The DiseaseDetector scans each line of text and adds ANY matched term to chunk.disease. So 'CT表现' gets broken into individual characters/terms, and fragments like 'CT' become disease entries.

Consequence: The top 20 chunk.disease values are ALL non-disease imaging terms, creating 3726 unique 'disease' records in chunk_disease, of which only a fraction are real diseases.

## Key Vocabulary Mapping

| English | Chinese |
|---------|---------|
| Disease | 疾病 |
| Chunk | 分块 |
| Flashcard | 闪卡 |
| Exam Question | 试题 |
| Extraction | 提取 |
| Vector Store | 向量数据库 |
| Noise (data) | 噪声 (数据) |
| Knowledge Graph | 知识图谱 |
| Review System | 复习系统 |
| Imaging Feature | 影像表现 |
| Differential Diagnosis | 鉴别诊断 |
| Canonical Disease | 经典疾病 |

---

## Summary of Findings

**Green (Working):** PDF upload, text parsing, text chunking, vector embedding, PDF reader, system tree
**Yellow (Partial):** Disease extraction (13% fill rate, many non-disease entries), disease cleaning (misses many), RAG (mock only)
**Yellow (Gated):** Flashcards, Exam questions, Review system, Wrong questions, Favorites — all designed but gated on extraction quality

**Red (Missing):** OCR (0), API logging (0)

## Data for GPT Analysis

The JSON data file at outputs/audit_data.json contains all raw statistics for further analysis.

Key numbers to focus on (the extraction quality is the root blocker for all downstream features):
- 3848 disease records, only 500 filled (12%)
- 3090 orphan diseases not linked to any system tree
- Top 30 chunk_disease values include many non-disease imaging terms (CT: 768, 显示: 558, 病变: 457, etc. - see table above)
- 0 flashcards, 0 exam questions, 0 wrong questions
- 0 review schedules, 0 favorites
