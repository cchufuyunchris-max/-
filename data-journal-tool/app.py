#!/usr/bin/env python3
"""Local web UI for deterministic China Scientific Data DOCX typesetting."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid
from zipfile import ZipFile

from flask import Flask, jsonify, render_template, request, send_file
from lxml import etree
from openpyxl import load_workbook
from werkzeug.utils import secure_filename


APP_DIR = Path(__file__).resolve().parent
WORKSPACE = APP_DIR.parent
SKILL_DIR = WORKSPACE / "data-journal-typesetter"
JOBS_DIR = Path(
    os.environ.get("DATA_JOURNAL_JOBS_DIR", str(APP_DIR / "jobs"))
).expanduser().resolve()
TOPIC_TEMPLATE = SKILL_DIR / "assets" / "published-reference.docx"
NO_TOPIC_TEMPLATE = SKILL_DIR / "assets" / "published-reference-no-topic.docx"
JOBS_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
MAX_UPLOAD_MB = int(os.environ.get("DATA_JOURNAL_MAX_UPLOAD_MB", "80"))
JOB_RETENTION_HOURS = int(
    os.environ.get("DATA_JOURNAL_JOB_RETENTION_HOURS", "0")
)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = lambda tag: f"{{{W_NS}}}{tag}"


def cleanup_expired_jobs(now: datetime | None = None) -> int:
    """Remove expired UUID job folders without following symlinks."""
    if JOB_RETENTION_HOURS <= 0:
        return 0
    cutoff = (now or datetime.now()).timestamp() - timedelta(
        hours=JOB_RETENTION_HOURS
    ).total_seconds()
    removed = 0
    for candidate in JOBS_DIR.iterdir():
        if (
            not candidate.is_dir()
            or candidate.is_symlink()
            or not re.fullmatch(r"[0-9a-f]{32}", candidate.name)
        ):
            continue
        if candidate.stat().st_mtime < cutoff:
            shutil.rmtree(candidate)
            removed += 1
    return removed


cleanup_expired_jobs()


def run(arguments: list[str], *, cwd: Path = WORKSPACE) -> subprocess.CompletedProcess:
    return subprocess.run(
        arguments,
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def readable_process_error(error: subprocess.CalledProcessError) -> str:
    raw = (error.stderr or error.stdout or str(error)).strip()
    error_lines = [
        line.removeprefix("ERROR: ").strip()
        for line in raw.splitlines()
        if line.strip().startswith("ERROR:")
    ]
    if error_lines:
        return "；".join(dict.fromkeys(error_lines))
    if "missing_required_segments" in raw and "english_front" in raw:
        return "未能识别英文题名与摘要区，请检查英文题名、Abstract 和 Keywords 是否完整。"
    if "duplicate_anchor_segments" in raw:
        return "稿件中检测到重复的标准分区标题，请检查 Profile、引言或参考文献标题。"
    if "author_contributions" in raw:
        return "未识别作者分工部分，请确认标题使用“作者分工职责”或“数据作者分工职责”。"
    return "稿件结构识别未通过。请检查中英文题名、Profile、引言、作者分工和参考文献是否齐全。"


def safe_job(job_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", job_id or ""):
        raise ValueError("任务编号无效")
    job_dir = JOBS_DIR / job_id
    if not job_dir.is_dir():
        raise FileNotFoundError("任务不存在或已清理")
    return job_dir


def normalize_date(value: str) -> str:
    value = (value or "").strip()
    if re.fullmatch(r"\d{4}-\*\*-\*\*", value):
        return value
    datetime.strptime(value, "%Y-%m-%d")
    return value


def publication_year(online: str) -> int:
    return int(online[:4])


def make_metadata(payload: dict, inspection: dict) -> dict:
    topic_enabled = bool(payload.get("topic_enabled"))
    topic_name = str(payload.get("topic_name") or "").strip()
    title = str(payload.get("title") or inspection.get("title_candidate") or "").strip()
    citation_authors = str(payload.get("citation_authors") or "").strip()
    version = str(payload.get("dataset_version") or "V1").strip()
    dataset_year = str(payload.get("dataset_year") or "").strip()
    access_date = normalize_date(str(payload.get("access_date") or "").strip())
    online = normalize_date(str(payload.get("online_date") or "").strip())
    year = publication_year(online)
    volume = 11 + year - 2026
    issue = ""
    if "**" not in online:
        issue = f"({(int(online[5:7]) - 1) // 3 + 1})"
    journal_ref = f"{year}, {volume}{issue}"

    article_doi = str(payload.get("article_doi") or "").strip()
    dataset_doi = str(payload.get("dataset_doi") or "").strip()
    article_citation = (
        f"{citation_authors}. {title}[J/OL]. 中国科学数据, {journal_ref}. "
        f"({online}). DOI:{article_doi}."
    )
    dataset_citation = (
        f"{citation_authors}. {title}[DS/OL].{version}.Science Data Bank, "
        f"{dataset_year}. ({access_date}). DOI:{dataset_doi}."
    )
    aliases = [
        item.strip()
        for item in re.split(r"[;\n]+", str(payload.get("email_aliases") or ""))
        if item.strip()
    ]
    return {
        "title": title,
        "topic": {"enabled": topic_enabled, "name": topic_name if topic_enabled else ""},
        "classification": str(payload.get("classification") or "").strip(),
        "running_title": str(payload.get("running_title") or "").strip(),
        "article_doi": article_doi,
        "article_cstr": str(payload.get("article_cstr") or "").strip(),
        "dataset_dois": [dataset_doi],
        "dates": {
            "received": normalize_date(str(payload.get("received_date") or "").strip()),
            "accepted": normalize_date(str(payload.get("accepted_date") or "").strip()),
            "online": online,
        },
        "data_corresponding_author": {
            "name": str(payload.get("author_name") or "").strip(),
            "email": str(payload.get("author_email") or "").strip(),
            "email_aliases": aliases,
        },
        "citations": {"article": article_citation, "dataset": dataset_citation},
        "pagination": {"start_page": None, "end_page": None, "article_number": None},
    }


def paragraph_text(paragraph) -> str:
    return "".join(node.text or "" for node in paragraph.iter(W("t"))).strip()


def layout_gate(docx_path: Path, metadata: dict) -> dict:
    checks = []
    with ZipFile(docx_path) as archive:
        root = etree.fromstring(archive.read("word/document.xml"))
        xml_text = archive.read("word/document.xml").decode("utf-8")

    headings = []
    profiles = {}
    forced_english_breaks = []
    visible_chinese_title = False
    body_children = list(root.find(W("body")))
    for paragraph in root.iter(W("p")):
        text = paragraph_text(paragraph)
        ppr = paragraph.find(W("pPr"))
        style = ppr.find(W("pStyle")) if ppr is not None else None
        style_id = style.get(W("val")) if style is not None else None
        if style_id in {"3", "4"} and text:
            headings.append(
                {
                    "text": text,
                    "level": style_id,
                    "has_auto_numbering": ppr.find(W("numPr")) is not None,
                    "colors": [node.get(W("val")) for node in paragraph.iter(W("color"))],
                    "fills": [node.get(W("fill")) for node in paragraph.iter(W("shd"))],
                }
            )
        if text in {"数据集基本信息简介", "数据库（集）基本信息简介", "Dataset Profile"}:
            profiles[text] = [node.get(W("val")) for node in paragraph.iter(W("color"))]
        if text.startswith("An ") or text == "Dataset Profile":
            if ppr is not None and ppr.find(W("pageBreakBefore")) is not None:
                forced_english_breaks.append(text)
        if text == metadata.get("title"):
            colors = [node.get(W("val")) for node in paragraph.iter(W("color"))]
            if style_id == "2" and "0070C0" in colors:
                visible_chinese_title = True

    level3 = [item for item in headings if item["level"] == "3"]
    level4 = [item for item in headings if item["level"] == "4"]
    checks.extend(
        [
            {
                "name": "中文标题可见",
                "passed": visible_chinese_title,
                "detail": "中文题名必须使用标准标题样式和蓝色，不得被边栏锚点格式覆盖。",
            },
            {
                "name": "一级标题蓝条",
                "passed": bool(level3)
                and all(
                    "9DC3E6" in item["fills"]
                    and "FFFFFF" in item["colors"]
                    for item in level3
                ),
                "detail": f"检查 {len(level3)} 个一级标题，均须使用标准浅蓝底和白字。",
            },
            {
                "name": "标题编号",
                "passed": all(not item["has_auto_numbering"] for item in headings),
                "detail": "标题仅保留原稿编号，不允许叠加 Word 自动编号。",
            },
            {
                "name": "二级标题蓝字",
                "passed": bool(level4)
                and all(
                    "0070C0" in item["colors"] and not item["fills"]
                    for item in level4
                ),
                "detail": f"检查 {len(level4)} 个二、三级标题，均须为蓝字且无底框。",
            },
            {
                "name": "中英文 Profile 蓝字",
                "passed": bool(profiles)
                and all("0070C0" in colors for colors in profiles.values()),
                "detail": "数据集基本信息简介和 Dataset Profile 均须为标准蓝色。",
            },
            {
                "name": "英文自然接排",
                "passed": not forced_english_breaks,
                "detail": "英文摘要与 Dataset Profile 不得设置强制分页。",
            },
            {
                "name": "占位符清理",
                "passed": not re.search(r"\[\[[A-Z_]+\]\]", xml_text),
                "detail": "终稿中不得残留内部占位符。",
            },
        ]
    )
    profile_table_indexes = []
    for index, child in enumerate(body_children):
        if child.tag != W("tbl"):
            continue
        text = "".join(node.text or "" for node in child.iter(W("t")))
        if "数据库（集）名称" in text or "数据库（集）组成" in text:
            profile_table_indexes.append((index, text))
    profile_continuation_ok = False
    if len(profile_table_indexes) >= 2:
        first_index, first_text = profile_table_indexes[0]
        second_index, second_text = profile_table_indexes[1]
        between = body_children[first_index + 1 : second_index]
        profile_continuation_ok = (
            "数据库（集）名称" in first_text
            and "数据库（集）组成" not in first_text
            and "数据库（集）组成" in second_text
            and any(item.find(f".//{W('sectPr')}") is not None for item in between)
        )
    checks.append(
        {
            "name": "基本信息续表全宽",
            "passed": profile_continuation_ok,
            "detail": "首页基本信息表使用侧栏后的窄版心；数据库（集）组成续表须跨分节后在第二页使用全宽版心。",
        }
    )
    if not metadata["topic"]["enabled"]:
        full_text = "".join(node.text or "" for node in root.iter(W("t")))
        topic_labels = [
            node
            for node in root.iter(W("t"))
            if (node.text or "").strip() == "专题"
        ]
        checks.append(
            {
                "name": "无专题首页边栏",
                "passed": (
                    not topic_labels
                    and "生态系统国家野外站历史数据整编专题" not in full_text
                    and "文献CSTR" in full_text
                    and "论文通信作者" in full_text
                ),
                "detail": "仅移除专题标签；CSTR、DOI、日期和通信作者边栏必须保留。",
            }
        )
    return {"passed": all(item["passed"] for item in checks), "checks": checks}


def execute_build(job_dir: Path, payload: dict, inspection: dict) -> tuple[dict, Path]:
    metadata = make_metadata(payload, inspection)
    metadata_path = job_dir / "metadata.json"
    metadata_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    normalized = job_dir / "metadata-normalized.json"
    run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts" / "validate_metadata.py"),
            str(metadata_path),
            "--normalized-output",
            str(normalized),
        ]
    )
    output = job_dir / "publication.docx"
    audit_dir = job_dir / "audit"
    selected_template = (
        TOPIC_TEMPLATE if metadata["topic"]["enabled"] else NO_TOPIC_TEMPLATE
    )
    run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts" / "build_publication.py"),
            "--source",
            str(job_dir / "source.docx"),
            "--template",
            str(selected_template),
            "--metadata",
            str(metadata_path),
            "--output",
            str(output),
            "--audit-dir",
            str(audit_dir),
        ]
    )
    layout = layout_gate(output, metadata)
    report = {
        "passed": layout["passed"],
        "layout": layout,
        "content": json.loads(
            (audit_dir / "final-content-comparison.json").read_text(encoding="utf-8")
        ),
        "metadata": json.loads(
            (audit_dir / "metadata-audit.json").read_text(encoding="utf-8")
        ),
    }
    (job_dir / "quality-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if not report["passed"]:
        failed = [
            item["name"]
            for item in layout["checks"]
            if not item["passed"]
        ]
        raise ValueError("版式门禁未通过：" + "、".join(failed))
    return report, output


BATCH_HEADERS = {
    "稿件文件名": "filename",
    "是否专题": "topic_enabled",
    "专题名称": "topic_name",
    "文献分类": "classification",
    "页眉短标题": "running_title",
    "中文题名": "title",
    "论文 DOI": "article_doi",
    "论文 CSTR": "article_cstr",
    "数据集 DOI": "dataset_doi",
    "收稿日期": "received_date",
    "录用日期": "accepted_date",
    "网络出版日期": "online_date",
    "数据通信作者": "author_name",
    "通信作者邮箱": "author_email",
    "旧邮箱别名": "email_aliases",
    "引用作者": "citation_authors",
    "数据集版本": "dataset_version",
    "数据集发布年份": "dataset_year",
    "数据访问日期": "access_date",
}


def read_batch_rows(path: Path) -> list[dict]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    if "批量排版元数据" not in workbook.sheetnames:
        raise ValueError("Excel 缺少“批量排版元数据”工作表")
    sheet = workbook["批量排版元数据"]
    headers = [str(cell.value or "").strip() for cell in sheet[2]]
    missing = [name for name in BATCH_HEADERS if name not in headers]
    if missing:
        raise ValueError("Excel 缺少列：" + "、".join(missing))
    index = {name: headers.index(name) for name in BATCH_HEADERS}
    rows = []
    for row_number, values in enumerate(
        sheet.iter_rows(min_row=3, values_only=True), start=3
    ):
        filename = str(values[index["稿件文件名"]] or "").strip()
        if not filename:
            continue
        payload = {"excel_row": row_number}
        for label, field in BATCH_HEADERS.items():
            value = values[index[label]]
            payload[field] = "" if value is None else str(value).strip()
        topic_value = payload["topic_enabled"].lower()
        if topic_value not in {"是", "否"}:
            raise ValueError(f"第 {row_number} 行“是否专题”必须填写“是”或“否”")
        payload["topic_enabled"] = topic_value == "是"
        rows.append(payload)
    if not rows:
        raise ValueError("Excel 中没有可处理的稿件行")
    return rows


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/healthz")
def healthcheck():
    return jsonify({"ok": True})


@app.post("/api/inspect")
def inspect_document():
    cleanup_expired_jobs()
    upload = request.files.get("manuscript")
    if not upload or not upload.filename:
        return jsonify({"error": "请选择 DOCX 稿件"}), 400
    if Path(upload.filename).suffix.lower() != ".docx":
        return jsonify({"error": "仅支持 .docx 文件"}), 400

    job_id = uuid.uuid4().hex
    job_dir = JOBS_DIR / job_id
    job_dir.mkdir()
    source = job_dir / "source.docx"
    upload.save(source)
    report_path = job_dir / "inspection.json"
    try:
        run(
            [
                sys.executable,
                str(SKILL_DIR / "scripts" / "inspect_manuscript.py"),
                str(source),
                "--output",
                str(report_path),
            ]
        )
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception as error:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify({"error": f"稿件解析失败：{error}"}), 422

    return jsonify(
        {
            "job_id": job_id,
            "filename": secure_filename(upload.filename) or "manuscript.docx",
            "inspection": report,
        }
    )


@app.post("/api/build")
def build_document():
    payload = request.get_json(force=True)
    try:
        job_dir = safe_job(str(payload.get("job_id") or ""))
        inspection = json.loads((job_dir / "inspection.json").read_text(encoding="utf-8"))
        report, _ = execute_build(job_dir, payload, inspection)
        return jsonify(
            {
                "ok": True,
                "download_url": f"/download/{job_dir.name}/docx",
                "report_url": f"/download/{job_dir.name}/report",
                "report": report,
            }
        )
    except subprocess.CalledProcessError as error:
        message = readable_process_error(error)
        return jsonify({"error": message}), 422
    except (ValueError, FileNotFoundError) as error:
        return jsonify({"error": str(error)}), 400
    except Exception as error:
        return jsonify({"error": f"生成失败：{error}"}), 500


@app.post("/api/batch")
def build_batch():
    cleanup_expired_jobs()
    metadata_upload = request.files.get("metadata")
    manuscript_uploads = request.files.getlist("manuscripts")
    if not metadata_upload or not metadata_upload.filename:
        return jsonify({"error": "请选择批量元数据 Excel"}), 400
    if not manuscript_uploads:
        return jsonify({"error": "请选择需要批量排版的 DOCX"}), 400

    batch_id = uuid.uuid4().hex
    batch_dir = JOBS_DIR / batch_id
    batch_dir.mkdir()
    metadata_path = batch_dir / "batch.xlsx"
    metadata_upload.save(metadata_path)
    try:
        rows = read_batch_rows(metadata_path)
        uploads = {}
        for upload in manuscript_uploads:
            name = Path(upload.filename or "").name
            if Path(name).suffix.lower() != ".docx":
                continue
            uploads[name] = upload
        missing_files = [row["filename"] for row in rows if row["filename"] not in uploads]
        if missing_files:
            raise ValueError("未找到对应稿件：" + "、".join(missing_files))

        results = []
        archive_path = batch_dir / "批量出版终稿.zip"
        with ZipFile(archive_path, "w") as archive:
            for item_number, row in enumerate(rows, start=1):
                article_dir = batch_dir / f"article-{item_number:03d}"
                article_dir.mkdir()
                source = article_dir / "source.docx"
                uploads[row["filename"]].save(source)
                inspection_path = article_dir / "inspection.json"
                try:
                    run(
                        [
                            sys.executable,
                            str(SKILL_DIR / "scripts" / "inspect_manuscript.py"),
                            str(source),
                            "--output",
                            str(inspection_path),
                        ]
                    )
                    inspection = json.loads(inspection_path.read_text(encoding="utf-8"))
                    report, output = execute_build(article_dir, row, inspection)
                    output_name = f"{Path(row['filename']).stem}-出版终稿.docx"
                    archive.write(output, output_name)
                    archive.write(
                        article_dir / "quality-report.json",
                        f"质检报告/{Path(row['filename']).stem}.json",
                    )
                    results.append(
                        {
                            "filename": row["filename"],
                            "status": "success",
                            "checks": len(report["layout"]["checks"]),
                        }
                    )
                except Exception as error:
                    results.append(
                        {
                            "filename": row["filename"],
                            "status": "failed",
                            "error": str(error),
                        }
                    )
            summary = {
                "batch_id": batch_id,
                "total": len(results),
                "success": sum(item["status"] == "success" for item in results),
                "failed": sum(item["status"] == "failed" for item in results),
                "results": results,
            }
            summary_path = batch_dir / "批量质检汇总.json"
            summary_path.write_text(
                json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            archive.write(summary_path, "批量质检汇总.json")
        if summary["success"] == 0:
            return jsonify({"error": "所有稿件均生成失败", "summary": summary}), 422
        return jsonify(
            {
                "ok": True,
                "download_url": f"/download/batch/{batch_id}",
                "summary": summary,
            }
        )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except Exception as error:
        return jsonify({"error": f"批量排版失败：{error}"}), 500


@app.get("/download/<job_id>/docx")
def download_docx(job_id: str):
    job_dir = safe_job(job_id)
    return send_file(
        job_dir / "publication.docx",
        as_attachment=True,
        download_name="数据期刊出版终稿.docx",
    )


@app.get("/download/<job_id>/report")
def download_report(job_id: str):
    job_dir = safe_job(job_id)
    return send_file(
        job_dir / "quality-report.json",
        as_attachment=True,
        download_name="出版终稿质检报告.json",
    )


@app.get("/download/batch/<batch_id>")
def download_batch(batch_id: str):
    batch_dir = safe_job(batch_id)
    return send_file(
        batch_dir / "批量出版终稿.zip",
        as_attachment=True,
        download_name="批量出版终稿.zip",
    )


if __name__ == "__main__":
    app.run(
        host=os.environ.get("DATA_JOURNAL_HOST", "127.0.0.1"),
        port=int(os.environ.get("DATA_JOURNAL_PORT", "8765")),
        debug=False,
    )
