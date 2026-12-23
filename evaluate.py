"""定量评估：把系统输出的事件表与仿真真值对照，计算计数准确率与测速误差。

用法：
    python tools/evaluate.py --pred output/scene_sim/events.csv \
                             --gt assets/sim_traffic_gt.csv \
                             --out output/scene_sim/eval.json
"""
from __future__ import annotations

import argparse
import json
import os
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

CLASS_CN = {"car": "轿车", "truck": "卡车", "bus": "公交", "motorcycle": "摩托"}


def match_speeds(pred: pd.DataFrame, gt: pd.DataFrame, tol: float = 0.45):
    """按“方向 + 时间就近”配对，返回配对后的速度绝对误差列表。"""
    errors, pairs = [], 0
    gt_groups = defaultdict(list)
    for _, row in gt.iterrows():
        gt_groups[row["direction"]].append(row)
    for _, row in pred.iterrows():
        cands = [g for g in gt_groups.get(row["direction"], []) if abs(g["time_s"] - row["time_s"]) <= tol]
        if not cands:
            continue
        best = min(cands, key=lambda g: abs(g["time_s"] - row["time_s"]))
        errors.append(abs(best["speed_kmh"] - row["speed_kmh"]))
        pairs += 1
    return errors, pairs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    pred = pd.read_csv(args.pred)
    gt = pd.read_csv(args.gt)
    pred_col = "direction" if "direction" in pred.columns else "方向"

    gt_dir = Counter(gt["direction"])
    pr_dir = Counter(pred[pred_col])
    gt_cls = Counter(gt["class"].map(lambda c: CLASS_CN.get(c, c)))
    pr_cls = Counter(pred["cls_name"].map(lambda c: CLASS_CN.get(c, c)))

    n_gt, n_pr = len(gt), len(pred)
    errors, pairs = match_speeds(pred, gt)

    result = {
        "真值车辆数": int(n_gt),
        "系统计数": int(n_pr),
        "计数准确率": round(n_pr / n_gt, 4) if n_gt else 0.0,
        "漏检数": int(max(n_gt - n_pr, 0)),
        "方向计数_真值": dict(gt_dir),
        "方向计数_系统": dict(pr_dir),
        "车型计数_真值": dict(gt_cls),
        "车型计数_系统": dict(pr_cls),
        "测速配对样本数": int(pairs),
        "测速平均绝对误差km_h": round(float(np.mean(errors)), 2) if errors else None,
        "测速中位绝对误差km_h": round(float(np.median(errors)), 2) if errors else None,
        "测速平均相对误差": round(float(np.mean(errors) / gt["speed_kmh"].mean()), 4) if errors else None,
        "真值平均车速km_h": round(float(gt["speed_kmh"].mean()), 2),
        "系统平均车速km_h": round(float(pred["speed_kmh"].mean()), 2),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.out:
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"[ok] 评估结果写入 {args.out}")


if __name__ == "__main__":
    main()
