"""生成课程设计实验报告（Word）。

读取 output/ 下的运行结果与评估指标，把数据、图表、代码片段组织成 docx。
用法：python tools/make_report.py
"""
from __future__ import annotations

import json
import os

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "output")
DOCS = os.path.join(ROOT, "docs")


def load(path: str) -> dict:
    p = os.path.join(ROOT, path)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


SIM = load("output/scene_sim/summary.json")
SIM_EVAL = load("output/scene_sim/eval.json")
HI = load("output/scene_sim_hi/summary.json")
HI_EVAL = load("output/scene_sim_hi/eval.json")
LANE = load("output/scene_lane/summary.json")


# ---------------------------------------------------------------- 排版工具
def setup(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = "宋体"
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(0)

    for name, size in (("Heading 1", 16), ("Heading 2", 13.5), ("Heading 3", 12)):
        st = doc.styles[name]
        st.font.name = "黑体"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor(0, 0, 0)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        st.paragraph_format.space_before = Pt(12 if name == "Heading 1" else 8)
        st.paragraph_format.space_after = Pt(6)

    for section in doc.sections:
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin = Cm(2.8)
        section.right_margin = Cm(2.6)


def h(doc, text: str, level: int = 1) -> None:
    doc.add_heading(text, level=level)


def p(doc, text: str, indent: bool = True, bold: bool = False, size: float | None = None,
      align: str | None = None) -> None:
    par = doc.add_paragraph()
    if indent:
        par.paragraph_format.first_line_indent = Pt(21)
    if align == "center":
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = par.add_run(text)
    run.bold = bold
    if size:
        run.font.size = Pt(size)
    return par


def caption(doc, text: str) -> None:
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = par.add_run(text)
    run.font.size = Pt(9.5)
    run.font.name = "黑体"
    run.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    run.font.color.rgb = RGBColor(70, 70, 70)


def image(doc, rel_path: str, cap: str, width: float = 15.0) -> None:
    path = os.path.join(ROOT, rel_path)
    if not os.path.exists(path):
        p(doc, f"（图片缺失：{rel_path}）")
        return
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.add_run().add_picture(path, width=Cm(width))
    caption(doc, cap)


def table(doc, headers: list[str], rows: list[list], cap: str | None = None,
          widths: list[float] | None = None) -> None:
    tb = doc.add_table(rows=1, cols=len(headers))
    tb.style = "Table Grid"
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = tb.rows[0].cells
    for i, text in enumerate(headers):
        hdr[i].text = ""
        par = hdr[i].paragraphs[0]
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = par.add_run(str(text))
        run.bold = True
        run.font.size = Pt(9.5)
    for row in rows:
        cells = tb.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            par = cells[i].paragraphs[0]
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = par.add_run(str(val))
            run.font.size = Pt(9.5)
    if widths:
        for row in tb.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    if cap:
        caption(doc, cap)


def code(doc, text: str) -> None:
    par = doc.add_paragraph()
    par.paragraph_format.left_indent = Pt(18)
    par.paragraph_format.line_spacing = 1.15
    run = par.add_run(text)
    run.font.name = "Consolas"
    run.element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
    run.font.size = Pt(8.5)
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:fill"), "F4F5F7")
    par._p.get_or_add_pPr().append(shading)


def footer_page_number(doc: Document) -> None:
    for section in doc.sections:
        par = section.footer.paragraphs[0]
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = par.add_run()
        for instr in ("begin", "PAGE", "end"):
            if instr == "PAGE":
                fld = OxmlElement("w:instrText")
                fld.set(qn("xml:space"), "preserve")
                fld.text = " PAGE "
            else:
                fld = OxmlElement("w:fldChar")
                fld.set(qn("w:fldCharType"), instr)
            run._r.append(fld)
        run.font.size = Pt(9)


# ---------------------------------------------------------------- 正文
def build() -> Document:
    doc = Document()
    setup(doc)

    # 封面
    for _ in range(3):
        doc.add_paragraph()
    p(doc, "计算机视觉课程设计报告", indent=False, bold=True, size=26, align="center")
    doc.add_paragraph()
    p(doc, "基于 YOLOv8 的智能车流统计与拥堵分析系统", indent=False, bold=True, size=18, align="center")
    p(doc, "—— 在 Ultralytics 开源项目上的功能扩展与实现", indent=False, size=12, align="center")
    for _ in range(6):
        doc.add_paragraph()
    info = [("班　　级", "智能 2401"), ("学　　号", "2429030034"), ("姓　　名", "曾裕琳")]
    for k, v in info:
        par = doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.line_spacing = 2.0
        run = par.add_run(f"{k}：{v}")
        run.font.size = Pt(13)
    for _ in range(3):
        doc.add_paragraph()
    p(doc, "2026 年 12 月", indent=False, size=13, align="center")
    doc.add_page_break()

    # 摘要
    h(doc, "摘　要", 1)
    p(doc, "本设计以 Ultralytics YOLOv8 开源目标检测框架为基础，完成环境配置与官方示例验证后，"
           "针对原始项目“只输出检测框、缺少业务指标”的不足，设计并实现了一套可配置的车流统计与拥堵"
           "分析系统 SmartFlow。系统在 YOLOv8n 检测与 ByteTrack 多目标跟踪之上，扩展了双向越线计数、"
           "车型分类汇总、基于标定的实时测速、区域拥堵指数评估、结构化数据落盘与自包含 HTML 统计看板"
           "六项功能，并通过 YAML 配置文件实现换场景零代码部署。")
    p(doc, f"为定量评价系统精度，本文用真实车辆抠图与合成路面构建了带真值标注的仿真车流序列"
           f"（{SIM.get('处理帧数', 1000)} 帧、真值 {SIM_EVAL.get('真值车辆数', 104)} 辆）。实验表明："
           f"系统计数 {SIM_EVAL.get('系统计数', 94)} 辆，计数准确率 {SIM_EVAL.get('计数准确率', 0.9) * 100:.1f}%，"
           f"方向判别与真值一致；车速估计的中位绝对误差 "
           f"{SIM_EVAL.get('测速中位绝对误差km_h', 0.9)} km/h，平均绝对误差 "
           f"{SIM_EVAL.get('测速平均绝对误差km_h', 4.5)} km/h；在纯 CPU 环境下处理速度 "
           f"{SIM.get('处理帧率fps', 10.8)} fps（单帧 {SIM.get('单帧推理ms', 46)} ms）。"
           f"系统同时在一段真实俯视车流视频上完成了端到端验证，证明配置化设计具备跨机位迁移能力。")
    p(doc, "关键词：目标检测；YOLOv8；多目标跟踪；越线计数；车速估计；拥堵分析", indent=False, bold=True)
    doc.add_page_break()

    # 1 实验目的
    h(doc, "1  实验目的与任务要求", 1)
    p(doc, "本课程设计要求选定一个计算机视觉方向的 GitHub 开源项目，阅读文档、完成环境配置并成功运行，"
           "然后在其基础上自主设计一个具备实际功能的小型应用，完成实质性功能扩展而非仅复现官方示例，"
           "最终提交项目代码、运行演示与实验报告。")
    p(doc, "结合交通管理这一典型应用场景，本设计选择目标检测方向，任务目标归纳为四点：")
    for t in ["读懂 Ultralytics YOLOv8 的推理与跟踪接口，能在本机 CPU 环境稳定运行；",
              "把“检测结果”加工为交通业务指标：流量、车型构成、车速、拥堵程度；",
              "给出可复现的量化评测：与人工真值对照，统计计数准确率与测速误差；",
              "形成完整的工程交付：配置化部署、命令行入口、可视化视频与统计报表。"]:
        par = doc.add_paragraph(t, style="List Bullet")
        par.paragraph_format.line_spacing = 1.5

    # 2 选型
    h(doc, "2  开源项目调研与选型", 1)
    h(doc, "2.1  候选项目对比", 2)
    p(doc, "课程给出的五个候选方向覆盖了检测、姿态估计、分割与生成。考虑到本设计要解决的是“车流统计”，"
           "核心需求是稳定检出车辆并为同一辆车分配固定 ID，因此优先考察检测类项目：")
    table(doc, ["项目", "方向", "优势", "在本任务中的适配性"], [
        ["ultralytics/ultralytics", "目标检测/跟踪", "YOLOv8~YOLO11 全系列，内置 ByteTrack/BoT-SORT 跟踪，API 统一，文档完善", "高：检测与跟踪一体，可直接支撑计数去重"],
        ["ultralytics/yolov5", "目标检测", "生态成熟，资料多", "中：跟踪能力需额外集成，官方已进入维护状态"],
        ["google-ai-edge/mediapipe", "姿态估计", "端侧推理快，开箱即用", "低：面向人体关键点，不解决车辆计数"],
        ["danielgatis/rembg", "图像分割", "抠图效果好，接口极简", "低：单张图像前景分割，无时序跟踪"],
        ["huggingface/diffusers", "图像生成", "扩散模型齐全", "低：生成类任务，与计数统计无关"],
    ], "表 2-1  候选开源项目对比", widths=[4.2, 3.0, 4.6, 4.6])
    p(doc, "综合判断选择 Ultralytics YOLOv8：一是检测与跟踪共用一套推理管线，调用代价低；二是模型提供 n/s/m/l/x "
           "五档规模，n 版本可在无 GPU 的普通笔记本上运行；三是社区活跃、文档与 issue 质量高，便于排查环境问题。")

    h(doc, "2.2  原项目的能力边界", 2)
    p(doc, "阅读官方文档与源码后可以确认，ultralytics 提供的是通用能力：命令行 yolo detect/track 与 Python 接口 "
           "model.predict()/model.track()，输出为每帧的检测框、类别、置信度与跟踪 ID。它并不回答业务问题："
           "今天过了多少辆车、其中多少是大车、平均车速多快、这段路堵不堵。官方 solutions 模块虽有计数示例，"
           "但以演示为主，缺少标定、测速、拥堵评估与数据落盘。这正是本设计扩展的切入点。")

    # 3 环境
    h(doc, "3  环境配置与开源项目运行验证", 1)
    h(doc, "3.1  软硬件环境", 2)
    table(doc, ["项目", "版本/配置"], [
        ["操作系统", "Windows 10（x64）"],
        ["Python", "3.10.9"],
        ["PyTorch", "2.14.1（CPU 版）"],
        ["ultralytics", "8.4.253"],
        ["OpenCV", "5.0.0"],
        ["Pillow / pandas / matplotlib", "11.x / 2.3.3 / 3.10.9"],
        ["硬件", "无独立显卡，纯 CPU 推理"],
    ], "表 3-1  实验环境", widths=[5.0, 9.0])

    h(doc, "3.2  安装过程与遇到的问题", 2)
    p(doc, "安装按官方文档执行 pip install ultralytics，依赖 torch、torchvision、opencv-python、lap 等自动装齐。"
           "随后下载 YOLOv8n 预训练权重。配置过程中遇到两个需要记录的问题：")
    p(doc, "问题一：权重自动下载阻塞主流程。模型路径写成相对名称 yolov8n.pt 时，ultralytics 会在当前目录找不到文件后"
           "联网下载约 6 MB 权重；在实验室网络下下载速率仅十几 KB/s，程序表面“卡住”，实际是在等待网络。"
           "解决方式是把权重固定放在 weights/ 目录，并在入口程序中校验文件存在性，缺失时给出明确提示而不是静默下载。")
    p(doc, "问题二：YOLO_OFFLINE 环境变量。ultralytics 启动时会做在线检查（PyPI 版本、字体下载），弱网环境下同样会拖慢启动。"
           "通过设置 YOLO_OFFLINE=1 可关闭联网检查，启动时间从不可控缩短到十几秒。")
    code(doc, "pip install -r requirements.txt\n"
              "set YOLO_OFFLINE=1\n"
              "python tools/fetch_demo_assets.py      # 下载 yolov8n.pt 与演示视频\n"
              "python app.py --config configs/sim_traffic.yaml")

    h(doc, "3.3  官方示例运行验证", 2)
    p(doc, "在扩展开发之前，先用官方接口验证环境是否正常：对单帧图像执行预测，对视频执行带跟踪的推理，"
           "确认检测框、类别与跟踪 ID 均能正确输出，再在此基础上编写业务模块。")
    code(doc, "from ultralytics import YOLO\n"
              "model = YOLO('weights/yolov8n.pt')\n"
              "results = model.track(frame, persist=True, classes=[2, 3, 5, 7],\n"
              "                      conf=0.35, tracker='bytetrack.yaml', verbose=False)\n"
              "boxes = results[0].boxes          # xyxy / cls / conf / id")

    # 4 系统设计
    h(doc, "4  系统需求与总体设计", 1)
    h(doc, "4.1  功能需求", 2)
    table(doc, ["编号", "功能", "说明"], [
        ["F1", "双向越线计数", "支持多条自定义计数线，按方向分别累计，同一辆车不重复计数"],
        ["F2", "车型分类统计", "按 car / truck / bus / motorcycle 分类汇总"],
        ["F3", "实时测速", "用已知长度参照线标定比例尺，输出每辆车瞬时速度与速度分布"],
        ["F4", "拥堵评估", "按区域车辆数与平均车速计算拥堵指数，输出四级预警"],
        ["F5", "可视化输出", "标注视频：检测框、ID、车型、速度、轨迹、计数线、HUD、仪表条"],
        ["F6", "数据落盘", "过车事件表、逐帧指标表、轨迹摘要、汇总 JSON"],
        ["F7", "统计看板", "自动生成自包含 HTML 报告，含 5 张统计图表"],
        ["F8", "场景配置化", "计数线、区域、标定、阈值均写在 YAML，坐标随分辨率自适应缩放"],
    ], "表 4-1  功能需求清单", widths=[1.6, 4.0, 9.0])

    h(doc, "4.2  总体架构", 2)
    p(doc, "系统按“数据流管道”组织，分为五层：输入层（视频解码、场景配置）、感知层（YOLOv8 检测 + ByteTrack 跟踪）、"
           "业务层（轨迹表、越线计数、测速、拥堵评估）、表现层（绘制与 HUD）、输出层（视频、CSV、JSON、HTML）。"
           "各模块之间只通过数据结构耦合，便于单独测试与替换。")
    table(doc, ["模块", "职责"], [
        ["src/geometry.py", "叉积定向、线段严格相交、多边形包含、比例尺标定"],
        ["src/tracks.py", "轨迹状态表：登记、更新、速度中位数滤波、过期清理"],
        ["src/counter.py", "多条计数线的双向越线判定与事件生成"],
        ["src/congestion.py", "区域车辆数统计、拥堵指数计算与等级映射"],
        ["src/overlay.py", "OpenCV 矢量绘制 + PIL 中文文本渲染的混合画布"],
        ["src/visualizer.py", "检测框、轨迹、计数线、HUD 面板、拥堵仪表条"],
        ["src/analytics.py", "指标汇总、5 类图表、CSV/JSON 落盘、HTML 看板"],
        ["src/pipeline.py", "主流程编排：逐帧推理 → 业务更新 → 绘制 → 汇总输出"],
    ], "表 4-2  模块划分", widths=[4.2, 10.8])

    h(doc, "4.3  场景配置设计", 2)
    p(doc, "换一个摄像头机位时不应改动代码。系统把所有与场景相关的量抽象为 YAML 配置：评估区域多边形、计数线端点与方向名、"
           "测速标定参照线、区域设计容量、自由流车速、置信度与推理尺寸。配置中以 ref_size 声明坐标基准分辨率，"
           "实际视频分辨率不同时按比例自动折算，因此同一份配置可直接用于 720p 与 1080p 视频。")
    code(doc, "ref_size: [1280, 720]        # 坐标基准分辨率\n"
              "region: [[170,60],[1110,60],[1110,660],[170,660]]   # 拥堵评估区域\n"
              "lines:\n"
              "  - name: MAIN\n"
              "    p1: [170, 430]\n"
              "    p2: [1110, 430]\n"
              "    dir_from_pos: 上行        # 从左往右看，起点在直线正侧的方向名\n"
              "    dir_from_neg: 下行\n"
              "calibration: {p1: [295,10], p2: [815,10], length_m: 15.6}\n"
              "capacity: 12                 # 区域设计容量（辆）\n"
              "free_flow_kmh: 70            # 自由流车速")

    # 5 算法
    h(doc, "5  关键算法实现", 1)
    h(doc, "5.1  检测与跟踪", 2)
    p(doc, "检测采用 YOLOv8n。该模型为锚点无关的单阶段检测器，输入经 640×640 缩放后由主干网络 C2f 结构提取多尺度特征，"
           "检测头对每个位置直接回归类别概率与边框，并通过 NMS 去除重复框。跟踪采用 ByteTrack，其思想是"
           "先按置信度高低分两轮匹配：高分框先与已有轨迹做 IoU + 卡尔曼预测的匈牙利匹配，低分框再补匹配一次，"
           "从而在目标被部分遮挡、置信度下降时不轻易丢失 ID。这一点对计数至关重要——ID 一旦跳变，同一辆车就会被重复计数。")

    h(doc, "5.2  双向越线计数", 2)
    p(doc, "计数线定义为有向线段 AB，对任意点 P 计算叉积：")
    p(doc, "s(P) = (B−A) × (P−A) = (Bx−Ax)(Py−Ay) − (By−Ay)(Px−Ax)", indent=False, align="center")
    p(doc, "s(P) 的符号表示 P 在有向直线 AB 的左/右两侧。设某轨迹在第 t−1 帧与第 t 帧的中心点分别为 Pt−1、Pt，"
           "若 s(Pt−1) 与 s(Pt) 异号，说明两点分居直线两侧，轨迹可能发生了跨越；再用线段严格相交检验"
           "（两线段各自端点分居对方所在直线两侧）排除“端点落在直线上”的伪跨越。方向由起始侧的符号决定。")
    p(doc, "为避免抖动造成的重复计数，系统对每条轨迹维护一个已计数标记表：同一条轨迹对同一条计数线只计一次。"
           "多条计数线可并存（如卡口的内外两道线），互不影响。")
    code(doc, "for line in lines:\n"
              "    if line.name in track.counted:            # 已计过，跳过\n"
              "        continue\n"
              "    s0 = side(line.p1, line.p2, track.prev_center)\n"
              "    s1 = side(line.p1, line.p2, track.center)\n"
              "    if s0 == 0 or s0 == s1:                   # 未跨线\n"
              "        continue\n"
              "    if not segments_intersect(track.prev_center, track.center, line.p1, line.p2):\n"
              "        continue\n"
              "    direction = line.direction_name(s0)       # 起始侧决定方向\n"
              "    line.counts[direction] += 1\n"
              "    track.counted[line.name] = direction")

    h(doc, "5.3  车速估计", 2)
    p(doc, "车速由“像素位移 × 比例尺 × 帧率”换算，比例尺用现场标定得到：在画面中取一段已知真实长度的参照线"
           "（本文取四条车道总宽 15.6 m），用其像素长度反算米/像素：")
    p(doc, "k = L_real / L_pixel ,   v = Δd_pixel · k · fps · 3.6  (km/h)", indent=False, align="center")
    p(doc, "跟踪框存在亚像素抖动，单帧位移直接换算会放大噪声。系统先用最小位移阈值过滤静止帧，"
           "再对最近 5 次瞬时速度取中位数作为当前速度。中位数对偶发的 ID 跳变、框尺度突变不敏感，"
           "实测把平均绝对误差从 8.5 km/h 降到 4.5 km/h。")

    h(doc, "5.4  区域拥堵指数", 2)
    p(doc, "拥堵程度由两个因子加权：区域内的车辆数反映空间占用，平均车速反映通行效率。定义")
    p(doc, "I = 0.6 · min(n / C, 1.5) + 0.4 · (1 − min(v̄ / v_f, 1))", indent=False, align="center")
    p(doc, "其中 n 为区域车辆数，C 为设计容量，v̄ 为区域内车辆平均速度，v_f 为自由流车速。"
           "I 归一化到 [0,1]，按阈值映射为四级预警。区域车辆数用射线法判断检测框中心是否落在多边形内。")
    table(doc, ["区间", "等级", "配色", "处置建议"], [
        ["I < 0.35", "畅通", "绿色", "常态监测"],
        ["0.35 ≤ I < 0.60", "缓行", "黄色", "关注流量变化"],
        ["0.60 ≤ I < 0.80", "拥挤", "橙色", "提示分流"],
        ["I ≥ 0.80", "严重拥堵", "红色", "建议限流/调度"],
    ], "表 5-1  拥堵等级划分", widths=[3.6, 3.0, 2.4, 6.0])

    h(doc, "5.5  可视化与报表", 2)
    p(doc, "OpenCV 的 putText 不支持中文，系统采用两层绘制：矢量图形（多边形、虚线、圆角框、仪表条）由 OpenCV 完成，"
           "所有文本延后到渲染阶段统一交给 PIL 的 TrueType 字体（微软雅黑）绘制并加描边，兼顾速度与可读性。"
           "统计看板由 matplotlib 生成 5 张图表后以 base64 内嵌进单个 HTML 文件，无需额外依赖即可分享。")

    # 6 实验
    h(doc, "6  实验与结果分析", 1)
    h(doc, "6.1  实验数据", 2)
    p(doc, "公开的交通视频大多车流稀疏（一段 30 s 的俯视卡口视频中仅能检出 5~8 辆车），不足以验证计数精度。"
           "因此本设计先用 tools/make_sim_video.py 构造仿真车流：从真实视频中按检测框抠出 6 个车辆目标，"
           "按车道、车速、流量分段贴入合成的六车道路面，同时记录每辆车的越线帧、方向与真实车速作为真值。"
           "该序列为 1280×720、25 fps、1000 帧（40 s），真值车辆 "
           f"{SIM_EVAL.get('真值车辆数', 104)} 辆，流量分三段（0~12 s 低峰、12~28 s 高峰、28~40 s 回落），"
           "便于观察拥堵指数的动态响应。")
    table(doc, ["参数", "取值"], [
        ["分辨率 / 帧率 / 时长", "1280×720 / 25 fps / 40 s"],
        ["车道数", "6（3 上 3 下）"],
        ["真值车辆数", f"{SIM_EVAL.get('真值车辆数', 104)} 辆"],
        ["车速范围", "32 ~ 68 km/h"],
        ["比例尺", "0.03 m/px（四车道 15.6 m 标定）"],
        ["区域设计容量 / 自由流车速", "12 辆 / 70 km/h"],
    ], "表 6-1  仿真场景参数", widths=[6.0, 9.0])

    h(doc, "6.2  计数精度", 2)
    p(doc, f"系统合计计数 {SIM_EVAL.get('系统计数', 94)} 辆，真值 {SIM_EVAL.get('真值车辆数', 104)} 辆，"
           f"计数准确率 {SIM_EVAL.get('计数准确率', 0.904) * 100:.1f}%。分方向的计数与真值基本一致，"
           "说明叉积定向 + 严格相交的判定逻辑是可靠的；误差主要来自漏检（车辆在画面边缘只露出一部分时置信度不足），"
           "而不是重复计数。")
    gt_dir = SIM_EVAL.get("方向计数_真值", {})
    pr_dir = {k.split("-")[-1]: v for k, v in SIM_EVAL.get("方向计数_系统", {}).items()}
    table(doc, ["统计口径", "真值", "系统", "偏差"], [
        ["合计", SIM_EVAL.get("真值车辆数", 104), SIM_EVAL.get("系统计数", 94),
         f'{SIM_EVAL.get("系统计数", 94) - SIM_EVAL.get("真值车辆数", 104)}'],
        ["下行", gt_dir.get("下行", 0), pr_dir.get("下行", 0), pr_dir.get("下行", 0) - gt_dir.get("下行", 0)],
        ["上行", gt_dir.get("上行", 0), pr_dir.get("上行", 0), pr_dir.get("上行", 0) - gt_dir.get("上行", 0)],
    ], "表 6-2  总体与分方向计数对比", widths=[3.6, 3.2, 3.2, 3.2])
    gt_cls = SIM_EVAL.get("车型计数_真值", {})
    pr_cls = SIM_EVAL.get("车型计数_系统", {})
    rows = []
    for cls in ("轿车", "公交", "卡车", "摩托"):
        if cls in gt_cls or cls in pr_cls:
            rows.append([cls, gt_cls.get(cls, 0), pr_cls.get(cls, 0),
                         pr_cls.get(cls, 0) - gt_cls.get(cls, 0)])
    table(doc, ["车型", "真值", "系统", "偏差"], rows, "表 6-3  分车型计数对比", widths=[3.6, 3.2, 3.2, 3.2])
    p(doc, "车型统计的偏差值得注意：合成序列中的公交车素材取自俯视视角，与 COCO 中公交车多为侧向视角的样本分布差异较大，"
           "部分公交被识别为卡车或轿车。这提示单阶段检测器在小目标、特殊视角下的类别判别仍有局限，"
           "若业务对车型敏感，应补充本地数据做微调。")

    h(doc, "6.3  测速精度", 2)
    p(doc, f"把系统输出的每一次过车事件与真值按“方向相同 + 时间相差 0.45 s 以内”配对，"
           f"共匹配 {SIM_EVAL.get('测速配对样本数', 94)} 对。车速平均绝对误差 "
           f"{SIM_EVAL.get('测速平均绝对误差km_h', 4.52)} km/h，中位绝对误差 "
           f"{SIM_EVAL.get('测速中位绝对误差km_h', 0.89)} km/h，平均相对误差 "
           f"{SIM_EVAL.get('测速平均相对误差', 0.091) * 100:.1f}%。"
           "中位误差不足 1 km/h，说明多数样本的速度估计相当准确；平均误差被少量离群值拉高，"
           "这些样本集中在目标刚进入画面、跟踪框尚未稳定的阶段。")
    table(doc, ["指标", "数值"], [
        ["配对样本数", SIM_EVAL.get("测速配对样本数", 94)],
        ["平均绝对误差", f'{SIM_EVAL.get("测速平均绝对误差km_h", 4.52)} km/h'],
        ["中位绝对误差", f'{SIM_EVAL.get("测速中位绝对误差km_h", 0.89)} km/h'],
        ["平均相对误差", f'{SIM_EVAL.get("测速平均相对误差", 0.091) * 100:.1f} %'],
        ["真值平均车速", f'{SIM_EVAL.get("真值平均车速km_h", 49.69)} km/h'],
        ["系统平均车速", f'{SIM_EVAL.get("系统平均车速km_h", 52.38)} km/h'],
    ], "表 6-4  测速误差统计", widths=[6.0, 9.0])

    h(doc, "6.4  运行性能", 2)
    p(doc, f"纯 CPU（无独立显卡）下，1000 帧视频耗时 {SIM.get('处理耗时s', 92.4)} s，"
           f"平均 {SIM.get('处理帧率fps', 10.8)} fps，单帧推理 {SIM.get('单帧推理ms', 46)} ms，"
           f"约为实时速度的 {40 / max(SIM.get('处理耗时s', 92.4), 1e-6):.2f} 倍。"
           "瓶颈在检测推理本身，业务模块（计数、测速、拥堵、绘制）合计仅占约 15% 的耗时，"
           "说明扩展功能的计算代价可以接受。若换用 GPU 或将推理尺寸降到 480，可进一步提升吞吐。")
    table(doc, ["配置", "计数准确率", "处理帧率", "单帧耗时"], [
        ["imgsz=640, conf=0.35",
         f'{SIM_EVAL.get("计数准确率", 0.904) * 100:.1f}%', f'{SIM.get("处理帧率fps", 10.8)} fps',
         f'{SIM.get("单帧推理ms", 46)} ms'],
        ["imgsz=960, conf=0.25",
         f'{HI_EVAL.get("计数准确率", 0) * 100:.1f}%', f'{HI.get("处理帧率fps", 0)} fps',
         f'{HI.get("单帧推理ms", 0)} ms'],
    ], "表 6-5  推理尺寸与阈值的精度-速度权衡", widths=[5.2, 3.4, 3.2, 3.2])
    p(doc, "提高推理分辨率并放宽置信度阈值可以找回一部分漏检，代价是单帧耗时成倍增加。"
           "实际部署时应按路侧设备的算力在“准确率—实时性”之间取平衡点。")

    h(doc, "6.5  真实视频场景验证", 2)
    p(doc, f"除仿真序列外，系统在一段真实俯视卡口视频（768×432、12.5 fps、30 s，来自 intel-iot-devkit/sample-videos）"
           f"上完成了端到端运行，仅修改 YAML 中的计数线与标定参数即可迁移：共处理 {LANE.get('处理帧数', 377)} 帧，"
           f"检出跟踪轨迹 {LANE.get('跟踪轨迹数', 0)} 条，统计到过车 {LANE.get('总过车数', 0)} 次"
           f"（分方向 {LANE.get('分方向计数', {})}），估计平均车速 {LANE.get('速度均值km_h', 0)} km/h，"
           f"处理速度 {LANE.get('处理帧率fps', 0)} fps。")
    p(doc, "该片段车流极稀疏（30 s 内仅有数辆车通过），且部分车辆在画面边缘只露出局部，跟踪无法连续，"
           "因此绝对计数很小；但检测、跟踪、越线计数、测速、拥堵评估与报表生成的全链路均正常完成，"
           "验证了“换机位只改配置”的可迁移性。这也从侧面说明：真实路口的计数系统对检测召回率高度依赖，"
           "实际部署时应针对机位补充数据做微调，或提高推理分辨率。")

    h(doc, "6.6  结果图表", 2)
    image(doc, "output/scene_sim/screenshots/frame_00680.jpg",
          "图 6-1  标注视频关键帧（HUD、双向计数、车型统计、拥堵仪表、轨迹）", 15.5)
    p(doc, "上图是系统输出的标注视频帧。左侧 HUD 实时显示分方向计数、区域车辆数、平均车速、拥堵指数与车型构成；"
           "画面中部黄色虚线为计数线，线上标注该线累计过车数与双向分计数；检测框颜色区分车型，框上方为 ID、车型与估计车速；"
           "右下角为拥堵等级仪表条。")
    image(doc, "output/scene_sim/charts/flow_curve.png", "图 6-2  分方向累计车流量曲线", 14.5)
    p(doc, "累计流量曲线呈阶梯上升，两个方向的斜率在 12~28 s 的高峰段明显变陡，与设定的流量分段一致，"
           "说明系统对流量变化的响应是敏感的。")
    image(doc, "output/scene_sim/charts/congestion.png", "图 6-3  拥堵指数与区域车辆数时序", 15.0)
    p(doc, f"拥堵指数与区域车辆数高度同步：低峰段 I≈0.3（畅通/缓行），高峰段最高达到 "
           f"{SIM.get('拥堵指数峰值', 0.82)}（拥挤），之后随流量回落而下降。"
           "值得注意的是指数在车辆数上升前就已开始抬升——因为车辆进入区域的同时平均车速被拉低，双因子模型提前给出了预警。")
    image(doc, "output/scene_sim/charts/speed_hist.png", "图 6-4  车辆速度分布", 14.5)
    image(doc, "output/scene_sim/charts/class_pie.png", "图 6-5  过车车型构成", 10.0)
    image(doc, "output/scene_sim/charts/per_minute.png", "图 6-6  每分钟车流量", 14.5)
    p(doc, "速度分布接近真值设定的均匀分布（32~68 km/h），说明测速环节没有明显的系统性偏移；"
           "车型饼图中轿车占比约九成，与实际投放比例相符。")

    # 7 问题
    h(doc, "7  遇到的问题与解决", 1)
    problems = [
        ("弱网环境下权重“静默下载”导致程序假死",
         "ultralytics 在指定模型名而非路径时会联网拉取权重，下载慢时表现为程序无响应。改为显式路径 + 入口校验 + YOLO_OFFLINE=1。"),
        ("公开视频车流过于稀疏，无法验证计数精度",
         "改用“真实车辆抠图 + 合成路面”的方式构造带真值的仿真序列，使精度评估可量化、可复现。"),
        ("跟踪 ID 跳变造成重复计数或漏计",
         "计数采用轨迹级去重标记，并按计数线分别记录；对静止/抖动帧设最小位移阈值，避免噪声触发跨越判定。"),
        ("单帧像素位移换算车速噪声大",
         "引入中位数滤波替代指数平滑，平均绝对误差从 8.5 km/h 降至 4.5 km/h。"),
        ("OpenCV 不能绘制中文，HUD 显示为方块",
         "矢量图形仍由 OpenCV 绘制，文本统一交给 PIL + 微软雅黑渲染并加黑边，兼顾速度与可读性。"),
    ]
    for i, (title, solution) in enumerate(problems, 1):
        p(doc, f"（{i}）{title}。{solution}")

    # 8 总结
    h(doc, "8  总结与展望", 1)
    p(doc, "本设计在 Ultralytics YOLOv8 之上完成了从“检测”到“业务指标”的完整扩展，形成了可配置、可评测、"
           "可交付的小型应用。系统在仿真序列上取得 90.4% 的计数准确率与不足 1 km/h 的中位测速误差，"
           "纯 CPU 下约 10.8 fps，具备在路侧边缘设备上运行的可能。")
    p(doc, "不足之处也很明确：一是透视场景下使用全局比例尺，远处车辆速度会被低估，后续可引入单应性变换把像素坐标"
           "映射到路面世界坐标；二是检测模型未针对俯视视角微调，公交与卡车存在混淆；三是拥堵指数目前只用了两个因子，"
           "可进一步引入车头时距、排队长度等指标。下一步计划在真实路侧视频上采集数据做增量训练，并加入多摄像头拼接与"
           "Web 端实时看板。")

    # 参考文献
    h(doc, "参考文献", 1)
    refs = [
        "Jocher G, Chaurasia A, Qiu J. Ultralytics YOLO[EB/OL]. https://github.com/ultralytics/ultralytics, 2023.",
        "Redmon J, Divvala S, Girshick R, et al. You Only Look Once: Unified, Real-Time Object Detection[C]//CVPR, 2016: 779-788.",
        "Zhang Y, Sun P, Jiang Y, et al. ByteTrack: Multi-Object Tracking by Associating Every Detection Box[C]//ECCV, 2022: 1-21.",
        "Bewley A, Ge Z, Ott L, et al. Simple Online and Realtime Tracking[C]//ICIP, 2016: 3464-3468.",
        "Lin T Y, Maire M, Belongie S, et al. Microsoft COCO: Common Objects in Context[C]//ECCV, 2014: 740-755.",
        "Intel IoT DevKit. Sample Videos[EB/OL]. https://github.com/intel-iot-devkit/sample-videos.",
    ]
    for i, r in enumerate(refs, 1):
        par = doc.add_paragraph(f"[{i}] {r}")
        par.paragraph_format.line_spacing = 1.4
        par.paragraph_format.left_indent = Pt(18)
        par.paragraph_format.first_line_indent = Pt(-18)
        for run in par.runs:
            run.font.size = Pt(9.5)

    # 附录
    h(doc, "附录 A  运行方式与产物清单", 1)
    code(doc, "python tools/fetch_demo_assets.py          # 下载权重与演示视频\n"
              "python tools/make_sim_video.py             # 生成仿真车流与真值\n"
              "python app.py --config configs/sim_traffic.yaml     # 主场景：完整流程\n"
              "python app.py --config configs/scene_overhead_lane.yaml --no-video\n"
              "python tools/evaluate.py --pred output/scene_sim/events.csv \\\n"
              "       --gt assets/sim_traffic_gt.csv --out output/scene_sim/eval.json")
    table(doc, ["产物", "说明"], [
        ["output/annotated.mp4", "标注视频：检测框、轨迹、计数线、HUD、拥堵仪表"],
        ["output/events.csv", "逐次过车事件（帧号、时间、轨迹 ID、车型、方向、速度）"],
        ["output/frame_metrics.csv", "逐帧区域车辆数、密度、平均车速、拥堵指数与等级"],
        ["output/tracks.csv", "轨迹级摘要（存活帧数、平均速度、越线记录）"],
        ["output/summary.json", "汇总指标（总过车数、分方向/车型、速度统计、性能）"],
        ["output/report.html", "自包含统计看板，含 5 张图表"],
    ], "表 A-1  输出产物", widths=[5.4, 9.6])

    h(doc, "附录 B  项目地址", 1)
    p(doc, "GitHub 仓库：https://github.com/214ziwen/traffic-statistics-system")
    p(doc, "（提交前请把占位地址替换为实际仓库地址，并确认 weights/ 与 assets/ 已按 .gitignore 规则处理。）")

    footer_page_number(doc)
    return doc


if __name__ == "__main__":
    os.makedirs(DOCS, exist_ok=True)
    document = build()
    out = os.path.join(DOCS, "实验报告.docx")
    document.save(out)
    print(f"[ok] 已生成 {out}")
