#!/usr/bin/env python3
"""Reorder source DOCX semantic zones into the journal publication order."""

import argparse
from collections import defaultdict
from pathlib import Path
import zipfile

from lxml import etree

from segment_manuscript import anchor_for, element_text


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W_P = f"{{{W_NS}}}p"
W_TBL = f"{{{W_NS}}}tbl"
W_BODY = f"{{{W_NS}}}body"
W_SECTPR = f"{{{W_NS}}}sectPr"
W_PPR = f"{{{W_NS}}}pPr"
W_PAGE_BREAK_BEFORE = f"{{{W_NS}}}pageBreakBefore"

PUBLICATION_ORDER = [
    "chinese_front",
    "chinese_profile",
    "body",
    "author_contributions",
    "references",
    "english_front",
    "english_profile",
]


def add_page_break_before(paragraph):
    ppr = paragraph.find(W_PPR)
    if ppr is None:
        ppr = etree.Element(W_PPR)
        paragraph.insert(0, ppr)
    if ppr.find(W_PAGE_BREAK_BEFORE) is None:
        ppr.append(etree.Element(W_PAGE_BREAK_BEFORE))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.input, "r") as source, zipfile.ZipFile(
        output, "w", compression=zipfile.ZIP_DEFLATED
    ) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == "word/document.xml":
                root = etree.fromstring(
                    data, parser=etree.XMLParser(remove_blank_text=False)
                )
                body = root.find(W_BODY)
                groups = defaultdict(list)
                active = "chinese_front"
                sectpr = None
                for child in list(body):
                    if child.tag == W_SECTPR:
                        sectpr = child
                        body.remove(child)
                        continue
                    if child.tag not in {W_P, W_TBL}:
                        continue
                    anchor = anchor_for(element_text(child))
                    if anchor:
                        active = anchor
                    groups[active].append(child)
                    body.remove(child)
                missing = [name for name in PUBLICATION_ORDER if not groups[name]]
                if missing:
                    raise SystemExit(
                        "ERROR: missing semantic segments: " + ", ".join(missing)
                    )
                first_english = groups["english_front"][0]
                if first_english.tag == W_P:
                    add_page_break_before(first_english)
                for name in PUBLICATION_ORDER:
                    for child in groups[name]:
                        body.append(child)
                if sectpr is not None:
                    body.append(sectpr)
                data = etree.tostring(
                    root,
                    xml_declaration=True,
                    encoding="UTF-8",
                    standalone=True,
                )
            target.writestr(item, data)
    print(str(output))


if __name__ == "__main__":
    main()
