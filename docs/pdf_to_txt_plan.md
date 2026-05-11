# 全量 PDF 提取为 TXT 的执行计划

## 1. 现状分析 (Current State Analysis)
- **原始数据**: `c:\0_code\analyze_data\2、文本-处罚决定书\处罚决定书` 目录下共有 **56,196** 份 PDF 文件。
- **提取脚本**: 已存在 `extract_pdf_to_txt.py`，基于 `PyMuPDF` (fitz) 并采用了多进程与断点续传机制。
- **当前进度**: 后台已初步运行了该脚本，成功提取了 **56,193** 份文件至 `output/txt_extracted` 目录。
- **遗留问题**: 提取日志 `output/pdf_extract_error.log` 中记录了 **3 份** 文件报错（提示 `Failed to open file`）。这通常是因为 Windows 路径编码/特殊字符导致 `fitz` 无法直接根据路径读取，或者文件本身存在损坏。

## 2. 目标与范围 (Goal & Scope)
- **核心目标**: 严格贯彻“先彻底完成全量 PDF 到 TXT 提取”的原则。确保所有 56,196 份 PDF 均得到妥善处理（成功提取，或被明确标记为损坏）。
- **范围**: 仅限 PDF 到 TXT 的转换与质量校验。暂不进行 TXT 到 JSON 的批量处理，直到 TXT 数据集被验证为完整可靠。

## 3. 拟定实施步骤 (Proposed Steps)

### 步骤 1: 诊断并解决失败的 3 份 PDF
- **原因排查**: 针对 `pdf_extract_error.log` 中的 3 份报错文件，检查是否为中文特殊字符导致 `fitz` 路径解析失败。
- **修复方案**:
  - 修改 `extract_pdf_to_txt.py` 中的读取方式。将 `fitz.open(pdf_path)` 优化为先用 Python 原生方法将文件读入内存流，再交给 fitz 解析：
    ```python
    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        # 提取文本...
    ```
  - 如果读取依然失败，说明 PDF 文件本身已损坏，将其记录到专用的 `corrupted_files.csv` 中，不再阻碍主流程。

### 步骤 2: 全量提取一致性校验
- **数量对齐**: 编写简单的对账脚本，比对 `2、文本-处罚决定书\处罚决定书` 中的 PDF 文件名与 `output/txt_extracted` 中的 TXT 文件名，找出漏提取的差集。
- **空文件检测**: 扫描所有生成的 TXT 文件，识别出文件大小为 0 KB 或文本长度极短（如小于 10 个字符）的异常文件，这可能是纯扫描版 PDF（无文本层）。

### 步骤 3: 形成干净的 TXT 语料库
- 在完成上述修复与校验后，输出一份《TXT 提取质量报告》（包括成功数量、损坏数量、疑似扫描件数量），正式结束 PDF->TXT 阶段。

## 4. 假设与决策 (Assumptions & Decisions)
- **内存读取决策**: 针对少部分因 Windows 路径编码问题导致 `fitz` 报错的文件，统一采用 `stream` 内存流读取作为兜底策略，这能解决 99% 的 `Failed to open file` 问题。
- **质量前置**: 在开始 TXT 到 JSON 解析前，必须确保 TXT 文件的提取率达到最大化，避免后续结构化解析时因源文件缺失导致数据对账失败。

## 5. 验收标准 (Verification Steps)
1. `pdf_extract_error.log` 被彻底清空或不再产生由于路径引起的读取错误。
2. 成功提取的 TXT 数量 + 明确损坏的 PDF 数量 = 56,196。
3. 提供空文件/极短文件的统计数据，供后续决定是否引入 OCR。