"""Build an inference-only ZIP without reference labels or human submissions."""
import argparse
import json
import zipfile
from pathlib import Path

from annotabench.data import file_hash, read_json, validate

parser = argparse.ArgumentParser()
parser.add_argument("--reference", required=True)
parser.add_argument("--images", required=True)
parser.add_argument("--output", default="artifacts/cloud_bundle.zip")
args = parser.parse_args()
reference = validate(read_json(args.reference))
root = Path(__file__).resolve().parents[1]
Path(args.output).parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(args.output,"w",zipfile.ZIP_DEFLATED) as archive:
    manifest = dict(images=reference["images"],categories=reference["categories"],annotations=[])
    archive.writestr("manifest.json",json.dumps(manifest))
    archive.write(root/"pyproject.toml","project/pyproject.toml")
    for source in (root/"src").rglob("*"):
        if source.is_file() and "__pycache__" not in source.parts:
            archive.write(source, "project/"+source.relative_to(root).as_posix())
    for image in reference["images"]:
        path = Path(args.images)/image["file_name"]
        if image.get("sha256") and file_hash(path) != image["sha256"]:
            raise ValueError("Image checksum mismatch")
        archive.write(path,"images/"+image["file_name"])
print(args.output)
