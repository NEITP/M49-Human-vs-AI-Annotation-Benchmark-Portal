"""Allowlisted offline delivery packaging with fail-closed secret checks."""
# Đóng gói theo allowlist và quét bí mật trước khi ghi ZIP; đầu vào không an toàn bị từ chối.
import argparse
import hashlib
import json
import re
import tempfile
import zipfile
from pathlib import Path


DIRECTORIES = ("src", "tests", "configs", "docs", "tools", "notebooks", "nuclio-yolo-coco-bdd5", ".github")
FILES = ("pyproject.toml", "Dockerfile", ".dockerignore", ".gitignore", "compose.yaml", "LICENSE", "README.md")
EXCLUDED = {"__pycache__", ".pytest_cache", ".git", ".venv", "artifacts"}
FORBIDDEN = {".cvat-session.json", ".team-credentials.json", "private-access.json", "private_reminders.md", ".env"}
PATTERNS = (
    ("tailnet hostname", r"[a-z0-9-]+\.tail[a-f0-9]+\.ts\.net"),
    ("personal user path", r'''[A-Za-z]:[/\\]Users[/\\][^/\\\s"']+'''),
    ("authorization token", r"Authorization:\s*Token\s+\S+"),
    ("session cookie", r"sessionid=[A-Za-z0-9_-]{8,}"),
    ("CSRF cookie", r"csrftoken=[A-Za-z0-9_-]{8,}"),
    ("private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)


# Chặn tên tệp bí mật và dạng khóa riêng trước khi đọc nội dung.
def _check_name(rel_path):
    for part in Path(rel_path).parts:
        if part.lower() in FORBIDDEN or Path(part).suffix.lower() in (".pem", ".key"):
            raise ValueError(f"Forbidden filename: {rel_path}")


# Quét cả UTF-16 và đường dẫn escape; ngoại lệ fixture chỉ hiệu lực khi hash toàn nguồn khớp.
def scan_forbidden_content(rel_path, content_bytes):
    """Reject actual sensitive literals, including in source; regex syntax is not a literal."""
    _check_name(rel_path)
    # UTF-16 text must be scanned too; binary assets are scanned with ASCII-compatible decoding.
    if content_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = content_bytes.decode("utf-16")
    else:
        text = content_bytes.decode("utf-8", errors="replace")
    # JSON and source files may escape literal backslashes in Windows paths.
    text = text.replace("\\\\", "\\")
    # These two public, synthetic cookie fixtures exercise CVAT proxy isolation.
    # Pin the entire reviewed source: any edit revokes this narrow exception.
    if (str(rel_path).replace("\\", "/").removeprefix("source-tool/m49-benchmark-portal/") == "tests/test_access_hardening.py"
            and hashlib.sha256(content_bytes.replace(b"\r\n", b"\n")).hexdigest() ==
            "dd632f10e16250b61483abe67975c3cff044e6cf4a3200d19583fd4ca693f355"):
        for fixture in ("cvat-only", "cvat-cookie"):
            text = text.replace("sessionid=" + fixture, "synthetic-cookie-fixture")
    for reason, pattern in PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            raise ValueError(f"Forbidden content in {rel_path}: {reason}")


# Chặn symlink tại tệp và thư mục cha để tránh đọc ngoài nguồn dự kiến.
def _no_links(path):
    if path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise ValueError("Symlink sources are not permitted")


# Duyệt thư mục đã chọn, bỏ cây loại trừ và chỉ nhận file thường.
def _walk(path):
    """Walk only selected directories; never recurse into excluded trees."""
    _no_links(path)
    for child in sorted(path.iterdir()):
        if child.name.lower() in EXCLUDED or child.suffix.lower() in (".pyc", ".pyo"):
            continue
        _check_name(child.name)
        _no_links(child)
        if child.is_dir():
            yield from _walk(child)
        elif child.is_file():
            yield child
        else:
            raise ValueError("Non-regular source is not permitted")


# Chọn theo allowlist, quét và giữ đúng byte đã quét trước khi nén; thay output qua ZIP tạm sau thành công.
def build_delivery_zip(workspace, output, include_runs=(), include_files=()):
    root = Path(workspace).resolve()
    output = Path(output).absolute()
    selected = {}

    def add(path, destination):
        _check_name(destination)
        _no_links(path)
        if destination in selected:
            raise ValueError(f"Duplicate archive path: {destination}")
        if path.resolve() == output.resolve():
            raise ValueError("Output overlaps an input")
        selected[destination] = path

    # Keep CI and the sibling Nuclio module at the paths used by the suite.
    portal_layout = root.name == "m49-benchmark-portal" and root.parent.name == "source-tool"
    prefix = "source-tool/m49-benchmark-portal/" if portal_layout else ""
    if portal_layout:
        repo = root.parent.parent
        for relative in (".github/workflows/ci.yml", "source-tool/README.md",
                         "source-tool/nuclio-yolo-coco-bdd5/main.py",
                         "source-tool/nuclio-yolo-coco-bdd5/function.yaml",
                         "source-tool/nuclio-yolo-coco-bdd5/README.md"):
            add(repo / relative, relative)

    for name in DIRECTORIES:
        folder = root / name
        _no_links(folder)
        if folder.is_dir():
            for path in _walk(folder):
                add(path, prefix + path.relative_to(root).as_posix())
    for name in FILES:
        path = root / name
        _no_links(path)
        if path.is_file():
            add(path, prefix + name)
    for entry in include_runs:
        run = Path(entry)
        if not run.is_absolute():
            run = root / run
        _no_links(run)
        if not re.fullmatch(r"[a-fA-F0-9]{64}", run.name):
            raise ValueError("Run directory must be a 64-character hex run_id")
        result_path = run / "result.json"
        _no_links(result_path)
        result_bytes = result_path.read_bytes()
        scan_forbidden_content("result.json", result_bytes)
        if json.loads(result_bytes).get("run_id") != run.name:
            raise ValueError("Run result does not match directory")
        for path in _walk(run):
            if path.suffix.lower() != ".json":
                raise ValueError("Only JSON files are permitted in delivery runs")
            add(path, f"delivery_runs/{run.name}/{path.relative_to(run).as_posix()}")
    for entry in include_files:
        path = Path(entry)
        if not path.is_absolute():
            path = root / path
        _check_name(path.name)
        if path.suffix.lower() not in (".json", ".md", ".txt", ".csv", ".pdf"):
            raise ValueError("Unsupported report format")
        add(path, f"delivery_reports/{path.name}")
    # Scan every byte before creating even the temporary ZIP. Cache scanned bytes so
    # a concurrent edit cannot insert unscanned content between scan and compression.
    contents = {}
    for name, path in sorted(selected.items()):
        data = path.read_bytes()
        scan_forbidden_content(name, data)
        contents[name] = data
    checksums = {name: {"file_sha256": hashlib.sha256(data).hexdigest()} for name, data in contents.items()}
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in contents.items():
                archive.writestr(name, data)
            archive.writestr("SHA256SUMS.json", json.dumps(checksums, sort_keys=True, indent=2))
        temporary.replace(output)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return dict(output=str(output), file_count=len(contents), sha256sums_count=len(checksums))


# Đọc tham số CLI và thực hiện các bước của công cụ, giữ nguyên thông báo và mã thoát.
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--output", required=True)
    parser.add_argument("--include-run", action="append", default=[])
    parser.add_argument("--include-file", action="append", default=[])
    args = parser.parse_args(argv)
    print(json.dumps(build_delivery_zip(args.workspace, args.output, args.include_run, args.include_file)))


if __name__ == "__main__":
    main()
