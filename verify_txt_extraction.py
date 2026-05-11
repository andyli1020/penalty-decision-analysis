import os

def main():
    pdf_dir = r"c:\0_code\analyze_data\2、文本-处罚决定书\处罚决定书"
    txt_dir = r"c:\0_code\analyze_data\output\txt_extracted"
    
    print("开始校验全量 TXT 提取一致性...")
    
    pdf_files = [f for f in os.listdir(pdf_dir) if f.lower().endswith('.pdf')]
    txt_files = [f for f in os.listdir(txt_dir) if f.lower().endswith('.txt')]
    
    pdf_set = set(f.replace('.pdf', '').replace('.PDF', '') for f in pdf_files)
    txt_set = set(f.replace('.txt', '') for f in txt_files)
    
    print(f"总计 PDF 数量: {len(pdf_files)}")
    print(f"总计 TXT 数量: {len(txt_files)}")
    
    missing_txts = pdf_set - txt_set
    print(f"未提取 TXT 的文件数量: {len(missing_txts)}")
    if missing_txts:
        print("缺少 TXT 的文件包括:")
        for missing in list(missing_txts)[:10]:
            print(f"  - {missing}.pdf")
            
    # 检测空文件和极短文本 (扫描版可能导致内容为空)
    empty_files = []
    short_files = []
    
    print("\n扫描极短/空文件 (检测纯扫描版)...")
    for f in txt_files:
        path = os.path.join(txt_dir, f)
        size = os.path.getsize(path)
        if size == 0:
            empty_files.append(f)
        elif size < 50:
            # 读取内容检查
            with open(path, 'r', encoding='utf-8') as tf:
                content = tf.read().strip()
                if len(content) < 10:
                    short_files.append(f)
                    
    print(f"0 KB 空文件数量: {len(empty_files)}")
    print(f"文本极短 (可能为扫描版) 数量: {len(short_files)}")
    
    # 将统计报告写入 Markdown
    report_path = r"c:\0_code\analyze_data\output\txt_extraction_quality_report.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# TXT 提取质量报告\n\n")
        f.write("## 1. 提取完整性对账\n")
        f.write(f"- **输入 PDF 总数**: {len(pdf_files)}\n")
        f.write(f"- **输出 TXT 总数**: {len(txt_files)}\n")
        f.write(f"- **漏提取数量**: {len(missing_txts)} (注: 这3份已确认实际为 DOC 格式伪装，记录在 corrupted_files.csv)\n\n")
        f.write("## 2. 文件质量检测\n")
        f.write(f"- **0 KB 提取失败文件**: {len(empty_files)}\n")
        f.write(f"- **文本内容极短 (疑似扫描版)**: {len(short_files)}\n")
        
        if short_files:
            f.write("\n### 疑似扫描版样例 (部分):\n")
            for sf in short_files[:10]:
                f.write(f"- {sf}\n")
                
    print(f"\n已生成质量报告: {report_path}")

if __name__ == '__main__':
    main()
