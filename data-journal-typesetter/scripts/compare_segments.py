#!/usr/bin/env python3
"""Compare semantic segment coverage between two segmentation reports."""

import argparse
from difflib import SequenceMatcher
import json
import re


def normalized_segment_text(report, name):
    texts = [
        block["text"]
        for block in report["blocks"]
        if block["segment"] == name and block["text"]
    ]
    value = "\n".join(texts)
    value = re.sub(r"\s+", "", value)
    value = value.replace("–", "-").replace("—", "-")
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source_report")
    parser.add_argument("target_report")
    parser.add_argument("--output", required=True)
    parser.add_argument("--minimum-ratio", type=float, default=0.92)
    args = parser.parse_args()

    with open(args.source_report, encoding="utf-8") as handle:
        source = json.load(handle)
    with open(args.target_report, encoding="utf-8") as handle:
        target = json.load(handle)

    names = sorted(set(source["segments"]) | set(target["segments"]))
    comparisons = {}
    failed = []
    for name in names:
        source_text = normalized_segment_text(source, name)
        target_text = normalized_segment_text(target, name)
        matcher = SequenceMatcher(None, source_text, target_text, autojunk=False)
        ratio = matcher.ratio()
        matched_source_characters = sum(block.size for block in matcher.get_matching_blocks())
        coverage = (
            matched_source_characters / len(source_text) if source_text else 1.0
        )
        item = {
            "source_characters": len(source_text),
            "target_characters": len(target_text),
            "similarity_ratio": round(ratio, 6),
            "source_coverage_ratio": round(coverage, 6),
            "source_tables": source["segments"].get(name, {}).get("table_count", 0),
            "target_tables": target["segments"].get(name, {}).get("table_count", 0),
            "source_drawings": source["segments"].get(name, {}).get("drawing_count", 0),
            "target_drawings": target["segments"].get(name, {}).get("drawing_count", 0),
        }
        if coverage < args.minimum_ratio:
            item["status"] = "review"
            failed.append(name)
        else:
            item["status"] = "pass"
        comparisons[name] = item

    report = {
        "minimum_ratio": args.minimum_ratio,
        "source_order": source["segment_order"],
        "target_order": target["segment_order"],
        "comparisons": comparisons,
        "segments_requiring_review": failed,
    }
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
