import pandas as pd
import json
import numpy as np
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent

def generate_statistical_features():
    """
    基于处罚决定书样本数据生成统计特征（Feature Engineering）
    对齐《特征说明(1).xlsx》中的 33 个维度
    """
    input_file = PROJECT_ROOT / "output" / "penalty_records.jsonl"
    
    records = []
    with open(input_file, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
                
    df = pd.json_normalize(records)
    
    print("开始生成对齐后的统计特征...\n")
    
    features = pd.DataFrame()

    # --- 1. 主体特征 ---
    features['entity_name'] = df['party.name'].fillna('未知')
    features['credit_code'] = df['party.credit_code'].fillna('未知')
    features['entity_type'] = df['party.entity_type'].fillna('其他')
    features['industry'] = df['party.industry'].fillna('其他')
    features['is_first_offense'] = df['party.is_first_offense'].fillna('无法判断')
    features['has_parent_chain'] = df['party.has_parent_chain'].fillna('否')
    
    # 提取区县和街道 (从地址中尝试提取)
    def extract_location(addr):
        if not isinstance(addr, str) or not addr: return "未知", "未知"
        district = "未知"
        street = "未知"
        # 简单正则匹配
        d_match = re.search(r'([^省市]+?[区县])', addr)
        if d_match: district = d_match.group(1)
        s_match = re.search(r'([^\s]+?[街道办事处|乡|镇])', addr)
        if s_match: street = s_match.group(1)
        return district, street

    import re
    locs = df['party.address'].apply(extract_location)
    features['location_district'] = [l[0] for l in locs]
    features['location_street'] = [l[1] for l in locs]

    # --- 2. 违法行为特征 ---
    features['violation_type'] = df['legal_basis.violated_laws'].fillna('未知')
    features['product_involved'] = "未知" # 暂无专门提取，后续可优化
    features['violation_duration_days'] = 0 # 暂无专门提取，默认0
    features['is_intentional'] = df['violation.is_intentional'].fillna('无法判断')
    features['supply_chain_issue'] = df['violation.supply_chain_issue'].fillna('否')

    # --- 3. 处罚结果特征 ---
    def get_penalty_types(row):
        types = []
        if row.get('penalty_result.warning'): types.append("警告")
        if row.get('penalty_result.confiscation'): types.append("没收违法所得")
        if row.get('penalty_result.fine_amount', 0) > 0: types.append("罚款")
        return ";".join(types) if types else "其他"

    features['penalty_types'] = df.apply(get_penalty_types, axis=1)
    features['fine_amount'] = pd.to_numeric(df['penalty_result.fine_amount'], errors='coerce').fillna(0)
    features['confiscated_amount'] = pd.to_numeric(df['penalty_result.illegal_income_amount'], errors='coerce').fillna(0)
    features['is_mitigated'] = df['penalty_result.is_mitigated'].fillna('否')
    features['mitigation_reason'] = df['penalty_result.mitigation_reason'].fillna('')
    features['total_penalty'] = features['fine_amount'] + features['confiscated_amount']

    # --- 4. 执法程序特征 ---
    features['case_source'] = df['document.case_source'].fillna('其他')
    features['is_registered'] = df['document.is_registered'].fillna('是')
    features['informed_rights'] = df['document.informed_rights'].fillna('是')
    features['has_statement_defense'] = df['document.has_statement_defense'].fillna('否')
    features['statement_accepted'] = "不适用" # 暂无提取逻辑
    features['case_processing_days'] = 0 # 暂无提取逻辑
    features['is_public'] = "是" # 默认为公开

    # --- 5. 时空与环境特征 ---
    # 处罚日期解析
    df['dt'] = pd.to_datetime(df['document.penalty_date'], errors='coerce')
    features['decision_year'] = df['dt'].dt.year.fillna(pd.to_numeric(df['filename_parse.year'], errors='coerce')).fillna(2021).astype(int)
    features['decision_month'] = df['dt'].dt.month.fillna(0).astype(int)
    features['decision_quarter'] = df['dt'].dt.quarter.fillna(0).astype(int)
    features['is_covid_period_related'] = df['text_content.is_covid_related'].apply(lambda x: "是" if x else "否")

    # --- 6. 文本特征 ---
    features['doc_length'] = df['text_content.text_length'].fillna(0).astype(int)
    features['has_recidivism_keyword'] = df['text_content.has_recidivism'].apply(lambda x: "是" if x else "否")
    features['has_complaint_keyword'] = df['text_content.has_complaint'].apply(lambda x: "是" if x else "否")

    print("\n特征工程完成！共生成了 {} 个维度。".format(len(features.columns)))
    print("-" * 50)
    
    # 保存特征到 CSV
    output_path = PROJECT_ROOT / "output" / "analysis_results" / "penalty_features_aligned.csv"
    if not os.path.exists(os.path.dirname(output_path)):
        os.makedirs(os.path.dirname(output_path))
    features.to_csv(output_path, index=False, encoding='utf-8-sig')
    print(f"\n对齐后的特征数据已保存至: {output_path}")

if __name__ == "__main__":
    generate_statistical_features()
