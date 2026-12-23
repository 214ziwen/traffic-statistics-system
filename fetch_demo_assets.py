"""下载演示素材与预训练权重（YOLOv8n 与公开交通视频）。"""
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
WEIGHTS = os.path.join(ROOT, "weights")

TARGETS = [
    ("https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt",
     os.path.join(WEIGHTS, "yolov8n.pt")),
    ("https://github.com/intel-iot-devkit/sample-videos/raw/master/car-detection.mp4",
     os.path.join(ASSETS, "car-detection.mp4")),
    ("https://github.com/intel-iot-devkit/sample-videos/raw/master/person-bicycle-car-detection.mp4",
     os.path.join(ASSETS, "person-bicycle-car-detection.mp4")),
]


def download(url, dst, retries=6):
    if os.path.exists(dst) and os.path.getsize(dst) > 1024:
        print(f"[skip] {os.path.basename(dst)} 已存在")
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    print(f"[get ] {url}")
    tmp = dst + ".part"
    for attempt in range(1, retries + 1):
        done = os.path.getsize(tmp) if os.path.exists(tmp) else 0
        req = urllib.request.Request(url)
        if done:
            req.add_header("Range", f"bytes={done}-")
        try:
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "ab") as f:
                total = int(r.headers.get("Content-Length") or 0) + done
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if total:
                        sys.stdout.write(f"\r      {done * 100 // total:3d}%  {done / 1e6:6.2f} MB")
                        sys.stdout.flush()
            if done:
                break
        except Exception as e:
            print(f"\n      [retry {attempt}] {type(e).__name__}: {str(e)[:60]}")
    os.replace(tmp, dst)
    print(f"\r      [ok ] {os.path.basename(dst)}  {os.path.getsize(dst) / 1e6:.2f} MB")


if __name__ == "__main__":
    for url, dst in TARGETS:
        download(url, dst)
