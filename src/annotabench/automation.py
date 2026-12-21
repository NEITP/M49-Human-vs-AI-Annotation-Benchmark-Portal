"""Resumable CVAT orchestration; human submissions and audit remain explicit.

Điều phối CVAT có thể tiếp tục; bài người làm và audit luôn cần xác nhận tường minh.
"""
import argparse
import csv
from datetime import datetime, timezone
import io
import json
import math
import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path

from .data import CLASSES, digest, file_hash, import_coco, read_json, validate, write_json
from .references import manifest_hash, archive_reference, current_audit, evaluated_status, split_writer


# Ghi tệp tạm rồi thay thế để người đọc không thấy JSON mới ghi dở.
def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
        write_json(temporary, value)
        for attempt in range(6):
            try:
                temporary.replace(path)
                break
            except PermissionError:
                # Windows may briefly hold a destination during another replace/read.
                if os.name != "nt" or attempt == 5:
                    raise
                time.sleep(.01 * (attempt + 1))
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


# REST client kiểm tra origin nhằm bảo vệ credential khi gửi yêu cầu.
class CVATRequestError(RuntimeError):
    def __init__(self, status_code, message):
        self.status_code = status_code
        super().__init__(message)


class CVAT:
    # Nạp xác thực; credential từ tệp phải khớp origin cấu hình.
    def __init__(self, url, credentials=None):
        self.url = url.rstrip("/")
        self.headers = {"Accept": "application/vnd.cvat+json"}
        if os.environ.get("CVAT_TOKEN"):
            self.headers["Authorization"] = "Token " + os.environ["CVAT_TOKEN"]
        elif credentials and Path(credentials).is_file():
            auth = read_json(credentials)
            if auth.get("origin", self.url) != self.url:
                raise ValueError("Credential origin does not match CVAT URL")
            self.headers.update(auth["headers"])

    # Gửi JSON/multipart; kiểm tra tiền tố origin trước khi gắn header xác thực.
    def request(self, method, path, data=None, files=None, raw=False):
        if self.url == "http://host.docker.internal:8080" and path.startswith("http://localhost:8080/"):
            path = path[len("http://localhost:8080"):]
        url = path if path.startswith(self.url + "/") else self.url + path
        if not url.startswith(self.url + "/"):
            raise ValueError("Refusing to send CVAT credentials to another origin")
        headers = dict(self.headers)
        # Default CVAT Traefik matches Host=localhost even across a Docker bridge.
        if self.url == "http://host.docker.internal:8080":
            headers["Host"] = "localhost:8080"
        body = None
        if files:
            boundary = "m49-" + uuid.uuid4().hex
            parts = []
            for key, value in (data or {}).items():
                parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n').encode())
            for index, path in enumerate(files):
                path = Path(path)
                parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="client_files[{index}]"; filename="{path.name}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode() + path.read_bytes() + b"\r\n")
            body = b"".join(parts) + f"--{boundary}--\r\n".encode()
            headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
        elif data is not None:
            body = json.dumps(data, allow_nan=False).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                content = response.read()
        except urllib.error.HTTPError as error:
            message = error.read().decode(errors="replace")[:1000]
            raise CVATRequestError(error.code, f"CVAT {method} {path}: HTTP {error.code}: {message}") from None
        return content if raw else (json.loads(content) if content else {})

    # Gom các trang CVAT, hỗ trợ cả endpoint trả danh sách trực tiếp.
    def list(self, path):
        result = []
        while path:
            page = self.request("GET", path)
            if isinstance(page, list):
                return result + page
            result.extend(page["results"])
            path = page.get("next")
        return result

    # Chờ tác vụ nền hoàn tất; báo lỗi/timeout tường minh trước khi tiếp tục.
    def wait(self, request_id, timeout=600):
        until = time.monotonic() + timeout
        path = "/api/requests/" + urllib.parse.quote(request_id, safe="")
        while time.monotonic() < until:
            result = self.request("GET", path)
            if result["status"] == "finished":
                return result
            if result["status"] in ("failed", "canceled"):
                raise RuntimeError("CVAT background request failed: " + result.get("message", ""))
            time.sleep(2)
        raise TimeoutError("CVAT request still running; rerun to resume")


def _assigned_event(row, assignee):
    """Prefer stable CVAT IDs. Never count anonymous or unassigned events."""
    if isinstance(assignee, str):
        assignee = {"username": assignee}
    if not isinstance(assignee, dict) or not assignee:
        return False
    uid = str(row.get("user_id") or "").strip()
    if uid and assignee.get("id") is not None:
        return uid == str(assignee["id"])
    name = row.get("user_name") or row.get("username")
    return bool(name and name == assignee.get("username"))


def parse_cvat_events_csv(csv_text, task_id, job_ranges, idle_cutoff_sec=60.0):
    """Estimate active time between events without attributing long idle gaps."""
    if (isinstance(idle_cutoff_sec, bool) or not isinstance(idle_cutoff_sec, (int, float))
            or not math.isfinite(idle_cutoff_sec) or idle_cutoff_sec <= 0):
        raise ValueError("idle_cutoff_sec must be finite and positive")
    events = {}
    for row in csv.DictReader(io.StringIO(csv_text)):
        if str(row.get("task_id") or "") != str(task_id):
            continue
        try:
            jid = int(row.get("job_id") or "")
            if jid not in job_ranges or not _assigned_event(row, job_ranges[jid][2]):
                continue
            timestamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError, KeyError):
            continue
        events.setdefault(jid, []).append((timestamp, row))
    per_job_sec = {jid: 0.0 for jid in job_ranges}
    per_job_wall = {jid: 0.0 for jid in job_ranges}
    per_frame_sec = {}
    idle_gaps_skipped = 0
    for jid, records in events.items():
        records.sort(key=lambda item: item[0])
        if len(records) >= 2:
            per_job_wall[jid] = max(0.0, (records[-1][0] - records[0][0]).total_seconds())
        start, stop, _ = job_ranges[jid]
        cur_frame = start
        for index, (timestamp, row) in enumerate(records):
            if row.get("scope") == "change:frame":
                try:
                    target = json.loads(row.get("payload") or "{}")["to"]
                    if isinstance(target, int) and not isinstance(target, bool) and start <= target <= stop:
                        cur_frame = target
                except (ValueError, TypeError, KeyError):
                    pass
            if index + 1 == len(records):
                continue
            delta = (records[index + 1][0] - timestamp).total_seconds()
            if 0 < delta <= idle_cutoff_sec:
                per_job_sec[jid] += delta
                per_frame_sec[cur_frame] = per_frame_sec.get(cur_frame, 0.0) + delta
            elif delta > idle_cutoff_sec:
                idle_gaps_skipped += 1
    total_sec = round(sum(per_job_sec.values()), 2)
    wall_sec = max(total_sec, round(sum(per_job_wall.values()), 2))
    return dict(total_sec=total_sec,
                wall_sec=wall_sec,
                per_job_sec={k: round(v, 2) for k, v in per_job_sec.items()},
                per_frame_sec={k: round(v, 2) for k, v in per_frame_sec.items()},
                idle_gaps_skipped=idle_gaps_skipped, idle_cutoff_sec=float(idle_cutoff_sec))


def fetch_cvat_telemetry(client, task_id, idle_cutoff_sec=60.0, expected_user_id=None):
    jobs = client.list(f"/api/jobs?task_id={task_id}&page_size=100")
    job_ranges = {int(j["id"]): (int(j["start_frame"]), int(j["stop_frame"]),
                  j.get("assignee")) for j in jobs}
    if expected_user_id is not None and any(
        (owner or {}).get("id") != expected_user_id for _, _, owner in job_ranges.values()
    ):
        raise ValueError("Job assignee differs from the enrolled annotator")
    job_states = {int(j["id"]): str(j.get("state", "new")) for j in jobs}
    response = client.request("POST", f"/api/events/export?task_id={task_id}")
    if not response.get("rq_id"):
        raise RuntimeError("CVAT events/export is unsupported or returned no request id")
    ready = client.wait(response["rq_id"])
    if not ready.get("result_url"):
        raise RuntimeError("CVAT events export returned no result_url")
    raw = client.request("GET", ready["result_url"], raw=True)
    csv_text = raw.decode("utf-8-sig")
    fields = csv.DictReader(io.StringIO(csv_text)).fieldnames or []
    if not {"user_id", "user_name", "username"}.intersection(fields):
        raise RuntimeError("CVAT event export lacks user identity; existing timings preserved")
    result = parse_cvat_events_csv(csv_text, task_id, job_ranges, idle_cutoff_sec)
    return dict(result, job_states=job_states)


def sync_cvat_telemetry(client, split_folder, idle_cutoff_sec=60.0):
    folder = Path(split_folder)
    state_path = folder / "state.json"
    if not state_path.is_file() or not (tasks := read_json(state_path).get("tasks")):
        raise ValueError("Split tasks not synchronized yet")
    status_path = folder / "status.json"
    if status_path.is_file() and read_json(status_path).get("status") == "evaluated":
        raise ValueError("Timing is locked after split evaluation; existing timings preserved")
    blocks = []
    timing_rows = []
    from .access import members, enrollment_configured
    enrolled = {u["role"]: u["id"] for u in members().values()}
    for task in tasks.values():
        expected = enrolled.get(task.get("annotator"))
        if enrollment_configured() and expected is None:
            raise ValueError("No enrolled annotator for telemetry")
        telem = fetch_cvat_telemetry(client, task["id"], idle_cutoff_sec, expected)
        block = task["block"]
        active_sec = round(float(telem["total_sec"]), 2)
        wall_sec = max(active_sec, round(float(telem.get("wall_sec", active_sec)), 2))
        job_states = {str(jid): state for jid, state in sorted(telem["job_states"].items())}
        if not job_states:
            job_status = "unknown"
        elif len(job_states) == 1:
            job_status = next(iter(job_states.values()))
        else:
            job_status = ", ".join(f"#{jid}:{state}" for jid, state in sorted(telem["job_states"].items()))
        all_completed = bool(job_states) and all(st == "completed" for st in job_states.values())
        recorded = bool(all_completed and active_sec > 0 and task.get("annotator") and task.get("workflow") and block
                        and all(seconds > 0 for seconds in telem.get("per_job_sec", {}).values()))
        blocks.append(dict(
            block=block, annotator=task.get("annotator"), workflow=task.get("workflow"),
            task_id=task["id"], clickhouse_seconds=active_sec, wall_seconds=wall_sec,
            job_status=job_status, job_states=job_states,
            idle_gaps_skipped=telem["idle_gaps_skipped"],
            recorded_to_timings=recorded,
        ))
        if recorded:
            timing_rows.append(dict(
                session_id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"cvat:{task['id']}:{block}")),
                annotator=task["annotator"], workflow=task["workflow"], block=block,
                active_seconds=active_sec, wall_seconds=wall_sec,
            ))
    if timing_rows or (folder / "timings.csv").exists():
        timing_rows.sort(key=lambda r: (r["annotator"], r["workflow"], r["block"]))
        fields = ["session_id", "annotator", "workflow", "block", "active_seconds", "wall_seconds"]
        tmp_csv = folder / "timings.csv.tmp"
        with tmp_csv.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=fields)
            writer.writeheader()
            writer.writerows(timing_rows)
        tmp_csv.replace(folder / "timings.csv")
    result = dict(
        synced_at=datetime.now(timezone.utc).isoformat(),
        idle_cutoff_sec=float(idle_cutoff_sec),
        synced_tasks=len(blocks),
        recorded_blocks=len(timing_rows),
        timing_source="cvat_clickhouse",
        event_filter="job_assignee",
        blocks=blocks,
    )
    atomic_json(folder / "telemetry.json", result)
    return result


def task_plan(reference, assignment, split):
    validate(reference)
    rows = assignment["assignments"]
    expected = {im["id"]: im for im in reference["images"]}
    if len(rows) != len(expected) or {r["image_id"] for r in rows} != set(expected):
        raise ValueError("Assignments must contain each reference image exactly once")
    for row in rows:
        if row["manual"] == row["ai_assisted"] or row["file_name"] != expected[row["image_id"]]["file_name"]:
            raise ValueError("Invalid assignment or repeated annotator on the same image")
    signature = digest(dict(manifest=manifest_hash(reference), assignment=assignment))[:10]
    plan = []
    for workflow in ("manual", "ai_assisted"):
        for annotator in sorted({r[workflow] for r in rows}):
            chosen = [expected[r["image_id"]] for r in rows if r[workflow] == annotator]
            plan.append(dict(key=f"{workflow}_{annotator}", name=f"M49-{split}-{signature}-{workflow}-{annotator}",
                             workflow=workflow, annotator=annotator, images=chosen,
                             block=f"{split}_{annotator}_{workflow}"))
    return plan


# Dùng tên ảnh/thứ tự frame thực tế của CVAT để tránh gán bbox sang ảnh khác.
def cvat_shapes(prediction, frames, labels, images):
    """Use CVAT's actual filenames/frame order, never the upload order."""
    by_id = {im["id"]: im for im in images}
    frame_ids = {f["name"]: i for i, f in enumerate(frames)}
    if set(frame_ids) != {im["file_name"] for im in images}:
        raise ValueError("CVAT filenames do not match planned images")
    label_ids = {label["name"]: label["id"] for label in labels}
    if set(label_ids) != set(CLASSES):
        raise ValueError("CVAT taxonomy must match exactly five benchmark classes")
    shapes = []
    for annotation in prediction["annotations"]:
        image = by_id.get(annotation["image_id"])
        if image is None:
            continue
        x, y, w, h = annotation["bbox"]
        shapes.append(dict(type="rectangle", frame=frame_ids[image["file_name"]],
                           label_id=label_ids[CLASSES[annotation["category_id"] - 1]],
                           points=[x, y, x + w, y + h], occluded=False,
                           outside=False, z_order=0, rotation=0, source="auto", attributes=[]))
    return shapes


# Tiếp tục task đã lưu; chỉ seed assisted trống và chưa làm, không ghi đè nhãn người.
def synchronize(client, reference, prediction, plan, state_path, image_root):
    from .access import members, enrollment_configured
    enrollment = members()
    if enrollment_configured():
        for spec in plan:
            if len([u for u in enrollment.values() if u["role"] == spec["annotator"]]) != 1:
                raise ValueError("Missing or ambiguous account mapping for " + spec["annotator"])
    state = read_json(state_path) if Path(state_path).exists() else dict(tasks={})
    binding = experiment_binding(reference, prediction, plan, client.url)
    state = migrate_state(state, reference, prediction, plan, client.url, state_path)
    if state.get("binding", binding) != binding:
        raise ValueError("Manifest/assignment/prelabel/server changed; preserve existing experiment")
    state["binding"] = binding
    existing = client.list("/api/tasks?page_size=100&search=" + urllib.parse.quote("M49-"))
    for spec in plan:
        spec = dict(spec, name=state["tasks"].get(spec["key"], {}).get("name", spec["name"]))
        matches = [task for task in existing if task["name"] == spec["name"]]
        if len(matches) > 1:
            raise ValueError("Ambiguous task name: " + spec["name"])
        saved = state["tasks"].setdefault(spec["key"], {})
        matches_role = [user["id"] for user in enrollment.values() if user["role"] == spec["annotator"]]
        if members() and not matches_role:
            raise ValueError("Missing account mapping for " + spec["annotator"])
        if len(matches_role) > 1:
            raise ValueError("Ambiguous account mapping for " + spec["annotator"])
        assignee = matches_role[0] if matches_role else None
        if saved.get("id"):
            task = client.request("GET", f"/api/tasks/{saved['id']}")
            if task["name"] != spec["name"]:
                raise ValueError("Saved CVAT task was renamed; inspect before resuming")
        elif matches:
            task = matches[0]
        else:
            payload = dict(name=spec["name"], labels=[dict(name=name, type="rectangle", attributes=[]) for name in CLASSES], segment_size=100)
            if assignee is not None:
                payload["assignee_id"] = assignee
            task = client.request("POST", "/api/tasks", payload)
            print("Created task", task["id"], spec["name"], flush=True)
        saved["id"] = task["id"]
        saved["name"] = spec["name"]
        atomic_json(state_path, state)
        task_id = task["id"]
        if saved.get("upload_request") and not task.get("size"):
            client.wait(saved["upload_request"])
            task = client.request("GET", f"/api/tasks/{task_id}")
        if not task.get("size"):
            result = client.request("POST", f"/api/tasks/{task_id}/data/",
                dict(image_quality=100, sorting_method="lexicographical", use_cache="false"),
                files=[Path(image_root) / im["file_name"] for im in spec["images"]])
            saved["upload_request"] = result["rq_id"]
            atomic_json(state_path, state)
            client.wait(result["rq_id"])
        saved.pop("upload_request", None)
        if assignee is not None:
            if (task.get("assignee") or {}).get("id") != assignee:
                client.request("PATCH", f"/api/tasks/{task_id}", dict(assignee_id=assignee))
            for job in client.list(f"/api/jobs?task_id={task_id}&page_size=100"):
                if (job.get("assignee") or {}).get("id") != assignee:
                    client.request("PATCH", f"/api/jobs/{job['id']}", dict(assignee=assignee))
        atomic_json(state_path, state)
        meta = client.request("GET", f"/api/tasks/{task_id}/data/meta")
        labels = client.list(f"/api/labels?task_id={task_id}&page_size=100")
        desired = cvat_shapes(prediction, meta["frames"], labels, spec["images"])
        current = client.request("GET", f"/api/tasks/{task_id}/annotations/")
        if spec["workflow"] == "ai_assisted" and not saved.get("seeded"):
            if current.get("shapes") or current.get("tracks") or current.get("tags"):
                raise ValueError(f"Task {task_id} already contains annotations; refusing to overwrite. Inspect initial snapshot recovery manually.")
            jobs = client.list(f"/api/jobs?task_id={task_id}&page_size=100")
            if any(job.get("state") != "new" for job in jobs):
                raise ValueError(f"Task {task_id} was already opened for work; refusing to seed")
            client.request("PUT", f"/api/tasks/{task_id}/annotations/", dict(version=current.get("version", 0), shapes=desired, tags=[], tracks=[]))
            saved["seeded"] = True
            saved["initial_prelabel_sha256"] = digest(prediction)
            saved["initial_shapes"] = len(desired)
            atomic_json(state_path, state)
            print("Seeded AI boxes", task_id, len(desired), flush=True)
        saved.update(url=f"{client.url}/tasks/{task_id}", block=spec["block"], workflow=spec["workflow"], annotator=spec["annotator"])
        atomic_json(state_path, state)
    return state


# Ràng buộc manifest, assignment, prelabel và server để không trộn hai thí nghiệm.
def experiment_binding(reference, prediction, plan, server):
    assignment = [{k: s[k] for k in ("key", "workflow", "annotator", "images", "block")} for s in plan]
    return dict(manifest_sha256=manifest_hash(reference), assignment_sha256=digest(assignment),
                prelabel=digest(prediction), server=server)


# Chuyển state cũ khi đầu vào gốc khớp; giữ bản sao/tham chiếu cũ để truy vết.
def migrate_state(state, reference, prediction, plan, server, state_path):
    old = state.get("binding", {})
    if "reference" not in old:
        return state
    if old != dict(reference=digest(reference), prelabel=digest(prediction), server=server):
        raise ValueError("Legacy migration requires the original reference/prelabel/server")
    archive_reference(Path(state_path).parent, reference)
    backup = Path(str(state_path) + ".legacy.json")
    if not backup.exists():
        write_json(backup, state)
    for spec in plan:
        if spec["key"] in state["tasks"]:
            parts = spec["name"].split("-", 3)
            state["tasks"][spec["key"]]["name"] = "-".join(parts[:2] + [old["reference"][:10], parts[3]])
    state["binding"] = experiment_binding(reference, prediction, plan, server)
    atomic_json(state_path, state)
    return state


# Chỉ thu job completed; chụp sớm task_snapshots dù còn task chưa xong, chặn sửa sau snapshot.
def collect(client, reference, plan, state, output, prelabel_path=None):
    """Only export completed jobs; no inference is substituted for human work."""
    if prelabel_path is None:
        seed_path = Path(output).parent / "ai_prelabel_seed.json"
        prelabel_path = seed_path if seed_path.exists() else Path(output).parent / "ai_prelabel.json"
    if state.get("binding") and state["binding"] != experiment_binding(reference, read_json(prelabel_path), plan, client.url):
        raise ValueError("Collection experiment binding changed")
    waiting = []
    for spec in plan:
        task_id = state["tasks"][spec["key"]]["id"]
        jobs = client.list(f"/api/jobs?task_id={task_id}&page_size=100")
        if not jobs or any(job["state"] != "completed" for job in jobs):
            waiting.append(dict(task_id=task_id, block=spec["block"], jobs=[dict(id=j["id"], state=j["state"]) for j in jobs]))
        elif not (Path(output) / "collection.json").is_file():
            current = client.request("GET", f"/api/tasks/{task_id}/annotations/")
            snap_hash = digest(current)
            snap_dir = Path(output) / "task_snapshots"
            snapshot_path = snap_dir / f"{spec['key']}.snapshot.json"
            if snapshot_path.is_file():
                if read_json(snapshot_path)["annotation_sha256"] != snap_hash:
                    raise ValueError(f"Completed task {task_id} changed after early snapshot; inspect preserved snapshot before proceeding")
            else:
                atomic_json(snap_dir / f"{spec['key']}.annotations.json", current)
                atomic_json(snapshot_path, dict(task_id=task_id, key=spec["key"], block=spec["block"],
                            workflow=spec["workflow"], annotator=spec["annotator"],
                            annotation_sha256=snap_hash, recorded_at=datetime.now(timezone.utc).isoformat()))
    if waiting:
        return dict(status="waiting_for_human_submissions", waiting=waiting)
    output = Path(output)
    collection_path = output / "collection.json"
    if collection_path.is_file():
        collection = read_json(collection_path)
        if "manifest_sha256" not in collection:
            archived = Path(output).parent / "references" / (collection["reference_sha256"] + ".json")
            if not archived.exists() or digest(read_json(archived)) != collection["reference_sha256"]:
                raise ValueError("Legacy collection requires its archived original reference")
            if manifest_hash(read_json(archived)) != manifest_hash(reference):
                raise ValueError("Collected submissions use a different manifest")
        elif collection["manifest_sha256"] != manifest_hash(reference):
            raise ValueError("Collected submissions use a different manifest")
        for spec in plan:
            task_id = state["tasks"][spec["key"]]["id"]
            current = client.request("GET", f"/api/tasks/{task_id}/annotations/")
            if digest(current) != collection["annotation_snapshots"][spec["key"]]:
                raise ValueError(f"Task {task_id} changed after submission lock; preserve exports and inspect before recollecting")
        for name, expected in collection["file_hashes"].items():
            if file_hash(output / name) != expected:
                raise ValueError("Collected submission artifact changed: " + name)
        return dict(status="human_submissions_collected")
    exports = {name: [] for name in ("manual", "ai_assisted")}
    snapshots = {}
    for spec in plan:
        task_id = state["tasks"][spec["key"]]["id"]
        snapshots[spec["key"]] = digest(client.request("GET", f"/api/tasks/{task_id}/annotations/"))
        result = client.request("POST", f"/api/tasks/{task_id}/dataset/export?format=COCO%201.0&save_images=false")
        ready = client.wait(result["rq_id"])
        if not ready.get("result_url"):
            raise RuntimeError("Completed export has no download URL")
        content = client.request("GET", ready["result_url"], raw=True)
        if digest(client.request("GET", f"/api/tasks/{task_id}/annotations/")) != snapshots[spec["key"]]:
            raise ValueError(f"Task {task_id} was edited during export; retry once annotation is stopped")
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            candidates = [n for n in archive.namelist() if n.endswith(".json") and "/instances_" in n]
            if len(candidates) != 1:
                raise ValueError("Expected one COCO annotations file")
            exported = json.loads(archive.read(candidates[0]))
        expected_names = {im["file_name"] for im in spec["images"]}
        if {im["file_name"] for im in exported["images"]} != expected_names:
            raise ValueError("CVAT export changed filenames or lost images")
        output.mkdir(parents=True, exist_ok=True)
        (output / f"{spec['key']}.zip").write_bytes(content)
        write_json(output / f"{spec['key']}.json", exported)
        exports[spec["workflow"]].append(exported)
    for workflow, records in exports.items():
        write_json(Path(output) / f"{workflow}.json", import_coco(reference, records))
    atomic_json(collection_path, dict(reference_sha256=digest(reference), manifest_sha256=manifest_hash(reference), annotation_snapshots=snapshots,
                file_hashes={p.name: file_hash(p) for p in output.iterdir() if p.suffix in (".json", ".zip") and p.name != "collection.json"}))
    return dict(status="human_submissions_collected")


# Kiểm tra từng phiên trước khi báo chờ timing, không che dữ liệu lỗi bằng trạng thái chờ.
def missing_timing_blocks(path, plan):
    """Validate every collected row before treating incomplete timing as waiting."""
    expected = {(s["annotator"], s["workflow"], s["block"]) for s in plan}
    observed = set()
    seen = set()
    if not Path(path).is_file():
        return sorted(key[2] for key in expected)
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            key = (row["annotator"], row["workflow"], row["block"])
            if key not in expected:
                raise ValueError("Timing session does not match assignment: " + str(key))
            if row["session_id"] in seen:
                raise ValueError("Duplicate session or invalid human workflow")
            seen.add(row["session_id"])
            active, wall = float(row["active_seconds"]), float(row["wall_seconds"])
            if not 0 <= active <= wall < float("inf"):
                raise ValueError("Timing requires 0 <= active_seconds <= wall_seconds")
            if active > 0:
                observed.add(key)
    return sorted(key[2] for key in expected - observed)


# Chỉ tổng hợp khi mọi block dự kiến có active time dương được báo cáo.
def measured_timings(path, plan):
    from .pipeline import read_timings
    expected = {(s["annotator"], s["workflow"], s["block"]) for s in plan}
    observed = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            key = (row["annotator"], row["workflow"], row["block"])
            if key not in expected:
                raise ValueError("Timing session does not match assignment: " + str(key))
            if float(row["active_seconds"]) > 0:
                observed.add(key)
    if observed != expected:
        raise ValueError("Missing measured timing for blocks: " + str(sorted(expected - observed)))
    return read_timings(path)


# Ngưỡng seed tùy chọn phải hữu hạn, dương và conf <= cvat_seed_conf <= 1.
def validate_seed_conf(settings):
    value = settings.get("cvat_seed_conf")
    if value is None:
        return None
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not 0 < value <= 1 or not math.isfinite(value)):
        raise ValueError("cvat_seed_conf must be a finite number in (0,1]")
    if settings.get("conf") is not None and not float(value) >= float(settings["conf"]):
        raise ValueError("cvat_seed_conf must be >= conf")
    return float(value)


# Lọc seed riêng nếu có, giữ bộ dự đoán đầy đủ dùng cho AP.
def seed_prelabel(reference, prediction, settings):
    seed_conf = validate_seed_conf(settings)
    if seed_conf is None:
        return prediction
    from .pipeline import filter_predictions
    return filter_predictions(prediction, reference, seed_conf)


# Chỉ dùng lại snapshot khi hash/cấu hình/checkpoint khớp; không đổi snapshot trong Pilot.
def infer_once(reference, settings, output, image_root, weights):
    validate_seed_conf(settings)
    from .pipeline import infer
    metadata_path = Path(str(output) + ".metadata.json")
    if Path(output).exists() or metadata_path.exists():
        if not (Path(output).exists() and metadata_path.exists()):
            raise ValueError("Incomplete inference output; preserve and inspect before retrying")
        prediction = validate(read_json(output), reference, require_scores=True)
        metadata = read_json(metadata_path)
        expected = dict(conf=settings["conf"], iou=settings["nms_iou"], imgsz=settings["imgsz"], device=settings["device"], seed=settings["seed"])
        if metadata["manifest_sha256"] != digest(reference["images"]) or metadata["predictions_sha256"] != digest(prediction):
            raise ValueError("Cached inference hash mismatch")
        if any(metadata["config"].get(k) != v for k, v in expected.items()) or metadata["model_sha256"] != file_hash(weights):
            raise ValueError("Inference settings/checkpoint changed; create a new experiment")
        return prediction
    infer(reference, image_root, str(weights), str(output),
          **{key: settings[key] for key in ("conf", "nms_iou", "imgsz", "device", "seed")})
    return read_json(output)


# Đối chiếu model/cấu hình khóa; kiểm tra hash mở rộng khi có, tách khỏi revision nhãn.
def verify_final_lock(lock_path, config, reference, assignments_path,
                      benchmark_config_path="configs/benchmark.json", guide_path="docs/annotation-guide.md"):
    """Verify frozen experiment inputs, independently of audited label revisions."""
    validate_seed_conf(config["inference"])
    if not Path(lock_path).is_file():
        raise ValueError("Final requires final-lock.json")
    lock = read_json(lock_path)
    if not str(lock.get("pilot_reviewed_by") or "").strip():
        raise ValueError("Final lock requires pilot_reviewed_by")
    if lock.get("inference") != config["inference"]:
        raise ValueError("Final lock inference settings differ from the pilot approval")
    weights = config.get("weights")
    if not weights or not Path(weights).is_file():
        raise ValueError("Configured model weights file not found")
    if lock.get("checkpoint_sha256") != file_hash(weights):
        raise ValueError("Checkpoint differs from the pilot-approved final lock")
    for key, path, hasher in (
        ("benchmark_config_sha256", benchmark_config_path, lambda p: digest(read_json(p))),
        ("final_assignments_sha256", assignments_path, lambda p: digest(read_json(p))),
        ("annotation_guide_sha256", guide_path, file_hash),
    ):
        if not lock.get(key) or not Path(path).is_file() or hasher(path) != lock[key]:
            raise ValueError(f"Final lock {key} mismatch or file missing")
    if manifest_hash(reference) != lock.get("final_manifest_sha256"):
        raise ValueError("Final lock image manifest mismatch")


# Điều phối các bước; chờ đủ bài người, audit hiện hành và timing thật trước đánh giá.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["pilot", "final"], default="pilot")
    parser.add_argument("--step", choices=["plan", "infer", "sync", "collect", "telemetry", "evaluate", "all"], default="all")
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--config", default="configs/automation.json")
    parser.add_argument("--credentials", default="artifacts/automation/.cvat-session.json")
    args = parser.parse_args()
    root = Path("artifacts/automation") / args.split
    with split_writer(root):
        if status := evaluated_status(root):
            if args.step == "telemetry":
                raise ValueError("Timing is locked after split evaluation; existing timings preserved")
            # Preserve integrity diagnostics without resuming a finished experiment.
            run = Path(status.get("run") or "") / "result.json"
            if run.is_file():
                seed_hash = read_json(run).get("provenance", {}).get("prelabel_seed")
                seed_file = root / "ai_prelabel_seed.json"
                if seed_hash and (not seed_file.is_file() or digest(read_json(seed_file)) != seed_hash):
                    raise ValueError("Seeded prelabel snapshot changed; create a new experiment")
            print(json.dumps(status))
            return
        _run(args, root)


def _run(args, root):
    config = read_json(args.config)
    seed_conf = validate_seed_conf(config.get("inference", {}))
    reference = validate(read_json(f"artifacts/data/{args.split}.reference.json"))
    assignments_path = "artifacts/data/assignments.json" if args.split == "final" else "artifacts/data/pilot.assignments.json"
    plan = task_plan(reference, read_json(assignments_path), args.split)
    root.mkdir(parents=True, exist_ok=True)
    archive_reference(root, reference)
    atomic_json(root / "plan.json", plan)
    status = dict(split=args.split, status="planned", task_count=len(plan))
    if args.step == "plan":
        print(json.dumps(status))
        return
    if args.split == "final":
        verify_final_lock("artifacts/automation/final-lock.json", config, reference, assignments_path)
    weights = Path(config["weights"])
    output = root / "ai_prelabel.json"
    if args.step in ("infer", "all", "sync"):
        if not weights.is_file():
            from ultralytics import YOLO
            weights.parent.mkdir(parents=True, exist_ok=True)
            model = YOLO(weights.name)
            downloaded = Path(weights.name)
            if not downloaded.is_file():
                raise ValueError("Checkpoint download not found")
            downloaded.replace(weights)
            del model
        prediction = infer_once(reference, config["inference"], output, "artifacts/images", weights)
        status.update(status="inference_ready", boxes=len(prediction["annotations"]))
        if args.step == "infer" or not (root / "status.json").exists():
            atomic_json(root / "status.json", status)
    seed_prediction = None
    if seed_conf is not None:
        seed_prediction = seed_prelabel(reference, read_json(output), config["inference"])
        seed_output = root / "ai_prelabel_seed.json"
        if seed_output.exists():
            if digest(read_json(seed_output)) != digest(seed_prediction):
                raise ValueError("Seeded prelabel snapshot changed; create a new experiment")
        else:
            atomic_json(seed_output, seed_prediction)
    if args.step == "infer":
        print(json.dumps(status))
        return
    client = CVAT(args.url, args.credentials)
    user = client.request("GET", "/api/users/self")
    status["cvat_user"] = user["username"]
    state_path = root / "state.json"
    if args.step in ("sync", "all"):
        state = synchronize(client, reference, seed_prediction if seed_prediction is not None else validate(read_json(output), reference, require_scores=True), plan, state_path, "artifacts/images")
        status["status"] = "cvat_tasks_ready"
    else:
        state = read_json(state_path)
        state = migrate_state(state, reference, seed_prediction if seed_prediction is not None else read_json(output), plan, client.url, state_path)
    temporary_worklist = root / "worklist.csv.tmp"
    with temporary_worklist.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=["annotator", "workflow", "block", "url"])
        writer.writeheader()
        for spec in plan:
            saved = state["tasks"][spec["key"]]
            writer.writerow({k: saved[k] for k in writer.fieldnames})
    temporary_worklist.replace(root / "worklist.csv")
    if args.step == "telemetry":
        print(json.dumps(sync_cvat_telemetry(client, root), indent=2))
        return
    if args.step in ("collect", "evaluate", "all"):
        status.update(collect(client, reference, plan, state, root / "submissions"))
    if args.step in ("evaluate", "all") and status["status"] == "human_submissions_collected":
        audit = root / "reference_audit.json"
        timings = root / "timings.csv"
        audit_record = current_audit(root, reference)
        if audit_record is None:
            status.update(status="waiting_for_reference_audit", required=str(audit), reference_sha256=digest(reference))
        else:
            missing = missing_timing_blocks(timings, plan)
            if missing and args.step == "all":
                try:
                    sync_cvat_telemetry(client, root)
                except (RuntimeError, OSError) as error:
                    print(f"CVAT telemetry sync unavailable: {error}", flush=True)
                missing = missing_timing_blocks(timings, plan)
            if missing:
                status.update(status="waiting_for_measured_timings", required=str(timings),
                              missing_blocks=missing)
            else:
                from .pipeline import evaluate_run, timing_breakdown
                evaluation_config = dict(read_json("configs/benchmark.json"), reference_audit_confirmed=True, automation_audit=audit_record)
                if seed_conf is not None:
                    evaluation_config["cvat_seed_conf"] = seed_conf
                predictions = {name: read_json(root / "submissions" / f"{name}.json") for name in ("manual", "ai_assisted")}
                predictions["ai_prelabel"] = read_json(output)
                run = evaluate_run(reference, predictions, "artifacts/runs", evaluation_config,
                                   measured_timings(timings, plan), read_json(str(output) + ".metadata.json"),
                                   timing_details=timing_breakdown(timings),
                                   **({"prelabel_seed": seed_prediction} if seed_prediction is not None else {}))
                status.update(status="evaluated", run=str(run))
    atomic_json(root / "status.json", status)
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
