#!/usr/bin/env python3
"""Write publication metadata into the retained journal reference DOCX.

This script deliberately handles only the publication metadata layer. Article
content transfer is a separate stage because it requires semantic manuscript
mapping rather than global string replacement.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

from lxml import etree

from validate_metadata import validate


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W_NS}
W_T = f"{{{W_NS}}}t"
W_P = f"{{{W_NS}}}p"
W_R = f"{{{W_NS}}}r"
W_TBL = f"{{{W_NS}}}tbl"
W_RPR = f"{{{W_NS}}}rPr"
W_SZ = f"{{{W_NS}}}sz"
W_SZCS = f"{{{W_NS}}}szCs"

DEFAULTS = {
    "topic": "生态系统国家野外站历史数据整编专题",
    "classification": "地理科学",
    "article_cstr": "32001.14.11-6035.nesdc.2025.0115.zh",
    "article_doi": "10.11922/11-6035.nesdc.2025.0115.zh",
    "dataset_doi": "10.57760/sciencedb.j00001.01525",
    "received": "2025-06-25",
    "accepted": "2026-**-**",
    "online": "2026-**-**",
    "author_name": "陈仕东",
    "author_email": "sdchen@fjnu.edu.cn",
    "footer_citation": "2026, 11(2)",
}


def paragraph_text(paragraph):
    return "".join(node.text or "" for node in paragraph.iter(W_T))


def replace_in_paragraph(paragraph, old, new):
    if old == new:
        return 0
    nodes = list(paragraph.iter(W_T))
    if not nodes:
        return 0
    count = 0
    for node in nodes:
        text = node.text or ""
        if old in text:
            count += text.count(old)
            node.text = text.replace(old, new)
    if count:
        return count

    original = "".join(node.text or "" for node in nodes)
    start = original.find(old)
    if start < 0:
        return 0
    end = start + len(old)
    offsets = []
    cursor = 0
    for node in nodes:
        text = node.text or ""
        offsets.append((cursor, cursor + len(text), node))
        cursor += len(text)
    affected = [
        (node_start, node_end, node)
        for node_start, node_end, node in offsets
        if node_end > start and node_start < end
    ]
    first_start, _, first = affected[0]
    last_start, _, last = affected[-1]
    first_text = first.text or ""
    last_text = last.text or ""
    prefix = first_text[: start - first_start]
    suffix = last_text[end - last_start :]
    first.text = prefix + new + (suffix if first is last else "")
    for _, _, node in affected[1:-1]:
        node.text = ""
    if last is not first:
        last.text = suffix
    return 1


def replace_in_root(root, old, new):
    count = 0
    for paragraph in root.iter(W_P):
        count += replace_in_paragraph(paragraph, old, new)
    return count


def remove_topic_banner(root):
    for table in root.iter(W_TBL):
        text = "".join(node.text or "" for node in table.iter(W_T))
        if "专题" in text and DEFAULTS["topic"] in text:
            row = table.find(f"{{{W_NS}}}tr")
            cells = row.findall(f"{{{W_NS}}}tc") if row is not None else []
            if len(cells) != 2:
                continue

            # The publication template stores the whole floating left sidebar
            # inside the first cell of the topic table. Never delete the table:
            # doing so removes DOI/CSTR, dates, OA marks and correspondence.
            for node in list(cells[0].iter(W_T)):
                if (node.text or "").strip() == "专题":
                    run = node.getparent()
                    if run is not None and run.tag == W_R:
                        parent = run.getparent()
                        if parent is not None:
                            parent.remove(run)
                    else:
                        node.text = ""
            sidebar_paragraph = cells[0].find(W_P)
            parent = table.getparent()
            if sidebar_paragraph is None or parent is None:
                continue
            table_index = parent.index(table)
            parent.insert(table_index, sidebar_paragraph)
            parent.remove(table)
            return True
    return False


def set_topic_font_size(root, topic_name):
    length = len(topic_name)
    half_points = 18 if length <= 22 else 13 if length <= 34 else 11
    for paragraph in root.iter(W_P):
        if topic_name not in paragraph_text(paragraph):
            continue
        for rpr in paragraph.iter(W_RPR):
            for tag in (W_SZ, W_SZCS):
                size = rpr.find(tag)
                if size is None:
                    size = etree.SubElement(rpr, tag)
                size.set(f"{{{W_NS}}}val", str(half_points))


def parse_xml(data):
    return etree.fromstring(data, parser=etree.XMLParser(remove_blank_text=False))


def serialize_xml(root):
    return etree.tostring(
        root,
        xml_declaration=True,
        encoding="UTF-8",
        standalone=True,
    )


def build_replacements(metadata):
    author = metadata["data_corresponding_author"]
    dataset_value = "；".join(metadata["dataset_dois"])
    computed = metadata["computed"]
    footer = f"{computed['publication_year']}, {computed['volume']}"
    if computed.get("issue") is not None:
        footer += f"({computed['issue']})"
    replacements = [
        (DEFAULTS["classification"], metadata["classification"]),
        (DEFAULTS["article_cstr"], metadata["article_cstr"]),
        (DEFAULTS["article_doi"], metadata["article_doi"]),
        (DEFAULTS["dataset_doi"], dataset_value),
        (DEFAULTS["received"], metadata["dates"]["received"]),
        (
            f"{DEFAULTS['author_name']}：{DEFAULTS['author_email']}",
            f"{author['name']}：{author['email']}",
        ),
        (
            f"{DEFAULTS['author_name']}（{DEFAULTS['author_email']}）",
            f"{author['name']}（{author['email']}）",
        ),
        (DEFAULTS["footer_citation"], footer),
        ("[[ARTICLE_CITATION]]", metadata["citations"]["article"]),
        ("[[DATASET_CITATION]]", metadata["citations"]["dataset"]),
    ]
    for alias in author.get("email_aliases") or []:
        alias = str(alias).strip()
        if alias and alias != author["email"]:
            replacements.append((alias, author["email"]))
    return replacements


def replace_labeled_date(root, label, old, new):
    count = 0
    for paragraph in root.iter(W_P):
        text = paragraph_text(paragraph)
        if label in text:
            count += replace_in_paragraph(paragraph, old, new)
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", required=True)
    parser.add_argument("--metadata", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--report")
    args = parser.parse_args()

    metadata = json.loads(Path(args.metadata).read_text(encoding="utf-8"))
    errors, normalized = validate(metadata)
    if errors:
        raise SystemExit("\n".join(f"ERROR: {error}" for error in errors))

    template = Path(args.template)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    replacements = build_replacements(normalized)
    audit = {"replacements": [], "topic_removed": False}

    with zipfile.ZipFile(template, "r") as source, zipfile.ZipFile(
        output, "w", compression=zipfile.ZIP_DEFLATED
    ) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if (
                item.filename == "word/document.xml"
                or item.filename.startswith("word/header")
                or item.filename.startswith("word/footer")
            ) and item.filename.endswith(".xml"):
                root = parse_xml(data)
                if item.filename == "word/document.xml":
                    topic = normalized["topic"]
                    if topic["enabled"]:
                        count = 0
                        if topic["name"] != DEFAULTS["topic"]:
                            count = replace_in_root(
                                root, DEFAULTS["topic"], topic["name"]
                            )
                        audit["replacements"].append(
                            {
                                "part": item.filename,
                                "field": "topic",
                                "count": count,
                            }
                        )
                        set_topic_font_size(root, topic["name"])
                    else:
                        audit["topic_removed"] = remove_topic_banner(root)
                    for field, label, old, new in (
                        (
                            "accepted_date",
                            "录用日期",
                            DEFAULTS["accepted"],
                            normalized["dates"]["accepted"],
                        ),
                        (
                            "online_date",
                            "发表日期",
                            DEFAULTS["online"],
                            normalized["dates"]["online"],
                        ),
                    ):
                        count = replace_labeled_date(root, label, old, new)
                        audit["replacements"].append(
                            {
                                "part": item.filename,
                                "field": field,
                                "new": new,
                                "count": count,
                            }
                        )
                for old, new in replacements:
                    count = replace_in_root(root, old, new)
                    if count:
                        audit["replacements"].append(
                            {
                                "part": item.filename,
                                "old": old,
                                "new": new,
                                "count": count,
                            }
                        )
                if item.filename.startswith("word/header"):
                    count = replace_in_root(
                        root,
                        str(normalized.get("template_running_title") or "2017-2022"),
                        str(normalized["running_title"]),
                    )
                    if count:
                        audit["replacements"].append(
                            {
                                "part": item.filename,
                                "field": "running_title",
                                "new": normalized["running_title"],
                                "count": count,
                            }
                        )
                data = serialize_xml(root)
            target.writestr(item, data)

    audit["output"] = str(output)
    if args.report:
        Path(args.report).write_text(
            json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
