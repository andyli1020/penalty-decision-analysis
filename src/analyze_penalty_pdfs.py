from __future__ import annotations

import argparse
import html
import json
import random
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
import pandas as pd
import pdfplumber


DEFAULT_PROJECT_ROOT = Path(__file__).parent.parent
DEFAULT_INPUT_DIR = DEFAULT_PROJECT_ROOT / "data" / "raw"
DEFAULT_OUTPUT_DIR = DEFAULT_PROJECT_ROOT / "output"
DEFAULT_JSON_DIR = DEFAULT_OUTPUT_DIR / "json_records"
DEFAULT_TEXT_DIR = DEFAULT_OUTPUT_DIR / "txt_records"
DEFAULT_STATE_FILE = DEFAULT_OUTPUT_DIR / "run_state.json"

FILENAME_PATTERN = re.compile(
    r"^(?P<platform>[^_]+)_(?P<authority>[^_]+)_(?P<title>[^_]+)_(?P<doc_no>.+)$"
)
YEAR_PATTERN = re.compile(r"(20\d{2})")
MONEY_PATTERN = re.compile(
    r"(?:罚款|罚没款|没收金额|没收违法所得|合计罚没款|处以罚款)[^\d]{0,10}"
    r"(?P<amount>\d+(?:,\d{3})*(?:\.\d+)?)"
)


@dataclass
class PdfRecord:
    file_name: str
    file_stem: str
    relative_path: str
    file_size_kb: float
    platform: str
    authority: str
    title: str
    doc_no: str
    year: str
    page_count: int
    text_length: int
    extract_status: str
    extracted_amount: str
    text_preview: str


CSV_COLUMNS = list(PdfRecord.__annotations__.keys())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="批量分析处罚决定书 PDF")
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_INPUT_DIR,
        help="PDF 文件目录",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="输出目录",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="仅处理前 N 个文件，0 表示处理全部",
    )
    parser.add_argument(
        "--preview-chars",
        type=int,
        default=200,
        help="正文预览保留字符数",
    )
    parser.add_argument(
        "--extract-text",
        action="store_true",
        help="启用 PDF 正文提取；默认只做文件名汇总",
    )
    parser.add_argument(
        "--json-dir",
        type=Path,
        default=DEFAULT_JSON_DIR,
        help="单文件 JSON 输出目录",
    )
    parser.add_argument(
        "--text-dir",
        type=Path,
        default=DEFAULT_TEXT_DIR,
        help="单文件原文 TXT 输出目录",
    )
    parser.add_argument(
        "--start-index",
        type=int,
        default=0,
        help="从第几个 PDF 开始处理，基于排序后的 0 起始下标",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=0,
        help="每次最多处理多少个 PDF，0 表示处理到末尾",
    )
    parser.add_argument(
        "--force-reprocess",
        action="store_true",
        help="忽略已有结果，强制重新处理当前批次文件",
    )
    parser.add_argument(
        "--state-file",
        type=Path,
        default=DEFAULT_STATE_FILE,
        help="运行状态文件路径，用于记录下次建议起点",
    )
    parser.add_argument(
        "--resume-from-state",
        action="store_true",
        help="从状态文件记录的 next_start_index 继续处理",
    )
    parser.add_argument(
        "--sample-size",
        type=int,
        default=0,
        help="从全部文件中固定随机抽样 N 份；0 表示不启用抽样模式",
    )
    parser.add_argument(
        "--sample-seed",
        type=int,
        default=42,
        help="随机抽样种子；同一种子可复现同一组样本",
    )
    parser.add_argument(
        "--rebuild-jsonl-only",
        action="store_true",
        help="不处理 PDF，只根据 json_dir 重新生成去重后的 JSONL",
    )
    return parser.parse_args()


def iter_pdf_files(input_dir: Path, limit: int = 0) -> list[Path]:
    files = sorted(input_dir.rglob("*.pdf"))
    if limit > 0:
        files = files[:limit]
    return files


def parse_filename(file_path: Path) -> dict[str, str]:
    stem = file_path.stem
    match = FILENAME_PATTERN.match(stem)
    year_match = YEAR_PATTERN.search(stem)

    if match:
        parts = match.groupdict()
    else:
        parts = {
            "platform": "",
            "authority": "",
            "title": "",
            "doc_no": "",
        }

    parts["year"] = year_match.group(1) if year_match else ""
    return parts


def extract_pdf_text(file_path: Path) -> tuple[str, int, dict[str, str], str]:
    try:
        texts: list[str] = []
        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            metadata = dict(pdf.metadata or {})
            for page in pdf.pages:
                texts.append(page.extract_text() or "")
        full_text = "\n".join(texts).strip()
        status = "ok" if full_text else "empty_text"
        return full_text, page_count, metadata, status
    except Exception as exc:  # noqa: BLE001
        return "", 0, {}, f"error: {type(exc).__name__}"


def extract_amount(text: str) -> str:
    match = MONEY_PATTERN.search(text)
    if not match:
        return ""
    return match.group("amount").replace(",", "")


def build_record_id(file_path: Path) -> str:
    return file_path.stem


def sanitize_output_name(name: str, max_len: int = 120) -> str:
    sanitized = re.sub(r'[<>:"/\\|?*]', "_", name).strip(" .")
    return sanitized[:max_len] or "record"


def build_output_paths(record_id: str, json_dir: Path, text_dir: Path) -> tuple[Path, Path]:
    safe_name = sanitize_output_name(record_id)
    return json_dir / f"{safe_name}.json", text_dir / f"{safe_name}.txt"


def get_json_record_key(record: dict[str, object]) -> str:
    source = record.get("source", {})
    if isinstance(source, dict):
        relative_path = source.get("relative_path")
        if isinstance(relative_path, str) and relative_path:
            return relative_path
    record_id = record.get("record_id")
    return str(record_id) if record_id is not None else ""


def load_resume_start_index(state_file: Path, resume_from_state: bool, default_start_index: int) -> int:
    if not resume_from_state or not state_file.exists():
        return default_start_index

    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default_start_index

    next_start_index = state.get("next_start_index")
    if isinstance(next_start_index, int) and next_start_index >= 0:
        return next_start_index
    return default_start_index


def load_state_data(state_file: Path) -> dict[str, object]:
    if not state_file.exists():
        return {}

    try:
        return json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def resolve_sample_pool(
    files: list[Path],
    input_dir: Path,
    state_file: Path,
    resume_from_state: bool,
    sample_size: int,
    sample_seed: int,
) -> tuple[list[Path], dict[str, object]]:
    state = load_state_data(state_file)
    stored_relative_paths = state.get("sampled_relative_paths")
    if resume_from_state and isinstance(stored_relative_paths, list) and stored_relative_paths:
        file_map = {str(file_path.relative_to(input_dir)): file_path for file_path in files}
        sampled_files = [file_map[path] for path in stored_relative_paths if path in file_map]
        sample_meta = {
            "sample_mode": True,
            "sample_size": len(sampled_files),
            "sample_seed": state.get("sample_seed", sample_seed),
            "sampled_relative_paths": [str(file_path.relative_to(input_dir)) for file_path in sampled_files],
        }
        return sampled_files, sample_meta

    if sample_size <= 0:
        return files, {
            "sample_mode": False,
            "sample_size": 0,
            "sample_seed": sample_seed,
            "sampled_relative_paths": [],
        }

    actual_sample_size = min(sample_size, len(files))
    rng = random.Random(sample_seed)
    sampled_files = rng.sample(files, actual_sample_size)
    sample_meta = {
        "sample_mode": True,
        "sample_size": actual_sample_size,
        "sample_seed": sample_seed,
        "sampled_relative_paths": [str(file_path.relative_to(input_dir)) for file_path in sampled_files],
    }
    return sampled_files, sample_meta


def split_lines(text: str) -> list[str]:
    normalized_lines = []
    for line in text.splitlines():
        normalized = html.unescape(line).replace("\xa0", " ").strip()
        if normalized:
            normalized_lines.append(normalized)
    return normalized_lines


def pick_line(lines: list[str], prefixes: list[str]) -> str:
    for line in lines:
        for prefix in prefixes:
            if line.startswith(prefix):
                return line
    return ""


def clean_field_value(line: str) -> str:
    line = html.unescape(line).replace("\xa0", " ").strip()
    if "：" in line:
        return line.split("：", 1)[1].strip()
    if ":" in line:
        return line.split(":", 1)[1].strip()
    return line.strip()


def join_continuation_line(lines: list[str], current_line: str) -> str:
    if not current_line:
        return ""

    try:
        index = lines.index(current_line)
    except ValueError:
        return clean_field_value(current_line)

    value = clean_field_value(current_line)
    if index + 1 >= len(lines):
        return value

    next_line = lines[index + 1]
    if "：" in next_line or ":" in next_line:
        return value

    # 地址字段常见换行续写，适度拼接下一行
    if len(next_line) <= 30:
        return f"{value}{next_line}"
    return value


def extract_first_amount_from_line(line: str) -> float | None:
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*元", line)
    if not match:
        return None
    return float(match.group(1))


def extract_document_fields(text: str) -> dict[str, object]:
    lines = split_lines(text)
    authority = ""
    doc_no = ""

    for index, line in enumerate(lines):
        if "行政处罚决定书" in line:
            if index > 0:
                authority = lines[index - 1]
            if index + 1 < len(lines):
                doc_no = lines[index + 1]
            break

    address_line = pick_line(lines, ["住所（住址）：", "住所：", "住所(住址)：", "住所:"])
    legal_basis_lines = [
        line for line in lines if "依据《" in line or "违反了《" in line or "《中华人民共和国" in line
    ]
    amount_lines = [line for line in lines if "元" in line and any(key in line for key in ["罚款", "没收", "罚没", "违法所得"])]
    illegal_behavior_lines = [line for line in lines if "涉嫌" in line or "违法" in line]
    date_candidates = re.findall(r"\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日", text)

    fine_amount = None
    illegal_income_amount = None
    warning = any("警告" in line for line in lines)

    for line in amount_lines:
        amount = extract_first_amount_from_line(line)
        if amount is None:
            continue
        if "罚款" in line and fine_amount is None:
            fine_amount = amount
        if "违法所得" in line and illegal_income_amount is None:
            illegal_income_amount = amount

    total_amount = None
    if fine_amount is not None and illegal_income_amount is not None:
        total_amount = round(fine_amount + illegal_income_amount, 2)
    elif fine_amount is not None:
        total_amount = fine_amount

    return {
        "authority": authority,
        "document_type": "行政处罚决定书" if "行政处罚决定书" in text else "",
        "doc_no": doc_no,
        "party_name": clean_field_value(pick_line(lines, ["当事人：", "当 事 人：", "当事人:"])),
        "credit_code": clean_field_value(
            pick_line(lines, ["统一社会信用代码（注册号）：", "统一社会信用代码：", "统一社会信用代码:"])
        ),
        "address": join_continuation_line(lines, address_line),
        "legal_representative": clean_field_value(
            pick_line(lines, ["法定代表人（负责人、经营者）：", "法定代表人：", "法定代表人:"])
        ),
        "id_number_masked": clean_field_value(
            pick_line(lines, ["身份证件号码：", "身份证号码：", "身份证件号码:", "身份证号码:"])
        ),
        "penalty_date": date_candidates[-1].replace(" ", "") if date_candidates else "",
        "raw_date_candidates": date_candidates[:20],
        "amount_lines": amount_lines[:20],
        "legal_basis_lines": legal_basis_lines[:20],
        "illegal_behavior_lines": illegal_behavior_lines[:20],
        "warning": warning,
        "fine_amount": fine_amount,
        "illegal_income_amount": illegal_income_amount,
        "total_amount": total_amount,
    }


def build_json_record(
    file_path: Path,
    root_dir: Path,
    metadata: dict[str, str],
    meta: dict[str, str],
    text: str,
    page_count: int,
    status: str,
    preview_chars: int,
    raw_text_path: str,
) -> dict[str, object]:
    record_id = build_record_id(file_path)
    text_preview = re.sub(r"\s+", " ", text[:preview_chars]).strip()
    document_fields = extract_document_fields(text) if text else {}

    return {
        "record_id": record_id,
        "source": {
            "file_name": file_path.name,
            "file_path": str(file_path),
            "relative_path": str(file_path.relative_to(root_dir)),
            "file_size_kb": round(file_path.stat().st_size / 1024, 2),
            "page_count": page_count,
            "pdf_metadata": metadata,
            "raw_text_path": raw_text_path,
        },
        "filename_parse": {
            "platform": meta["platform"],
            "authority": meta["authority"],
            "title": meta["title"],
            "doc_no": meta["doc_no"],
            "year": meta["year"],
            "parsed_success": bool(meta["platform"] or meta["authority"] or meta["title"] or meta["doc_no"]),
        },
        "document": {
            "document_type": document_fields.get("document_type", ""),
            "authority": document_fields.get("authority", ""),
            "doc_no": document_fields.get("doc_no", meta["doc_no"]),
            "penalty_date": document_fields.get("penalty_date", ""),
            "raw_date_text": document_fields.get("penalty_date", ""),
        },
        "party": {
            "name": document_fields.get("party_name", ""),
            "credit_code": document_fields.get("credit_code", ""),
            "address": document_fields.get("address", ""),
            "legal_representative": document_fields.get("legal_representative", ""),
            "id_number_masked": document_fields.get("id_number_masked", ""),
            "party_type": "",
        },
        "case_facts": {
            "case_source": "",
            "products_involved": [],
            "illegal_behavior": document_fields.get("illegal_behavior_lines", []),
            "fact_summary": "",
        },
        "legal_basis": {
            "violated_laws": document_fields.get("legal_basis_lines", []),
            "penalty_basis": document_fields.get("legal_basis_lines", []),
            "discretion_basis": [],
        },
        "penalty_result": {
            "warning": document_fields.get("warning", False),
            "confiscation": {
                "has_confiscation": any("没收" in line for line in document_fields.get("amount_lines", [])),
                "confiscated_items": [],
                "confiscated_amount": None,
            },
            "fine_amount": document_fields.get("fine_amount"),
            "illegal_income_amount": document_fields.get("illegal_income_amount"),
            "total_amount": document_fields.get("total_amount"),
            "penalty_items": document_fields.get("amount_lines", []),
        },
        "text_content": {
            "full_text": text,
            "text_preview": text_preview,
            "text_length": len(text),
        },
        "extraction": {
            "extract_status": status,
            "extract_engine": "pdfplumber" if text else "",
            "ocr_used": False,
            "field_confidence": {},
            "warnings": [],
            "error_message": "" if not status.startswith("error:") else status,
        },
    }


def build_records_dataframe(records: list[PdfRecord]) -> pd.DataFrame:
    if not records:
        return pd.DataFrame(columns=CSV_COLUMNS)
    return pd.DataFrame(asdict(record) for record in records)


def merge_detail_dataframe(existing_csv_path: Path, new_records: list[PdfRecord]) -> pd.DataFrame:
    new_df = build_records_dataframe(new_records)
    if existing_csv_path.exists():
        existing_df = pd.read_csv(existing_csv_path, dtype=str).fillna("")
        for column in CSV_COLUMNS:
            if column not in existing_df.columns:
                existing_df[column] = ""
        existing_df = existing_df[CSV_COLUMNS]
    else:
        existing_df = pd.DataFrame(columns=CSV_COLUMNS)

    if not new_df.empty:
        new_df = new_df.fillna("")

    if existing_df.empty:
        combined_df = new_df.copy()
    elif new_df.empty:
        combined_df = existing_df.copy()
    else:
        combined_df = pd.concat([existing_df, new_df], ignore_index=True)
    if combined_df.empty:
        return pd.DataFrame(columns=CSV_COLUMNS)

    combined_df = combined_df.drop_duplicates(subset=["relative_path"], keep="last")
    combined_df = combined_df.sort_values(by=["relative_path"]).reset_index(drop=True)
    return combined_df


def build_summary_from_df(detail_df: pd.DataFrame) -> pd.DataFrame:
    total_files = len(detail_df)
    success_files = int((detail_df["extract_status"] == "ok").sum()) if total_files else 0
    empty_files = int((detail_df["extract_status"] == "empty_text").sum()) if total_files else 0
    error_files = total_files - success_files - empty_files
    parsed_files = int(
        (
            detail_df["platform"].astype(str).ne("")
            | detail_df["authority"].astype(str).ne("")
            | detail_df["title"].astype(str).ne("")
            | detail_df["doc_no"].astype(str).ne("")
        ).sum()
    ) if total_files else 0
    unparsed_files = total_files - parsed_files

    year_counter = Counter((value or "未知") for value in detail_df["year"].tolist()) if total_files else Counter()
    platform_counter = Counter((value or "未识别") for value in detail_df["platform"].tolist()) if total_files else Counter()
    authority_counter = Counter((value or "未识别") for value in detail_df["authority"].tolist()) if total_files else Counter()

    rows = [
        {"metric": "文件总数", "value": total_files},
        {"metric": "文件名可解析", "value": parsed_files},
        {"metric": "文件名未解析", "value": unparsed_files},
        {"metric": "成功提取文本", "value": success_files},
        {"metric": "空文本文件", "value": empty_files},
        {"metric": "提取失败文件", "value": error_files},
        {"metric": "年份Top1", "value": format_top_item(year_counter)},
        {"metric": "平台Top1", "value": format_top_item(platform_counter)},
        {"metric": "机构Top1", "value": format_top_item(authority_counter)},
    ]
    return pd.DataFrame(rows)


def build_top_counts_from_df(detail_df: pd.DataFrame, field_name: str, empty_label: str) -> pd.DataFrame:
    if detail_df.empty:
        return pd.DataFrame(columns=["name", "count"])
    counter = Counter((value or empty_label) for value in detail_df[field_name].tolist())
    rows = [{"name": name, "count": count} for name, count in counter.most_common()]
    return pd.DataFrame(rows)


def select_target_files(
    files: list[Path],
    start_index: int,
    batch_size: int,
    skip_completed: bool,
    extract_text: bool,
    json_dir: Path,
    text_dir: Path,
) -> tuple[list[Path], int]:
    sliced_files = files[start_index:]
    if batch_size > 0:
        sliced_files = sliced_files[:batch_size]

    skipped_completed_count = 0
    if not skip_completed:
        return sliced_files, skipped_completed_count

    selected_files: list[Path] = []
    for file_path in sliced_files:
        record_id = build_record_id(file_path)
        json_path, text_path = build_output_paths(record_id, json_dir, text_dir)
        is_completed = json_path.exists() and (not extract_text or text_path.exists())
        if is_completed:
            skipped_completed_count += 1
            continue
        selected_files.append(file_path)
    return selected_files, skipped_completed_count


def write_run_state(
    state_file: Path,
    *,
    input_dir: Path,
    output_dir: Path,
    json_dir: Path,
    text_dir: Path,
    total_files: int,
    start_index: int,
    batch_size: int,
    batch_candidate_count: int,
    skipped_completed_count: int,
    processed_count: int,
    total_saved_records: int,
    extract_text: bool,
    force_reprocess: bool,
    sample_mode: bool,
    sample_size: int,
    sample_seed: int,
    sampled_relative_paths: list[str],
) -> Path:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    planned_window = batch_size if batch_size > 0 else max(total_files - start_index, 0)
    next_start_index = min(total_files, start_index + planned_window)

    state = {
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "json_dir": str(json_dir),
        "text_dir": str(text_dir),
        "total_files": total_files,
        "start_index": start_index,
        "batch_size": batch_size,
        "batch_candidate_count": batch_candidate_count,
        "skipped_completed_count": skipped_completed_count,
        "processed_count": processed_count,
        "total_saved_records": total_saved_records,
        "extract_text": extract_text,
        "force_reprocess": force_reprocess,
        "sample_mode": sample_mode,
        "sample_size": sample_size,
        "sample_seed": sample_seed,
        "sampled_relative_paths": sampled_relative_paths,
        "next_start_index": next_start_index,
        "resume_command_hint": f"python scripts\\analyze_penalty_pdfs.py --extract-text --resume-from-state --state-file {state_file}",
    }
    state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state_file


def build_record(
    file_path: Path,
    root_dir: Path,
    preview_chars: int,
    extract_text: bool,
) -> PdfRecord:
    meta = parse_filename(file_path)
    metadata: dict[str, str] = {}
    if extract_text:
        text, page_count, metadata, status = extract_pdf_text(file_path)
        preview = re.sub(r"\s+", " ", text[:preview_chars]).strip()
        extracted_amount = extract_amount(text)
    else:
        text = ""
        page_count = 0
        status = "metadata_only"
        preview = ""
        extracted_amount = ""

    return PdfRecord(
        file_name=file_path.name,
        file_stem=file_path.stem,
        relative_path=str(file_path.relative_to(root_dir)),
        file_size_kb=round(file_path.stat().st_size / 1024, 2),
        platform=meta["platform"],
        authority=meta["authority"],
        title=meta["title"],
        doc_no=meta["doc_no"],
        year=meta["year"],
        page_count=page_count,
        text_length=len(text),
        extract_status=status,
        extracted_amount=extracted_amount,
        text_preview=preview,
    )


def format_top_item(counter: Counter[str]) -> str:
    if not counter:
        return ""
    name, count = counter.most_common(1)[0]
    return f"{name} ({count})"


def save_outputs(records: list[PdfRecord], output_dir: Path) -> tuple[Path, Path, int]:
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = output_dir / "penalty_cases_detail.csv"
    excel_path = output_dir / "penalty_cases_analysis.xlsx"
    detail_df = merge_detail_dataframe(csv_path, records)
    summary_df = build_summary_from_df(detail_df)
    year_df = build_top_counts_from_df(detail_df, "year", "未知")
    platform_df = build_top_counts_from_df(detail_df, "platform", "未识别")
    authority_df = build_top_counts_from_df(detail_df, "authority", "未识别")
    status_df = build_top_counts_from_df(detail_df, "extract_status", "未知")

    detail_df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        summary_df.to_excel(writer, index=False, sheet_name="summary")
        year_df.to_excel(writer, index=False, sheet_name="year_counts")
        platform_df.to_excel(writer, index=False, sheet_name="platform_counts")
        authority_df.to_excel(writer, index=False, sheet_name="authority_counts")
        status_df.to_excel(writer, index=False, sheet_name="status_counts")
        detail_df.to_excel(writer, index=False, sheet_name="detail")

    return csv_path, excel_path, len(detail_df)


def save_json_outputs(json_records: list[dict[str, object]], json_dir: Path, output_dir: Path) -> Path:
    json_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = output_dir / "penalty_records.jsonl"

    for record in json_records:
        record_id = str(record["record_id"])
        file_name = f"{sanitize_output_name(record_id)}.json"
        file_path = json_dir / file_name
        file_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    deduped_records: dict[str, dict[str, object]] = {}
    for file_path in sorted(json_dir.glob("*.json")):
        try:
            record = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        record_key = get_json_record_key(record)
        if not record_key:
            continue
        deduped_records[record_key] = record

    sorted_records = sorted(deduped_records.values(), key=get_json_record_key)
    temp_jsonl_path = jsonl_path.with_suffix(".jsonl.tmp")
    with temp_jsonl_path.open("w", encoding="utf-8") as jsonl_file:
        for record in sorted_records:
            jsonl_file.write(json.dumps(record, ensure_ascii=False) + "\n")
    temp_jsonl_path.replace(jsonl_path)

    return jsonl_path


def save_text_outputs(text_records: list[tuple[str, str]], text_dir: Path) -> Path:
    text_dir.mkdir(parents=True, exist_ok=True)

    for record_id, text in text_records:
        file_name = f"{sanitize_output_name(record_id)}.txt"
        file_path = text_dir / file_name
        file_path.write_text(text, encoding="utf-8")

    return text_dir


def main() -> None:
    args = parse_args()
    input_dir = args.input_dir
    output_dir = args.output_dir
    json_dir = args.json_dir
    text_dir = args.text_dir
    state_file = args.state_file

    if args.rebuild_jsonl_only:
        jsonl_path = save_json_outputs([], json_dir, output_dir)
        print(f"已重建 JSONL: {jsonl_path}")
        return

    if not input_dir.exists():
        raise SystemExit(f"输入目录不存在: {input_dir}")

    pdf_files = list(iter_pdf_files(input_dir, args.limit))
    if not pdf_files:
        raise SystemExit(f"未找到 PDF 文件: {input_dir}")
    pool_files, sample_meta = resolve_sample_pool(
        files=pdf_files,
        input_dir=input_dir,
        state_file=state_file,
        resume_from_state=args.resume_from_state,
        sample_size=args.sample_size,
        sample_seed=args.sample_seed,
    )
    start_index = load_resume_start_index(
        state_file=state_file,
        resume_from_state=args.resume_from_state,
        default_start_index=args.start_index,
    )
    batch_candidate_count = min(
        max(len(pool_files) - start_index, 0),
        args.batch_size if args.batch_size > 0 else max(len(pool_files) - start_index, 0),
    )
    target_files, skipped_completed_count = select_target_files(
        files=pool_files,
        start_index=start_index,
        batch_size=args.batch_size,
        skip_completed=not args.force_reprocess,
        extract_text=args.extract_text,
        json_dir=json_dir,
        text_dir=text_dir,
    )

    records: list[PdfRecord] = []
    json_records: list[dict[str, object]] = []
    text_records: list[tuple[str, str]] = []

    for file_path in target_files:
        meta = parse_filename(file_path)
        record_id = build_record_id(file_path)
        raw_text_path = ""
        if args.extract_text:
            text, page_count, metadata, status = extract_pdf_text(file_path)
            raw_text_file_name = f"{sanitize_output_name(record_id)}.txt"
            raw_text_path = str(text_dir / raw_text_file_name)
            text_records.append((record_id, text))
        else:
            text, page_count, metadata, status = "", 0, {}, "metadata_only"

        record = PdfRecord(
            file_name=file_path.name,
            file_stem=file_path.stem,
            relative_path=str(file_path.relative_to(input_dir)),
            file_size_kb=round(file_path.stat().st_size / 1024, 2),
            platform=meta["platform"],
            authority=meta["authority"],
            title=meta["title"],
            doc_no=meta["doc_no"],
            year=meta["year"],
            page_count=page_count,
            text_length=len(text),
            extract_status=status,
            extracted_amount=extract_amount(text) if text else "",
            text_preview=re.sub(r"\s+", " ", text[: args.preview_chars]).strip() if text else "",
        )
        json_record = build_json_record(
            file_path=file_path,
            root_dir=input_dir,
            metadata=metadata,
            meta=meta,
            text=text,
            page_count=page_count,
            status=status,
            preview_chars=args.preview_chars,
            raw_text_path=raw_text_path,
        )
        records.append(record)
        json_records.append(json_record)

    saved_text_dir = save_text_outputs(text_records, text_dir) if args.extract_text else None
    jsonl_path = save_json_outputs(json_records, json_dir, output_dir)
    csv_path, excel_path, total_saved_records = save_outputs(records, output_dir)
    saved_state_file = write_run_state(
        state_file=state_file,
        input_dir=input_dir,
        output_dir=output_dir,
        json_dir=json_dir,
        text_dir=text_dir,
        total_files=len(pool_files),
        start_index=start_index,
        batch_size=args.batch_size,
        batch_candidate_count=batch_candidate_count,
        skipped_completed_count=skipped_completed_count,
        processed_count=len(records),
        total_saved_records=total_saved_records,
        extract_text=args.extract_text,
        force_reprocess=args.force_reprocess,
        sample_mode=bool(sample_meta["sample_mode"]),
        sample_size=int(sample_meta["sample_size"]),
        sample_seed=int(sample_meta["sample_seed"]),
        sampled_relative_paths=list(sample_meta["sampled_relative_paths"]),
    )

    print(f"样本池模式: {'开启' if sample_meta['sample_mode'] else '关闭'}")
    if sample_meta["sample_mode"]:
        print(f"样本池大小: {sample_meta['sample_size']}")
        print(f"抽样种子: {sample_meta['sample_seed']}")
    print(f"起始下标: {start_index}")
    print(f"批次候选数: {batch_candidate_count}")
    print(f"跳过已完成: {skipped_completed_count}")
    print(f"本次处理完成: {len(records)} 个 PDF")
    print(f"累计汇总记录: {total_saved_records}")
    print(f"CSV 输出: {csv_path}")
    print(f"Excel 输出: {excel_path}")
    print(f"JSON 目录: {json_dir}")
    if saved_text_dir is not None:
        print(f"TXT 目录: {saved_text_dir}")
    print(f"JSONL 输出: {jsonl_path}")
    print(f"状态文件: {saved_state_file}")


if __name__ == "__main__":
    main()
