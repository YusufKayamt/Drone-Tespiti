"""Rapor şekilleri: ara adımlar (Şekil 2) ve örnek tespitler (Şekil 3)."""
import sys, cv2, numpy as np
sys.path.insert(0, 'C:/Users/kayay/Projects/Drone-Tespiti')
import detector as D
S = 'C:/Users/kayay/AppData/Local/Temp/claude/s/263869395469/scratchpad/'
P = 'C:/Users/kayay/Projects/Drone-Tespiti/'
V = S + 'ds/repo/Data/Video_V/'
OUT = P + 'rapor/sekiller/'


def run_to(f, k):
    c = cv2.VideoCapture(f); fps = c.get(5); st = max(1, round(fps / 30)) if 1 < fps < 300 else 1
    p = D.DetectionPipeline(); i = done = 0
    while done < k:
        if not c.grab(): break
        i += 1
        if i % st: continue
        ok, fr = c.retrieve(); fr = D.resize_keep_aspect(fr); tr, m = p.process(fr); done += 1
    return fr, tr, m


from PIL import Image, ImageDraw, ImageFont
FONT = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 22)


def label(img, text):
    cv2.rectangle(img, (0, 0), (img.shape[1], 34), (255, 255, 255), -1)
    im = Image.fromarray(img[:, :, ::-1].copy()); ImageDraw.Draw(im).text((10, 5), text, font=FONT, fill=(0, 0, 0))
    return np.ascontiguousarray(np.array(im)[:, :, ::-1])


# ---- Şekil 2: ara adımlar ----
fr, tr, m = run_to(V + 'V_DRONE_001.mp4', 150)
raw = fr.copy()
g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
ground = m['ground'] > 0
b = raw.copy(); b[ground] = (0.5 * b[ground] + [0, 90, 0]).astype(np.uint8)
cand = cv2.dilate(m['clean'], np.ones((7, 7), np.uint8))
cand = cv2.cvtColor(255 - cand, cv2.COLOR_GRAY2BGR)
res = raw.copy(); D.draw_tracks(res, tr)
x, y, w, h = [t for t in tr if t.label == 'DRONE'][0].box
for im in (cand,):
    cv2.circle(im, (x + w // 2, y + h // 2), 40, (0, 0, 255), 2)
tiles = [label(raw.copy(), '(a) Giriş karesi'), label(b, '(b) Zemin maskesi (yeşil)'),
         label(cand, '(c) Aday pikseller (top-hat + hareket)'), label(res, '(d) Takip ve sınıflandırma sonucu')]
tiles = [cv2.copyMakeBorder(t, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=(255, 255, 255)) for t in tiles]
grid = np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:])])
cv2.imwrite(OUT + 'ara_adimlar.jpg', cv2.resize(grid, None, fx=0.75, fy=0.75, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 90])

# ---- Şekil 3: örnek tespitler (hedef çevresinden kırpılmış) ----
J = [(V + 'V_DRONE_090.mp4', 150, 'DRONE', '(a) Uzak drone (Svanström)'),
     (V + 'V_BIRD_045.mp4', 150, 'KUS', '(b) Kuş (Svanström)'),
     (V + 'V_AIRPLANE_050.mp4', 150, 'UCAK', '(c) Uçak (Svanström)'),
     (P + 'test.mp4', 200, 'DRONE', '(d) Yakın drone (test videosu)'),
     (S + 'cm/AIRPLANE_056.webm', 150, 'UCAK', '(e) Savaş uçağı (Commons)'),
     (P + 'videolar/drone1.mp4', 200, 'DRONE', '(f) Yakın drone (test videosu)')]
tiles = []
for f, k, cls, title in J:
    fr, tr, m = run_to(f, k)
    D.draw_tracks(fr, tr)
    t = [t for t in tr if t.label == cls][0]
    x, y, w, h = t.box
    cw, ch = max(480, int(w * 1.8)), max(360, int(h * 2.2))
    cw = max(cw, int(ch * 4 / 3)); ch = int(cw * 3 / 4)
    cx, cy = x + w // 2, y + h // 2 - 10
    x0 = int(np.clip(cx - cw // 2, 0, max(0, fr.shape[1] - cw))); y0 = int(np.clip(cy - ch // 2, 0, max(0, fr.shape[0] - ch)))
    crop = fr[y0:y0 + ch, x0:x0 + cw]
    crop = cv2.resize(crop, (480, 360), interpolation=cv2.INTER_AREA)
    tiles.append(cv2.copyMakeBorder(label(crop, title), 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=(255, 255, 255)))
grid = np.vstack([np.hstack(tiles[:3]), np.hstack(tiles[3:])])
cv2.imwrite(OUT + 'ornek_tespitler.jpg', grid, [cv2.IMWRITE_JPEG_QUALITY, 90])
print('ok')
