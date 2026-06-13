# 核心医学疾病知识库升级项目

## 项目目标

1. 构建干净、可用的核心疾病库（DiseaseV2），替代旧 Disease 表。
2. 支持闪卡、题库、AI导师、Summary回填。
3. 保证数据质量，动态验证污染和泛化概念。
4. 支持分步执行和阶段性验收，输出中文报告。
5. 避免修改旧数据库或回填非CORE疾病。

## 管线阶段概览

Phase 1：核验 MedicalEntityRecognizerV2  
Phase 2：构建核心疾病库（DiseaseV2）  
Phase 3：孤儿疾病系统/器官回填  
Phase 4：疾病等级分级（CORE/COMMON/GENERAL/SUBTYPE/PATHOLOGY）  
Phase 5：来源标记（TEXTBOOK/DICTIONARY/MERGED）  
Phase 6：下游模块重构（Flashcard/QuestionGenerator/AI Teacher）  
Phase 7：最终验收（中文报告、表格、示例）