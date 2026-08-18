#!/usr/bin/env python3
"""Inject semantic manuscript zones into the retained publication template."""

import argparse
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import posixpath
import re
import zipfile

from lxml import etree

from segment_manuscript import anchor_for, element_text


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPE_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
W_P = f"{{{W_NS}}}p"
W_TBL = f"{{{W_NS}}}tbl"
W_TR = f"{{{W_NS}}}tr"
W_BODY = f"{{{W_NS}}}body"
W_SECTPR = f"{{{W_NS}}}sectPr"
W_PPR = f"{{{W_NS}}}pPr"
W_PSTYLE = f"{{{W_NS}}}pStyle"
W_NUMPR = f"{{{W_NS}}}numPr"
W_RPR = f"{{{W_NS}}}rPr"
W_R = f"{{{W_NS}}}r"
W_PAGE_BREAK_BEFORE = f"{{{W_NS}}}pageBreakBefore"
W_SHD = f"{{{W_NS}}}shd"
W_COLOR = f"{{{W_NS}}}color"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
R_EMBED = f"{{{R_NS}}}embed"
R_LINK = f"{{{R_NS}}}link"
R_ID = f"{{{R_NS}}}id"
REL = f"{{{PKG_REL_NS}}}Relationship"
CT_DEFAULT = f"{{{CONTENT_TYPE_NS}}}Default"
CT_OVERRIDE = f"{{{CONTENT_TYPE_NS}}}Override"

ORDER = [
    "chinese_front",
    "chinese_profile",
    "body",
    "author_contributions",
    "references",
    "english_front",
    "english_profile",
]


def parse_xml(data):
    return etree.fromstring(data, parser=etree.XMLParser(remove_blank_text=False))


def serialize(root):
    return etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True
    )


def set_paragraph_text(paragraph, value):
    nodes = list(paragraph.iter(f"{{{W_NS}}}t"))
    if not nodes:
        run = etree.SubElement(paragraph, W_R)
        nodes = [etree.SubElement(run, f"{{{W_NS}}}t")]
    nodes[0].text = value
    for node in nodes[1:]:
        node.text = ""


def group_body(root):
    body = root.find(W_BODY)
    groups = defaultdict(list)
    active = "chinese_front"
    final_sectpr = None
    for child in list(body):
        if child.tag == W_SECTPR:
            final_sectpr = child
            continue
        if child.tag not in {W_P, W_TBL}:
            continue
        style_id = None
        if child.tag == W_P:
            ppr = child.find(W_PPR)
            style = ppr.find(W_PSTYLE) if ppr is not None else None
            style_id = (
                style.get(f"{{{W_NS}}}val") if style is not None else None
            )
        anchor = anchor_for(
            element_text(child),
            allow_english_front=(active == "chinese_front" or style_id == "2"),
        )
        if anchor:
            active = anchor
        groups[active].append(child)
    return body, groups, final_sectpr


def set_paragraph_style(paragraph, style_id):
    ppr = paragraph.find(W_PPR)
    if ppr is None:
        ppr = etree.Element(W_PPR)
        paragraph.insert(0, ppr)
    style = ppr.find(W_PSTYLE)
    if style is None:
        style = etree.Element(W_PSTYLE)
        ppr.insert(0, style)
    style.set(f"{{{W_NS}}}val", style_id)


def copy_paragraph_formatting(paragraph, exemplar, shaded_heading=False):
    text = element_text(paragraph).strip()
    exemplar_text = "".join(
        node.text or "" for node in exemplar.iter(f"{{{W_NS}}}t")
    )
    trailing_spaces = len(exemplar_text) - len(exemplar_text.rstrip(" "))
    exemplar_ppr = exemplar.find(W_PPR)
    existing_ppr = paragraph.find(W_PPR)
    if existing_ppr is not None:
        paragraph.remove(existing_ppr)
    if exemplar_ppr is not None:
        paragraph.insert(0, deepcopy(exemplar_ppr))
    ppr = paragraph.find(W_PPR)
    if ppr is not None:
        for numpr in list(ppr.findall(W_NUMPR)):
            ppr.remove(numpr)
        for shading in list(ppr.findall(W_SHD)):
            ppr.remove(shading)
    set_paragraph_text(
        paragraph,
        text + (" " * trailing_spaces if shaded_heading else ""),
    )
    if shaded_heading:
        first_text = paragraph.find(f".//{{{W_NS}}}t")
        if first_text is not None:
            first_text.set(XML_SPACE, "preserve")
    exemplar_rpr = exemplar.find(f".//{W_RPR}")
    if exemplar_rpr is None:
        return
    for run in paragraph.findall(W_R):
        existing_rpr = run.find(W_RPR)
        if existing_rpr is not None:
            run.remove(existing_rpr)
        run.insert(0, deepcopy(exemplar_rpr))


def apply_template_heading_formatting(source_groups, template_groups):
    english_title = source_groups["english_front"][0]
    if english_title.tag == W_P:
        set_paragraph_style(english_title, "2")

    template_paragraphs = [
        block
        for blocks in template_groups.values()
        for block in blocks
        if block.tag == W_P
    ]
    profile_exemplar = next(
        (
            paragraph
            for paragraph in template_paragraphs
            if "基本信息简介" in element_text(paragraph)
        ),
        None,
    )
    style_exemplars = {}
    for paragraph in template_paragraphs:
        ppr = paragraph.find(W_PPR)
        style = ppr.find(W_PSTYLE) if ppr is not None else None
        style_id = style.get(f"{{{W_NS}}}val") if style is not None else None
        if style_id in {"3", "4"} and element_text(paragraph).strip():
            style_exemplars.setdefault(style_id, paragraph)

    if profile_exemplar is None or {"3", "4"} - set(style_exemplars):
        raise SystemExit("ERROR: template heading exemplars are incomplete")

    profile_title = source_groups["chinese_profile"][0]
    if profile_title.tag == W_P:
        copy_paragraph_formatting(profile_title, profile_exemplar)

    # Manuscript style ids do not have the same meaning as the publication
    # template.  In submitted files style 2 is the first-level heading, while
    # styles 3 and 4 are both lower levels.  Map them explicitly instead of
    # copying by identical numeric id.
    lower_heading_style_map = {"3": "4", "4": "4"}
    for segment_name in ("body", "author_contributions", "references"):
        blocks = source_groups[segment_name]
        for block in blocks:
            if block.tag != W_P:
                continue
            ppr = block.find(W_PPR)
            style = ppr.find(W_PSTYLE) if ppr is not None else None
            style_id = style.get(f"{{{W_NS}}}val") if style is not None else None
            paragraph_text = element_text(block).strip()
            is_first_level = style_id == "2" and (
                re.match(r"^\d+\s+\S", paragraph_text)
                or re.sub(r"\s+", "", paragraph_text)
                in {
                    "引言",
                    "致谢",
                    "数据作者分工职责",
                    "参考文献",
                }
            )
            target_style = (
                "3" if is_first_level else lower_heading_style_map.get(style_id)
            )
            if target_style in style_exemplars:
                copy_paragraph_formatting(
                    block,
                    style_exemplars[target_style],
                    shaded_heading=target_style == "3",
                )

    # These semantic anchors are always first-level publication headings even
    # when a manuscript labels them with Normal or another local style.
    for segment_name in ("body", "author_contributions", "references"):
        first = source_groups[segment_name][0]
        if first.tag == W_P:
            copy_paragraph_formatting(
                first, style_exemplars["3"], shaded_heading=True
            )

    english_profile_title = source_groups["english_profile"][0]
    if english_profile_title.tag == W_P:
        profile_rpr = profile_exemplar.find(f".//{W_RPR}")
        if profile_rpr is not None:
            for run in english_profile_title.findall(W_R):
                existing_rpr = run.find(W_RPR)
                if existing_rpr is None:
                    existing_rpr = etree.Element(W_RPR)
                    run.insert(0, existing_rpr)
                color = existing_rpr.find(W_COLOR)
                if color is None:
                    color = etree.SubElement(existing_rpr, W_COLOR)
                color.set(f"{{{W_NS}}}val", "0070C0")


def add_page_break_before(paragraph):
    ppr = paragraph.find(W_PPR)
    if ppr is None:
        ppr = etree.Element(W_PPR)
        paragraph.insert(0, ppr)
    if ppr.find(W_PAGE_BREAK_BEFORE) is None:
        ppr.append(etree.Element(W_PAGE_BREAK_BEFORE))


def split_profile_for_full_width_continuation(blocks, section_breaks):
    """Split the profile table at 数据库（集）组成 around the margin change.

    Page one uses the narrow body area beside the editorial sidebar.  The
    continuation table must follow the template section break so it can use
    the full-width body area from page two onward.
    """
    result = []
    split_done = False
    for block in blocks:
        if block.tag != W_TBL or split_done:
            result.append(block)
            continue
        rows = list(block.findall(W_TR))
        split_at = next(
            (
                index
                for index, row in enumerate(rows)
                if "数据库（集）组成" in element_text(row)
                or "数据库(集)组成" in element_text(row)
            ),
            None,
        )
        if split_at is None or split_at == 0:
            result.append(block)
            continue
        first_table = deepcopy(block)
        continuation_table = deepcopy(block)
        for row in list(first_table.findall(W_TR))[split_at:]:
            first_table.remove(row)
        for row in list(continuation_table.findall(W_TR))[:split_at]:
            continuation_table.remove(row)
        result.append(first_table)
        result.extend(deepcopy(item) for item in section_breaks)
        result.append(continuation_table)
        split_done = True
    if not split_done:
        result.extend(deepcopy(item) for item in section_breaks)
    return result


def normalize_reference_formatting(groups):
    removable = {
        f"{{{W_NS}}}color",
        f"{{{W_NS}}}highlight",
        f"{{{W_NS}}}shd",
        f"{{{W_NS}}}u",
        f"{{{W_NS}}}rStyle",
    }
    for block in groups["references"]:
        if block.tag == W_P:
            ppr = block.find(W_PPR)
            style = ppr.find(W_PSTYLE) if ppr is not None else None
            style_id = (
                style.get(f"{{{W_NS}}}val") if style is not None else None
            )
            if style_id in {"3", "4"}:
                continue
        for run_properties in block.findall(f".//{W_RPR}"):
            for child in list(run_properties):
                if child.tag in removable:
                    run_properties.remove(child)


def apply_template_title_formatting(source_groups, template_groups):
    for name in ("chinese_front", "english_front"):
        source_title = source_groups[name][0]
        template_title = next(
            (
                block
                for block in template_groups[name]
                if block.tag == W_P
                and block.find(
                    f"./{W_PPR}/{W_PSTYLE}[@{{{W_NS}}}val='2']"
                )
                is not None
            ),
            None,
        )
        if source_title.tag != W_P or template_title is None:
            raise SystemExit(f"ERROR: title paragraph not found for {name}")
        source_ppr = source_title.find(W_PPR)
        template_ppr = template_title.find(W_PPR)
        if source_ppr is not None:
            source_title.remove(source_ppr)
        if template_ppr is not None:
            source_title.insert(0, deepcopy(template_ppr))
        template_rpr = template_title.find(f".//{W_RPR}")
        if template_rpr is None:
            continue
        for run in source_title.findall(W_R):
            existing = run.find(W_RPR)
            if existing is not None:
                run.remove(existing)
            run.insert(0, deepcopy(template_rpr))


def next_relationship_id(relationships):
    used = {
        rel.get("Id")
        for rel in relationships.findall(REL)
        if rel.get("Id")
    }
    number = 100
    while f"rId{number}" in used:
        number += 1
    return f"rId{number}"


def unique_media_name(existing, original):
    stem = Path(original).stem
    suffix = Path(original).suffix
    candidate = f"word/media/source-{stem}{suffix}"
    number = 2
    while candidate in existing:
        candidate = f"word/media/source-{stem}-{number}{suffix}"
        number += 1
    return candidate


def merge_body_relationships(source_zip, template_members, inserted, template_rels):
    source_rels_path = "word/_rels/document.xml.rels"
    source_rels = parse_xml(source_zip.read(source_rels_path))
    source_by_id = {
        rel.get("Id"): rel for rel in source_rels.findall(REL) if rel.get("Id")
    }
    referenced_ids = set()
    for element in inserted:
        for node in element.iter():
            for attribute in (R_EMBED, R_LINK, R_ID):
                value = node.get(attribute)
                if value:
                    referenced_ids.add(value)

    remap = {}
    new_parts = {}
    for old_id in sorted(referenced_ids):
        rel = source_by_id.get(old_id)
        if rel is None:
            continue
        new_id = next_relationship_id(template_rels)
        new_rel = deepcopy(rel)
        new_rel.set("Id", new_id)
        target = rel.get("Target")
        mode = rel.get("TargetMode")
        if target and mode != "External":
            source_part = posixpath.normpath(posixpath.join("word", target))
            if source_part.startswith("word/media/"):
                target_part = unique_media_name(
                    template_members | set(new_parts), source_part
                )
                new_rel.set("Target", target_part.removeprefix("word/"))
                new_parts[target_part] = source_zip.read(source_part)
        template_rels.append(new_rel)
        remap[old_id] = new_id

    for element in inserted:
        for node in element.iter():
            for attribute in (R_EMBED, R_LINK, R_ID):
                value = node.get(attribute)
                if value in remap:
                    node.set(attribute, remap[value])
    return new_parts, remap


def merge_content_types(source_zip, template_zip, new_parts):
    source_root = parse_xml(source_zip.read("[Content_Types].xml"))
    template_root = parse_xml(template_zip.read("[Content_Types].xml"))
    source_defaults = {
        node.get("Extension", "").lower(): node
        for node in source_root.findall(CT_DEFAULT)
    }
    template_extensions = {
        node.get("Extension", "").lower()
        for node in template_root.findall(CT_DEFAULT)
    }
    source_overrides = {
        node.get("PartName", "").lstrip("/"): node
        for node in source_root.findall(CT_OVERRIDE)
    }
    template_parts = {
        node.get("PartName", "").lstrip("/")
        for node in template_root.findall(CT_OVERRIDE)
    }
    for part_name in new_parts:
        extension = Path(part_name).suffix.lstrip(".").lower()
        if extension and extension not in template_extensions:
            default = source_defaults.get(extension)
            if default is None:
                raise SystemExit(
                    f"ERROR: source content type missing for .{extension}"
                )
            template_root.append(deepcopy(default))
            template_extensions.add(extension)
        if part_name in source_overrides and part_name not in template_parts:
            template_root.append(deepcopy(source_overrides[part_name]))
            template_parts.add(part_name)
    return template_root


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--template", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.source, "r") as source_zip, zipfile.ZipFile(
        args.template, "r"
    ) as template_zip:
        source_root = parse_xml(source_zip.read("word/document.xml"))
        template_root = parse_xml(template_zip.read("word/document.xml"))
        _, source_groups, _ = group_body(source_root)
        template_body, template_groups, template_sectpr = group_body(template_root)
        apply_template_heading_formatting(source_groups, template_groups)
        normalize_reference_formatting(source_groups)
        apply_template_title_formatting(source_groups, template_groups)

        missing = [name for name in ORDER if not source_groups[name]]
        if missing:
            raise SystemExit("ERROR: source missing segments: " + ", ".join(missing))

        furniture = [
            deepcopy(block)
            for block in template_groups["chinese_front"]
            if block.tag in {W_P, W_TBL} and "文献CSTR" in element_text(block)
        ]
        if len(furniture) != 1:
            raise SystemExit("ERROR: publication furniture table not uniquely located")

        editorial_references = []
        preserve = False
        for block in template_groups["references"]:
            text = element_text(block)
            if text == "论文引用格式":
                preserve = True
            if preserve:
                editorial_references.append(deepcopy(block))
        if not editorial_references:
            raise SystemExit("ERROR: editorial citation block not found")
        if len(editorial_references) < 4:
            raise SystemExit("ERROR: editorial citation block is incomplete")
        set_paragraph_text(editorial_references[1], "[[ARTICLE_CITATION]]")
        set_paragraph_text(editorial_references[3], "[[DATASET_CITATION]]")

        internal_section_breaks = [
            deepcopy(block)
            for blocks in template_groups.values()
            for block in blocks
            if block.tag == W_P and block.find(f".//{W_SECTPR}") is not None
        ]
        if not internal_section_breaks:
            raise SystemExit("ERROR: template internal section break not found")

        inserted = []
        source_inserted = []
        inserted.extend(furniture)
        for name in ORDER:
            copied_source_blocks = [
                deepcopy(block) for block in source_groups[name]
            ]
            if name == "chinese_profile":
                inserted.extend(
                    split_profile_for_full_width_continuation(
                        copied_source_blocks, internal_section_breaks
                    )
                )
            else:
                inserted.extend(copied_source_blocks)
            source_inserted.extend(copied_source_blocks)
            if name == "references":
                inserted.extend(editorial_references)

        template_rels = parse_xml(
            template_zip.read("word/_rels/document.xml.rels")
        )
        members = set(template_zip.namelist())
        new_parts, remap = merge_body_relationships(
            source_zip, members, source_inserted, template_rels
        )
        content_types = merge_content_types(
            source_zip, template_zip, new_parts
        )

        for child in list(template_body):
            template_body.remove(child)
        for child in inserted:
            template_body.append(child)
        if template_sectpr is not None:
            template_body.append(deepcopy(template_sectpr))

        with zipfile.ZipFile(
            output, "w", compression=zipfile.ZIP_DEFLATED
        ) as target_zip:
            for item in template_zip.infolist():
                data = template_zip.read(item.filename)
                if item.filename == "word/document.xml":
                    data = serialize(template_root)
                elif item.filename == "word/_rels/document.xml.rels":
                    data = serialize(template_rels)
                elif item.filename == "[Content_Types].xml":
                    data = serialize(content_types)
                target_zip.writestr(item, data)
            for name, data in new_parts.items():
                target_zip.writestr(name, data)

    print(
        f"{output}\n"
        f"inserted_blocks={len(inserted)} "
        f"relationship_remaps={len(remap)} new_parts={len(new_parts)}"
    )


if __name__ == "__main__":
    main()
