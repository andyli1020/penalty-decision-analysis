import pandas as pd
import json
import os

def analyze_data():
    input_file = r"c:\0_code\analyze_data\output\random_sample_1000_seed42\penalty_records.jsonl"
    
    print(f"开始读取数据文件：{input_file}")
    records = []
    with open(input_file, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
                
    df = pd.json_normalize(records)
    print(f"成功加载 {len(df)} 条处罚记录。")
    print("="*50)
    
    print("\n[1] 文本抽取状态统计:")
    status_counts = df['extraction.extract_status'].value_counts()
    print(status_counts.to_string())
    
    print("\n[2] 涉事平台案件数量 Top 10:")
    if 'filename_parse.platform' in df.columns:
        platforms = df['filename_parse.platform'].replace('', pd.NA).dropna()
        print(platforms.value_counts().head(10).to_string())

    print("\n[3] 罚款金额统计:")
    if 'penalty_result.fine_amount' in df.columns:
        fines = pd.to_numeric(df['penalty_result.fine_amount'], errors='coerce')
        valid_fines = fines.dropna()
        valid_fines = valid_fines[valid_fines > 0]
        
        print(f"  - 提取到有效罚款金额的案件数: {len(valid_fines)}")
        if len(valid_fines) > 0:
            print(f"  - 最高罚款: {valid_fines.max():,.2f} 元")
            print(f"  - 平均罚款: {valid_fines.mean():,.2f} 元")
            print(f"  - 中位数: {valid_fines.median():,.2f} 元")
            
            bins = [0, 1000, 10000, 50000, 100000, float('inf')]
            labels = ['1千元以下', '1千-1万', '1万-5万', '5万-10万', '10万以上']
            cats = pd.cut(valid_fines, bins=bins, labels=labels, right=False)
            print("\n  - 罚款金额区间分布:")
            print(cats.value_counts().sort_index().to_string())

    print("\n[4] 做出行政处罚最多的机关 Top 10:")
    if 'document.authority' in df.columns:
        auth_counts = df['document.authority'].replace('', pd.NA).dropna()
        print(auth_counts.value_counts().head(10).to_string())
        
    print("\n[5] 常见高频触犯法律统计 (粗略关键字匹配):")
    if 'legal_basis.violated_laws' in df.columns:
        all_laws = []
        for law_list in df['legal_basis.violated_laws'].dropna():
            if isinstance(law_list, list):
                all_laws.extend(law_list)
        
        if all_laws:
            law_keywords = ['食品安全法', '反不正当竞争法', '广告法', '电子商务法', '价格法', '产品质量法', '消费者权益保护法']
            law_stats = {kw: 0 for kw in law_keywords}
            
            for text in all_laws:
                if not isinstance(text, str): continue
                for kw in law_keywords:
                    if kw in text:
                        law_stats[kw] += 1
                        
            law_stats = {k: v for k, v in law_stats.items() if v > 0}
            if law_stats:
                sorted_laws = sorted(law_stats.items(), key=lambda x: x[1], reverse=True)
                for name, count in sorted_laws:
                    print(f"  - {name}: {count} 次")

    print("\n" + "="*50)
    print("分析完成！")

if __name__ == "__main__":
    analyze_data()
