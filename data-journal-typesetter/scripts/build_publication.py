#!/usr/bin/env python3
"""Run the deterministic data-journal publication build pipeline."""

import argparse
from pathlib import Path
import subprocess
import sys
import tempfile


def run(arguments):
    subprocess.run(arguments, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--template", required=True)
    parser.add_argument("--metadata", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--audit-dir", required=True)
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    audit_dir = Path(args.audit_dir)
    audit_dir.mkdir(parents=True, exist_ok=True)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    source_segments = audit_dir / "source-segments.json"
    injected_segments = audit_dir / "injected-segments.json"
    injected_comparison = audit_dir / "injected-content-comparison.json"
    output_segments = audit_dir / "output-segments.json"
    comparison = audit_dir / "final-content-comparison.json"
    metadata_audit = audit_dir / "metadata-audit.json"

    with tempfile.TemporaryDirectory(prefix="data-journal-build-") as temp:
        injected = Path(temp) / "injected.docx"
        run(
            [
                sys.executable,
                str(script_dir / "segment_manuscript.py"),
                args.source,
                "--output",
                str(source_segments),
            ]
        )
        run(
            [
                sys.executable,
                str(script_dir / "inject_content.py"),
                "--source",
                args.source,
                "--template",
                args.template,
                "--output",
                str(injected),
            ]
        )
        run(
            [
                sys.executable,
                str(script_dir / "apply_publication_metadata.py"),
                "--template",
                str(injected),
                "--metadata",
                args.metadata,
                "--output",
                str(output),
                "--report",
                str(metadata_audit),
            ]
        )
        run(
            [
                sys.executable,
                str(script_dir / "segment_manuscript.py"),
                str(injected),
                "--output",
                str(injected_segments),
            ]
        )
        run(
            [
                sys.executable,
                str(script_dir / "compare_segments.py"),
                str(source_segments),
                str(injected_segments),
                "--output",
                str(injected_comparison),
                "--minimum-ratio",
                "1.0",
            ]
        )
        run(
            [
                sys.executable,
                str(script_dir / "segment_manuscript.py"),
                str(output),
                "--output",
                str(output_segments),
            ]
        )
        run(
            [
                sys.executable,
                str(script_dir / "compare_segments.py"),
                str(source_segments),
                str(output_segments),
                "--output",
                str(comparison),
                "--minimum-ratio",
                "0.99",
            ]
        )
    print(str(output))


if __name__ == "__main__":
    main()
