import os
import fitz  # PyMuPDF
import logging
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from tqdm import tqdm

PROJECT_ROOT = Path(__file__).parent.parent.parent
LOG_FILE = PROJECT_ROOT / "output" / "pdf_extract_error.log"

# 配置日志记录提取失败的文件
logging.basicConfig(
    filename=str(LOG_FILE),
    level=logging.ERROR,
    format='%(asctime)s - %(message)s'
)

def extract_text(pdf_path, txt_path):
    """提取单个PDF文本并保存为TXT，支持断点续传"""
    if os.path.exists(txt_path):
        return True  # 已经提取过，直接跳过，实现断点续传
    
    try:
        text_content = []
        # 使用内存流读取解决部分 Windows 路径中包含特殊字符导致 fitz.open 失败的问题
        with open(pdf_path, "rb") as f:
            pdf_bytes = f.read()
            
        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            for page in doc:
                text_content.append(page.get_text())
        
        full_text = "\n".join(text_content)
        
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(full_text)
            
        return True
    except Exception as e:
        logging.error(f"Error processing {pdf_path}: {str(e)}")
        return False

def main():
    input_dir = PROJECT_ROOT / "data" / "raw"
    output_dir = PROJECT_ROOT / "output" / "txt_extracted"
    
    # 确保输出目录存在
    os.makedirs(output_dir, exist_ok=True)
    
    # 获取所有PDF文件路径
    pdf_files = [f for f in os.listdir(input_dir) if f.lower().endswith('.pdf')]
    total_files = len(pdf_files)
    
    print(f"找到 {total_files} 个 PDF 文件，准备开始提取...")
    if total_files == 0:
        return
        
    tasks = []
    for f in pdf_files:
        pdf_path = os.path.join(input_dir, f)
        txt_path = os.path.join(output_dir, f.replace('.pdf', '.txt').replace('.PDF', '.txt'))
        tasks.append((pdf_path, txt_path))
        
    # 启动多进程池（自动使用所有可用CPU核心）
    max_workers = os.cpu_count() or 4
    print(f"启动多进程提取，分配进程数: {max_workers}")
    
    success = 0
    errors = 0
    
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        futures = {executor.submit(extract_text, pdf, txt): pdf for pdf, txt in tasks}
        
        # 使用 tqdm 进度条展示进度
        for future in tqdm(as_completed(futures), total=total_files, desc="提取进度"):
            if future.result():
                success += 1
            else:
                errors += 1
                
    print(f"\n提取完成！")
    print(f"成功: {success} 份")
    if errors > 0:
        print(f"失败: {errors} 份 (请查看 output/pdf_extract_error.log 了解详情)")

if __name__ == "__main__":
    main()
