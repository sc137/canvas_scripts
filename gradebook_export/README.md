`./scripts/get_student_grades.py` saves CSV files in a `YYYY-MM-DD/` folder here. Running it again on the same day replaces the previous files. Use `--output-dir` to choose a different folder or `--parquet` to include Parquet files.

Keep gradebook exports private. Git ignores generated files in this folder.
