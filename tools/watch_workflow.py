"""Poll CVAT, resume export/evaluation, and stop cleanly using a STOP file."""
# Theo dõi split, đợi khóa Final, dùng khóa OS chống chạy trùng và xoay log trước lượt xử lý.
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from annotabench.automation import atomic_json
from annotabench.references import evaluated_status, split_writer, SplitBusy

# Chuyển log vượt ngưỡng sang bản .1 trước lượt ghi tiếp theo, ngưỡng mặc định 2 MiB.
def rotate_log(path, max_bytes=2 * 1024 * 1024):
    path = Path(path)
    if path.is_file() and path.stat().st_size > max_bytes:
        path.replace(path.with_suffix(path.suffix + ".1"))


# Đọc tham số CLI và thực hiện các bước của công cụ, giữ nguyên thông báo và mã thoát.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["pilot", "final"], default="pilot")
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()
    os.chdir(ROOT)
    folder = ROOT / "artifacts/automation" / args.split
    folder.mkdir(parents=True, exist_ok=True)
    # OS releases this lock when the process exits, including crashes.
    # Khóa hệ điều hành tự giải phóng khi tiến trình thoát, kể cả khi lỗi; mỗi split chỉ có một watcher.
    lock = (folder / ".watch.lock").open("a+b")
    if lock.seek(0, 2) == 0:
        lock.write(b"0")
        lock.flush()
    lock.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise SystemExit("A watcher already owns this split")
    stop = folder / "STOP"
    # Tôn trọng STOP, Final chờ final-lock và dừng sau khi đánh giá thành công.
    while not stop.exists() and not evaluated_status(folder):
        if args.split == "final" and not (ROOT / "artifacts/automation/final-lock.json").is_file():
            try:
                with split_writer(folder):
                    if not evaluated_status(folder) and not (folder.parent / "final-lock.json").exists():
                        atomic_json(folder / "status.json", dict(split="final", status="waiting_for_pilot_lock"))
            except SplitBusy:
                time.sleep(5)
                continue
            atomic_json(folder / "watcher.json", dict(pid=os.getpid(), last_check=datetime.now(timezone.utc).isoformat(), waiting="pilot_lock"))
            time.sleep(5)
            continue
        rotate_log(folder / "watch.log")
        with (folder / "watch.log").open("a", encoding="utf-8") as log:
            log.write("\n" + datetime.now(timezone.utc).isoformat() + "\n")
            log.flush()
            result = subprocess.run([sys.executable, "-B", "-m", "annotabench.automation", "--split", args.split, "--step", "all"],
                                    stdout=log, stderr=subprocess.STDOUT)
        atomic_json(folder / "watcher.json", dict(pid=os.getpid(), last_check=datetime.now(timezone.utc).isoformat(),
                    returncode=result.returncode, stop_file=str(stop)))
        status_file = folder / "status.json"
        if result.returncode == 0 and status_file.exists() and json.loads(status_file.read_text())["status"] == "evaluated":
            break
        for _ in range(max(5, args.interval)):
            if stop.exists():
                break
            time.sleep(1)
    atomic_json(folder / "watcher.json", dict(pid=os.getpid(), stopped=True, stopped_at=datetime.now(timezone.utc).isoformat()))


if __name__ == "__main__":
    main()
