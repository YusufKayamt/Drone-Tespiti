"""
Drone / Kuş / Uçak tespit çekirdeği (klasik sayısal görüntü işleme, derin öğrenme yok).

Her kare için işlem hattı:
  1. Boyut normalizasyonu   : en-boy oranı korunarak genişlik 1024 px yapılır.
  2. Kamera hareketi        : faz korelasyonu (Fourier) ile kareler arası kayma ölçülür.
  3. Zemin maskesi          : dokulu (ağaç, bina, tarla) bölgeler gökyüzünden ayrılır.
  4. Uzamsal tespit         : iki ölçekte morfolojik top-hat / black-hat. Gökyüzünden parlak ya da
                              koyu olan yalıtık nesneleri, hareketsiz (hover) olsalar bile bulur.
  5. Zamansal tespit        : MOG2 arka plan çıkarma (sabit kamera) veya hareket telafili
                              üç kare farkı (hareketli kamera). Zemin önündeki hedefleri bulur.
  6. Takip                  : hız tahminli, mesafe tabanlı global açgözlü eşleştirme.
  7. Sınıflandırma          : yörünge + şekil + kanat çırpma özellikleri (classifier.py).
"""
import math
from collections import Counter, deque

import cv2
import numpy as np

import classifier

TARGET_WIDTH = 1024
MAX_HEIGHT = 1024        # dikey telefon videolarında yükseklik bununla sınırlanır

# BGR renkleri
COLORS = {
    "DRONE": (0, 0, 255),       # kırmızı
    "KUS": (255, 140, 30),      # mavi
    "UCAK": (0, 215, 255),      # sarı
    "ANALIZ": (200, 200, 200),  # gri: henüz yeterli geçmiş yok
}

MERGE_RATIO = 3.0        # hareketli leke, içindeki parçadan bu kadar büyükse bütün sayılır
ROTOR_MIN_SIZE = 40      # pervane titreşimi bu boydan büyük hedeflerde ölçülür (px)
CANONICAL_SIZE = 24      # şekil özellikleri nesne bu boydayken ölçülür (px)
CANONICAL_CORE = 15      # ... ve bu kadar gerçek pikselden oluşuyormuş gibi (uzak hedef bulanıklığı)
MOTION_WIDTH = 256       # faz korelasyonu bu genişlikte yapılır (hız için)
CAM_MOVE_ON = 1.5        # medyan kayma (px/kare) bunu aşarsa "hareketli kamera" modu
CAM_MOVE_OFF = 0.6       # bunun altına inerse tekrar "sabit kamera" modu

CLOUDY_RATIO = 0.03      # top-hat yanıtı gökyüzünün bu kadarını kaplıyorsa hava bulutludur

# Yerinde duran bir leke ancak belirgin ve keskin kenarlıysa hedeftir (bulut parçası elemesi)
STATIC_SPEED = -1.0      # log(gövde boyu / sn): saniyede gövdesinin ~1/3'ünden az yol alan
STATIC_MIN_PEAK = 29.0   # gri seviye
STATIC_MIN_SHARP = 0.42  # komşu piksel farkı / tepe karşıtlık
SLOW_SPEED = -0.3        # saniyede gövdesinin ~3/4'ünden az yol alan
SOFT_SHARP = 0.46


def resize_keep_aspect(frame, target_width=TARGET_WIDTH, max_height=MAX_HEIGHT):
    """En-boy oranını bozmadan genişliği target_width'e (yüksekliği en çok max_height'e) getirir."""
    h, w = frame.shape[:2]
    scale = min(target_width / float(w), max_height / float(h))
    if abs(scale - 1.0) < 1e-3:
        return frame
    interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    return cv2.resize(frame, (int(round(w * scale)), int(round(h * scale))), interpolation=interp)


def _rect(k):
    return cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))


# --------------------------------------------------------------------------- #
#  Leke ölçümü
# --------------------------------------------------------------------------- #
def measure_blob(residual, box, offset=(0, 0), min_level=5.0):
    """
    Bir aday bölgede nesnenin siluetini yarı-tepe eşiğiyle çıkarıp şeklini ölçer.
    residual: arka plan farkı (işaretli, float32). Dönen sözlükte kutu, alan, momentlerden
    ana/yan eksen, yön, doluluk ve işaretli karşıtlık bulunur; nesne yoksa None.
    """
    H, W = residual.shape
    x, y, w, h = box
    x0, y0, x1, y1 = max(0, x - 3), max(0, y - 3), min(W, x + w + 3), min(H, y + h + 3)
    r = residual[y0:y1, x0:x1]
    a = np.abs(r)
    peak = float(a.max()) if a.size else 0.0
    if peak < min_level:
        return None
    m = (a > max(min_level * 0.8, 0.3 * peak)).astype(np.uint8)
    pts = cv2.findNonZero(m)
    if pts is None:
        return None
    bx, by, bw, bh = cv2.boundingRect(pts)
    M = cv2.moments(m, binaryImage=True)
    area = M["m00"]
    if area < 1:
        return None
    mu20, mu02, mu11 = M["mu20"] / area, M["mu02"] / area, M["mu11"] / area
    common = math.sqrt(4 * mu11 ** 2 + (mu20 - mu02) ** 2)
    major = 4 * math.sqrt(max((mu20 + mu02 + common) / 2, 0.08))
    minor = 4 * math.sqrt(max((mu20 + mu02 - common) / 2, 0.08))
    angle = 0.5 * math.atan2(2 * mu11, mu20 - mu02)
    ys, xs = np.nonzero(m)
    values = r[ys, xs]
    weights = np.abs(values)
    wsum = float(weights.sum())
    hull = cv2.contourArea(cv2.convexHull(pts)) if len(pts) >= 3 else 0.0
    return {
        "box": (int(x0 + bx + offset[0]), int(y0 + by + offset[1]), bw, bh),
        "centroid": (x0 + offset[0] + float((xs * weights).sum()) / wsum,
                     y0 + offset[1] + float((ys * weights).sum()) / wsum),
        "area": float(area), "major": major, "minor": minor, "angle": angle,
        "solidity": min(1.0, area / (hull + 0.5 * (bw + bh))),
        "peak": peak,
        "bright": float(values[values > 0].sum()) / wsum,  # 1: tamamen parlak, 0: tamamen koyu
    }


def measure_normalized(residual, box, scale, min_level=5.0):
    """
    Ölçek normalizasyonu: büyük (yakın) nesneler, uzak nesnelerle aynı çözünürlüğe indirilip
    öyle ölçülür. Aksi halde yakındaki dronun ince kolları ile uzaktaki dronun bulanık silueti
    çok farklı doluluk/uzama değerleri verir ve aynı kurallar ikisinde birden çalışmaz.
    scale: residual'ın tam (1024 px) çözünürlüğe oranı. Sonuç tam çözünürlük cinsindendir.
    """
    H, W = residual.shape
    x, y, w, h = box
    native = measure_blob(residual, box, min_level=min_level)
    if native is None:
        return None
    longest = max(native["box"][2:])
    out = _scale_blob(native, scale) if scale != 1.0 else native
    if longest * scale <= CANONICAL_SIZE:
        return out
    m = max(4, longest // 4)
    x0, y0, x1, y1 = max(0, x - m), max(0, y - m), min(W, x + w + m), min(H, y + h + m)
    roi = residual[y0:y1, x0:x1]
    f = CANONICAL_CORE / longest
    size = (max(4, round(roi.shape[1] * f)), max(4, round(roi.shape[0] * f)))
    small = cv2.resize(roi, size, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_LINEAR)
    up = CANONICAL_SIZE / CANONICAL_CORE
    small = cv2.resize(small, None, fx=up, fy=up, interpolation=cv2.INTER_LINEAR)
    c = measure_blob(small, (0, 0, small.shape[1], small.shape[0]), min_level=0.5 * min_level)
    if c is None:
        return out
    c = _scale_blob(c, scale * longest / CANONICAL_SIZE)
    for key in ("area", "major", "minor", "angle", "solidity", "bright"):
        out[key] = c[key]
    out["shape"] = c["box"][2:]
    return out


def _scale_blob(b, k):
    """Küçültülmüş görüntüde ölçülen lekeyi tam çözünürlüğe taşır."""
    x, y, w, h = b["box"]
    b = dict(b)
    b["box"] = (int(x * k), int(y * k), int(round(w * k)), int(round(h * k)))
    b["centroid"] = ((b["centroid"][0] + 0.5) * k, (b["centroid"][1] + 0.5) * k)
    b["area"] *= k * k
    b["major"] *= k
    b["minor"] *= k
    return b


def _measure_against_ring(gray, labels, index, stat, scale, m=4):
    """
    Maskesi bilinen bir lekeyi, hemen çevresindeki halkanın medyan parlaklığına göre ölçer.
    (Arka plan tahmini gerektirmez: bulut ya da zemin önündeki nesnelerde de çalışır.)
    """
    H, W = gray.shape
    x, y, w, h, _ = stat
    x0, y0, x1, y1 = max(0, x - m), max(0, y - m), min(W, x + w + m), min(H, y + h + m)
    inside = labels[y0:y1, x0:x1] == index
    g = gray[y0:y1, x0:x1].astype(np.float32)
    ring = g[~cv2.dilate(inside.astype(np.uint8), _rect(3)).astype(bool)]
    diff = np.where(inside, g - (float(np.median(ring)) if ring.size else 0.0), 0.0)
    diff = diff.astype(np.float32)
    b = measure_normalized(diff, (0, 0, x1 - x0, y1 - y0), scale)
    if b is None:
        return None
    ox, oy = x0 * scale, y0 * scale
    bx, by, bw, bh = b["box"]
    b["box"] = (int(bx + ox), int(by + oy), bw, bh)
    b["centroid"] = (b["centroid"][0] + ox, b["centroid"][1] + oy)
    edge = max(np.abs(np.diff(g, axis=1)).max(initial=0), np.abs(np.diff(g, axis=0)).max(initial=0))
    b["sharp"] = float(edge / b["peak"])
    return b


def _inside(pt, box, margin=0):
    x, y, w, h = box
    return x - margin <= pt[0] <= x + w + margin and y - margin <= pt[1] <= y + h + margin


# --------------------------------------------------------------------------- #
#  Takip
# --------------------------------------------------------------------------- #
class Track:
    def __init__(self, track_id, det, max_trace):
        self.id = track_id
        self.trace = deque(maxlen=max_trace)        # ekranda çizilen rota (kamera telafili)
        self.obs = deque(maxlen=classifier.WINDOW)  # özellik geçmişi: tam görünen kareler
        self.cam = np.zeros(2)                      # birikmiş kamera kayması
        self.velocity = np.zeros(2)
        self.label = "ANALIZ"
        self.scores = {}
        self.evidence = np.zeros(len(classifier.CLASSES))
        self.features = None
        self.missed = 0
        self.hits = 0
        self.age = 0
        self.origin = det["centroid"]
        self.max_travel = 0.0
        self.sky_hits = 0
        self.rotor = deque(maxlen=60)   # pervane titreşimi ölçümleri (büyük hedeflerde)
        self._patch = None
        self.add(det)

    @property
    def color(self):
        return COLORS[self.label]

    def predicted_position(self):
        """Son hıza göre bir sonraki konum tahmini (hızlı hedefleri kaçırmamak için)."""
        x, y = self.trace[-1]
        k = min(self.missed + 1, 6)
        return x + self.velocity[0] * k, y + self.velocity[1] * k

    def shift(self, dx, dy):
        """Kamera hareketini telafi et: geçmiş konumları kamerayla birlikte kaydır."""
        self.trace = deque(((x + dx, y + dy) for x, y in self.trace), maxlen=self.trace.maxlen)
        self.origin = (self.origin[0] + dx, self.origin[1] + dy)
        self.cam += (dx, dy)
        x, y, w, h = self.box
        self.box = (int(round(x + dx)), int(round(y + dy)), w, h)

    def add(self, det):
        c = det["centroid"]
        if self.trace:
            step = (np.array(c) - self.trace[-1]) / (self.missed + 1)
            alpha = 0.5 if self.hits < 4 else 0.3
            self.velocity = (1 - alpha) * self.velocity + alpha * step
        self.box = det["box"]
        self.trace.append(c)
        self.missed = 0
        self.hits += 1
        self.sky_hits += det["source"] == "sky"
        self.max_travel = max(self.max_travel, math.hypot(c[0] - self.origin[0],
                                                          c[1] - self.origin[1]))
        if det["partial"]:
            return  # kadraj kenarında kırpılmış nesne: şekil ölçümü güvenilmez
        w, h = det.get("shape", det["box"][2:])
        self.obs.append((self.age, c[0] - self.cam[0], c[1] - self.cam[1], w, h, det["area"], det["major"], det["minor"], det["angle"],
                         det["solidity"], det["peak"], det["bright"], det["sharp"],
                         c[0], c[1], self.rotor[-1] if self.rotor else np.nan))
        if len(self.obs) >= classifier.MIN_HISTORY:
            self._classify()

    def measure_rotor(self, gray):
        """
        Pervane titreşimi: hedefin bu kareki görüntüsü bir önceki kareyle en iyi biçimde hizalanır
        (şablon eşleştirme), kalan normalize kare farkı ölçülür. Katı gövdeli uçakta ve kuşta fark
        küçüktür; dronun dönen pervaneleri ise her karede farklı göründüğü için fark büyüktür.
        Yalnızca yeterince büyük (>= ROTOR_MIN_SIZE px) hedeflerde anlamlıdır.
        """
        x, y, w, h = self.box
        if max(w, h) < ROTOR_MIN_SIZE or self.missed:
            self._patch = None
            return
        m = 6
        patch = gray[max(0, y - m):y + h + m, max(0, x - m):x + w + m]
        prev, self._patch = self._patch, patch
        if prev is None or patch.shape[0] < 12 or patch.shape[1] < 12:
            return
        prev = cv2.resize(prev, (patch.shape[1], patch.shape[0]), interpolation=cv2.INTER_AREA)
        search = cv2.copyMakeBorder(prev, 4, 4, 4, 4, cv2.BORDER_REPLICATE)
        score = cv2.matchTemplate(search, patch[2:-2, 2:-2], cv2.TM_SQDIFF_NORMED)
        self.rotor.append(float(score.min()))

    def _classify(self):
        self.features = classifier.compute_features(self.obs)
        # Kanıt biriktirme: tek bir karenin yanılması kararı değiştirmesin
        self.evidence = 0.97 * self.evidence + classifier.score(self.features, self.rotor)
        p = self.evidence / self.evidence.sum()
        self.scores = dict(zip(classifier.CLASSES, map(float, p)))
        best = classifier.CLASSES[int(np.argmax(p))]
        # Histerezis: etiket ancak belirgin bir üstünlükte değişir (titremeyi önler)
        if self.label == "ANALIZ" or self.scores[best] > self.scores[self.label] + 0.05:
            self.label = best

    def confirmed(self):
        """
        Hedef sayılma koşulu: gökyüzünde yalıtık duran nesne kısa bir doğrulama süresi sonunda;
        zemin önündeki hareketli leke ise ancak gerçekten yer değiştirdiyse gösterilir
        (yerinde sallanan ağaç dalları böylece elenir).
        """
        if self.hits < 5 or self.hits < 0.5 * self.age:
            return False
        if self.sky_hits >= 0.6 * self.hits:
            if self.features and self._is_clutter(self.features):
                return False
            return self.max_travel > 6 or self.hits >= 12
        return self.max_travel > max(30, 0.8 * max(self.box[2], self.box[3]))


    @staticmethod
    def _is_clutter(f):
        """Uçan nesne olmayan gökyüzü lekeleri: bulut parçası, uzak zemin dokusu, mercek lekesi."""
        if f["size"] > 30 and f["peak"] < 15:
            return True  # büyük ve çok soluk: bulut
        if f["speed"] < STATIC_SPEED and (
                f["peak"] < STATIC_MIN_PEAK or f["sharp"] < STATIC_MIN_SHARP
                or (f["peak"] < 1.4 * STATIC_MIN_PEAK and f["sharp"] < 1.25 * STATIC_MIN_SHARP)):
            return True  # yerinde duran, soluk ya da yumuşak kenarlı: bulut parçası / zemin
        if f["speed"] < SLOW_SPEED and f["sharp"] < SOFT_SHARP and f["peak"] < 1.4 * STATIC_MIN_PEAK:
            return True  # yavaş ve bulanık: odak dışı zemin dokusu (titreyen el kamerası)
        # Mercek üzerindeki toz: kamera ne yaparsa yapsın ekranda aynı noktada, aynı biçimde kalır
        return (f["n"] >= 45 and f["size"] < 18
                and (f["screen_std"] < 0.3 or (f["screen_std"] < 0.6 and f["scene_std"] > 4)))


class CentroidTracker:
    """
    Mesafe tabanlı çoklu nesne takibi. Tüm (iz, tespit) çiftleri mesafeye göre sıralanıp en
    yakından başlanarak eşleştirilir; eşleşmeyen iz max_missed kare boyunca hayatta tutulur.
    """

    def __init__(self, max_missed=12, max_trace=90):
        self.tracks = {}
        self.next_id = 0
        self.max_missed = max_missed
        self.max_trace = max_trace

    def update(self, detections):
        pairs = []
        for tid, tr in self.tracks.items():
            tr.age += 1
            px, py = tr.predicted_position()
            size = max(tr.box[2], tr.box[3])
            gate = 18 + 0.6 * size + 0.7 * math.hypot(*tr.velocity) + 3 * tr.missed
            if tr.hits < 3:
                gate += 15  # hızı henüz bilinmeyen yeni iz
            for di, det in enumerate(detections):
                d = math.hypot(det["centroid"][0] - px, det["centroid"][1] - py)
                ds = max(det["box"][2], det["box"][3])
                ratio = max(size, ds, 8) / max(min(size, ds), 8)
                if d < gate and ratio < 4:
                    pairs.append((d + 4 * (ratio - 1) - 0.3 * min(tr.hits, 20), tid, di))
        pairs.sort()

        used_tracks, used_dets = set(), set()
        for _, tid, di in pairs:
            if tid in used_tracks or di in used_dets:
                continue
            self.tracks[tid].add(detections[di])
            used_tracks.add(tid)
            used_dets.add(di)

        for tid in list(self.tracks):
            tr = self.tracks[tid]
            if tid not in used_tracks:
                tr.missed += 1
                if tr.missed > (self.max_missed if tr.hits > 8 else 3):
                    del self.tracks[tid]
        for di, det in enumerate(detections):
            if di not in used_dets:
                self.tracks[self.next_id] = Track(self.next_id, det, self.max_trace)
                self.next_id += 1
        return self.visible_tracks()

    def shift(self, dx, dy):
        for t in self.tracks.values():
            t.shift(dx, dy)

    def visible_tracks(self):
        """Doğrulanmış ve bu karede (ya da en çok 2 kare önce) görülmüş izler."""
        return [t for t in self.tracks.values() if t.missed <= 2 and t.confirmed()]


# --------------------------------------------------------------------------- #
#  Tespit hattı
# --------------------------------------------------------------------------- #
class DetectionPipeline:
    def __init__(self, min_pixels=8, warmup_frames=15, max_foreground_ratio=0.35, history=400,
                 scene_hist_threshold=0.25, scene_sharpness_ratio=3.0):
        """
        min_pixels          : bir hedefin sahip olması gereken min. piksel sayısı (1024 px ölçeğinde)
        warmup_frames       : MOG2 arka planı öğrenirken kare farkının kullanıldığı ilk kareler
        max_foreground_ratio: zamansal ön plan bunu aşarsa (sarsıntı, sahne değişimi) o kare atlanır
        """
        self.min_pixels = min_pixels
        self.warmup_frames = warmup_frames
        self.max_foreground_ratio = max_foreground_ratio
        self.history = history
        self.scene_hist_threshold = scene_hist_threshold
        self.scene_sharpness_ratio = scene_sharpness_ratio
        self.k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        self._prev_scene = None
        self.scene_changes = 0
        self.tracker = None
        self.reset()

    def reset(self):
        self.bg = self._new_background_model()
        next_id = self.tracker.next_id if self.tracker else 0
        self.tracker = CentroidTracker()
        self.tracker.next_id = next_id  # sıfırlamadan sonra da ID'ler tekrar etmesin
        self.frame_idx = 0
        self.bg_age = 0
        self._bg_stale = False
        self._overflow_frames = 0
        self.camera_moving = False
        self.camera_shift = (0.0, 0.0)
        self._prev_motion = None
        self._hann = None
        self._shift_mags = deque(maxlen=5)
        self._gray_hist = deque(maxlen=2)
        self._last_shift = (0.0, 0.0)

    def _new_background_model(self):
        # detectShadows=True: gölgeler 127 ile işaretlenir ve sonra eşiklenerek atılır
        return cv2.createBackgroundSubtractorMOG2(history=self.history, varThreshold=40,
                                                  detectShadows=True)

    # ---- sahne ve kamera ---------------------------------------------------- #
    def _is_scene_change(self, gray):
        """Kurgu kesmesi / ani odak değişimi: histogram (Bhattacharyya) ve keskinlik (Laplace)."""
        small = cv2.resize(gray, (256, 144), interpolation=cv2.INTER_AREA)
        hist = cv2.calcHist([small], [0], None, [32], [0, 256])
        hist = cv2.GaussianBlur(hist, (1, 5), 0)
        sharp = float(cv2.Laplacian(small, cv2.CV_32F).var()) + 5.0
        prev, self._prev_scene = self._prev_scene, (hist, sharp)
        if prev is None:
            return False
        dist = cv2.compareHist(prev[0], hist, cv2.HISTCMP_BHATTACHARYYA)
        ratio = max(sharp, prev[1]) / min(sharp, prev[1])
        return dist > self.scene_hist_threshold or ratio > self.scene_sharpness_ratio

    def _estimate_camera_shift(self, gray):
        """
        Ardışık karelerin faz korelasyonu (Fourier uzayında çapraz güç spektrumu).
        Takip edilen hedefler maskelenir ki kamera yerine hedefin hareketi ölçülmesin.
        """
        k = MOTION_WIDTH / float(gray.shape[1])
        size = (MOTION_WIDTH, int(round(gray.shape[0] * k)))
        small = cv2.resize(gray, size, interpolation=cv2.INTER_AREA).astype(np.float32)
        small = cv2.GaussianBlur(small, (0, 0), 1.2)
        prev, self._prev_motion = self._prev_motion, small
        if prev is None or prev.shape != small.shape:
            return 0.0, 0.0
        a, b = prev.copy(), small.copy()
        for t in self.tracker.tracks.values():
            if t.hits < 3:
                continue
            x, y, w, h = t.box
            x0, y0 = max(0, int((x - 15) * k)), max(0, int((y - 15) * k))
            x1, y1 = max(0, int((x + w + 15) * k) + 1), max(0, int((y + h + 15) * k) + 1)
            if b[y0:y1, x0:x1].size:
                fill = float(np.median(b[y0:y1, x0:x1]))
                a[y0:y1, x0:x1] = fill
                b[y0:y1, x0:x1] = fill
        if float(cv2.Laplacian(b, cv2.CV_32F).std()) < 0.35:
            return 0.0, 0.0  # dokusuz gökyüzü: kayma ölçülemez
        if self._hann is None or self._hann.shape != small.shape:
            self._hann = cv2.createHanningWindow(size, cv2.CV_32F)
        (dx, dy), response = cv2.phaseCorrelate(a, b, self._hann)
        if response < 0.08 or math.hypot(dx, dy) > MOTION_WIDTH / 6:
            return 0.0, 0.0  # güvenilmez tepe: kayma yok say
        return dx / k, dy / k

    # ---- uzamsal tespit (gökyüzü) -------------------------------------------- #
    def _ground_mask(self, half):
        """
        Dokulu zemin maskesi (1/8 çözünürlük): ince ayrıntının (yüksek frekans) yoğun olduğu ve
        kadraj kenarına bağlı geniş bölgeler (ağaç, bina, tarla). Bulutlarda ince ayrıntı yoktur;
        gökyüzündeki yalıtık hedefler ise kenara bağlı geniş bir bölge oluşturmaz.
        """
        a = (cv2.absdiff(half, cv2.GaussianBlur(half, (0, 0), 2)) > 4).astype(np.uint8) * 255
        small = cv2.resize(a, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
        density = cv2.blur(small, (7, 7))
        tex = (density > 0.13 * 255).astype(np.uint8)
        tex = cv2.morphologyEx(tex, cv2.MORPH_CLOSE, _rect(9))
        n, lab, st, _ = cv2.connectedComponentsWithStats(tex)
        out = np.zeros_like(tex)
        H, W = tex.shape
        for i in range(1, n):
            x, y, w, h, area = st[i]
            at_edge = x <= 1 or y <= 1 or x + w >= W - 1 or y + h >= H - 1
            if (at_edge and area > 0.012 * H * W) or area > 0.12 * H * W:
                out[lab == i] = 1
        out = cv2.dilate(out, _rect(3))
        # Gökyüzü üst kenara ulaşır: zeminin içinde/altında kalan boşluklar da zemindir
        n, lab, st, _ = cv2.connectedComponentsWithStats((out == 0).astype(np.uint8), connectivity=4)
        for i in range(1, n):
            x, y, w, h, area = st[i]
            if y > 1 and (area < 0.05 * H * W or (y + h >= H - 1 and y > 0.4 * H)):
                out[lab == i] = 1
        return out

    @staticmethod
    def _background_estimate(gray, k):
        """
        k pikselden küçük nesneleri silinmiş gökyüzü. Açılış parlak, kapanış koyu nesneyi siler;
        ikisinin iki sıradaki zincirinin ortalaması her iki türü de temizler. Bu tahminin
        görüntüden farkı, işaretli bir top-hat (+) / black-hat (-) dönüşümüdür.
        """
        ker = _rect(k)
        oc = cv2.morphologyEx(cv2.morphologyEx(gray, cv2.MORPH_OPEN, ker), cv2.MORPH_CLOSE, ker)
        co = cv2.morphologyEx(cv2.morphologyEx(gray, cv2.MORPH_CLOSE, ker), cv2.MORPH_OPEN, ker)
        s = k // 2 | 1
        return cv2.blur(cv2.addWeighted(oc, 0.5, co, 0.5, 0).astype(np.float32), (s, s))

    def _spatial_candidates(self, gray):
        """İki ölçekli top-hat / black-hat ile gökyüzündeki yalıtık nesneler."""
        H, W = gray.shape
        half = cv2.resize(gray, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
        base = self._background_estimate(half, 25)
        ground = self._ground_mask(half)
        resid = gray - cv2.resize(base, (W, H), interpolation=cv2.INTER_LINEAR)
        ground_full = cv2.resize(ground, (W, H), interpolation=cv2.INTER_NEAREST)
        sky = ground_full == 0
        if sky.mean() < 0.02:
            return [], ground_full, np.zeros((H, W), np.uint8)
        # Eşikler gürültüden (medyan mutlak sapma) otomatik belirlenir
        sigma = 1.4826 * float(np.median(np.abs(resid[::4, ::4][sky[::4, ::4]])))
        low = float(np.clip(3.5 * sigma, 4.0, 14.0))
        high = float(np.clip(6.0 * sigma, 9.0, 28.0))

        mask = ((np.abs(resid) > low) & sky).astype(np.uint8) * 255
        if cv2.countNonZero(mask) > CLOUDY_RATIO * np.count_nonzero(sky):
            # Bulutlu gökyüzü: top-hat bulut lekelerine de yanıt verir, kenar keskinliğine geç
            dets, sharp_mask = self._sharp_candidates(half, ground)
            return dets, ground_full, cv2.resize(sharp_mask, (W, H), interpolation=cv2.INTER_NEAREST)
        # --- küçük ölçek: ~50 px'e kadar nesneler ---
        joined = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, _rect(9))  # gövde + pervane parçaları
        small = self._components(joined, resid, high, low, ground_full, 1.0, 64)
        # --- büyük ölçek: ~50-300 px nesneler (1/4 çözünürlük) ---
        q = cv2.resize(gray, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        p = 40
        qp = cv2.copyMakeBorder(q, p, p, p, p, cv2.BORDER_REPLICATE)
        rq = (qp - self._background_estimate(qp, 75))[p:-p, p:-p]
        gq = cv2.resize(ground, (rq.shape[1], rq.shape[0]), interpolation=cv2.INTER_NEAREST)
        mq = ((np.abs(rq) > max(12.0, low)) & (gq == 0)).astype(np.uint8) * 255
        mq = cv2.morphologyEx(mq, cv2.MORPH_CLOSE, _rect(5))
        big = [b for b in self._components(mq, rq, max(25.0, high), 12.0, gq, 4.0, 400)
               if max(b["box"][2:]) >= 44]
        dets = big + [d for d in small if not any(_inside(d["centroid"], b["box"], 12) for b in big)]
        return dets, ground_full, mask

    def _sharp_candidates(self, half, ground):
        """
        Bulutlu gökyüzünde tespit (1/2 çözünürlük): bulutlar yumuşak, uçan nesneler keskin kenarlıdır.
        Yüksek geçiren süzgeçle (görüntü - Gauss) yalnızca keskin ayrıntılar bırakılır, kapanışla
        birleştirilir; nesne, hemen çevresindeki halkanın medyanına göre ölçülür.
        """
        H, W = half.shape
        detail = cv2.absdiff(half, cv2.GaussianBlur(half, (0, 0), 3))
        sky = cv2.resize(ground, (W, H), interpolation=cv2.INTER_NEAREST) == 0
        noise = 1.4826 * float(np.median(detail[sky]))
        mask = ((detail > max(9.0, 6 * noise)) & sky).astype(np.uint8) * 255
        blob = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, _rect(9))
        n, lab, st, _ = cv2.connectedComponentsWithStats(blob, connectivity=8)
        out = []
        for i in np.argsort(-st[1:, cv2.CC_STAT_AREA])[:60] + 1:
            x, y, w, h, area = st[i]
            if area * 4 < self.min_pixels or max(w, h) > 0.5 * max(W, H):
                continue
            if not sky[max(0, y - 1):y + h + 1, max(0, x - 1):x + w + 1].all():
                continue
            b = _measure_against_ring(half, lab, i, st[i], 2.0)
            if b is None or b["peak"] < 25 or b["sharp"] < 0.3 or b["area"] < self.min_pixels:
                continue
            b["partial"] = bool(x <= 1 or y <= 1 or x + w >= W - 1 or y + h >= H - 1)
            b["source"] = "sky"
            out.append(b)
        return out, mask

    def _components(self, mask, resid, high, low, ground, scale, max_size):
        """İkili maskedeki bileşenlerden nesne ölçütlerini sağlayanları ölçer."""
        n, _, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        H, W = mask.shape
        order = np.argsort(-st[1:, cv2.CC_STAT_AREA])[:300] + 1
        out = []
        for i in order:
            x, y, w, h, area = st[i]
            if max(w, h) * scale > max_size or area * scale * scale < self.min_pixels * 0.5:
                continue
            # zemine değen parça (direk ucu, dal) yalıtık değildir
            if ground[max(0, y - 2):y + h + 2, max(0, x - 2):x + w + 2].any():
                continue
            b = measure_normalized(resid, (x, y, w, h), scale, min_level=low)
            if b is None or b["peak"] < high or b["area"] < self.min_pixels:
                continue
            # Bulut kenarı elemesi: gerçek nesnenin kenarı keskin, bulutunki yumuşaktır
            roi = resid[max(0, y - 2):y + h + 2, max(0, x - 2):x + w + 2]
            edge = max(np.abs(np.diff(roi, axis=1)).max(initial=0),
                       np.abs(np.diff(roi, axis=0)).max(initial=0))
            if edge < (0.16 if scale == 1.0 else 0.35) * b["peak"]:
                continue
            b["sharp"] = float(edge / b["peak"])
            m = 1 if scale == 1.0 else 0
            b["partial"] = bool(x <= m or y <= m or x + w >= W - m or y + h >= H - m)
            b["source"] = "sky"
            out.append(b)
        return out

    # ---- zamansal tespit ------------------------------------------------------ #
    def _frame_difference(self, gray, shift):
        """
        Hareket telafili üç kare farkı: t-1 ve t-2 kamera kaymasına göre hizalanır;
        |t-(t-1)| VE |t-(t-2)| birlikte eşiği aşan pikseller hareketlidir.
        """
        if len(self._gray_hist) < 2:
            return np.zeros_like(gray)
        g2, g1 = self._gray_hist
        H, W = gray.shape
        s1 = shift
        s2 = (shift[0] + self._last_shift[0], shift[1] + self._last_shift[1])
        d = []
        for g, s in ((g1, s1), (g2, s2)):
            m = np.float32([[1, 0, s[0]], [0, 1, s[1]]])
            d.append(cv2.absdiff(gray, cv2.warpAffine(g, m, (W, H),
                                                      borderMode=cv2.BORDER_REPLICATE)))
        sigma = 1.4826 * float(np.median(d[0][::4, ::4]))
        thr = max(15.0, 4.0 * sigma)
        fg = ((d[0] > thr) & (d[1] > thr)).astype(np.uint8) * 255
        b = int(math.ceil(max(map(abs, s1 + s2)))) + 2  # hizalama sonrası geçersiz kenar bandı
        fg[:b], fg[-b:], fg[:, :b], fg[:, -b:] = 0, 0, 0, 0
        return fg

    def _mog2_foreground(self, frame):
        if self._bg_stale:  # kamera durdu: eski model geçersiz, yeniden öğren
            self.bg = self._new_background_model()
            self.bg_age = 0
            self._bg_stale = False
        self.bg_age += 1
        return self.bg.apply(frame, learningRate=1.0 / min(self.bg_age, self.history))

    def _temporal_candidates(self, frame_half, shift):
        gray = cv2.cvtColor(frame_half, cv2.COLOR_BGR2GRAY)
        s = (shift[0] / 2, shift[1] / 2)
        if self.camera_moving:
            self._bg_stale = True
            fg = self._frame_difference(gray, s)
        else:
            fg = self._mog2_foreground(frame_half)
            if self.bg_age <= self.warmup_frames:
                fg = self._frame_difference(gray, s)
        self._gray_hist.append(gray)
        self._last_shift = s
        _, fg = cv2.threshold(fg, 254, 255, cv2.THRESH_BINARY)       # gölgeleri (127) at
        clean = cv2.morphologyEx(fg, cv2.MORPH_OPEN, self.k3)        # tuz-biber gürültüsü
        if cv2.countNonZero(clean) > self.max_foreground_ratio * clean.size:
            self._overflow_frames += 1
            if self._overflow_frames >= 5:
                self._bg_stale = True  # model sahneye uymuyor: yeniden öğren
                self._overflow_frames = 0
            return [], clean
        self._overflow_frames = 0
        blob = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, _rect(11))   # kopuk parçaları birleştir
        n, lab, st, _ = cv2.connectedComponentsWithStats(blob, connectivity=8)
        H, W = clean.shape
        dets = []
        for i in np.argsort(-st[1:, cv2.CC_STAT_AREA])[:40] + 1:
            x, y, w, h, area = st[i]
            if area < self.min_pixels or max(w, h) > 0.7 * W:
                continue
            b = _measure_against_ring(gray, lab, i, st[i], 2.0)
            if b is None:
                continue
            b["partial"] = bool(x <= 1 or y <= 1 or x + w >= W - 1 or y + h >= H - 1)
            b["source"] = "motion"
            dets.append(b)
        return dets, clean

    # ---- ana döngü ------------------------------------------------------------ #
    def detect(self, frame):
        """Bir kareden tespit listesi ve ara maskeleri döndürür."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if self._is_scene_change(gray):
            self.scene_changes += 1
            self.reset()
        self.frame_idx += 1

        shift = self._estimate_camera_shift(gray)
        self.camera_shift = shift
        self._shift_mags.append(math.hypot(*shift))
        med = float(np.median(self._shift_mags))
        if not self.camera_moving and med > CAM_MOVE_ON:
            self.camera_moving = True
        elif self.camera_moving and med < CAM_MOVE_OFF:
            self.camera_moving = False
        if math.hypot(*shift) > 0.05:
            self.tracker.shift(*shift)

        sky, ground, sky_mask = self._spatial_candidates(gray)
        H, W = gray.shape
        frame_half = cv2.resize(frame, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
        motion, fg = self._temporal_candidates(frame_half, shift)
        if len(motion) > (3 if self.camera_moving else 12):
            motion = []  # kamera kayması/rüzgâr: sahnenin kendisi kıpırdıyor, hedef değil
        # Büyük bir hareketli nesnenin içindeki küçük gökyüzü adayları onun parçalarıdır
        for m in motion:
            if not m["partial"] or m["box"][2] > 60:
                sky = [s for s in sky if not (_inside(s["centroid"], m["box"], 6)
                                              and m["box"][2] * m["box"][3] > MERGE_RATIO
                                              * s["box"][2] * s["box"][3])]
        # Gökyüzü adayının ölçümü daha hassastır; hareket adayı yalnızca kalanları tamamlar
        motion = [m for m in motion
                  if not any(_inside(s["centroid"], m["box"], 10)
                             or _inside(m["centroid"], s["box"], 14) for s in sky)]
        fg_full = cv2.resize(fg, (W, H), interpolation=cv2.INTER_NEAREST)
        masks = {"clean": cv2.bitwise_or(fg_full, sky_mask), "sky": sky_mask, "motion": fg_full,
                 "ground": ground * 255}
        return sky + motion, masks

    def process(self, frame):
        detections, masks = self.detect(frame)
        tracks = self.tracker.update(detections)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
        for t in self.tracker.tracks.values():
            if t.hits >= 3:
                t.measure_rotor(gray)
        return tracks, masks


# --------------------------------------------------------------------------- #
#  Çizim
# --------------------------------------------------------------------------- #
def draw_tracks(frame, tracks):
    counts = Counter()
    for t in tracks:
        color = t.color
        counts[t.label] += 1
        pts = [(int(x), int(y)) for x, y in t.trace]
        for i in range(1, len(pts)):   # rota: eskiden yeniye kalınlaşan çizgi
            cv2.line(frame, pts[i - 1], pts[i], color, 1 + (3 * i) // len(pts), cv2.LINE_AA)
        x, y, w, h = t.box
        pad = 6
        cv2.rectangle(frame, (x - pad, y - pad), (x + w + pad, y + h + pad), color, 2)
        text = f"#{t.id} {t.label}"
        if t.scores:
            text += f" %{100 * t.scores[t.label]:.0f}"
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
        tx = int(np.clip(x - pad, 0, max(0, frame.shape[1] - tw - 6)))
        ty = y - pad - 8 if y - pad - 8 > 15 else y + h + pad + 18
        cv2.rectangle(frame, (tx, ty - th - 4), (tx + tw + 4, ty + 5), (25, 25, 25), -1)
        cv2.putText(frame, text, (tx + 2, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 1,
                    cv2.LINE_AA)
    return counts


def draw_hud(frame, counts, fps=None, extra=None):
    panel = frame[10:50, 10:440]
    panel[:] = (panel * 0.35 + 13).astype(np.uint8)  # yarı saydam koyu şerit
    for name, x in (("DRONE", 20), ("KUS", 135), ("UCAK", 235)):
        cv2.putText(frame, f"{name}: {counts.get(name, 0)}", (x, 37),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLORS[name], 2)
    if fps is not None:
        cv2.putText(frame, f"FPS: {fps:.0f}", (350, 37), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (220, 220, 220), 1)
    if extra:
        cv2.putText(frame, extra, (12, frame.shape[0] - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                    (230, 230, 230), 1)
