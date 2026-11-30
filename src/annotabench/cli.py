"""Điểm vào dòng lệnh cho chuẩn bị dữ liệu, trao đổi CVAT và đánh giá benchmark."""
import argparse
import zipfile
from pathlib import Path

from .data import WORKFLOWS, import_coco, read_json, validate, write_json
from .pipeline import assignments, evaluate_prelabel, evaluate_run, infer, prepare, prepare_kitti, read_timings, timing_breakdown


# Khai báo và điều phối tám subcommand; kiểm tra dữ liệu tại ranh giới nhập/xuất.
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
    command.add_argument("--van-policy", choices=["exclude", "car", "truck"], default="exclude")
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
        import json
        Path(args.output).parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(args.output,"w",zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("annotations/instances_default.json",json.dumps(data))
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


if __name__ == "__main__":
    main()
