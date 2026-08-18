#!/usr/bin/env python3
"""Create a stable no-topic template without leaving an empty topic table."""

import argparse
from pathlib import Path
import zipfile

from apply_publication_metadata import parse_xml, remove_topic_banner, serialize_xml


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    source = Path(args.source)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source, "r") as input_zip, zipfile.ZipFile(
        output, "w", compression=zipfile.ZIP_DEFLATED
    ) as output_zip:
        for item in input_zip.infolist():
            data = input_zip.read(item.filename)
            if item.filename == "word/document.xml":
                root = parse_xml(data)
                if not remove_topic_banner(root):
                    raise SystemExit("ERROR: topic furniture not found")
                data = serialize_xml(root)
            output_zip.writestr(item, data)
    print(output)


if __name__ == "__main__":
    main()
