---
name: data-management
description: 'Conventions for data organization, cleaning, and pipeline structure across research projects. Use this skill whenever creating, modifying, or reviewing data processing scripts, when the user mentions data cleaning, merging datasets, constructing variables, sample restrictions, handling missing data, working with panel data, or organizing project files. Also use when writing code that reads from data/raw/ or writes to data/processed/ or data/clean/.'
---

# Data Management Conventions

How data flows through projects in this folder. Every project should be reproducible end-to-end from raw data to final tables/figures.

## Directory Structure

```
data/
├── raw/            # Untouched source files. NEVER modify after initial download.
│   └── README.md   # Document each file: source URL, download date, description.
├── processed/      # Intermediate files (cleaned, reshaped, but not analysis-ready)
├── clean/          # Analysis-ready datasets
├── temp/           # Throwaway intermediate files (gitignored)
└── codebook/       # Variable descriptions, value labels
```

## Naming Conventions

- Files: `snake_case`, descriptive. `inegi_census_2020_municipal.csv` not `data2.csv`.
- Variables: `snake_case` in Python/R. Stata allows this too — avoid abbreviations only you understand.
- Date variables: ISO 8601 format (`YYYY-MM-DD`). Store as date types, not strings.
- ID variables: always named `{entity}_id` (e.g., `muni_id`, `user_id`, `article_id`). Must be unique within the unit of observation.

## Cleaning Scripts

Every cleaning script should:

1. **State its input and output at the top** in a docstring or comment:
   ```python
   """
   Input:  data/raw/inegi_census_2020.csv
   Output: data/processed/census_municipal_2020.parquet
   Unit:   municipality (N = 2,469)
   """
   ```

2. **Log observation counts** at every major step (load, filter, merge, dedup):
   ```python
   print(f"Loaded: {len(df):,} rows")
   df = df.dropna(subset=["muni_id"])
   print(
       f"After dropping missing muni_id: {len(df):,} rows ({original - len(df):,} dropped)"
   )
   ```

3. **Never silently drop observations.** Every sample restriction must be intentional and logged.

4. **Assert expected properties** after critical operations:
   ```python
   assert df["muni_id"].is_unique, "Duplicate municipality IDs after merge"
   assert df["year"].between(2000, 2024).all(), "Year out of expected range"
   ```

## Merges

- Always specify the merge type explicitly (`how="left"`, `how="inner"`, `1:1`, `m:1`).
- Always check merge diagnostics:
  ```python
  merged = df1.merge(df2, on="muni_id", how="left", indicator=True, validate="1:1")
  print(merged["_merge"].value_counts())
  ```
  In Stata: `merge 1:1 muni_id using ..., assert(match)` or at minimum check `_merge`.
- Document how unmatched observations are handled and why.

## File Formats

- **Intermediate/processed data**: `.parquet` (Python) or `.rds` (R). These preserve types, are fast, and compress well.
- **Final analysis data**: `.parquet` or `.csv`. If CSV, include a codebook documenting every variable.
- **Stata interop**: `.dta` (Stata 14+ format). Use `pyreadstat` or `haven` for reading in Python/R.
- **Avoid** `.xlsx` for data storage — it corrupts leading zeros, mangles dates, and has row limits.

## Panel Data Specifics

- Always define and enforce the panel structure: `entity_id × time_period`.
- Check for balance: is the panel balanced? If not, document the pattern of missingness.
- Variable types:
  - Time-invariant: should be constant within entity. Assert this.
  - Time-varying: check for implausible jumps (a municipality's population tripling in one year is probably a merge error).
- Lag/lead variables: explicitly construct with `shift()` (pandas) or `L.`/`F.` (Stata). Watch for gaps in the time dimension.

## Missing Data

- **Document**: how much is missing, for which variables, and whether it's plausibly random.
- **Never fill/impute silently.** If you impute, use a separate script, flag imputed values, and test robustness to excluding them.
- For regression samples: report the final N and compare summary statistics between the regression sample and the full dataset to check for selection.

## Reproducibility Checklist

Before considering a pipeline "done":
- [ ] Can you delete everything in `data/processed/`, `data/clean/`, and `output/` and regenerate it all by running the scripts in order?
- [ ] Are all file paths relative (no `/Users/fer/...` or `C:\...`)?
- [ ] Is there a `requirements.txt` or `environment.yml`?
- [ ] Are random seeds set for any stochastic steps?
- [ ] Is every data source documented with its provenance in `data/raw/README.md`?
