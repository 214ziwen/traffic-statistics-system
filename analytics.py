"""统计分析与报告生成：指标汇总、图表绘制、单文件 HTML 看板。"""
from __future__ import annotations

import base64
import json
import os
from collections import Counter, defaultdict
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .congestion import FrameMetrics
from .counter import CrossEvent
from .tracks import TrackState

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"

PALETTE = ["#2f80ed", "#f2994a", "#27ae60", "#9b51e0", "#eb5757", "#56ccf2"]
CN_CLASS = {"car": "轿车", "truck": "卡车", "bus": "公交", "motorcycle": "摩托", "bicycle": "自行车"}


class Analytics:
    def __init__(self, out_dir: str):
        self.out_dir = out_dir
        self.chart_dir = os.path.join(out_dir, "charts")
        os.makedirs(self.chart_dir, exist_ok=True)
        self.images: dict[str, str] = {}

    # ---------------- 汇总 ----------------
    def summarize(self, events: list[CrossEvent], metrics: list[FrameMetrics],
                  tracks: list[TrackState], extra: dict) -> dict:
        cls_counter = Counter()
        dir_counter = Counter()
        for e in events:
            cls_counter[CN_CLASS.get(e.cls_name, e.cls_name)] += 1
            dir_counter[f"{e.line}-{e.direction}"] += 1

        speeds = [t.speed_kmh for t in tracks if t.speed_ready and t.speed_kmh > 1]
        idx = [m.index for m in metrics] or [0.0]
        level_counter = Counter(m.level for m in metrics)
        dominant = level_counter.most_common(1)[0][0] if level_counter else "畅通"

        summary = {
            "生成时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "总过车数": len(events),
            "分方向计数": dict(dir_counter),
            "分车型计数": dict(cls_counter),
            "速度均值km_h": round(float(np.mean(speeds)), 2) if speeds else 0.0,
            "速度中位数km_h": round(float(np.median(speeds)), 2) if speeds else 0.0,
            "速度P85km_h": round(float(np.percentile(speeds, 85)), 2) if speeds else 0.0,
            "速度最大值km_h": round(float(np.max(speeds)), 2) if speeds else 0.0,
            "拥堵指数均值": round(float(np.mean(idx)), 4),
            "拥堵指数峰值": round(float(np.max(idx)), 4),
            "主导拥堵等级": dominant,
            "区域车辆峰值": max((m.in_region for m in metrics), default=0),
        }
        summary.update(extra)
        return summary

    # ---------------- 图表 ----------------
    def plot_flow_curve(self, events: list[CrossEvent], fps: float) -> None:
        if not events:
            return
        fig, ax = plt.subplots(figsize=(8.4, 3.6), dpi=150)
        directions = sorted({f"{e.line}-{e.direction}" for e in events})
        for i, key in enumerate(directions):
            times = [e.time_s for e in events if f"{e.line}-{e.direction}" == key]
            times.sort()
            ax.step(times, np.arange(1, len(times) + 1), where="post",
                    label=key, color=PALETTE[i % len(PALETTE)], linewidth=1.8)
        ax.set_xlabel("时间 / s")
        ax.set_ylabel("累计过车数 / 辆")
        ax.set_title("分方向累计车流量曲线")
        ax.grid(alpha=0.3, linestyle="--")
        ax.legend(fontsize=9, frameon=False)
        fig.tight_layout()
        self._save(fig, "flow_curve")

    def plot_class_pie(self, summary: dict) -> None:
        data = summary.get("分车型计数") or {}
        if not data:
            return
        labels = list(data.keys())
        values = list(data.values())
        fig, ax = plt.subplots(figsize=(4.6, 3.8), dpi=150)
        wedges, _, autotexts = ax.pie(
            values, labels=labels, autopct=lambda p: f"{p:.1f}%",
            colors=PALETTE[:len(labels)], startangle=100,
            wedgeprops={"width": 0.55, "edgecolor": "white"})
        for t in autotexts:
            t.set_fontsize(9)
        ax.set_title("过车车型构成")
        fig.tight_layout()
        self._save(fig, "class_pie")

    def plot_speed_hist(self, tracks: list[TrackState]) -> None:
        speeds = [t.speed_kmh for t in tracks if t.speed_ready and t.speed_kmh > 1]
        if len(speeds) < 5:
            return
        fig, ax = plt.subplots(figsize=(8.4, 3.2), dpi=150)
        bins = min(30, max(8, len(speeds) // 4))
        ax.hist(speeds, bins=bins, color=PALETTE[0], alpha=0.85, edgecolor="white")
        ax.axvline(float(np.mean(speeds)), color=PALETTE[4], linestyle="--",
                   label=f"均值 {np.mean(speeds):.1f} km/h")
        ax.axvline(float(np.percentile(speeds, 85)), color=PALETTE[1], linestyle=":",
                   label=f"P85 {np.percentile(speeds, 85):.1f} km/h")
        ax.set_xlabel("估计车速 / (km/h)")
        ax.set_ylabel("轨迹数量")
        ax.set_title("车辆速度分布")
        ax.grid(alpha=0.3, axis="y", linestyle="--")
        ax.legend(fontsize=9, frameon=False)
        fig.tight_layout()
        self._save(fig, "speed_hist")

    def plot_congestion(self, metrics: list[FrameMetrics], fps: float) -> None:
        if not metrics:
            return
        t = np.array([m.time_s for m in metrics])
        idx = np.array([m.index for m in metrics])
        n = np.array([m.in_region for m in metrics])
        fig, ax = plt.subplots(figsize=(8.4, 3.6), dpi=150)
        ax.plot(t, idx, color=PALETTE[0], linewidth=1.6, label="拥堵指数")
        ax.fill_between(t, 0, idx, color=PALETTE[0], alpha=0.18)
        for lo, hi, c in ((0, 0.35, "#e8f5e9"), (0.35, 0.6, "#fff8e1"),
                          (0.6, 0.8, "#ffe0b2"), (0.8, 1.05, "#ffcdd2")):
            ax.axhspan(lo, min(hi, 1.0), color=c, alpha=0.45, zorder=0)
        ax.set_ylim(0, 1.05)
        ax.set_xlabel("时间 / s")
        ax.set_ylabel("拥堵指数")
        ax.set_title("拥堵指数与区域车辆数时序")
        ax.grid(alpha=0.25, linestyle="--")
        ax2 = ax.twinx()
        ax2.plot(t, n, color=PALETTE[1], linewidth=1.2, alpha=0.9, label="区域车辆数")
        ax2.set_ylabel("区域车辆数 / 辆", color=PALETTE[1])
        ax2.tick_params(axis="y", colors=PALETTE[1])
        h1, l1 = ax.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(h1 + h2, l1 + l2, fontsize=9, loc="upper left", frameon=False)
        fig.tight_layout()
        self._save(fig, "congestion")

    def plot_per_minute(self, events: list[CrossEvent]) -> None:
        if not events:
            return
        df = pd.DataFrame([{"minute": int(e.time_s // 60), "n": 1} for e in events])
        agg = df.groupby("minute").sum().reset_index()
        fig, ax = plt.subplots(figsize=(8.4, 3.0), dpi=150)
        ax.bar(agg["minute"], agg["n"], color=PALETTE[2], width=0.55)
        for x, y in zip(agg["minute"], agg["n"]):
            ax.text(x, y + 0.2, str(int(y)), ha="center", fontsize=9)
        ax.set_xlabel("时间 / min")
        ax.set_ylabel("过车数 / 辆")
        ax.set_title("每分钟车流量")
        ax.set_xticks(agg["minute"])
        ax.grid(alpha=0.3, axis="y", linestyle="--")
        fig.tight_layout()
        self._save(fig, "per_minute")

    def _save(self, fig, name: str) -> None:
        path = os.path.join(self.chart_dir, f"{name}.png")
        fig.savefig(path, bbox_inches="tight")
        plt.close(fig)
        with open(path, "rb") as f:
            self.images[name] = base64.b64encode(f.read()).decode()

    # ---------------- 数据文件 ----------------
    def dump_tables(self, events: list[CrossEvent], metrics: list[FrameMetrics],
                    tracks: list[TrackState], summary: dict) -> dict[str, str]:
        paths = {}
        ev_csv = os.path.join(self.out_dir, "events.csv")
        pd.DataFrame([e.__dict__ for e in events]).to_csv(ev_csv, index=False, encoding="utf-8-sig")
        paths["events"] = ev_csv

        mt_csv = os.path.join(self.out_dir, "frame_metrics.csv")
        pd.DataFrame([m.__dict__ for m in metrics]).to_csv(mt_csv, index=False, encoding="utf-8-sig")
        paths["metrics"] = mt_csv

        tr_csv = os.path.join(self.out_dir, "tracks.csv")
        rows = [{
            "track_id": t.track_id, "车型": CN_CLASS.get(t.cls_name, t.cls_name),
            "起始帧": t.first_frame, "结束帧": t.last_frame, "存活帧数": t.dwell_frames,
            "估计车速km/h": round(t.speed_kmh, 1), "越线记录": json.dumps(t.counted, ensure_ascii=False),
        } for t in tracks]
        pd.DataFrame(rows).to_csv(tr_csv, index=False, encoding="utf-8-sig")
        paths["tracks"] = tr_csv

        sm_json = os.path.join(self.out_dir, "summary.json")
        with open(sm_json, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        paths["summary"] = sm_json
        return paths

    # ---------------- HTML 看板 ----------------
    def render_html(self, summary: dict, params: dict, video_name: str) -> str:
        cards = [
            ("总过车数", f'{summary["总过车数"]}', "辆"),
            ("速度均值", f'{summary["速度均值km_h"]}', "km/h"),
            ("拥堵指数均值", f'{summary["拥堵指数均值"]}', ""),
            ("主导等级", f'{summary["主导拥堵等级"]}', ""),
        ]
        card_html = "".join(
            f'<div class="card"><div class="k">{k}</div><div class="v">{v}<span>{u}</span></div></div>'
            for k, v, u in cards)

        dir_rows = "".join(
            f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in summary["分方向计数"].items()) or \
            "<tr><td colspan='2'>无</td></tr>"
        cls_rows = "".join(
            f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in summary["分车型计数"].items()) or \
            "<tr><td colspan='2'>无</td></tr>"
        param_rows = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in params.items())

        figs = [
            ("flow_curve", "分方向累计车流量"),
            ("per_minute", "每分钟车流量"),
            ("congestion", "拥堵指数时序"),
            ("speed_hist", "速度分布"),
            ("class_pie", "车型构成"),
        ]
        fig_html = "".join(
            f'<figure><img src="data:image/png;base64,{self.images[k]}" alt="{t}"><figcaption>{t}</figcaption></figure>'
            for k, t in figs if k in self.images)

        html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>SmartFlow 车流分析报告</title>
<style>
 body{{font-family:"Microsoft YaHei",system-ui,sans-serif;margin:0;background:#f5f7fa;color:#1d2733}}
 .wrap{{max-width:1080px;margin:0 auto;padding:28px 24px 60px}}
 h1{{font-size:26px;margin:0 0 6px}}
 .sub{{color:#6b7a8d;font-size:13px;margin-bottom:22px}}
 .cards{{display:flex;gap:14px;flex-wrap:wrap;margin-bottom:26px}}
 .card{{flex:1 1 180px;background:#fff;border-radius:12px;padding:16px 18px;box-shadow:0 2px 10px rgba(20,40,80,.07)}}
 .card .k{{font-size:13px;color:#6b7a8d}}
 .card .v{{font-size:28px;font-weight:700;color:#1b6ef3;margin-top:6px}}
 .card .v span{{font-size:13px;font-weight:400;color:#8a98a8;margin-left:4px}}
 .grid{{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-bottom:22px}}
 table{{border-collapse:collapse;width:100%;background:#fff;border-radius:10px;overflow:hidden;
        box-shadow:0 2px 10px rgba(20,40,80,.07);font-size:14px}}
 th,td{{padding:9px 14px;text-align:left;border-bottom:1px solid #eef1f5}}
 th{{background:#eef4ff;font-weight:600}}
 h2{{font-size:18px;margin:30px 0 12px;padding-left:10px;border-left:4px solid #1b6ef3}}
 figure{{margin:0 0 18px;background:#fff;border-radius:12px;padding:10px;box-shadow:0 2px 10px rgba(20,40,80,.07)}}
 figure img{{width:100%;display:block;border-radius:6px}}
 figcaption{{font-size:13px;color:#6b7a8d;text-align:center;padding-top:8px}}
 .full{{grid-column:1 / -1}}
 code{{background:#eef1f5;padding:1px 5px;border-radius:4px;font-size:12px}}
</style></head><body><div class="wrap">
<h1>SmartFlow 智能车流统计与拥堵分析报告</h1>
<div class="sub">视频源：{video_name} ｜ 生成时间：{summary["生成时间"]} ｜ 模型：YOLOv8n + ByteTrack</div>
<div class="cards">{card_html}</div>
<div class="grid">
  <div><h2>分方向计数</h2><table><tr><th>方向</th><th>计数</th></tr>{dir_rows}</table></div>
  <div><h2>分车型计数</h2><table><tr><th>车型</th><th>数量</th></tr>{cls_rows}</table></div>
</div>
<h2>运行参数</h2><table><tr><th>参数</th><th>取值</th></tr>{param_rows}</table>
<h2>统计分析图表</h2>{fig_html}
<h2>详细数据</h2>
<p style="font-size:13px;color:#6b7a8d">原始数据见同目录 <code>events.csv</code>（逐次过车事件）、
<code>frame_metrics.csv</code>（逐帧密度与拥堵）、<code>tracks.csv</code>（轨迹级摘要）、
<code>summary.json</code>（汇总指标）。</p>
</div></body></html>"""
        path = os.path.join(self.out_dir, "report.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        return path
