"""
Sentetik demo videosu üretir: gökyüzü + bulutlar + sensör gürültüsü üzerinde
  - bir DRONE (asılı kalır, yön değiştirir, pervaneleri döner),
  - bir KUŞ (kanat çırpar, hafifçe süzülür),
  - bir UÇAK (yüksek irtifada hızlı ve doğrusal geçer).

Her karede nesnelerin gerçek konumu demo_gt.json dosyasına yazılır;
evaluate.py bu dosyayla sistemin doğruluğunu ölçer.

Kullanım: python create_demo_video.py [--out demo.mp4] [--frames 900] [--seed 7]
"""
import argparse
import json
import math

import cv2
import numpy as np

W, H, FPS = 1024, 576, 30


def make_sky(rng):
    sky = np.zeros((H, W, 3), np.float32)
    top = np.array([200, 150, 90], np.float32)      # koyu mavi (BGR)
    bottom = np.array([245, 225, 200], np.float32)  # açık ufuk
    t = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    sky[:] = top * (1 - t) + bottom * t
    clouds = []
    for _ in range(6):
        clouds.append([rng.uniform(0, W), rng.uniform(40, H - 120),
                       rng.uniform(80, 180), rng.uniform(25, 50)])
    return sky, clouds


def render_background(sky, clouds, frame_idx):
    # Bulut katmanı 1/4 çözünürlükte çizilip bulanıklaştırılır (hız için), sonra büyütülür
    small = np.zeros((H // 4, W // 4), np.float32)
    for cx, cy, ax, ay in clouds:
        x = (cx + 0.15 * frame_idx) % (W + 2 * ax) - ax  # bulutlar çok yavaş kayar
        cv2.ellipse(small, (int(x / 4), int(cy / 4)), (int(ax / 4), int(ay / 4)), 0, 0, 360,
                    1.0, -1)
    small = cv2.GaussianBlur(small, (0, 0), 6) * 0.6
    layer = cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR)[..., None]
    return sky * (1 - layer) + 250 * layer


def bbox_of(points):
    pts = np.array(points)
    x0, y0 = pts.min(axis=0)
    x1, y1 = pts.max(axis=0)
    return [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]


def draw_drone(img, cx, cy, frame_idx):
    c = (55, 55, 60)
    cx, cy = int(cx), int(cy)
    cv2.rectangle(img, (cx - 14, cy - 5), (cx + 14, cy + 5), c, -1)          # gövde
    cv2.line(img, (cx - 32, cy - 3), (cx + 32, cy - 3), c, 3)               # kollar
    for sx in (-30, 30):
        cv2.rectangle(img, (cx + sx - 3, cy - 9), (cx + sx + 3, cy - 3), c, -1)  # motor
        rw = 12 + int(3 * math.sin(frame_idx * 1.7 + sx))                    # dönen pervane
        cv2.ellipse(img, (cx + sx, cy - 10), (rw, 2), 0, 0, 360, (80, 80, 85), -1)
    cv2.line(img, (cx - 9, cy + 5), (cx - 15, cy + 13), c, 2)               # iniş ayakları
    cv2.line(img, (cx + 9, cy + 5), (cx + 15, cy + 13), c, 2)
    return [cx - 45, cy - 12, 90, 26]


def draw_bird(img, cx, cy, phase):
    bx, by = int(cx), int(cy)
    wing = int(math.sin(phase) * 30)
    cv2.ellipse(img, (bx, by), (16, 8), 0, 0, 360, (30, 30, 30), -1)
    cv2.circle(img, (bx + 15, by - 3), 5, (30, 30, 30), -1)
    left = [[bx - 6, by], [bx - 10, by + wing], [bx + 4, by]]
    right = [[bx - 2, by], [bx + 8, by + wing], [bx + 8, by]]
    cv2.fillPoly(img, [np.array(left, np.int32)], (25, 25, 25))
    cv2.fillPoly(img, [np.array(right, np.int32)], (25, 25, 25))
    return bbox_of([[bx - 16, by - 8], [bx + 20, by + 8], left[1], right[1]])


def draw_plane(img, cx, cy):
    px, py = int(cx), int(cy)
    c = (70, 70, 75)
    cv2.ellipse(img, (px, py), (34, 5), 0, 0, 360, c, -1)
    wings = [[px - 4, py - 15], [px + 9, py], [px - 4, py + 15], [px - 1, py]]
    tail = [[px + 24, py - 11], [px + 31, py], [px + 21, py]]
    cv2.fillPoly(img, [np.array(wings, np.int32)], c)
    cv2.fillPoly(img, [np.array(tail, np.int32)], c)
    return [px - 34, py - 15, 68, 30]


# Drone rotası: (x, y, asılı kalma süresi [kare]). Noktalar arası ortalama ~2.5 px/kare.
DRONE_ROUTE = [(300, 380, 45), (520, 330, 70), (700, 430, 30), (450, 470, 60),
               (350, 360, 20), (650, 300, 75), (520, 420, 40)]
DRONE_AVG_SPEED = 2.5


def _drone_segments():
    segs = []
    n = len(DRONE_ROUTE)
    for i, (x, y, hover) in enumerate(DRONE_ROUTE):
        nx, ny, _ = DRONE_ROUTE[(i + 1) % n]
        segs.append(((x, y), (x, y), hover))                     # asılı kalma
        move = int(math.hypot(nx - x, ny - y) / DRONE_AVG_SPEED)
        segs.append(((x, y), (nx, ny), move))                    # yer değiştirme
    return segs


def drone_position(f):
    """Ara noktalar arasında yumuşak hızlanan/yavaşlayan hareket + hover evreleri."""
    segs = _drone_segments()
    f %= sum(s[2] for s in segs)
    for (x, y), (nx, ny), dur in segs:
        if f < dur:
            t = f / dur
            t = t * t * (3 - 2 * t)  # yumuşak hızlanma / yavaşlama
            jitter = math.sin(f * 0.9) * 1.0  # rüzgârda hafif sallanma
            return x + (nx - x) * t, y + (ny - y) * t + jitter
        f -= dur


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="demo.mp4")
    ap.add_argument("--frames", type=int, default=900)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    rng = np.random.default_rng(args.seed)
    sky, clouds = make_sky(rng)
    writer = cv2.VideoWriter(args.out, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    gt = {"width": W, "height": H, "fps": FPS, "frames": []}

    bird_x, bird_dir, bird_phase = -40.0, 1, 0.0
    plane_x, plane_dir = None, -1

    for f in range(args.frames):
        img = render_background(sky, clouds, f)
        noise = np.empty(img.shape, np.float32)
        cv2.randn(noise, 0, 2.0)  # sensör gürültüsü
        img = np.clip(img + noise, 0, 255).astype(np.uint8)
        objects = []

        # DRONE: her zaman sahnede
        dx, dy = drone_position(f)
        objects.append({"cls": "DRONE", "box": draw_drone(img, dx, dy, f)})

        # KUŞ: soldan sağa / sağdan sola süzülerek geçer
        bird_x += 3.2 * bird_dir
        bird_phase += 0.45
        if bird_x > W + 40 or bird_x < -40:
            bird_dir *= -1
        by = 190 + 15 * math.sin(f * 0.03)
        if -30 < bird_x < W + 30:
            objects.append({"cls": "KUS", "box": draw_bird(img, bird_x, by, bird_phase)})

        # UÇAK: her 300 karede bir yüksek irtifada hızlı geçiş
        if f % 300 == 60:
            plane_dir *= -1
            plane_x = W + 60 if plane_dir < 0 else -60
        if plane_x is not None:
            plane_x += 9.5 * plane_dir
            if -70 < plane_x < W + 70:
                objects.append({"cls": "UCAK", "box": draw_plane(img, plane_x, 80)})
            else:
                plane_x = None

        writer.write(img)
        gt["frames"].append(objects)

    writer.release()
    gt_path = args.out.rsplit(".", 1)[0] + "_gt.json"
    with open(gt_path, "w", encoding="utf-8") as fh:
        json.dump(gt, fh)
    print(f"Üretildi: {args.out} ({args.frames} kare, {args.frames / FPS:.0f} sn) + {gt_path}")


if __name__ == "__main__":
    main()
