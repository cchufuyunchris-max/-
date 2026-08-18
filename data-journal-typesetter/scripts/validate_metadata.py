#!/usr/bin/env python3
import argparse
from datetime import date
import json
import re
import sys


DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.I)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MASKED_DATE_RE = re.compile(r"^(\d{4})-\*\*-\*\*$")


def normalize_doi(value):
    value = str(value or "").strip()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value, flags=re.I)
    return value.rstrip(".,;")


def parse_date(value, path, errors):
    value = str(value or "")
    masked = MASKED_DATE_RE.match(value)
    if masked:
        return {"kind": "masked", "year": int(masked.group(1)), "value": value}
    try:
        parsed = date.fromisoformat(value)
        return {"kind": "exact", "date": parsed, "year": parsed.year, "value": value}
    except (TypeError, ValueError):
        errors.append(f"{path} 必须使用 YYYY-MM-DD 或 YYYY-**-**")
        return None


def validate(data):
    errors = []
    topic = data.get("topic") or {}
    enabled = topic.get("enabled")
    name = str(topic.get("name") or "").strip()
    if not isinstance(enabled, bool):
        errors.append("topic.enabled 必须是 true 或 false")
    elif enabled and not name:
        errors.append("有专题时 topic.name 必填")
    elif not enabled and name:
        errors.append("无专题时 topic.name 应为空")

    if not str(data.get("classification") or "").strip():
        errors.append("classification 必填")
    if not str(data.get("running_title") or "").strip():
        errors.append("running_title 必填")

    article_doi = normalize_doi(data.get("article_doi"))
    if not DOI_RE.match(article_doi):
        errors.append("article_doi 格式不正确")

    if not str(data.get("article_cstr") or "").strip():
        errors.append("article_cstr 必填")

    dataset_dois = [normalize_doi(v) for v in data.get("dataset_dois") or []]
    dataset_dois = list(dict.fromkeys(v for v in dataset_dois if v))
    if not dataset_dois:
        errors.append("dataset_dois 至少需要一个 DOI")
    for doi in dataset_dois:
        if not DOI_RE.match(doi):
            errors.append(f"数据集 DOI 格式不正确：{doi}")

    dates = data.get("dates") or {}
    received = parse_date(dates.get("received"), "dates.received", errors)
    accepted = parse_date(dates.get("accepted"), "dates.accepted", errors)
    online = parse_date(dates.get("online"), "dates.online", errors)
    if received and accepted and received["kind"] == accepted["kind"] == "exact" and received["date"] > accepted["date"]:
        errors.append("收稿日期不得晚于录用日期")
    if accepted and online and accepted["kind"] == online["kind"] == "exact" and accepted["date"] > online["date"]:
        errors.append("录用日期不得晚于网络出版日期")

    author = data.get("data_corresponding_author") or {}
    if not str(author.get("name") or "").strip():
        errors.append("数据通信作者姓名必填")
    if not EMAIL_RE.match(str(author.get("email") or "").strip()):
        errors.append("数据通信作者邮箱格式不正确")

    citations = data.get("citations") or {}
    if not str(citations.get("article") or "").strip():
        errors.append("citations.article 必填")
    if not str(citations.get("dataset") or "").strip():
        errors.append("citations.dataset 必填")

    computed = None
    if online:
        volume = 11 + online["year"] - 2026
        if volume < 1:
            errors.append("按 2026=第11卷计算出的卷号小于 1")
        else:
            computed = {
                "publication_year": online["year"],
                "volume": volume,
                "issue": None,
                "citation": f"{online['year']}, {volume}(*)",
            }
            if online["kind"] == "exact":
                issue = (online["date"].month - 1) // 3 + 1
                computed["issue"] = issue
                computed["citation"] = f"{online['year']}, {volume}({issue})"

    normalized = dict(data)
    normalized["article_doi"] = article_doi
    normalized["dataset_dois"] = dataset_dois
    if computed:
        normalized["computed"] = computed
    return errors, normalized


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("metadata")
    parser.add_argument("--normalized-output")
    args = parser.parse_args()
    with open(args.metadata, encoding="utf-8") as handle:
        data = json.load(handle)
    errors, normalized = validate(data)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    if args.normalized_output:
        with open(args.normalized_output, "w", encoding="utf-8") as handle:
            json.dump(normalized, handle, ensure_ascii=False, indent=2)
    print(json.dumps(normalized.get("computed"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
