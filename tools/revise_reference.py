"""Register a reference revision without changing CVAT tasks or submissions."""
# Đăng ký revision nhãn cùng manifest/taxonomy, giữ task và bài người; không ký audit thay người phụ trách.
import argparse
from pathlib import Path
from annotabench.data import read_json, validate
from annotabench.references import manifest_hash, revise_reference, require_editable_reference, split_writer
from annotabench.automation import migrate_state, task_plan

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--split", choices=["pilot", "final"], required=True)
parser.add_argument("--candidate", required=True)
parser.add_argument("--reviewer", required=True)
parser.add_argument("--notes", required=True)
args = parser.parse_args()
folder = Path("artifacts/automation") / args.split
with split_writer(folder):
    require_editable_reference(folder)
    current = Path(f"artifacts/data/{args.split}.reference.json")
    old, new = validate(read_json(current)), validate(read_json(args.candidate))
    # Thay ảnh hoặc taxonomy cần thí nghiệm mới, không được xử lý như sửa nhãn cùng phiên.
    if manifest_hash(old) != manifest_hash(new):
        raise SystemExit("Image/taxonomy changes require a new experiment")
    state_path = folder / "state.json"
    # Đối chiếu binding hiện có trước revision để bảo toàn task và bài người.
    if state_path.exists():
        state = read_json(state_path)
        assignments = "assignments.json" if args.split == "final" else "pilot.assignments.json"
        plan = task_plan(old, read_json(Path("artifacts/data") / assignments), args.split)
        migrate_state(state, old, read_json(folder / "ai_prelabel.json"), plan, state["binding"]["server"], state_path)
    print(revise_reference(current, args.candidate, folder, args.reviewer, args.notes))
