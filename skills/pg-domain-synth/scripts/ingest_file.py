#!/usr/bin/env python3
"""
Load synthetic CSV output into raw_synthetic.* schema with watermark columns.

Simplified version of pg-data-discovery/scripts/ingest_file.py — CSV-only,
adds synthetic metadata columns (_is_synthetic, _generation_id, _generated_at),
and logs to lineage.load_log with notes='synthetic data'.

Usage:
    python3 ingest_file.py \
        --file synthetic_events.csv \
        --database-url "$DATABASE_URL" \
        --generation-id "abc-123"

    python3 ingest_file.py \
        --directory ./synthetic_data/ \
        --database-url "$DATABASE_URL"
"""

import argparse
import csv
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

try:
    import psycopg

    PSYCOPG_VERSION = 3
except ImportError:
    import psycopg2 as psycopg

    PSYCOPG_VERSION = 2

SCHEMA = "raw_synthetic"


def sanitize_table_name(filename: str) -> str:
    """Convert a filename into a valid PostgreSQL table name."""
    name = Path(filename).stem
    name = name.lower()
    name = re.sub(r"[^a-z0-9_]", "_", name)
    name = re.sub(r"_+", "_", name)
    name = name.strip("_")
    if name[0].isdigit():
        name = f"t_{name}"
    return name[:63]


def sanitize_column_name(col: str) -> str:
    """Convert a column header into a valid PostgreSQL column name."""
    col = col.lower().strip()
    col = re.sub(r"[^a-z0-9_]", "_", col)
    col = re.sub(r"_+", "_", col)
    col = col.strip("_")
    if not col or col[0].isdigit():
        col = f"col_{col}"
    return col[:63]


def file_checksum(filepath: str) -> str:
    """Compute MD5 checksum of a file."""
    h = hashlib.md5()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def get_csv_headers(filepath: str) -> list[str]:
    """Read the first line of a CSV to get headers."""
    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        headers = next(reader)
    return [h.strip() for h in headers]


def get_generation_id(directory: str) -> str:
    """Try to read generation_id from metadata file in directory."""
    metadata_path = Path(directory) / "generation_metadata.json"
    if metadata_path.exists():
        with open(metadata_path) as f:
            meta = json.load(f)
        return meta.get("generation_id", "unknown")
    return "unknown"


def ingest_csv(filepath: str, database_url: str, generation_id: str) -> dict | None:
    """Ingest a single CSV file into raw_synthetic schema."""
    filepath = str(Path(filepath).resolve())
    filename = Path(filepath).name
    table_name = sanitize_table_name(filename)

    print(f"Ingesting: {filename}")
    print(f"  Target:  {SCHEMA}.{table_name}")

    # Read headers
    headers = get_csv_headers(filepath)
    safe_columns = [sanitize_column_name(c) for c in headers]

    # Handle duplicates
    seen = {}
    unique_columns = []
    for c in safe_columns:
        if c in seen:
            seen[c] += 1
            unique_columns.append(f"{c}_{seen[c]}")
        else:
            seen[c] = 0
            unique_columns.append(c)

    # Connect
    conn = psycopg.connect(database_url)
    cur = conn.cursor()

    # Ensure schema exists
    cur.execute(f"create schema if not exists {SCHEMA}")

    # Create table with watermark columns
    col_defs = [f'    "{c}" text' for c in unique_columns]
    col_defs.append("    _is_synthetic boolean default true")
    col_defs.append("    _generation_id text")
    col_defs.append("    _generated_at timestamptz default now()")
    col_defs.append("    _source_file text")
    col_defs.append("    _loaded_at timestamptz default now()")
    col_defs_str = ",\n".join(col_defs)

    cur.execute(f"drop table if exists {SCHEMA}.{table_name}")
    cur.execute(f"""
        create table {SCHEMA}.{table_name} (
{col_defs_str}
        )
    """)
    cur.execute(
        f"comment on table {SCHEMA}.{table_name} is "
        f"'Synthetic data from {filename}. Do not use for operational decisions.'"
    )

    # Set defaults for watermark columns
    cur.execute(
        f"alter table {SCHEMA}.{table_name} "
        f"alter column _generation_id set default '{generation_id}'"
    )
    cur.execute(
        f"alter table {SCHEMA}.{table_name} "
        f"alter column _source_file set default '{filename}'"
    )
    conn.commit()

    # Load CSV via COPY
    col_list = ", ".join(f'"{c}"' for c in unique_columns)
    copy_sql = f"""
        COPY {SCHEMA}.{table_name} ({col_list})
        FROM STDIN WITH (FORMAT csv, HEADER true)
    """

    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        if PSYCOPG_VERSION == 3:
            with cur.copy(copy_sql) as copy:
                while data := f.read(8192):
                    copy.write(data.encode("utf-8"))
        else:
            cur.copy_expert(copy_sql, f)

    conn.commit()

    # Row count
    cur.execute(f"select count(*) from {SCHEMA}.{table_name}")
    row_count = cur.fetchone()[0]

    # File metadata
    file_size = os.path.getsize(filepath)
    checksum = file_checksum(filepath)

    # Log to lineage
    try:
        cur.execute(
            """
            insert into lineage.load_log
                (source_file, target_schema, target_table,
                 rows_loaded, columns_loaded, file_size_bytes, file_checksum, notes)
            values (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
            (
                filename,
                SCHEMA,
                table_name,
                row_count,
                len(unique_columns),
                file_size,
                checksum,
                "synthetic data",
            ),
        )
        conn.commit()
        print("  Logged:  lineage.load_log (notes='synthetic data')")
    except Exception:
        conn.rollback()
        print("  Warning: lineage.load_log not available, skipping")

    print(f"  Loaded:  {row_count} rows, {len(unique_columns)} columns")
    print(f"  Watermarks: _is_synthetic=true, _generation_id={generation_id}")

    conn.close()
    return {
        "table": f"{SCHEMA}.{table_name}",
        "rows": row_count,
        "columns": len(unique_columns),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Load synthetic CSV files into raw_synthetic schema"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", help="Path to a single CSV file")
    group.add_argument("--directory", help="Path to directory of synthetic CSV files")
    parser.add_argument(
        "--database-url", required=True, help="PostgreSQL connection URL"
    )
    parser.add_argument(
        "--generation-id",
        default=None,
        help="Generation run ID (auto-detected from generation_metadata.json if omitted)",
    )

    args = parser.parse_args()

    if args.file:
        gen_id = args.generation_id or "manual"
        result = ingest_csv(args.file, args.database_url, gen_id)
        if result:
            print(f"\nDone: {result['table']} ({result['rows']} rows)")

    elif args.directory:
        gen_id = args.generation_id or get_generation_id(args.directory)
        files = sorted(
            f
            for f in Path(args.directory).iterdir()
            if f.suffix.lower() == ".csv" and not f.name.startswith(".")
        )
        print(f"Found {len(files)} CSV files to ingest (generation_id={gen_id})\n")
        results = []
        for f in files:
            r = ingest_csv(str(f), args.database_url, gen_id)
            if r:
                results.append(r)
            print()
        print(f"\nSummary: {len(results)} files loaded to {SCHEMA}")
        for r in results:
            print(f"  {r['table']}: {r['rows']} rows, {r['columns']} columns")


if __name__ == "__main__":
    main()
