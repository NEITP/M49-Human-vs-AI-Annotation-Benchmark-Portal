"""Reuse a signed-in local Orca CVAT tab without printing session secrets."""
# Kết nối phiên CVAT cục bộ qua CLI, lọc đúng miền và giữ origin bảo vệ thông tin xác thực.
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from annotabench.automation import CVAT, atomic_json

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--page", required=True, help="Orca browserPageId of the signed-in localhost CVAT tab")
args = parser.parse_args()
command = os.environ.get("ORCA_CLI_COMMAND") or shutil.which("orca-dev" if os.environ.get("ORCA_DEV_REPO_ROOT") else "orca")
if not command:
    raise SystemExit("Orca CLI unavailable")
reply = subprocess.run([command, "cookie", "get", "--page", args.page, "--json"],
                       capture_output=True, text=True, encoding="utf-8", check=True)
result = json.loads(reply.stdout)
if not result.get("ok"):
    raise SystemExit("Could not read the signed-in CVAT browser session")
# Chỉ lấy cookie localhost, không in dữ liệu phiên ra thông báo.
cookies = [c for c in result["result"]["cookies"] if c.get("domain", "").lstrip(".") == "localhost"]
headers = dict(Cookie="; ".join(c["name"] + "=" + c["value"] for c in cookies),
               Origin="http://localhost:8080", Referer="http://localhost:8080/")
csrf = next((c["value"] for c in cookies if c["name"] == "csrftoken"), None)
if csrf:
    headers["X-CSRFToken"] = csrf
client = CVAT("http://localhost:8080")
client.headers.update(headers)
# Kiểm tra danh tính CVAT trước khi lưu phiên cục bộ.
user = client.request("GET", "/api/users/self")
root = Path(__file__).resolve().parents[1]
atomic_json(root / "artifacts/automation/.cvat-session.json", dict(origin=client.url, headers=headers))
print("Connected CVAT user:", user["username"])
