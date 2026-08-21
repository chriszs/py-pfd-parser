import argparse
import csv
import re
from collections import Counter
from pathlib import Path

import pdfplumber


def find_column_boundaries(page):
    endpoints = []
    for line in page.lines:
        if line["width"] > 3 and line["height"] <= 1:
            endpoints.extend([round(line["x0"], 1), round(line["x1"], 1)])

    counts = Counter(endpoints)
    return sorted(x for x, count in counts.items() if count >= 2)


def find_headers(page):
    headers = []
    for line in page.extract_text_lines(return_chars=True):
        font_size = max(char["size"] for char in line["chars"])
        if font_size >= 14:
            headers.append((line["top"], line["bottom"], line["text"]))
    return headers


def extract_table(page):
    vertical_lines = find_column_boundaries(page)
    if len(vertical_lines) < 2:
        return [], []

    settings = {
        "vertical_strategy": "explicit",
        "horizontal_strategy": "lines",
        "explicit_vertical_lines": vertical_lines,
        "explicit_horizontal_lines": [page.bbox[1]],
    }
    tables = page.extract_tables(settings)
    if not tables:
        return [], []

    columns = []
    rows = []
    for table in tables:
        first_row = [(cell or "").replace("\n", " ") for cell in table[0]]
        is_header = not any(first_row) or all(
            not cell or cell == cell.upper() for cell in first_row
        )
        if is_header:
            columns = columns or first_row
            rows.extend(table[1:])
        else:
            rows.extend(table)

    return columns, rows


def remove_empty_columns(columns, rows):
    keep = [
        index
        for index, column in enumerate(columns)
        if column or any(index < len(row) and row[index] for row in rows)
    ]
    return [columns[index] for index in keep], [
        [row[index] if index < len(row) else None for index in keep] for row in rows
    ]


def extract_pdf(pdf_path, output_root):
    tables_by_header = {}
    columns_by_header = {}
    current_header = None

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            region_top = 0
            for header_top, header_bottom, header in find_headers(page):
                if current_header:
                    region = page.crop((0, region_top, page.width, header_top))
                    columns, rows = extract_table(region)
                    tables_by_header.setdefault(current_header, []).extend(rows)
                    if rows and current_header not in columns_by_header:
                        columns_by_header[current_header] = columns
                current_header = header
                region_top = header_bottom + 1

            if current_header:
                region = page.crop((0, region_top, page.width, page.height))
                columns, rows = extract_table(region)
                tables_by_header.setdefault(current_header, []).extend(rows)
                if rows and current_header not in columns_by_header:
                    columns_by_header[current_header] = columns

            page.close()

    output_dir = output_root / pdf_path.stem
    output_dir.mkdir(parents=True, exist_ok=True)
    for header, rows in tables_by_header.items():
        if not rows:
            continue

        filename = re.sub(r"[^a-z0-9]+", "_", header.lower()).strip("_") + ".csv"
        with (output_dir / filename).open(
            "w", newline="", encoding="utf-8"
        ) as file:
            writer = csv.writer(file)
            columns = columns_by_header[header]
            columns, rows = remove_empty_columns(columns, rows)
            writer.writerow(columns if any(columns) else [header])
            writer.writerows(rows)

    return output_dir


def cli():
    parser = argparse.ArgumentParser(description="Extract tables from PDFs")
    parser.add_argument("directory", type=Path, help="directory containing PDFs")
    parser.add_argument("output", type=Path, help="directory for extracted CSVs")
    args = parser.parse_args()

    if not args.directory.is_dir():
        parser.error(f"not a directory: {args.directory}")

    pdf_paths = sorted(
        path for path in args.directory.iterdir() if path.suffix.lower() == ".pdf"
    )
    if not pdf_paths:
        parser.error(f"no PDFs found in: {args.directory}")

    for pdf_path in pdf_paths:
        output_dir = extract_pdf(pdf_path, args.output)
        print(f"Extracted {pdf_path.name} to {output_dir}")


if __name__ == "__main__":
    cli()
