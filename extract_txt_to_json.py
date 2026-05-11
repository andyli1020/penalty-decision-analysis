import argparse
import os
import re
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm

logging.basicConfig(
    filename=r'c:\0_code\analyze_data\output\txt_to_json_error.log',
    level=logging.ERROR,
    format='%(asctime)s - %(message)s'
)

def parse_args():
    parser = argparse.ArgumentParser(description="批量将 TXT 解析为 JSON/JSONL")
    parser.add_argument(
        "--input-dir",
        default=r"c:\0_code\analyze_data\output\txt_extracted",
        help="TXT 输入目录",
    )
    parser.add_argument(
        "--json-dir",
        default=r"c:\0_code\analyze_data\output\json_records",
        help="单文件 JSON 输出目录",
    )
    parser.add_argument(
        "--jsonl-path",
        default=r"c:\0_code\analyze_data\output\penalty_records.jsonl",
        help="JSONL 输出路径",
    )
    parser.add_argument(
        "--clean-json-dir",
        action="store_true",
        help="重跑前清空目标 JSON 目录中的旧 JSON 文件，避免历史结果混入",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=min(16, os.cpu_count() or 4),
        help="并发线程数",
    )
    return parser.parse_args()

def parse_task(task):
    txt_path, json_path = task
    return parse_txt_to_json(txt_path, json_path)

def parse_txt_to_json(txt_path, json_path):
    """解析单个TXT文件并保存为JSON"""
    if os.path.exists(json_path):
        # 即使已经存在，我们也需要返回内容，否则无法汇总完整的 jsonl
        # 所以去掉直接 return True 的逻辑，或者我们不在这个函数里处理 jsonl，而是另外专门生成
        pass
    
    try:
        with open(txt_path, 'r', encoding='utf-8') as f:
            full_text = f.read()
        
        filename = os.path.basename(txt_path)
        
        # 1. 从文件名提取基础信息 (假设格式: 平台_处罚机关_文书标题_文号.txt)
        platform, authority_fn, title_fn, doc_no_fn, year_fn = "", "", "", "", ""
        parts = filename.replace('.txt', '').split('_')
        if len(parts) >= 4:
            platform = parts[0]
            authority_fn = parts[1]
            title_fn = parts[2]
            doc_no_fn = parts[3]
            # 尝试从文号提取年份
            year_match = re.search(r'〔(\d{4})〕|\[(\d{4})\]|（(\d{4})）', doc_no_fn)
            if year_match:
                year_fn = year_match.group(1) or year_match.group(2) or year_match.group(3)
        
        # 2. 从正文提取当事人信息
        party_name, credit_code, address, legal_rep = "", "", "", ""
        # 匹配当事人/公司名称
        name_match = re.search(r'(?:当事人|企业名称|名称)[:：]\s*([^\n]+)', full_text)
        if name_match:
            party_name = name_match.group(1).strip()
        
        # 匹配统一社会信用代码
        credit_code_match = re.search(r'(?:统一社会信用代码|注册号)[:：]\s*([0-9A-Z]{18})', full_text)
        if credit_code_match:
            credit_code = credit_code_match.group(1)
            
        # 匹配地址
        address_match = re.search(r'(?:住址|住所|地址)[:：]\s*([^\n]+)', full_text)
        if address_match:
            address = address_match.group(1).strip()
            
        # 匹配法定代表人/经营者
        legal_rep_match = re.search(r'(?:法定代表人|负责人|经营者)[:：]\s*([^\n]+)', full_text)
        if legal_rep_match:
            legal_rep = legal_rep_match.group(1).strip()

        # --- 新增：提取主体特征 ---
        entity_type = "其他"
        if re.search(r'公司|企业|厂', party_name):
            entity_type = "企业"
        elif re.search(r'店|经营部|商行|超市|个体', party_name):
            entity_type = "个体工商户"
        elif len(party_name) <= 4:
            entity_type = "个人"

        industry = "其他"
        if re.search(r'食品|餐饮|超市|便利店|饭店|餐厅', full_text):
            industry = "食品销售/餐饮服务"
        elif re.search(r'美容|美发|理发', full_text):
            industry = "美容美发"
            
        is_first_offense = "无法判断"
        if re.search(r'初次违法|首次违法|第一次违法', full_text):
            is_first_offense = "是"
        elif re.search(r'再次违法|累犯', full_text):
            is_first_offense = "否"

        has_parent_chain = "否"
        if re.search(r'分店|连锁|分支机构', full_text):
            has_parent_chain = "是"

        # 3. 提取处罚结果与金额
        is_warning = bool(re.search(r'警告', full_text))
        is_confiscation = bool(re.search(r'没收', full_text))
        
        fine_amount = 0.0
        # 提取罚款金额（支持数字及中文万）
        fine_match = re.search(r'罚款(?:人民币)?([0-9,]+(?:\.[0-9]+)?)(?:元|万)', full_text)
        if fine_match:
            amount_str = fine_match.group(1).replace(',', '')
            fine_amount = float(amount_str)
            if '万' in fine_match.group(0):
                fine_amount *= 10000
                
        illegal_income = 0.0
        income_match = re.search(r'违法所得(?:人民币)?([0-9,]+(?:\.[0-9]+)?)(?:元|万)', full_text)
        if income_match:
            amount_str = income_match.group(1).replace(',', '')
            illegal_income = float(amount_str)
            if '万' in income_match.group(0):
                illegal_income *= 10000
        
        # --- 新增：提取更多处罚特征 ---
        is_mitigated = "否"
        mitigation_reason = ""
        mitigation_match = re.search(r'(?:减轻|从轻)处罚(?:的理由|依据)?[:：]\s*([^\n。；]+)', full_text)
        if mitigation_match or re.search(r'减轻处罚|从轻处罚', full_text):
            is_mitigated = "是"
            if mitigation_match:
                mitigation_reason = mitigation_match.group(1).strip()
            else:
                # 尝试找附近的关键词
                reason_keywords = ['积极配合', '整改', '疫情', '初次', '主动', '轻微']
                found_reasons = [kw for kw in reason_keywords if kw in full_text]
                mitigation_reason = "、".join(found_reasons)

        # 4. 提取法律依据与处罚日期
        violated_laws, penalty_basis = "", ""
        # 提取违反的法律（通过“违反了”定位）
        violated_match = re.search(r'违反了?(《[^》]+》[^，。；\n]*)', full_text)
        if violated_match:
            violated_laws = violated_match.group(1).strip()
            
        # 提取处罚依据（通过“依据”定位）
        basis_match = re.search(r'依据?(《[^》]+》[^，。；\n]*)', full_text)
        if basis_match:
            penalty_basis = basis_match.group(1).strip()
            
        # 提取处罚日期（通常在文末，格式如 2023 年3 月8 日）
        penalty_date = ""
        # 倒序查找最接近文末的日期
        date_matches = re.findall(r'(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日', full_text)
        if date_matches:
            last_date = date_matches[-1] # 取文末的落款日期
            penalty_date = f"{last_date[0]}-{last_date[1].zfill(2)}-{last_date[2].zfill(2)}"

        # --- 新增：提取执法程序特征 ---
        case_source = "其他"
        if re.search(r'投诉|举报', full_text):
            case_source = "投诉举报"
        elif re.search(r'检查发现|日常巡查', full_text):
            case_source = "检查发现"
            
        is_registered = "是" if re.search(r'立案', full_text) else "否"
        informed_rights = "是" if re.search(r'告知书|陈述|申辩|听证', full_text) else "否"
        has_statement_defense = "是" if re.search(r'提出(?:了)?陈述|申辩', full_text) else "否"
        
        # --- 新增：提取违法行为特征 ---
        is_intentional = "无法判断"
        if re.search(r'故意|明知', full_text):
            is_intentional = "是"
        elif re.search(r'过失|不慎', full_text):
            is_intentional = "否"

        supply_chain_issue = "否"
        if re.search(r'进货查验|索证索票|供货商', full_text):
            supply_chain_issue = "是"

        # 组装JSON结构
        record = {
            "source": {
                "file_name": filename,
                "relative_path": f"txt_extracted/{filename}"
            },
            "filename_parse": {
                "platform": platform,
                "authority": authority_fn,
                "title": title_fn,
                "doc_no": doc_no_fn,
                "year": year_fn
            },
            "document": {
                "authority": authority_fn, 
                "title": title_fn,
                "doc_no": doc_no_fn,
                "penalty_date": penalty_date,
                "case_source": case_source,
                "is_registered": is_registered,
                "informed_rights": informed_rights,
                "has_statement_defense": has_statement_defense
            },
            "party": {
                "name": party_name,
                "credit_code": credit_code,
                "address": address,
                "legal_representative": legal_rep,
                "entity_type": entity_type,
                "industry": industry,
                "is_first_offense": is_first_offense,
                "has_parent_chain": has_parent_chain
            },
            "legal_basis": {
                "violated_laws": violated_laws,
                "penalty_basis": penalty_basis
            },
            "violation": {
                "is_intentional": is_intentional,
                "supply_chain_issue": supply_chain_issue
            },
            "penalty_result": {
                "warning": is_warning,
                "confiscation": is_confiscation,
                "fine_amount": fine_amount,
                "illegal_income_amount": illegal_income,
                "is_mitigated": is_mitigated,
                "mitigation_reason": mitigation_reason
            },
            "text_content": {
                "text_length": len(full_text),
                "has_recidivism": bool(re.search(r'再次违法|累犯', full_text)),
                "has_complaint": bool(re.search(r'投诉|举报', full_text)),
                "is_covid_related": bool(re.search(r'疫情|新冠|防控', full_text))
            },
            "extract_status": "ok"
        }
        
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
            
        return record
    except Exception as e:
        logging.error(f"Error processing {txt_path}: {str(e)}")
        return None

def main():
    args = parse_args()
    input_dir = args.input_dir
    json_dir = args.json_dir
    jsonl_path = args.jsonl_path
    
    os.makedirs(json_dir, exist_ok=True)

    if args.clean_json_dir:
        removed = 0
        for name in os.listdir(json_dir):
            if name.endswith('.json'):
                os.remove(os.path.join(json_dir, name))
                removed += 1
        print(f"已清理目标 JSON 目录中的 {removed} 个旧文件。")
    
    if not os.path.exists(input_dir):
        print(f"输入目录不存在: {input_dir}")
        return
        
    txt_files = [f for f in os.listdir(input_dir) if f.endswith('.txt')]
    total_files = len(txt_files)
    
    txt_files.sort()
    print(f"找到 {total_files} 个 TXT 文件，准备开始解析为 JSON...")
    if total_files == 0:
        return
        
    tasks = []
    for f in txt_files:
        txt_path = os.path.join(input_dir, f)
        json_path = os.path.join(json_dir, f.replace('.txt', '.json'))
        tasks.append((txt_path, json_path))
        
    max_workers = max(1, args.workers)
    success = 0
    errors = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for res in tqdm(executor.map(parse_task, tasks), total=total_files, desc="解析进度"):
            if res:
                success += 1
            else:
                errors += 1
                
    print(f"\n解析完成！成功: {success} 份, 失败: {errors} 份")
    
    # 汇总写入 jsonl (如果由于断点续传没有返回全量record，这里需要额外读取现有json文件，但为简化演示先写入本次提取的)
    # 更严谨的做法是遍历 json_dir 读取所有 json 写入 jsonl
    print(f"正在汇总生成全量 jsonl 文件...")
    json_files = sorted(f for f in os.listdir(json_dir) if f.endswith('.json'))
    with open(jsonl_path, 'w', encoding='utf-8') as f:
        for j_file in json_files:
            with open(os.path.join(json_dir, j_file), 'r', encoding='utf-8') as jf:
                data = json.load(jf)
                f.write(json.dumps(data, ensure_ascii=False) + '\n')
                    
    print(f"全量数据已保存至 {jsonl_path}")
    print(f"JSON 文件数: {len(json_files)}")

if __name__ == "__main__":
    main()
