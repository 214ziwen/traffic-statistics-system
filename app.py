"""SmartFlow：基于 YOLOv8 的智能车流统计与拥堵分析系统（命令行入口）。

用法示例：
    python app.py --config configs/demo_highway.yaml
    python app.py --config configs/demo_highway.yaml --max-frames 120 --no-video
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from src.pipeline import RunConfig, run

ROOT = os.path.dirname(os.path.abspath(__file__))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="SmartFlow 车流统计与拥堵分析")
    p.add_argument("--config", default=os.path.join(ROOT, "configs", "demo_highway.yaml"),
                   help="场景配置文件（计数线、区域、标定）")
    p.add_argument("--source", default=None, help="视频源，覆盖配置文件")
    p.add_argument("--weights", default=None, help="模型权重，覆盖配置文件")
    p.add_argument("--out", default=None, help="输出目录，覆盖配置文件")
    p.add_argument("--conf", type=float, default=None, help="置信度阈值")
    p.add_argument("--imgsz", type=int, default=None, help="推理分辨率")
    p.add_argument("--device", default=None, help="cpu / cuda:0")
    p.add_argument("--max-frames", type=int, default=None, help="最多处理帧数（调试用）")
    p.add_argument("--no-video", action="store_true", help="不写出标注视频，仅统计")
    return p


def main() -> int:
    args = build_parser().parse_args()
    overrides = {
        "source": args.source,
        "weights": args.weights,
        "out_dir": args.out,
        "conf": args.conf,
        "imgsz": args.imgsz,
        "device": args.device,
        "max_frames": args.max_frames,
        "save_video": False if args.no_video else None,
    }
    cfg = RunConfig.from_yaml(args.config, **overrides)
    cfg.source = os.path.join(ROOT, cfg.source) if not os.path.isabs(cfg.source) else cfg.source
    cfg.weights = os.path.join(ROOT, cfg.weights) if not os.path.isabs(cfg.weights) else cfg.weights
    cfg.out_dir = os.path.join(ROOT, cfg.out_dir) if not os.path.isabs(cfg.out_dir) else cfg.out_dir
    if not os.path.exists(cfg.source):
        print(f"[错误] 视频不存在：{cfg.source}\n请先执行 python tools/fetch_demo_assets.py")
        return 1
    if not os.path.exists(cfg.weights):
        print(f"[错误] 权重不存在：{cfg.weights}\n请先执行 python tools/fetch_demo_assets.py")
        return 1

    summary = run(cfg)
    keys = ["总过车数", "分方向计数", "分车型计数", "速度均值km_h", "速度P85km_h",
            "拥堵指数均值", "主导拥堵等级", "处理帧率fps", "单帧推理ms"]
    print("\n========== 运行结果摘要 ==========")
    for k in keys:
        print(f"{k:>12} : {summary.get(k)}")
    print(f"{'看板 HTML':>10} : {summary['产物']['看板']}")
    print(json.dumps(summary.get("分方向计数", {}), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
