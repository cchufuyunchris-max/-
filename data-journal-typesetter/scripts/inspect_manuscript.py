#!/usr/bin/env python3
import argparse
import json
import re

from docx import Document


EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
DOI_RE = re.compile(r"(?:https?://(?:dx\.)?doi\.org/)?(10\.\d{4,9}/[^\s，。；;,]+)", re.I)


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def table_rows(table):
    for row in table.rows:
        yield [clean(cell.text) for cell in row.cells]


def find_profile_author(doc):
    candidates = []
    for table_index, table in enumerate(doc.tables):
        for row_index, cells in enumerate(table_rows(table)):
            if not cells:
                continue
            label = cells[0].replace(" ", "")
            if "数据通信作者" in label or "Datacorrespondingauthor" in label.lower():
                value = clean(" ".join(cells[1:]))
                emails = EMAIL_RE.findall(value)
                name = re.sub(r"[（(]?\s*" + (re.escape(emails[0]) if emails else r"$^") + r"\s*[）)]?", "", value).strip(" ：:")
                candidates.append({
                    "name": name,
                    "email": emails[0] if emails else None,
                    "table_index": table_index,
                    "row_index": row_index,
                    "source_text": value,
                })
    return candidates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    doc = Document(args.input)
    paragraphs = [clean(p.text) for p in doc.paragraphs if clean(p.text)]
    full_text = "\n".join(
        paragraphs + [clean(cell.text) for table in doc.tables for row in table.rows for cell in row.cells]
    )
    dois = list(
        dict.fromkeys(
            match.group(1).rstrip(".,;:)]}。；，")
            for match in DOI_RE.finditer(full_text)
        )
    )
    report = {
        "title_candidate": paragraphs[0] if paragraphs else None,
        "data_corresponding_author_candidates": find_profile_author(doc),
        "dois_found": dois,
        "paragraph_count": len(doc.paragraphs),
        "table_count": len(doc.tables),
        "inline_shape_count": len(doc.inline_shapes),
        "section_count": len(doc.sections),
        "requires_user_confirmation": [
            "专题及专题名称",
            "分类",
            "论文 DOI",
            "论文 CSTR",
            "数据集 DOI",
            "收稿日期",
            "录用日期",
            "网络出版日期",
            "数据通信作者",
        ],
    }
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
