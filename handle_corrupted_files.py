import os
import csv

# 记录因为是DOC伪装成PDF而无法被PyMuPDF打开的文件
corrupted_files = [
    r'c:\0_code\analyze_data\2、文本-处罚决定书\处罚决定书\拼多多_唐山市丰南区市场监督管理局_行政处罚决定书_冀市监唐处〔2023〕13028223000501号.pdf',
    r'c:\0_code\analyze_data\2、文本-处罚决定书\处罚决定书\朋友圈_信都区市场监督管理局_行政处罚决定书_冀市监邢处〔2023〕13050323000049号.pdf',
    r'c:\0_code\analyze_data\2、文本-处罚决定书\处罚决定书\电商_河北省唐山市迁安市市场监督管理局_行政处罚决定书_冀市监唐处〔2023〕13028323000333号.pdf'
]

csv_path = r'c:\0_code\analyze_data\output\corrupted_files.csv'
with open(csv_path, 'w', encoding='utf-8', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['file_path', 'reason'])
    for file in corrupted_files:
        writer.writerow([file, 'File is actually an OLE CDF (.doc) document, not a valid PDF.'])

print(f"已将3份损坏/伪装的PDF记录至 {csv_path}")
