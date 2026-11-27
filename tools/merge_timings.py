import argparse
import csv
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("inputs",nargs="+")
parser.add_argument("--output",required=True)
args = parser.parse_args()
rows = []
ids = set()
for path in args.inputs:
    with Path(path).open(encoding="utf-8-sig",newline="") as source:
        for row in csv.DictReader(source):
            if row["session_id"] in ids:
                raise ValueError("Duplicate session_id")
            ids.add(row["session_id"])
            rows.append(row)
fields = ["session_id","annotator","workflow","block","active_seconds","wall_seconds"]
Path(args.output).parent.mkdir(parents=True,exist_ok=True)
with Path(args.output).open("w",encoding="utf-8",newline="") as target:
    writer = csv.DictWriter(target,fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
