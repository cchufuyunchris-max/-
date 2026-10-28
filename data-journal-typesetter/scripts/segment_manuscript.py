#!/usr/bin/env python3
"""Segment a data-journal DOCX into semantic publication zones."""

import argparse
from collections import Counter
import json
import re

from docx import Document
from docx.oxml.ns import qn


W_P = qn("w:p")
W_TBL = qn("w:tbl")
W_T = qn("w:t")
W_PSTYLE = qn("w:pStyle")
W_DRAWING = qn("w:drawing")
W_PICT = qn("w:pict")


def clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def element_text(element):
    return clean("".join(node.text or "" for node in element.iter(W_T)))


def paragraph_style(element):
    ppr = element.find(qn("w:pPr"))
    if ppr is None:
        return None
    style = ppr.find(W_PSTYLE)
    return style.get(qn("w:val")) if style is not None else None


def anchor_for(text, allow_english_front=True):
    compact = re.sub(r"\s+", "", text)
    lowered = compact.lower()
    if allow_english_front and re.match(
        r"^(?!abstract\s*:|keywords\s*:|dataset\s+profile\b)"
        r"[A-Za-z].{0,320}\bdataset\b",
        text.strip(),
        flags=re.I,
    ):
        return "english_front"
    if (
        "数据库（集）基本信息简介" in compact
        or "数据库(集)基本信息简介" in compact
        or compact in {"数据集基本信息简介", "数据库基本信息简介"}
    ):
        return "chinese_profile"
    if lowered in {"datasetprofile", "datasetprofile：", "datasetprofile:"}:
        return "english_profile"
    if compact in {"引言", "引言："}:
        return "body"
    if compact.startswith(("数据作者分工职责", "作者分工职责")):
        return "author_contributions"
    if compact in {"参考文献", "参考文献："}:
        return "references"
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    document = Document(args.input)
    blocks = []
    active_segment = "chinese_front"
    seen_segments = []
    for index, element in enumerate(document.element.body.iterchildren()):
        if element.tag not in {W_P, W_TBL}:
            continue
        text = element_text(element)
        style_id = paragraph_style(element) if element.tag == W_P else None
        anchor = anchor_for(
            text,
            allow_english_front=(
                active_segment == "chinese_front" or style_id == "2"
            ),
        )
        if anchor:
            active_segment = anchor
            if anchor not in seen_segments:
                seen_segments.append(anchor)
        block = {
            "index": index,
            "kind": "paragraph" if element.tag == W_P else "table",
            "segment": active_segment,
            "anchor": anchor,
            "text": text,
            "style_id": style_id,
            "drawing_count": len(element.findall(f".//{W_DRAWING}"))
            + len(element.findall(f".//{W_PICT}")),
        }
        if element.tag == W_TBL:
            rows = element.findall(qn("w:tr"))
            block["row_count"] = len(rows)
            block["cell_count"] = len(element.findall(f".//{qn('w:tc')}"))
        blocks.append(block)

    segment_order = []
    segment_stats = {}
    for block in blocks:
        name = block["segment"]
        if name not in segment_order:
            segment_order.append(name)
        stats = segment_stats.setdefault(
            name,
            {
                "block_count": 0,
                "paragraph_count": 0,
                "table_count": 0,
                "drawing_count": 0,
                "first_text": None,
                "last_text": None,
            },
        )
        stats["block_count"] += 1
        stats[f"{block['kind']}_count"] += 1
        stats["drawing_count"] += block["drawing_count"]
        if block["text"]:
            stats["first_text"] = stats["first_text"] or block["text"][:160]
            stats["last_text"] = block["text"][-160:]

    required = {
        "chinese_front",
        "english_front",
        "chinese_profile",
        "english_profile",
        "body",
        "author_contributions",
        "references",
    }
    found = set(segment_stats)
    report = {
        "input": args.input,
        "segment_order": segment_order,
        "segments": segment_stats,
        "missing_required_segments": sorted(required - found),
        "duplicate_anchor_segments": sorted(
            name
            for name, count in Counter(
                block["anchor"] for block in blocks if block["anchor"]
            ).items()
            if count > 1
        ),
        "blocks": blocks,
    }
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(json.dumps({k: report[k] for k in ("segment_order", "segments", "missing_required_segments", "duplicate_anchor_segments")}, ensure_ascii=False, indent=2))
    if report["missing_required_segments"] or report["duplicate_anchor_segments"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
