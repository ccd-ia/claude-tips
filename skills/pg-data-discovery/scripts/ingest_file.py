#!/usr/bin/env python3
"""
pg-data-discovery: Ingest a partner data file into PostgreSQL raw schema.

Creates a raw.* table with ALL columns as text, loads data via COPY (CSV)
or pandas with dtype=str (Excel), and logs the operation to lineage.load_log.

Usage:
    python3 ingest_file.py --file path/to/data.csv --database-url "$DATABASE_URL" [--schema raw]
    python3 ingest_file.py --file path/to/data.xlsx --database-url "$DATABASE_URL" [--sheet "Datos"]
    python3 ingest_file.py --directory path/to/files/ --database-url "$DATABASE_URL"

Supported formats: .csv, .tsv, .xlsx, .xls, .json, .jsonl, .geojson, .shp
"""

import argparse
import hashlib
import os
import re
from pathlib import Path

try:
    import psycopg

    PSYCOPG_VERSION = 3
except ImportError:
    import psycopg2 as psycopg

    PSYCOPG_VERSION = 2


def sanitize_table_name(filename: str) -> str:
    """Convert a filename into a valid PostgreSQL table name."""
    name = Path(filename).stem
    name = name.lower()
    name = re.sub(r"[^a-z0-9_]", "_", name)
    name = re.sub(r"_+", "_", name)
    name = name.strip("_")
    if name[0].isdigit():
        name = f"t_{name}"
    # Truncate to 63 chars (PostgreSQL identifier limit)
    return name[:63]


def file_checksum(filepath: str) -> str:
    """Compute MD5 checksum of a file."""
    h = hashlib.md5()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def get_csv_headers(filepath: str, delimiter: str = ",") -> list[str]:
    """Read the first line of a CSV to get headers."""
    import csv

    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f, delimiter=delimiter)
        headers = next(reader)
    return [h.strip() for h in headers]


def sanitize_column_name(col: str) -> str:
    """Convert a column header into a valid PostgreSQL column name."""
    col = col.lower().strip()
    col = re.sub(r"[^a-z0-9_áéíóúñü]", "_", col)
    col = re.sub(r"_+", "_", col)
    col = col.strip("_")
    if not col or col[0].isdigit():
        col = f"col_{col}"
    return col[:63]


def create_raw_table(
    conn, schema: str, table_name: str, columns: list[str], source_file: str
):
    """Create a raw table with all text columns + metadata columns."""
    safe_columns = [sanitize_column_name(c) for c in columns]

    # Handle duplicate column names
    seen = {}
    unique_columns = []
    for c in safe_columns:
        if c in seen:
            seen[c] += 1
            unique_columns.append(f"{c}_{seen[c]}")
        else:
            seen[c] = 0
            unique_columns.append(c)

    col_defs = [f'    "{c}" text' for c in unique_columns]
    col_defs.append("    _source_file text")
    col_defs.append("    _loaded_at timestamptz default now()")

    col_defs_str = ",\n".join(col_defs)
    sql = f"""
    drop table if exists {schema}.{table_name};
    create table {schema}.{table_name} (
{col_defs_str}
    );
    comment on table {schema}.{table_name} is
        'Raw ingestion from {source_file}. All columns text. Do not modify.';
    """

    cur = conn.cursor()
    cur.execute(sql)
    conn.commit()
    return unique_columns


def load_csv(
    conn,
    schema: str,
    table_name: str,
    filepath: str,
    columns: list[str],
    delimiter: str = ",",
):
    """Load a CSV file via COPY with all columns as text."""
    cur = conn.cursor()

    col_list = ", ".join(f'"{c}"' for c in columns)

    # Set source_file default before COPY
    cur.execute(f"""
        alter table {schema}.{table_name}
        alter column _source_file set default '{Path(filepath).name}';
    """)

    copy_sql = f"""
        COPY {schema}.{table_name} ({col_list})
        FROM STDIN WITH (FORMAT csv, HEADER true, DELIMITER '{delimiter}')
    """

    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        if PSYCOPG_VERSION == 3:
            with cur.copy(copy_sql) as copy:
                while data := f.read(8192):
                    copy.write(data.encode("utf-8"))
        else:
            cur.copy_expert(copy_sql, f)

    conn.commit()

    # Get row count
    cur.execute(f"select count(*) from {schema}.{table_name}")
    row_count = cur.fetchone()[0]
    return row_count


def load_excel(
    conn,
    schema: str,
    table_name: str,
    filepath: str,
    columns: list[str],
    sheet_name=None,
):
    """Load an Excel file via pandas with dtype=str."""
    import pandas as pd

    kwargs = {"dtype": str, "na_filter": False}
    if sheet_name:
        kwargs["sheet_name"] = sheet_name

    df = pd.read_excel(filepath, **kwargs)
    df.columns = columns  # Use sanitized column names
    df["_source_file"] = Path(filepath).name

    # Use SQLAlchemy for pandas to_sql
    from sqlalchemy import create_engine

    db_url = conn.info.dsn if PSYCOPG_VERSION == 3 else conn.dsn
    engine = create_engine(db_url.replace("postgresql://", "postgresql+psycopg2://"))

    df.to_sql(
        table_name,
        engine,
        schema=schema,
        if_exists="append",
        index=False,
        method="multi",
        chunksize=1000,
    )

    return len(df)


def load_json(conn, schema: str, table_name: str, filepath: str, columns: list[str]):
    """Load a JSON or JSONL file."""
    import json

    import pandas as pd

    if filepath.endswith(".jsonl"):
        records = []
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                records.append(json.loads(line.strip()))
        df = pd.DataFrame(records).astype(str)
    else:
        df = pd.read_json(filepath, dtype=str)

    df.columns = [sanitize_column_name(c) for c in df.columns]
    df["_source_file"] = Path(filepath).name

    from sqlalchemy import create_engine

    db_url = conn.info.dsn if PSYCOPG_VERSION == 3 else conn.dsn
    engine = create_engine(db_url.replace("postgresql://", "postgresql+psycopg2://"))

    df.to_sql(
        table_name,
        engine,
        schema=schema,
        if_exists="append",
        index=False,
        method="multi",
        chunksize=1000,
    )

    return len(df)


def log_load(
    conn,
    source_file: str,
    schema: str,
    table_name: str,
    rows: int,
    columns: int,
    file_size: int,
    checksum: str,
):
    """Log the load operation to lineage.load_log."""
    cur = conn.cursor()
    cur.execute(
        """
        insert into lineage.load_log
            (source_file, target_schema, target_table,
             rows_loaded, columns_loaded, file_size_bytes, file_checksum)
        values (%s, %s, %s, %s, %s, %s, %s)
    """,
        (source_file, schema, table_name, rows, columns, file_size, checksum),
    )
    conn.commit()


def ingest_file(
    filepath: str, database_url: str, schema: str = "raw", sheet_name: str = None
):
    """Main ingestion function for a single file."""
    filepath = str(Path(filepath).resolve())
    filename = Path(filepath).name
    table_name = sanitize_table_name(filename)
    ext = Path(filepath).suffix.lower()

    print(f"Ingesting: {filename}")
    print(f"  Target:  {schema}.{table_name}")

    # Connect
    if PSYCOPG_VERSION == 3:
        conn = psycopg.connect(database_url)
    else:
        conn = psycopg.connect(database_url)

    # File metadata
    file_size = os.path.getsize(filepath)
    checksum = file_checksum(filepath)

    if ext in (".csv", ".tsv"):
        delimiter = "\t" if ext == ".tsv" else ","
        headers = get_csv_headers(filepath, delimiter)
        columns = create_raw_table(conn, schema, table_name, headers, filename)
        rows = load_csv(conn, schema, table_name, filepath, columns, delimiter)

    elif ext in (".xlsx", ".xls"):
        import pandas as pd

        kwargs = {"dtype": str, "na_filter": False, "nrows": 0}
        if sheet_name:
            kwargs["sheet_name"] = sheet_name
        df_head = pd.read_excel(filepath, **kwargs)
        headers = list(df_head.columns)
        columns = create_raw_table(conn, schema, table_name, headers, filename)
        rows = load_excel(conn, schema, table_name, filepath, columns, sheet_name)

    elif ext in (".json", ".jsonl", ".geojson"):
        import json

        import pandas as pd

        if ext == ".jsonl":
            with open(filepath, "r") as f:
                first = json.loads(f.readline())
            headers = list(first.keys())
        else:
            with open(filepath, "r") as f:
                data = json.load(f)
            if isinstance(data, list):
                headers = list(data[0].keys()) if data else []
            elif "features" in data:  # GeoJSON
                headers = (
                    list(data["features"][0]["properties"].keys())
                    if data["features"]
                    else []
                )
                headers.append("geometry")
            else:
                headers = list(data.keys())
        columns = create_raw_table(conn, schema, table_name, headers, filename)
        rows = load_json(conn, schema, table_name, filepath, columns)

    else:
        print(f"  Unsupported format: {ext}")
        conn.close()
        return None

    # Log to lineage
    log_load(
        conn, filename, schema, table_name, rows, len(columns), file_size, checksum
    )

    print(f"  Loaded:  {rows} rows, {len(columns)} columns")
    print("  Logged:  lineage.load_log")

    conn.close()
    return {"table": f"{schema}.{table_name}", "rows": rows, "columns": len(columns)}


def main():
    parser = argparse.ArgumentParser(
        description="Ingest partner data files into PostgreSQL raw schema"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", help="Path to a single data file")
    group.add_argument("--directory", help="Path to directory of data files")
    parser.add_argument(
        "--database-url", required=True, help="PostgreSQL connection URL"
    )
    parser.add_argument("--schema", default="raw", help="Target schema (default: raw)")
    parser.add_argument("--sheet", default=None, help="Excel sheet name (optional)")

    args = parser.parse_args()

    if args.file:
        result = ingest_file(args.file, args.database_url, args.schema, args.sheet)
        if result:
            print(f"\nDone: {result['table']} ({result['rows']} rows)")
    elif args.directory:
        supported = {".csv", ".tsv", ".xlsx", ".xls", ".json", ".jsonl", ".geojson"}
        files = sorted(
            [
                f
                for f in Path(args.directory).iterdir()
                if f.suffix.lower() in supported and not f.name.startswith(".")
            ]
        )
        print(f"Found {len(files)} files to ingest\n")
        results = []
        for f in files:
            r = ingest_file(str(f), args.database_url, args.schema)
            if r:
                results.append(r)
            print()
        print(f"\nSummary: {len(results)} files loaded")
        for r in results:
            print(f"  {r['table']}: {r['rows']} rows, {r['columns']} columns")


if __name__ == "__main__":
    main()
