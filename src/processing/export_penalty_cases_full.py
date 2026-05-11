import html
import csv
import json
import os
import re
from typing import Any
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent
INPUT_JSONL = PROJECT_ROOT / "output" / "penalty_records.jsonl"
OUTPUT_CSV = PROJECT_ROOT / "output" / "penalty_cases_full.csv"


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = html.unescape(str(value)).replace("\xa0", " ").strip()
    text = re.sub(r"\s+", " ", text)
    return text


def compact_text(value: Any) -> str:
    return re.sub(r"\s+", "", clean_text(value))


def clean_bool(value: Any) -> int:
    return 1 if bool(value) else 0


def clean_number(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def normalize_platform(platform: str) -> str:
    text = clean_text(platform)
    if not text:
        return "未识别"

    mapping = {
        "淘宝": ["淘宝", "天猫", "阿里"],
        "美团": ["美团", "三快"],
        "拼多多": ["拼多多", "寻梦"],
        "抖音": ["抖音", "微播视界"],
        "饿了么": ["饿了么", "拉扎斯"],
        "京东": ["京东"],
        "快手": ["快手"],
        "小红书": ["小红书"],
        "1688": ["1688"],
    }
    for standard_name, aliases in mapping.items():
        if any(alias in text for alias in aliases):
            return standard_name
    return text


def infer_party_type(name: str) -> str:
    text = clean_text(name)
    if not text:
        return "未知"
    if re.search(r"公司|企业|厂", text):
        return "企业"
    if re.search(r"店|经营部|商行|超市|合作社", text):
        return "个体工商户"
    if 2 <= len(text) <= 4:
        return "自然人"
    return "其他主体"


def parse_penalty_date(value: str):
    text = clean_text(value)
    if not text:
        return None
    match = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})", text)
    if not match:
        return None
    year, month, day = match.groups()
    try:
        return int(year), int(month), int(day)
    except ValueError:
        return None


def amount_bin(amount: float, zero_label: str = "0") -> str:
    if amount <= 0:
        return zero_label
    if amount < 1000:
        return "0-1000"
    if amount < 10000:
        return "1000-10000"
    if amount < 50000:
        return "10000-50000"
    if amount < 100000:
        return "50000-100000"
    return "100000+"


def text_length_bin(text_length: int) -> str:
    if text_length <= 0:
        return "0"
    if text_length < 1000:
        return "0-999"
    if text_length < 3000:
        return "1000-2999"
    if text_length < 5000:
        return "3000-4999"
    if text_length < 8000:
        return "5000-7999"
    return "8000+"


def normalize_authority(document_authority: str, filename_authority: str) -> str:
    return clean_text(document_authority) or clean_text(filename_authority) or "未识别"


def infer_region(authority: str) -> str:
    text = clean_text(authority)
    if not text or text == "未识别":
        return "未识别"
    match = re.match(r"^(北京市|天津市|上海市|重庆市|[^省]+省|[^自治区]+自治区|[^特别行政区]+特别行政区)", text)
    if match:
        return match.group(1)
    return text[:3]


def normalize_law_text(value: Any) -> str:
    return compact_text(value)


def infer_primary_law_category(violated_laws: str, penalty_basis: str) -> str:
    text = normalize_law_text(violated_laws) + " " + normalize_law_text(penalty_basis)
    categories = [
        ("食品安全", ["食品安全法", "食品安全条例", "网络食品安全违法行为查处办法", "食用农产品市场销售质量安全监督管理办法"]),
        ("广告宣传", ["广告法"]),
        ("产品质量", ["产品质量法"]),
        ("价格监管", ["价格法"]),
        ("竞争秩序", ["反不正当竞争法"]),
        ("电子商务", ["电子商务法"]),
        ("无证经营", ["无证无照经营查处办法"]),
    ]
    for category, keywords in categories:
        if any(keyword in text for keyword in keywords):
            return category
    return "其他"


def completeness_score(values: list[bool]) -> int:
    return sum(1 for value in values if value)


def record_to_row(record: dict[str, Any]) -> dict[str, Any]:
    source = record.get("source", {})
    filename_parse = record.get("filename_parse", {})
    document = record.get("document", {})
    party = record.get("party", {})
    legal_basis = record.get("legal_basis", {})
    penalty_result = record.get("penalty_result", {})
    text_content = record.get("text_content", {})

    fine_amount = clean_number(penalty_result.get("fine_amount"))
    illegal_income_amount = clean_number(penalty_result.get("illegal_income_amount"))
    confiscation = penalty_result.get("confiscation")
    source_relative_path = clean_text(source.get("relative_path"))
    case_id = Path(source_relative_path).stem if source_relative_path else ""
    filename_authority = clean_text(filename_parse.get("authority"))
    document_authority = clean_text(document.get("authority"))
    authority_final = normalize_authority(document_authority, filename_authority)
    platform = clean_text(filename_parse.get("platform"))
    platform_normalized = normalize_platform(platform)
    penalty_date = clean_text(document.get("penalty_date"))
    penalty_date_ts = parse_penalty_date(penalty_date)
    penalty_year = penalty_date_ts[0] if penalty_date_ts else 0
    penalty_month = penalty_date_ts[1] if penalty_date_ts else 0
    penalty_quarter = f"Q{((penalty_month - 1) // 3) + 1}" if penalty_month else ""
    party_name = clean_text(party.get("name"))
    credit_code = clean_text(party.get("credit_code"))
    violated_laws = clean_text(legal_basis.get("violated_laws"))
    penalty_basis_text = clean_text(legal_basis.get("penalty_basis"))
    text_length = int(text_content.get("text_length") or 0)
    missing_party_name = clean_bool(not party_name)
    missing_penalty_date = clean_bool(not penalty_date)
    missing_violated_laws = clean_bool(not violated_laws)
    missing_penalty_basis = clean_bool(not penalty_basis_text)
    has_credit_code = clean_bool(bool(credit_code))
    completeness = completeness_score(
        [
            bool(party_name),
            bool(penalty_date),
            bool(violated_laws),
            bool(penalty_basis_text),
            bool(authority_final and authority_final != "未识别"),
        ]
    )

    return {
        "case_id": case_id,
        "source_file_name": clean_text(source.get("file_name")),
        "source_relative_path": source_relative_path,
        "platform": platform,
        "platform_normalized": platform_normalized,
        "filename_authority": filename_authority,
        "document_authority": document_authority,
        "authority_final": authority_final,
        "authority_region": infer_region(authority_final),
        "document_title": clean_text(document.get("title")),
        "document_doc_no": clean_text(document.get("doc_no")),
        "document_year": clean_text(filename_parse.get("year")),
        "penalty_date": penalty_date,
        "penalty_year": penalty_year,
        "penalty_month": penalty_month,
        "penalty_quarter": penalty_quarter,
        "party_name": party_name,
        "party_type": infer_party_type(party_name),
        "party_credit_code": credit_code,
        "has_credit_code": has_credit_code,
        "party_address": clean_text(party.get("address")),
        "party_legal_representative": clean_text(party.get("legal_representative")),
        "violated_laws": violated_laws,
        "penalty_basis": penalty_basis_text,
        "violated_laws_normalized": normalize_law_text(violated_laws),
        "penalty_basis_normalized": normalize_law_text(penalty_basis_text),
        "primary_law_category": infer_primary_law_category(violated_laws, penalty_basis_text),
        "is_warning": clean_bool(penalty_result.get("warning")),
        "is_confiscation": clean_bool(confiscation),
        "fine_amount": fine_amount,
        "fine_amount_bin": amount_bin(fine_amount, zero_label="无罚款"),
        "illegal_income_amount": illegal_income_amount,
        "illegal_income_bin": amount_bin(illegal_income_amount, zero_label="无违法所得"),
        "has_fine": clean_bool(fine_amount > 0),
        "has_illegal_income": clean_bool(illegal_income_amount > 0),
        "text_length": text_length,
        "text_length_bin": text_length_bin(text_length),
        "missing_party_name": missing_party_name,
        "missing_penalty_date": missing_penalty_date,
        "missing_violated_laws": missing_violated_laws,
        "missing_penalty_basis": missing_penalty_basis,
        "core_field_completeness_score": completeness,
        "extract_status": clean_text(record.get("extract_status")),
    }


def main() -> None:
    if not os.path.exists(INPUT_JSONL):
        raise SystemExit(f"输入文件不存在: {INPUT_JSONL}")

    row_map: dict[str, dict[str, Any]] = {}
    with open(INPUT_JSONL, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            record = json.loads(line)
            row = record_to_row(record)
            row_map[row["source_relative_path"]] = row

    rows = [row_map[key] for key in sorted(row_map.keys())]
    fieldnames = list(rows[0].keys()) if rows else []
    with open(OUTPUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"导出完成: {OUTPUT_CSV}")
    print(f"导出记录数: {len(rows)}")
    print(f"导出字段数: {len(fieldnames)}")


if __name__ == "__main__":
    main()
