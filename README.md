# SmartFlow：基于 YOLOv8 的智能车流统计与拥堵分析系统

> 计算机视觉课程设计 · 在 Ultralytics YOLOv8 开源项目基础上完成的功能扩展
> 原项目：https://github.com/ultralytics/ultralytics
> 本仓库：https://github.com/214ziwen/traffic-statistics-system

## 1. 项目简介

原版 `ultralytics` 提供了"检测 + 跟踪"的通用能力，官方示例停留在"把框画出来"。本项目在其
之上实现了一个可直接部署的车流分析应用：**视频输入 → 多目标跟踪 → 双向越线计数 → 车型分类
统计 → 车速估计 → 区域拥堵评估 → 标注视频与统计看板输出**。

核心扩展点（均为原项目示例不具备的功能）：

| 能力 | 说明 |
| --- | --- |
| 双向越线计数 | 支持任意多条自定义计数线，按方向分别累计，轨迹级去重，避免同一辆车重复计数 |
| 车型细分统计 | 基于 COCO 车辆类别（car / truck / bus / motorcycle）分别聚合 |
| 实时车速估计 | 由已知长度的参照线反算比例尺（m/px），结合逐帧位移与帧率估计速度，EMA 平滑抑制抖动 |
| 区域拥堵评估 | 以"区域车辆数/设计容量"与"平均车速/自由流车速"双因子加权得到拥堵指数，输出四级预警 |
| 结构化数据落盘 | 逐次过车事件、逐帧指标、轨迹摘要、汇总 JSON 四类文件，可直接进 Excel / BI |
| 自动统计看板 | 一键生成自包含 HTML 报告（累计流量曲线、每分钟流量、速度分布、车型占比、拥堵时序） |
| 中文可视化 | 基于 PIL 字体渲染中文 HUD、按类别着色的检测框与轨迹拖尾、拥堵等级仪表条 |
| 场景配置化 | 计数线/区域/标定/容量全部写在 YAML 中，坐标按参考分辨率自适应缩放，换场景只改配置 |

## 2. 目录结构

```
vehicle-counting-yolo/
├── app.py                      # 命令行入口
├── requirements.txt
├── configs/
│   ├── sim_traffic.yaml        # 场景 A：仿真六车道车流（含真值）
│   └── scene_overhead_lane.yaml# 场景 B：真实俯视卡口视频
├── src/
│   ├── geometry.py             # 叉积定向、线段相交、多边形判定、比例尺
│   ├── tracks.py               # 轨迹状态表 / 中位数测速 / 生命周期
│   ├── counter.py              # 多线双向越线计数
│   ├── congestion.py           # 区域密度与拥堵指数
│   ├── overlay.py              # OpenCV + PIL 混合绘制层（中文文本）
│   ├── visualizer.py           # HUD、检测框、轨迹、仪表条
│   ├── analytics.py            # 指标汇总、图表、HTML 看板
│   └── pipeline.py             # 主流程编排
├── tools/
│   ├── fetch_demo_assets.py    # 下载权重与演示视频
│   ├── make_sim_video.py       # 生成仿真车流视频与真值标注
│   ├── evaluate.py             # 与真值对照，计算计数准确率/测速误差
│   └── make_report.py          # 由运行结果生成 Word 实验报告
├── docs/                       # 实验报告
├── weights/                    # yolov8n.pt
├── assets/                     # 演示视频、仿真视频、真值表
└── output/                     # 运行产物（标注视频、CSV、图表、HTML）
```

## 3. 环境配置

```powershell
# Python 3.10
pip install -r requirements.txt
python tools/fetch_demo_assets.py   # 下载 yolov8n.pt 与演示视频
```

本机实测环境：Windows 10、Python 3.10.9、torch 2.14.1 (CPU)、ultralytics 8.4.253、OpenCV 5.0.0。

## 4. 运行

```powershell
# 场景 A：仿真六车道车流（完整流程：检测 + 跟踪 + 计数 + 测速 + 拥堵 + 报表）
python tools/make_sim_video.py                        # 首次运行生成仿真视频与真值
python app.py --config configs/sim_traffic.yaml

# 场景 B：真实俯视卡口视频
python app.py --config configs/scene_overhead_lane.yaml

# 快速验证（只处理前 120 帧、不写视频）
python app.py --config configs/sim_traffic.yaml --max-frames 120 --no-video

# 与真值对照，评估精度
python tools/evaluate.py --pred output/scene_sim/events.csv `
       --gt assets/sim_traffic_gt.csv --out output/scene_sim/eval.json

# 由运行结果生成 Word 实验报告
python tools/make_report.py
```

## 5. 输出产物

| 文件 | 内容 |
| --- | --- |
| `output/annotated.mp4` | 标注视频（检测框、ID、车型、速度、轨迹、计数线、HUD、拥堵仪表） |
| `output/events.csv` | 逐次越线事件（帧号、时间、轨迹 ID、车型、计数线、方向、速度） |
| `output/frame_metrics.csv` | 逐帧区域车辆数、密度、平均车速、拥堵指数与等级 |
| `output/tracks.csv` | 轨迹级摘要（存活帧数、平均速度、越线记录） |
| `output/summary.json` | 汇总指标 |
| `output/report.html` | 自包含统计看板（含全部图表） |
| `output/screenshots/*.jpg` | 关键时刻截图 |

## 6. 配置说明

`configs/sim_traffic.yaml` 关键字段：

```yaml
ref_size: [1280, 720]      # 坐标基准分辨率，实际分辨率不同则自动等比缩放
region: [[x, y], ...]      # 拥堵评估区域多边形
lines:                     # 计数线，p1→p2 有向，左右两侧分别对应两个方向
  - name: L1
    p1: [x1, y1]
    p2: [x2, y2]
    dir_from_pos: 驶入
    dir_from_neg: 驶出
calibration:               # 已知真实长度的参照线，用于反算 m/px
  p1: [x1, y1]
  p2: [x2, y2]
  length_m: 24.0
capacity: 12               # 区域设计容量（辆）
free_flow_kmh: 70          # 自由流车速
```

## 7. 算法要点

1. **跟踪**：采用 Ultralytics 内置 ByteTrack（`bytetrack.yaml`），卡尔曼滤波 + 匈牙利匹配，
   保证同一目标的 ID 稳定，是计数去重的基础。
2. **越线判定**：对轨迹相邻两帧中心点做有向叉积，符号变化说明跨越直线；再用线段严格相交
   判定避免"擦线抖动"误计；每条轨迹对每条计数线只记一次。
3. **测速**：`v = Δpx · (m/px) · fps · 3.6`，其中 `m/px` 由参照线真实长度反算；对最近 5 次
   瞬时速度取中位数（抑制跟踪框抖动），并过滤静止车辆。
4. **拥堵指数**：`I = 0.6 · min(n/capacity, 1.5) + 0.4 · (1 − min(v_avg/v_free, 1))`，
   映射为 `畅通 / 缓行 / 拥挤 / 严重拥堵` 四级。

## 8. 结果示例

场景 A（仿真 40 s / 1000 帧，真值 104 辆）：

| 指标 | 结果 |
| --- | --- |
| 系统计数 / 真值 | 94 / 104（准确率 90.4%） |
| 分方向 | 下行 45（真值 47）、上行 49（真值 57） |
| 测速中位绝对误差 | 0.89 km/h（平均 4.52 km/h，相对误差 9.1%） |
| 拥堵指数 | 均值 0.326，峰值 0.817（区域车辆峰值 13） |
| 处理性能 | 10.82 fps，单帧 46 ms（纯 CPU，1280×720） |

提高推理尺寸到 960、置信度降到 0.25 后，计数准确率提升至 92.3%，但帧率降到 6.96 fps，
可用于说明精度与实时性的权衡。完整分析见 `docs/实验报告.docx`。

## 9. 参考文献

1. Jocher G., Chaurasia A., Qiu J. *Ultralytics YOLO* (2023). https://github.com/ultralytics/ultralytics
2. Zhang Y. et al. *ByteTrack: Multi-Object Tracking by Associating Every Detection Box*. ECCV 2022.
3. Redmon J. et al. *You Only Look Once: Unified, Real-Time Object Detection*. CVPR 2016.
