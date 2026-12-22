"""
Gerçek videolardan sunum/demo videosu üretir: her video tespit hattından geçirilir, sonuç
(kutular, rotalar, etiketler) tek bir videoda art arda birleştirilir.

Kullanım:
  python create_demo_video.py                                   # videolar/ klasöründeki örnekler
  python create_demo_video.py a.mp4 b.mp4 --out demo_sonuc.mp4 --seconds 10
"""
import argparse
import glob
import os

import cv2
import numpy as np

from detector import DetectionPipeline, draw_hud, draw_tracks, resize_keep_aspect

CANVAS = (1280, 720)
DEFAULT = [
    ("videolar/ornek_drone.mp4", "Drone - uzak hedef, sabit kamera (Svanström veri seti)"),
    ("videolar/ornek_kus.mp4", "Kuş - süzülme ve kanat çırpma (Svanström veri seti)"),
    ("videolar/ornek_ucak.mp4", "Uçak - düz ve sabit hızlı rota (Svanström veri seti)"),
    ("test.mp4", "Drone - yakın çekim, bulutlu gökyüzü (test videosu)"),
    ("videolar/ornek_ucak_yakin.webm", "Uçak - yakın çekim, F-16 (Wikimedia Commons, kamu malı)"),
    ("videolar/drone1.mp4", "Drone - yakın çekim, pervane ipucu (test videosu)"),
]


def fit_canvas(frame):
    h, w = frame.shape[:2]
    k = min(CANVAS[0] / w, CANVAS[1] / h)
    img = cv2.resize(frame, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
    out = np.zeros((CANVAS[1], CANVAS[0], 3), np.uint8)
    y, x = (CANVAS[1] - img.shape[0]) // 2, (CANVAS[0] - img.shape[1]) // 2
    out[y:y + img.shape[0], x:x + img.shape[1]] = img
    return out


def put_text(img, text, org, scale, color, thick=2):
    """Türkçe karakterleri ASCII'ye indirerek yazar (OpenCV fontu yalnızca ASCII çizer)."""
    table = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cv2.putText(img, text.translate(table), org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


def title_card(text, sub):
    img = np.full((CANVAS[1], CANVAS[0], 3), 24, np.uint8)
    put_text(img, text, (60, 340), 1.1, (255, 255, 255), 2)
    put_text(img, sub, (60, 395), 0.75, (170, 170, 170), 1)
    return img


def process(path, caption, writer, seconds, index, total):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        print(f"  atlandı (açılamadı): {path}")
        return
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    step = max(1, int(round(fps / 30))) if 1 < fps < 300 else 1
    card = title_card(caption, f"Bolum {index}/{total}  -  {os.path.basename(path)}")
    for _ in range(36):
        writer.write(card)
    pipe = DetectionPipeline()
    n = i = 0
    while n < seconds * 30:
        if not cap.grab():
            break
        i += 1
        if i % step:
            continue
        ok, frame = cap.retrieve()
        frame = resize_keep_aspect(frame)
        tracks, _ = pipe.process(frame)
        counts = draw_tracks(frame, tracks)
        draw_hud(frame, counts)
        out = fit_canvas(frame)
        put_text(out, caption, (20, CANVAS[1] - 20), 0.7, (255, 255, 255), 2)
        writer.write(out)
        n += 1
    cap.release()
    print(f"  {path}: {n} kare")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("videos", nargs="*")
    ap.add_argument("--out", default="demo_sonuc.mp4")
    ap.add_argument("--seconds", type=float, default=9)
    args = ap.parse_args()
    items = [(v, os.path.basename(v)) for v in args.videos] or [d for d in DEFAULT if os.path.exists(d[0])]
    if not items:
        items = [(v, os.path.basename(v)) for v in sorted(glob.glob("videolar/*"))]
    writer = cv2.VideoWriter(args.out, cv2.VideoWriter_fourcc(*"avc1"), 30, CANVAS)
    if not writer.isOpened():  # H.264 kodlayıcı yoksa MPEG-4
        writer = cv2.VideoWriter(args.out, cv2.VideoWriter_fourcc(*"mp4v"), 30, CANVAS)
    for k, (path, caption) in enumerate(items, 1):
        process(path, caption, writer, args.seconds, k, len(items))
    writer.release()
    compress(args.out)
    print("Yazıldı:", args.out)


def compress(path):
    """imageio-ffmpeg kuruluysa videoyu H.264 ile sıkıştırır (Media Foundation çıktısı çok büyüktür)."""
    try:
        import subprocess
        import imageio_ffmpeg
    except ImportError:
        return
    tmp = path + ".tmp.mp4"
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", path, "-c:v", "libx264",
           "-crf", "24", "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp]
    if subprocess.run(cmd).returncode == 0:
        os.replace(tmp, path)


if __name__ == "__main__":
    main()
