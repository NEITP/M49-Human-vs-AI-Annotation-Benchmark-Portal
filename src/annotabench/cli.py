"""Điểm vào dòng lệnh cho chuẩn bị dữ liệu, trao đổi CVAT và đánh giá benchmark."""
import argparse
import json
import zipfile
from pathlib import Path

from .data import WORKFLOWS, import_coco, read_json, validate, write_json
from .pipeline import assignments, evaluate_prelabel, evaluate_run, infer, prepare, prepare_kitti, read_timings, timing_breakdown


# Khai báo và điều phối mười subcommand; kiểm tra dữ liệu tại ranh giới nhập/xuất.
def main():
    parser = argparse.ArgumentParser(description="AnnotaBench M49 CLI")
    commands = parser.add_subparsers(dest="command", required=True)
    # prepare / prepare-kitti chuyển nguồn sang reference; assign tạo phân công cân bằng.
    command = commands.add_parser("prepare")
    command.add_argument("--labels", required=True)
    command.add_argument("--images", required=True)
    command.add_argument("--output", required=True)
    command.add_argument("--pilot", type=int, default=12)
    command.add_argument("--final", type=int, default=48)
    command.add_argument("--seed", type=int, default=17)
    command = commands.add_parser("prepare-kitti")
    command.add_argument("--labels-dir", required=True)
    command.add_argument("--images", required=True)
    command.add_argument("--output", required=True)
    command.add_argument("--pilot", type=int, default=12)
    command.add_argument("--final", type=int, default=48)
    command.add_argument("--seed", type=int, default=17)
    command.add_argument("--van-policy", choices=["exclude", "car", "heavy_vehicle"], default="exclude")
    command.add_argument("--skip-dontcare-images", action="store_true")
    command = commands.add_parser("assign")
    command.add_argument("--reference", required=True)
    command.add_argument("--output", required=True)
    command = commands.add_parser("infer")
    # infer lưu dự đoán có score và metadata, không tạo bài gán nhãn của người.
    command.add_argument("--reference", required=True)
    command.add_argument("--images", required=True)
    command.add_argument("--weights", required=True)
    command.add_argument("--output", required=True)
    command.add_argument("--device", default="cpu")
    command.add_argument("--conf", type=float, default=0.05)
    command.add_argument("--nms-iou", type=float, default=0.7)
    command.add_argument("--imgsz", type=int, default=640)
    command = commands.add_parser("import-cvat")
    # import-cvat chuẩn hóa COCO đã xuất; export-cvat đóng ZIP theo cấu trúc CVAT nhận.
    command.add_argument("--reference", required=True)
    command.add_argument("--exports", nargs="+", required=True, help="Extracted COCO JSON exports")
    command.add_argument("--output", required=True)
    command.add_argument("--confirm-complete", action="store_true", required=True)
    command = commands.add_parser("export-cvat")
    command.add_argument("--annotations", required=True)
    command.add_argument("--output", required=True)
    command = commands.add_parser("evaluate-prelabel")
    # evaluate-prelabel chỉ chấm AI; evaluate so sánh đủ ba workflow cùng timing nếu được cung cấp.
    command.add_argument("--reference", required=True)
    command.add_argument("--ai-prelabel", required=True)
    command.add_argument("--config", required=True)
    command.add_argument("--output", required=True)
    command.add_argument("--inference-metadata")
    command.add_argument("--seed-conf", type=float)
    command = commands.add_parser("evaluate")
    command.add_argument("--reference", required=True)
    for workflow in WORKFLOWS:
        command.add_argument("--"+workflow.replace("_","-"), required=True)
    command.add_argument("--config", required=True)
    command.add_argument("--timings")
    command.add_argument("--inference-metadata")
    command.add_argument("--prelabel-seed")
    command.add_argument("--output", default="artifacts/runs")
    command = commands.add_parser("downstream-export")
    command.add_argument("--train", required=True)
    command.add_argument("--val", required=True)
    command.add_argument("--images", required=True)
    command.add_argument("--output", required=True)
    command = commands.add_parser("downstream-train")
    for option in ("manual", "ai-prelabel", "ai-assisted", "val", "images", "output"):
        command.add_argument("--" + option, required=True)
    command.add_argument("--weights", default="yolo26n.pt")
    command.add_argument("--epochs", type=int, default=40)
    command.add_argument("--imgsz", type=int, default=640)
    command.add_argument("--seeds", default="17,23,31")
    command.add_argument("--device", default="cpu")
    command = commands.add_parser("verify-run")
    command.add_argument("--run-dir", required=True)
    command = commands.add_parser("report")
    command.add_argument("--run-dir", required=True)
    command.add_argument("--output", required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.labels,args.images,args.output,args.pilot,args.final,args.seed)
    elif args.command == "prepare-kitti":
        prepare_kitti(args.labels_dir, args.images, args.output, args.pilot, args.final,
                      args.seed, args.van_policy, args.skip_dontcare_images)
    elif args.command == "assign":
        assignments(validate(read_json(args.reference)),args.output)
    elif args.command == "infer":
        infer(validate(read_json(args.reference)), args.images,args.weights,args.output,args.conf,args.nms_iou,args.imgsz,args.device)
    elif args.command == "import-cvat":
        reference = validate(read_json(args.reference))
        write_json(args.output,import_coco(reference,[read_json(p) for p in args.exports]))
    elif args.command == "export-cvat":
        data = validate(read_json(args.annotations))
        Path(args.output).parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(args.output,"w",zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("annotations/instances_default.json",json.dumps(data))
    elif args.command == "downstream-export":
        from .downstream import export_yolo_dataset
        print(json.dumps(export_yolo_dataset(read_json(args.train), read_json(args.val), args.images, args.output), indent=2))
    elif args.command == "downstream-train":
        from .downstream import run_downstream_benchmark
        seeds = tuple(int(seed.strip()) for seed in args.seeds.split(",") if seed.strip())
        report = run_downstream_benchmark({"manual": read_json(args.manual), "ai_prelabel": read_json(args.ai_prelabel), "ai_assisted": read_json(args.ai_assisted)}, read_json(args.val), args.images, args.output, args.weights, args.epochs, args.imgsz, seeds, args.device)
        print(json.dumps(report, indent=2))
    elif args.command == "evaluate-prelabel":
        evaluate_prelabel(read_json(args.reference), read_json(args.ai_prelabel), args.output,
            read_json(args.config), read_json(args.inference_metadata) if args.inference_metadata else None,
            args.seed_conf)
        print(args.output)
    elif args.command == "evaluate":
        predictions = {w:read_json(getattr(args,w)) for w in WORKFLOWS}
        output = evaluate_run(read_json(args.reference),predictions,args.output,read_json(args.config),
            read_timings(args.timings) if args.timings else None,
            read_json(args.inference_metadata) if args.inference_metadata else None,
            timing_details=timing_breakdown(args.timings) if args.timings else None,
            prelabel_seed=read_json(args.prelabel_seed) if args.prelabel_seed else None)
        print(output)
    elif args.command == "verify-run":
        from .diagnostics import verify_run_integrity
        report = verify_run_integrity(args.run_dir)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if not report["verified"]:
            raise SystemExit(1)
    elif args.command == "report":
        from .diagnostics import compute_diagnostics, render_run_report_markdown, verify_run_integrity
        run_dir = Path(args.run_dir)
        result = read_json(run_dir / "result.json")
        reference = read_json(run_dir / "reference.json")
        predictions = {wf: read_json(run_dir / f"{wf}.json") for wf in WORKFLOWS}
        md = render_run_report_markdown(result, compute_diagnostics(reference, predictions), verify_run_integrity(run_dir))
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        print(out_path)


if __name__ == "__main__":
    main()
