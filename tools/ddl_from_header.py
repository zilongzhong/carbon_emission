"""Write a raw-table script from a CSV header: every column as text, plus row_no.

    python tools\\ddl_from_header.py data\\file.csv raw.table sql\\NN_raw_table.sql

The script drops and recreates the table and loads the file with \\copy.
row_no is an identity column filled during the load, so row_no + 1 is the
line in the CSV (line 1 is the header).
"""
import csv
import sys

src, table, out = sys.argv[1:4]
with open(src, newline="", encoding="utf-8-sig") as f:
    header = next(csv.reader(f))

names = []
for i, col in enumerate(header, start=1):
    name = col.strip().lower() or f"col_{i}"
    names.append(name if name not in names else f"{name}_{i}")

body = ",\n    ".join(f'"{n}" text' for n in names)
cols = ", ".join(f'"{n}"' for n in names)
path = src.replace("\\", "/")
with open(out, "w", encoding="utf-8") as f:
    f.write(f"DROP TABLE IF EXISTS {table} CASCADE;\nCREATE TABLE {table} (\n    {body},\n"
            f"    row_no bigint GENERATED ALWAYS AS IDENTITY\n);\n"
            f"\\copy {table} ({cols}) FROM '{path}' WITH (FORMAT csv, HEADER true)\n")
print(f"{table}: {len(names)} columns written to {out}")
