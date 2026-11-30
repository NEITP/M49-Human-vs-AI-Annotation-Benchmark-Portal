"""Create M49 worker accounts and assign only M49 task/job ownership.
Cấp tài khoản worker và gán task/job dự án, bảo vệ tệp xác thực cục bộ và không in mật khẩu.
"""
import json
from pathlib import Path
import secrets
import os
import subprocess
import uuid
from annotabench.automation import CVAT, atomic_json
from annotabench.data import read_json

root = Path("artifacts/automation")


# Hạn chế quyền file xác thực; Windows đặt ACL cho file tạm trước khi ghi và thay đích.
def save_credentials(path, data):
    if os.name != "nt":
        atomic_json(path, data)
        path.chmod(0o600)
        return
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    temporary.touch(exist_ok=False)
    principal = os.environ["USERDOMAIN"] + "\\" + os.environ["USERNAME"]
    subprocess.run(["icacls", str(temporary), "/inheritance:r", "/grant:r", principal + ":(F)"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    temporary.write_text(json.dumps(data), encoding="utf-8")
    temporary.replace(path)

# Yêu cầu phiên quản trị đã có; không tiếp quản tài khoản ngoài bản ghi cấp phát.
operator = CVAT("http://localhost:8080", root / ".cvat-session.json")
admin = operator.request("GET", "/api/users/self")
if not admin.get("is_superuser"):
    raise SystemExit("An existing CVAT administrator session is required")
private = root / ".team-credentials.json"
secrets_file = read_json(private) if private.exists() else {"accounts": {}}
existing = {u["username"]: u for u in operator.list("/api/users?page_size=100")}
# Ánh xạ vai trò nghiên cứu với ID; từ chối tài khoản đổi ID hoặc có đặc quyền.
enrollment = {admin["username"]: dict(id=admin["id"], role="A5")}
for role in ["A1", "A2", "A3", "A4"]:
    username = "m49_" + role.lower()
    saved = secrets_file["accounts"].get(username)
    if username in existing and not saved:
        raise SystemExit("Account name already exists outside this provisioning record: " + username)
    if not saved:
        saved = dict(password=secrets.token_urlsafe(24), role=role)
        secrets_file["accounts"][username] = saved
        save_credentials(private, secrets_file)
    if username not in existing:
        anonymous = CVAT(operator.url)
        anonymous.headers = {"Accept": "application/vnd.cvat+json"}
        anonymous.request("POST", "/api/auth/register", dict(username=username,email=username+"@m49.invalid",password1=saved["password"],password2=saved["password"]))
        existing = {u["username"]: u for u in operator.list("/api/users?page_size=100")}
    user = existing[username]
    if saved.get("id") and saved["id"] != user["id"]:
        raise SystemExit("Account ID changed; inspect before continuing")
    saved["id"] = user["id"]
    save_credentials(private, secrets_file)
    if user.get("is_superuser") or user.get("is_staff"):
        raise SystemExit("Refusing to modify elevated account " + username)
    operator.request("PATCH", f"/api/users/{user['id']}", dict(groups=["worker"]))
    enrollment[username] = dict(id=user["id"], role=role)
atomic_json(root / "access.json", dict(users=enrollment))
# Chỉ gán sở hữu các task/job đã ghi trong state của từng split.
for split in ["pilot", "final"]:
    path = root / split / "state.json"
    if not path.exists():
        continue
    for task in read_json(path)["tasks"].values():
        user = enrollment["m49_" + task["annotator"].lower()]
        operator.request("PATCH", f"/api/tasks/{task['id']}", dict(assignee_id=user["id"]))
        for job in operator.list(f"/api/jobs?task_id={task['id']}&page_size=100"):
            operator.request("PATCH", f"/api/jobs/{job['id']}", dict(assignee=user["id"]))
print("Provisioned 4 worker accounts; existing operator is A5. Credentials kept locally; not printed.")
