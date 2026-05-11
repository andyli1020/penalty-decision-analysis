import json
import os
import pandas as pd

jsonl_path = r'c:\0_code\analyze_data\output\penalty_records.jsonl'
output_csv = r'c:\0_code\analyze_data\output\json_extraction_summary.csv'
report_md = r'c:\0_code\analyze_data\output\json_extraction_report.md'

def main():
    print("开始统计 JSONL 数据特征...")
    
    if not os.path.exists(jsonl_path):
        print(f"找不到 {jsonl_path}")
        return

    records = []
    with open(jsonl_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
                
    total_records = len(records)
    print(f"共读取到 {total_records} 条 JSON 记录。")
    
    # 统计各个核心字段的存在率/有效率
    stats = {
        'party_name': 0,
        'credit_code': 0,
        'address': 0,
        'penalty_date': 0,
        'violated_laws': 0,
        'penalty_basis': 0,
        'fine_amount_gt_0': 0,
        'illegal_income_gt_0': 0,
        'is_warning': 0,
        'is_confiscation': 0
    }
    
    for r in records:
        # party
        party = r.get('party', {})
        if party.get('name'): stats['party_name'] += 1
        if party.get('credit_code'): stats['credit_code'] += 1
        if party.get('address'): stats['address'] += 1
        
        # document
        doc = r.get('document', {})
        if doc.get('penalty_date'): stats['penalty_date'] += 1
        
        # legal basis
        lb = r.get('legal_basis', {})
        if lb.get('violated_laws'): stats['violated_laws'] += 1
        if lb.get('penalty_basis'): stats['penalty_basis'] += 1
        
        # penalty result
        pr = r.get('penalty_result', {})
        if pr.get('fine_amount', 0) > 0: stats['fine_amount_gt_0'] += 1
        if pr.get('illegal_income_amount', 0) > 0: stats['illegal_income_gt_0'] += 1
        if pr.get('warning'): stats['is_warning'] += 1
        if pr.get('confiscation'): stats['is_confiscation'] += 1

    # 生成统计 DataFrame
    data = []
    for field, count in stats.items():
        coverage = (count / total_records) * 100 if total_records > 0 else 0
        data.append({
            '字段维度': field,
            '有效提取数量': count,
            '覆盖率(%)': round(coverage, 2)
        })
        
    df = pd.DataFrame(data)
    df.to_csv(output_csv, index=False, encoding='utf-8-sig')
    print(f"\n统计结果已保存至 {output_csv}")
    
    # 写入 Markdown 报告
    with open(report_md, 'w', encoding='utf-8') as f:
        f.write("# 批量 TXT 到 JSON 结构化提取质量报告\n\n")
        f.write(f"- **目标提取总数**: {total_records}\n")
        f.write(f"- **实际成功汇总记录数**: {total_records}\n\n")
        
        f.write("## 核心字段覆盖率分析\n\n")
        f.write("| 提取字段维度 | 成功提取/判定数量 | 字段覆盖率/占比 |\n")
        f.write("| :--- | :--- | :--- |\n")
        for item in data:
            f.write(f"| {item['字段维度']} | {item['有效提取数量']} | {item['覆盖率(%)']}% |\n")
            
        f.write("\n### 下一步分析建议\n")
        f.write("- **高覆盖字段**（如当事人名称、处罚日期等）：可直接用于多维度统计（如时间趋势、主体类型分布）。\n")
        f.write("- **法律法规字段**：已提取的违法依据和处罚依据，可用于进行文本聚类或高频法条分析。\n")
        f.write("- **金额字段**：罚款金额大于 0 的案件，可结合后续的机器学习模型，深入分析决定罚款的核心影响因子。\n")

    print(f"质量报告已生成至 {report_md}")

if __name__ == '__main__':
    main()