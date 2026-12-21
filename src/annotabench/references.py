"""Immutable reference revisions; image/taxonomy identity stays independent of labels.

Quản lý revision tham chiếu bất biến theo hash, tách danh tính ảnh khỏi nội dung nhãn.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from filelock import FileLock, Timeout

from .data import digest, read_json, validate, write_json


class SplitBusy(ValueError):
    pass


@contextmanager
def split_writer(folder):
    """Serialize Portal, CLI and watcher writes across processes."""
    folder = Path(folder).resolve()
    folder.parent.mkdir(parents=True, exist_ok=True)
    lock = FileLock(folder.parent / f".{folder.name}.write.lock", timeout=0)
    try:
        lock.acquire()
    except Timeout:
        raise SplitBusy("Split is being updated; retry when the current operation finishes") from None
    try:
        yield
    finally:
        lock.release()


def evaluated_status(folder):
    path = Path(folder) / "status.json"
    status = read_json(path) if path.is_file() else {}
    return status if status.get("status") == "evaluated" else None


def require_editable_reference(folder):
    folder = Path(folder)
    if evaluated_status(folder) or (folder.name == "pilot" and (folder.parent / "final-lock.json").exists()):
        raise ValueError("Ground truth is locked after evaluation or Final lock")


# Hash ảnh/metadata/taxonomy độc lập nhãn để sửa nhãn mà giữ nguyên danh tính thí nghiệm.
def manifest_hash(reference):
    return digest(dict(images=reference["images"], categories=reference["categories"]))


# Chỉ nhận audit xác nhận đúng hash revision; hỗ trợ con trỏ cũ nếu còn khớp.
def current_audit(folder, reference):
    """Content-addressed audit is authoritative; support legacy pointer if matching."""
    key = digest(reference)
    for path in (Path(folder) / "references" / f"{key}.audit.json", Path(folder) / "reference_audit.json"):
        if path.is_file():
            audit = read_json(path)
            if audit.get("reference_sha256") == key and audit.get("confirmed") is True and audit.get("reviewer"):
                return audit
    return None


# Lưu theo hash bằng chế độ tạo mới; phát hiện bản lưu bị sửa thay vì ghi đè.
def archive_reference(folder, reference):
    validate(reference)
    key = digest(reference)
    path = Path(folder) / "references" / f"{key}.json"
    if path.exists():
        if digest(read_json(path)) != key:
            raise ValueError("Archived reference was modified")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as stream:
            import json
            json.dump(reference, stream, ensure_ascii=False, indent=2, allow_nan=False)
    return key


# Giữ manifest ảnh/taxonomy; lưu bản cũ và mới, revision mới cần audit lại.
def revise_reference(current_path, candidate_path, folder, reviewer, notes):
    require_editable_reference(folder)
    if not reviewer.strip() or not notes.strip():
        raise ValueError("Reviewer and revision notes required")
    old, new = validate(read_json(current_path)), validate(read_json(candidate_path))
    if manifest_hash(old) != manifest_hash(new):
        raise ValueError("Revision may not change images, metadata or taxonomy")
    parent = archive_reference(folder, old)
    key = archive_reference(folder, new)
    if key == parent:
        raise ValueError("Reference has not changed")
    record = dict(parent_reference_sha256=parent, reference_sha256=key,
                  manifest_sha256=manifest_hash(new), reviewer=reviewer, notes=notes,
                  recorded_at=datetime.now(timezone.utc).isoformat(), audit_confirmed=False)
    record["revision_id"] = uuid4().hex
    log = Path(folder) / "references" / "revisions" / (record["revision_id"] + ".json")
    write_json(log, record)
    temporary = Path(current_path).with_suffix(".revision.tmp")
    write_json(temporary, new)
    temporary.replace(current_path)
    return record
