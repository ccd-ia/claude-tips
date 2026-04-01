#!/usr/bin/env python3
"""
Migrate an early-stage project from Pydantic + Parquet to PostgreSQL-first.

This script:
1. Scans the project for Pydantic models and extracts schema information
2. Scans for Parquet/CSV/Excel source files
3. Sets up raw/clean/lineage schemas
4. Loads source data to raw.* (all text)
5. Generates a suggested clean schema based on Pydantic models
6. Generates contract definitions from Pydantic validators
7. Produces a migration report

Usage:
    python3 migrate_to_pg_first.py \
        --project-dir /path/to/project \
        --database-url "$DATABASE_URL" \
        --dry-run              # first run: shows what it would do
    
    python3 migrate_to_pg_first.py \
        --project-dir /path/to/project \
        --database-url "$DATABASE_URL" \
        --execute              # second run: actually does it
"""

import argparse
import ast
import json
import os
import re
from pathlib import Path


def find_pydantic_models(project_dir: str) -> list[dict]:
    """Scan Python files for Pydantic model definitions."""
    models = []
    for py_file in Path(project_dir).rglob("*.py"):
        try:
            with open(py_file, "r") as f:
                content = f.read()
        except (UnicodeDecodeError, PermissionError):
            continue

        # Quick check: does this file use Pydantic?
        if "BaseModel" not in content and "pydantic" not in content:
            continue

        # Extract class definitions that inherit from BaseModel
        try:
            tree = ast.parse(content)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue

            # Check if it inherits from BaseModel
            bases = [
                getattr(b, "id", None)
                or getattr(getattr(b, "attr", None), "__str__", lambda: "")()
                for b in node.bases
            ]
            if "BaseModel" not in bases:
                continue

            model = {
                "name": node.name,
                "file": str(py_file),
                "fields": [],
                "validators": [],
            }

            for item in node.body:
                # Annotated assignments (field: type = ...)
                if isinstance(item, ast.AnnAssign) and item.target:
                    field_name = getattr(item.target, "id", None)
                    if field_name and not field_name.startswith("_"):
                        field_info = {
                            "name": field_name,
                            "annotation": (
                                ast.dump(item.annotation) if item.annotation else None
                            ),
                            "has_default": item.value is not None,
                            "line": item.lineno,
                        }

                        # Try to extract type string
                        if item.annotation:
                            try:
                                field_info["type_str"] = ast.unparse(item.annotation)
                            except AttributeError:
                                pass

                        # Try to extract Field() arguments
                        if item.value and isinstance(item.value, ast.Call):
                            func_name = getattr(item.value.func, "id", "")
                            if func_name == "Field":
                                for kw in item.value.keywords:
                                    try:
                                        field_info[kw.arg] = ast.literal_eval(kw.value)
                                    except (ValueError, TypeError):
                                        field_info[kw.arg] = (
                                            ast.unparse(kw.value)
                                            if hasattr(ast, "unparse")
                                            else "..."
                                        )

                        model["fields"].append(field_info)

                # Validator methods
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for dec in item.decorator_list:
                        dec_name = getattr(dec, "id", None) or getattr(
                            getattr(dec, "func", None), "id", None
                        )
                        if dec_name in (
                            "validator",
                            "field_validator",
                            "model_validator",
                        ):
                            model["validators"].append(
                                {
                                    "name": item.name,
                                    "decorator": dec_name,
                                    "line": item.lineno,
                                }
                            )

            if model["fields"]:
                models.append(model)

    return models


def find_data_files(project_dir: str) -> dict:
    """Scan for data files: Parquet, CSV, Excel, JSON."""
    files = {
        "parquet": [],
        "csv": [],
        "excel": [],
        "json": [],
        "geojson": [],
        "shapefile": [],
    }

    extensions = {
        ".parquet": "parquet",
        ".csv": "csv",
        ".tsv": "csv",
        ".xlsx": "excel",
        ".xls": "excel",
        ".json": "json",
        ".jsonl": "json",
        ".geojson": "geojson",
        ".shp": "shapefile",
    }

    skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", ".tox"}

    for root, dirs, filenames in os.walk(project_dir):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fname in filenames:
            ext = Path(fname).suffix.lower()
            if ext in extensions:
                fpath = Path(root) / fname
                fsize = fpath.stat().st_size
                files[extensions[ext]].append(
                    {
                        "path": str(fpath),
                        "name": fname,
                        "size_bytes": fsize,
                        "size_human": _human_size(fsize),
                    }
                )

    return files


def _human_size(nbytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if nbytes < 1024:
            return f"{nbytes:.1f} {unit}"
        nbytes /= 1024
    return f"{nbytes:.1f} TB"


def pydantic_type_to_pg(type_str: str) -> str:
    """Map Pydantic type annotation to PostgreSQL type."""
    if type_str is None:
        return "text"

    type_str = type_str.strip()

    # Remove Optional wrapper
    if type_str.startswith("Optional["):
        type_str = type_str[9:-1]
    if type_str.endswith("| None") or type_str.endswith("| none"):
        type_str = type_str.rsplit("|", 1)[0].strip()

    mapping = {
        "str": "text",
        "int": "integer",
        "float": "numeric",
        "bool": "boolean",
        "datetime": "timestamptz",
        "date": "date",
        "time": "time",
        "Decimal": "numeric",
        "UUID": "uuid",
        "dict": "jsonb",
        "Dict": "jsonb",
        "list": "jsonb",
        "List": "jsonb",
        "Any": "jsonb",
    }

    for py_type, pg_type in mapping.items():
        if type_str == py_type or type_str.startswith(f"{py_type}["):
            return pg_type

    if "Literal[" in type_str:
        return "text"

    return "text"


def generate_clean_ddl(model: dict) -> str:
    """Generate CREATE TABLE DDL from a Pydantic model."""
    table_name = re.sub(r"(?<!^)(?=[A-Z])", "_", model["name"]).lower()
    lines = [f"create table clean.{table_name} ("]

    for i, field in enumerate(model["fields"]):
        pg_type = pydantic_type_to_pg(field.get("type_str"))
        nullable = field.get("has_default", False)
        not_null = "" if nullable else " not null"
        comma = "," if i < len(model["fields"]) - 1 else ""
        col_name = field["name"]
        lines.append(f"    {col_name:<30} {pg_type}{not_null}{comma}")

    lines.append(");")
    return "\n".join(lines)


def generate_contracts(model: dict) -> list[str]:
    """Generate contract SQL from Pydantic model fields."""
    table_name = re.sub(r"(?<!^)(?=[A-Z])", "_", model["name"]).lower()
    contracts = []

    for field in model["fields"]:
        col = field["name"]

        # Not null for required fields
        if not field.get("has_default", False):
            contracts.append(
                f"select contracts.add_contract('clean.{table_name}', '{col}', "
                f"'not_null', '{{}}', '{col} is required');"
            )

        # Numeric type validation
        type_str = field.get("type_str", "")
        if type_str in ("int", "float", "Decimal"):
            contracts.append(
                f"select contracts.add_contract('clean.{table_name}', '{col}', "
                f"'numeric', '{{}}', '{col} must be numeric');"
            )

        # Date type validation
        if type_str in ("datetime", "date"):
            contracts.append(
                f"select contracts.add_contract('clean.{table_name}', '{col}', "
                f"'date_format', '{{}}', '{col} must be a valid date');"
            )

        # Range constraints from Field(ge=, le=, gt=, lt=)
        range_params = {}
        if "ge" in field:
            range_params["min"] = field["ge"]
        if "gt" in field:
            range_params["min"] = field["gt"]
        if "le" in field:
            range_params["max"] = field["le"]
        if "lt" in field:
            range_params["max"] = field["lt"]
        if range_params:
            contracts.append(
                f"select contracts.add_contract('clean.{table_name}', '{col}', "
                f"'range', '{json.dumps(range_params)}', "
                f"'{col} must be in range {range_params}');"
            )

        # Regex from Field(regex=) or Field(pattern=)
        for regex_key in ("regex", "pattern"):
            if regex_key in field:
                pattern = field[regex_key].replace("'", "''")
                contracts.append(
                    f"select contracts.add_contract('clean.{table_name}', '{col}', "
                    f"'regex', '{{\"pattern\": \"{pattern}\"}}', "
                    f"'{col} must match pattern');"
                )

        # Literal types → allowed_values
        if type_str and "Literal[" in type_str:
            match = re.findall(r"'([^']+)'", type_str)
            if match:
                values = json.dumps(match)
                contracts.append(
                    f"select contracts.add_contract('clean.{table_name}', '{col}', "
                    f"'allowed_values', '{{\"values\": {values}}}', "
                    f"'{col} must be one of {match}');"
                )

        # Length constraints
        if "min_length" in field:
            min_len = field["min_length"]
            contracts.append(
                f"select contracts.add_contract('clean.{table_name}', '{col}', "
                f"'min_length', '{{\"min\": {min_len}}}', "
                f"'{col} minimum length {min_len}');"
            )
        if "max_length" in field:
            max_len = field["max_length"]
            contracts.append(
                f"select contracts.add_contract('clean.{table_name}', '{col}', "
                f"'max_length', '{{\"max\": {max_len}}}', "
                f"'{col} maximum length {max_len}');"
            )

    return contracts


def generate_report(models: list[dict], data_files: dict, project_dir: str) -> str:
    """Generate a human-readable migration report."""
    lines = []
    lines.append("=" * 70)
    lines.append("MIGRATION REPORT: Pydantic + Parquet → PostgreSQL-First")
    lines.append(f"Project: {project_dir}")
    lines.append("=" * 70)

    # Pydantic models found
    lines.append(f"\n## Pydantic Models Found: {len(models)}\n")
    for m in models:
        lines.append(f"  {m['name']} ({len(m['fields'])} fields) — {m['file']}")
        for f in m["fields"]:
            type_str = f.get("type_str", "?")
            pg_type = pydantic_type_to_pg(type_str)
            lines.append(f"    {f['name']:<30} {type_str:<20} → {pg_type}")
        if m["validators"]:
            lines.append(
                f"    ⚠ {len(m['validators'])} custom validators (review manually)"
            )
        lines.append("")

    # Data files found
    lines.append("\n## Data Files Found\n")
    total_size = 0
    for category, files in data_files.items():
        if files:
            lines.append(f"  {category}:")
            for f in files:
                lines.append(f"    {f['name']:<40} {f['size_human']:>10}")
                total_size += f["size_bytes"]
    lines.append(f"\n  Total data: {_human_size(total_size)}")

    # Generated SQL
    lines.append("\n## Generated Clean Schema DDL\n")
    for m in models:
        lines.append(generate_clean_ddl(m))
        lines.append("")

    # Generated contracts
    lines.append("\n## Generated Contracts (from Pydantic validators)\n")
    for m in models:
        contracts = generate_contracts(m)
        if contracts:
            lines.append(f"-- Contracts for {m['name']}")
            for c in contracts:
                lines.append(c)
            lines.append("")

    # Custom validators that need manual review
    manual_review = [m for m in models if m["validators"]]
    if manual_review:
        lines.append("\n## ⚠ Custom Validators Requiring Manual Review\n")
        lines.append("These Pydantic @validator/@field_validator methods contain")
        lines.append("custom logic that cannot be automatically converted.\n")
        for m in manual_review:
            for v in m["validators"]:
                lines.append(f"  {m['file']}:{v['line']}  {m['name']}.{v['name']}()")

    # Migration steps
    lines.append("\n## Migration Steps\n")
    lines.append("1. Review this report and adjust generated SQL as needed")
    lines.append("2. Run: psql $DATABASE_URL -f setup_schemas.sql")
    lines.append("3. Load source files to raw.* :")
    for category, files in data_files.items():
        for f in files:
            if category == "parquet":
                lines.append(
                    f"   python3 ingest_file.py --file '{f['path']}' --database-url $DATABASE_URL"
                )
            elif category in ("csv", "excel", "json", "geojson"):
                lines.append(
                    f"   python3 ingest_file.py --file '{f['path']}' --database-url $DATABASE_URL"
                )
    lines.append(
        "4. Profile: python3 profile_table.py --all-raw --database-url $DATABASE_URL"
    )
    lines.append("5. Create clean tables using generated DDL (adjust types as needed)")
    lines.append("6. Populate clean from raw with SQL casts")
    lines.append("7. Register contracts using generated SQL")
    lines.append("8. Archive Pydantic models to archive/ directory")
    lines.append("9. Archive Parquet files to NAS cold storage")
    lines.append("10. Update project CLAUDE.md (remove migration directive)")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Migrate early-stage project from Pydantic+Parquet to PostgreSQL-first"
    )
    parser.add_argument(
        "--project-dir", required=True, help="Root directory of the project"
    )
    parser.add_argument(
        "--database-url", help="PostgreSQL connection URL (required for --execute)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Scan and report only, no changes"
    )
    parser.add_argument("--execute", action="store_true", help="Execute the migration")
    parser.add_argument(
        "--output", default=None, help="Write report to file (default: stdout)"
    )

    args = parser.parse_args()

    if not args.dry_run and not args.execute:
        args.dry_run = True
        print("No --dry-run or --execute specified. Defaulting to --dry-run.\n")

    # Scan project
    print("Scanning for Pydantic models...")
    models = find_pydantic_models(args.project_dir)
    print(f"  Found {len(models)} models\n")

    print("Scanning for data files...")
    data_files = find_data_files(args.project_dir)
    total_files = sum(len(v) for v in data_files.values())
    print(f"  Found {total_files} data files\n")

    # Generate report
    report = generate_report(models, data_files, args.project_dir)

    if args.output:
        with open(args.output, "w") as f:
            f.write(report)
        print(f"Report written to {args.output}")
    else:
        print(report)

    # Write generated SQL files
    if args.dry_run:
        sql_dir = Path(args.project_dir) / "migration_preview"
        sql_dir.mkdir(exist_ok=True)

        # Clean DDL
        with open(sql_dir / "clean_schema.sql", "w") as f:
            f.write("-- Generated clean schema DDL from Pydantic models\n")
            f.write("-- Review and adjust before executing\n\n")
            for m in models:
                f.write(generate_clean_ddl(m))
                f.write("\n\n")

        # Contracts
        with open(sql_dir / "contracts.sql", "w") as f:
            f.write("-- Generated contracts from Pydantic validators\n")
            f.write("-- Review and adjust before executing\n\n")
            for m in models:
                contracts = generate_contracts(m)
                if contracts:
                    f.write(f"-- Contracts for {m['name']}\n")
                    for c in contracts:
                        f.write(c + "\n")
                    f.write("\n")

        print(f"\nPreview SQL files written to {sql_dir}/")
        print("Review them, then run with --execute to apply.")

    elif args.execute:
        if not args.database_url:
            print("ERROR: --database-url required for --execute")
            return

        print("\nExecuting migration...")
        # Import and use the ingestion infrastructure
        import subprocess

        # Step 1: Setup schemas
        skills_dir = Path(__file__).parent
        setup_sql = skills_dir / "setup_schemas.sql"
        if setup_sql.exists():
            print("  Creating schemas...")
            subprocess.run(
                ["psql", args.database_url, "-f", str(setup_sql)], check=True
            )
        else:
            print(f"  WARNING: {setup_sql} not found. Run setup_schemas.sql manually.")

        # Step 2: Load data files
        ingest_script = skills_dir / "ingest_file.py"
        for category, files in data_files.items():
            for f in files:
                print(f"  Loading {f['name']}...")
                subprocess.run(
                    [
                        "python3",
                        str(ingest_script),
                        "--file",
                        f["path"],
                        "--database-url",
                        args.database_url,
                    ],
                    check=True,
                )

        # Step 3: Profile
        profile_script = skills_dir / "profile_table.py"
        print("  Profiling raw tables...")
        subprocess.run(
            [
                "python3",
                str(profile_script),
                "--all-raw",
                "--database-url",
                args.database_url,
            ],
            check=True,
        )

        print("\n  Migration phase 1 complete.")
        print("  Next steps:")
        print("    1. Review migration_preview/clean_schema.sql")
        print("    2. Create clean tables and populate from raw")
        print("    3. Review migration_preview/contracts.sql")
        print("    4. Move Pydantic files to archive/")
        print("    5. Move Parquet files to NAS")


if __name__ == "__main__":
    main()
