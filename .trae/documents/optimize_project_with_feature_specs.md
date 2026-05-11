# 项目优化计划：基于《特征说明(1).xlsx》完善特征提取与工程

根据收到的特征说明文件，本项目需要从现有的基础字段提取优化为更全面、更专业的 33 维特征体系。以下是具体的实施步骤：

## 1. 特征体系对齐 (Dimension Alignment)

将根据《特征说明(1).xlsx》定义的 6 个维度进行特征提取：
- **主体特征**: entity_name, credit_code, entity_type, industry, is_first_offense, has_parent_chain, location_district, location_street
- **违法行为特征**: violation_type, product_involved, violation_duration_days, is_intentional, supply_chain_issue
- **处罚结果特征**: penalty_types, fine_amount, confiscated_amount, is_mitigated, mitigation_reason, total_penalty
- **执法程序特征**: case_source, is_registered, informed_rights, has_statement_defense, statement_accepted, case_processing_days, is_public
- **时空与环境特征**: decision_year, decision_month, decision_quarter, is_covid_period_related
- **文本特征**: doc_length, has_recidivism_keyword, has_complaint_keyword

## 2. 核心脚本升级 (Script Upgrades)

### 2.1 升级 `extract_txt_to_json.py`
- **目的**: 扩大原始字段提取范围，为特征工程提供更丰富的原始数据。
- **改动**:
    - 增强正则匹配逻辑，覆盖“行业”、“主体类型”、“减轻/从轻理由”等语义字段。
    - 增加对“违法持续时间”、“办案周期”等数值型字段的初步识别。
    - 细化处罚种类（警告、罚款、没收）的提取逻辑。

### 2.2 升级 `src/processing/feature_engineering.py`
- **目的**: 实现从 JSON 到特征矩阵的精准转换。
- **改动**:
    - 按照 Excel 定义的 33 个字段名重新组织特征生成逻辑。
    - 实现分类变量（如 `entity_type`, `industry`）的编码逻辑。
    - 增加时间维度特征（月份、季度）的计算。
    - 增加文本关键词特征（累犯、投诉、疫情相关）的布尔判定。

## 3. 质量评估与验证 (Verification)

- **字段覆盖率测试**: 运行 `evaluate_json_extraction.py` 查看新增字段的提取成功率。
- **数据对账**: 抽取部分样本，手动核对生成的 `penalty_features.csv` 是否与原始 PDF 内容一致。
- **统计描述**: 对生成的特征进行初步统计分析（均值、分布），确保数值逻辑合理（如 `total_penalty` 应等于 `fine_amount` + `confiscated_amount`）。

## 4. 实施顺序 (Execution Order)

1.  **准备阶段**: 确认环境依赖（已安装 `openpyxl`, `tabulate`）。
2.  **提取层优化**: 修改 `extract_txt_to_json.py` 并对少量样本进行重跑验证。
3.  **工程层优化**: 修改 `feature_engineering.py` 实现全量 33 维特征生成。
4.  **全量重跑**: 执行全量提取与特征生成。
5.  **总结报告**: 生成最终的特征提取质量报告。
