import json
import pandas as pd
from collections import Counter
import re

def main():
    jsonl_path = r'c:\0_code\analyze_data\output\penalty_records.jsonl'
    
    platforms = Counter()
    authorities = Counter()
    fines = []
    laws = Counter()
    
    total_records = 0
    ok_records = 0
    
    # 简单的平台别名映射字典
    platform_mapping = {
        '饿了么': ['饿了么', '拉扎斯'],
        '美团': ['美团', '三快'],
        '拼多多': ['拼多多', '寻梦'],
        '淘宝': ['淘宝', '天猫', '阿里'],
        '京东': ['京东'],
        '抖音': ['抖音', '微播视界'],
        '快手': ['快手'],
        '小红书': ['小红书']
    }
    
    def normalize_platform(text):
        if not text: return None
        for std_name, aliases in platform_mapping.items():
            for alias in aliases:
                if alias in text:
                    return std_name
        return None

    with open(jsonl_path, 'r', encoding='utf-8') as f:
        for line in f:
            if not line.strip(): continue
            total_records += 1
            record = json.loads(line)
            
            if record.get('extract_status') == 'ok':
                ok_records += 1
                
            # 统计机关
            auth = record.get('document', {}).get('authority') or record.get('filename_parse', {}).get('authority')
            if auth:
                authorities[auth] += 1
                
            # 统计平台 (优先从正文找，其次看文件名)
            full_text = record.get('text_content', {}).get('full_text', '')
            if not full_text and 'party' in record:
                # 如果没有存 full_text，尝试用别的方式，由于我们目前没有存 full_text 在 jsonl 里，我们主要依赖 filename_parse
                pass
                
            plat = record.get('filename_parse', {}).get('platform')
            if plat:
                norm_plat = normalize_platform(plat)
                if norm_plat:
                    platforms[norm_plat] += 1
                elif plat not in ['APP', '互联网', '网站', '电子商务', '网络经营', '电商', '网络', '微信']:
                    platforms[plat] += 1
                    
            # 统计金额
            fine = record.get('penalty_result', {}).get('fine_amount', 0)
            if fine > 0:
                fines.append(fine)
                
            # 统计法律
            violated = record.get('legal_basis', {}).get('violated_laws', '')
            if violated:
                # 简单提取书名号内的法律名称
                law_matches = re.findall(r'《([^》]+)》', violated)
                for law in law_matches:
                    laws[f"《{law}》"] += 1
                    
    print(f"总记录数: {total_records}")
    print(f"抽取成功数: {ok_records}")
    
    print("\n--- Top 10 平台 ---")
    for k, v in platforms.most_common(10):
        print(f"{k}: {v}")
        
    print("\n--- Top 10 机关 ---")
    for k, v in authorities.most_common(10):
        print(f"{k}: {v}")
        
    if fines:
        fines_series = pd.Series(fines)
        print("\n--- 罚款统计 ---")
        print(f"有罚款记录数: {len(fines)}")
        print(f"最高: {fines_series.max():.2f}")
        print(f"平均: {fines_series.mean():.2f}")
        print(f"中位数: {fines_series.median():.2f}")
        
        bins = [0, 1000, 10000, 50000, 100000, float('inf')]
        labels = ['1千元以下', '1千 - 1万', '1万 - 5万', '5万 - 10万', '10万以上']
        cuts = pd.cut(fines_series, bins=bins, labels=labels)
        print("\n罚款区间:")
        print(cuts.value_counts().sort_index())
        
    print("\n--- Top 10 法律 ---")
    for k, v in laws.most_common(10):
        print(f"{k}: {v}")

if __name__ == '__main__':
    main()