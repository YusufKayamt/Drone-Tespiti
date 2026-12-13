"""
Drone / Kuş / Uçak tespit çekirdeği.

Görüntü işleme hattı (her kare için):
  1. Boyut normalizasyonu  : En-boy oranı korunarak genişlik 1024 px'e getirilir.
  2. Arka plan çıkarma     : MOG2 ile hareketli pikseller bulunur, gölgeler (127) atılır.
  3. Morfolojik işlemler   :
       - Açma (opening, 3x3)       -> tuz-biber gürültüsünü siler  => "temiz maske"
       - Genişletme + kapanma       -> parçalı nesneyi tek lekeye birleştirir => "leke maskesi"
  4. Kontur + kutu birleştirme : Leke maskesinden aday bölgeler çıkarılır.
  5. Sıkı kutu (tight box)     : Her bölgede temiz maskedeki gerçek piksellerin kutusu alınır.
                                 (Genişletme kutuyu şişirdiği için özellikler buradan ölçülür.)
  6. Takip                     : Global açgözlü eşleştirme + kayıp kare toleransı.
  7. Sınıflandırma             : Kural tabanlı (en-boy oranı, kanat çırpma, doğrusallık, hız)
                                 + son kararların çoğunluk oylaması.
"""
import math
from collections import Counter, deque

import cv2
import numpy as np

TARGET_WIDTH = 1024

# BGR renkleri
COLORS = {
    "DRONE": (0, 0, 255),     # Kırmızı
    "KUS": (255, 140, 30),    # Mavi (koyu zeminde okunabilir ton)
    "UCAK": (0, 215, 255),    # Sarı / turuncu
    "ANALIZ": (200, 200, 200),  # Gri: henüz yeterli geçmiş yok
}

# Sınıflandırma eşikleri (1024 px genişlik ve ~30 fps için ayarlandı)
MIN_HISTORY = 8          # karar vermek için gereken minimum kare sayısı
FLAP_MIN_SIGN_CHANGES = 3
FLAP_MIN_REL_STD = 0.15  # yükseklik std / ortalama yükseklik
PLANE_MIN_LINEARITY = 0.95
PLANE_MIN_SPEED = 6.0    # px / kare
PLANE_MIN_AR = 1.60
PLANE_MAX_SPEED_CV = 0.25  # hız değişkenlik katsayısı: uçak sabit hızla uçar


# Kamera hareketi
MOTION_WIDTH = 256       # faz korelasyonu bu genişlikte yapılır (hız için)
CAM_MOVE_ON = 1.5        # medyan kayma (px/kare) bunu aşarsa "hareketli kamera" modu
CAM_MOVE_OFF = 0.6       # bunun altına inerse tekrar "sabit kamera" modu


def resize_keep_aspect(frame, target_width=TARGET_WIDTH):
    """En-boy oranını bozmadan genişliği target_width yapar."""
    h, w = frame.shape[:2]
    if w == target_width:
        return frame
    scale = target_width / float(w)
    interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    return cv2.resize(frame, (target_width, int(round(h * scale))), interpolation=interp)


# --------------------------------------------------------------------------- #
#  Sınıflandırma
# --------------------------------------------------------------------------- #
def compute_features(sizes, centroids):
    """Bir izin boyut ve konum geçmişinden kinematik/morfolojik özellikleri çıkarır."""
    ws = np.array([s[0] for s in sizes], dtype=float)
    hs = np.array([s[1] for s in sizes], dtype=float)

    # Zamanla yumuşatılmış en-boy oranı (medyan: anlık sıçramalara dayanıklı)
    ar = float(np.median(ws[-15:] / np.maximum(hs[-15:], 1.0)))

    # Kanat çırpma: yükseklik dalgalanmasının yön değiştirme sayısı ve genliği
    h_win = hs[-20:]
    mean_h = max(float(h_win.mean()), 1.0)
    diffs = np.diff(h_win)
    sig = diffs[np.abs(diffs) >= max(2.0, 0.08 * mean_h)]
    sign_changes = int(np.sum(sig[1:] * sig[:-1] < 0)) if len(sig) > 1 else 0
    rel_std = float(h_win.std() / mean_h)

    # Rota doğrusallığı (düz mesafe / kat edilen yol) ve hız
    pts = np.array(list(centroids)[-20:], dtype=float)
    if len(pts) >= 2:
        steps = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        path = float(steps.sum())
        linearity = float(np.linalg.norm(pts[-1] - pts[0]) / (path + 1e-5))
        speed = float(steps[-6:].mean())
        speed_cv = float(steps[-12:].std() / (steps[-12:].mean() + 1e-5))
    else:
        linearity, speed, speed_cv = 0.0, 0.0, 1.0

    return {
        "ar": ar,
        "sign_changes": sign_changes,
        "rel_std": rel_std,
        "linearity": linearity,
        "speed": speed,
        "speed_cv": speed_cv,
    }


def classify_features(f):
    """
    Kural tabanlı karar:
      KUS   : kanat çırpma (yükseklikte belirgin ve tekrarlı osilasyon)
              (Yalnızca en-boy oranına bakılmaz: alttan görülen drone da kare görünür.)
      UCAK  : doğrusal + hızlı + sabit hızlı rota VE yatay ince-uzun gövde
      DRONE : diğer katı gövdeli hedefler (asılı kalabilir, yön değiştirebilir)
    """
    is_flapping = (f["sign_changes"] >= FLAP_MIN_SIGN_CHANGES
                   and f["rel_std"] >= FLAP_MIN_REL_STD)
    if is_flapping:
        return "KUS"
    if (f["linearity"] >= PLANE_MIN_LINEARITY and f["speed"] >= PLANE_MIN_SPEED
            and f["speed_cv"] <= PLANE_MAX_SPEED_CV and f["ar"] >= PLANE_MIN_AR):
        return "UCAK"
    return "DRONE"


# --------------------------------------------------------------------------- #
#  Takip
# --------------------------------------------------------------------------- #
class Track:
    def __init__(self, track_id, box, centroid, max_trace):
        self.id = track_id
        self.box = box
        self.centroids = deque([centroid], maxlen=max_trace)
        # Özellik geçmişi yalnızca tamamen görünen karelerden tutulur
        self.sizes = deque(maxlen=max_trace)
        self.feat_centroids = deque(maxlen=max_trace)
        self.votes = deque(maxlen=15)
        self.label = "ANALIZ"
        self.features = None
        self.missed = 0
        self.hits = 1
        self.origin = centroid
        self.max_travel = 0.0  # başlangıçtan en uzak mesafe (gerçekten hareket etti mi?)

    @property
    def color(self):
        return COLORS[self.label]

    def predicted_position(self):
        """Son hıza göre bir sonraki konum tahmini (hızlı hedefleri kaçırmamak için)."""
        x, y = self.centroids[-1]
        if len(self.centroids) >= 2:
            px, py = self.centroids[-2]
            k = self.missed + 1
            return x + (x - px) * k, y + (y - py) * k
        return x, y

    def shift(self, dx, dy):
        """Kamera hareketini telafi et: geçmiş konumları kamerayla birlikte kaydır."""
        self.centroids = deque(((x + dx, y + dy) for x, y in self.centroids),
                               maxlen=self.centroids.maxlen)
        self.feat_centroids = deque(((x + dx, y + dy) for x, y in self.feat_centroids),
                                    maxlen=self.feat_centroids.maxlen)
        self.origin = (self.origin[0] + dx, self.origin[1] + dy)
        x, y, w, h = self.box
        self.box = (int(round(x + dx)), int(round(y + dy)), w, h)

    def add(self, box, centroid, partial=False):
        self.box = box
        self.centroids.append(centroid)
        self.missed = 0
        self.hits += 1
        self.max_travel = max(self.max_travel, math.hypot(centroid[0] - self.origin[0],
                                                          centroid[1] - self.origin[1]))
        if partial:
            return  # kadraj kenarında kırpılmış nesne: boyut/hız ölçümü güvenilmez
        self.sizes.append((box[2], box[3]))
        self.feat_centroids.append(centroid)
        if len(self.sizes) >= MIN_HISTORY:
            self.features = compute_features(self.sizes, self.feat_centroids)
            self.votes.append(classify_features(self.features))
            self.label = Counter(self.votes).most_common(1)[0][0]


class CentroidTracker:
    """
    Mesafe tabanlı çoklu nesne takibi.
    Tüm (iz, tespit) çiftleri mesafeye göre sıralanıp en yakından başlanarak
    eşleştirilir; eşleşmeyen iz max_missed kare boyunca hayatta tutulur.
    """

    def __init__(self, max_distance=100, max_missed=10, max_trace=60, min_hits=3):
        self.tracks = {}
        self.next_id = 0
        self.max_distance = max_distance
        self.max_missed = max_missed
        self.max_trace = max_trace
        self.min_hits = min_hits

    def update(self, detections):
        pairs = []
        for tid, tr in self.tracks.items():
            px, py = tr.predicted_position()
            for di, det in enumerate(detections):
                cx, cy = det["centroid"]
                d = math.hypot(cx - px, cy - py)
                if d < self.max_distance:
                    pairs.append((d, tid, di))
        pairs.sort()

        used_tracks, used_dets = set(), set()
        for _, tid, di in pairs:
            if tid in used_tracks or di in used_dets:
                continue
            det = detections[di]
            self.tracks[tid].add(det["box"], det["centroid"], det.get("partial", False))
            used_tracks.add(tid)
            used_dets.add(di)

        for tid in list(self.tracks):
            if tid not in used_tracks:
                self.tracks[tid].missed += 1
                if self.tracks[tid].missed > self.max_missed:
                    del self.tracks[tid]

        for di, det in enumerate(detections):
            if di not in used_dets:
                track = Track(self.next_id, det["box"], det["centroid"], self.max_trace)
                if not det.get("partial", False):
                    track.sizes.append((det["box"][2], det["box"][3]))
                    track.feat_centroids.append(det["centroid"])
                self.tracks[self.next_id] = track
                self.next_id += 1

        return self.visible_tracks()

    def shift(self, dx, dy):
        for t in self.tracks.values():
            t.shift(dx, dy)

    def visible_tracks(self):
        """Bu karede görülen ve en az min_hits kez doğrulanmış izler."""
        return [t for t in self.tracks.values() if t.missed == 0 and t.hits >= self.min_hits]


# --------------------------------------------------------------------------- #
#  Tespit hattı
# --------------------------------------------------------------------------- #
def merge_close_boxes(boxes, max_dist_x=40, max_dist_y=20):
    """Birbirine yakın kutuları (ör. gövde + pervane parçaları) tek kutuda birleştirir."""
    boxes = list(boxes)
    merged = True
    while merged:
        merged = False
        out = []
        while boxes:
            x1, y1, w1, h1 = boxes.pop()
            i = 0
            while i < len(boxes):
                x2, y2, w2, h2 = boxes[i]
                gap_x = max(0, max(x1, x2) - min(x1 + w1, x2 + w2))
                gap_y = max(0, max(y1, y2) - min(y1 + h1, y2 + h2))
                if gap_x <= max_dist_x and gap_y <= max_dist_y:
                    nx, ny = min(x1, x2), min(y1, y2)
                    w1 = max(x1 + w1, x2 + w2) - nx
                    h1 = max(y1 + h1, y2 + h2) - ny
                    x1, y1 = nx, ny
                    boxes.pop(i)
                    merged = True
                else:
                    i += 1
            out.append((x1, y1, w1, h1))
        boxes = out
    return boxes


def _gradient(gray):
    """Sobel gradyan büyüklüğü (kenar enerjisi)."""
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.magnitude(gx, gy)


class DetectionPipeline:
    def __init__(self, min_pixels=25, warmup_frames=15, max_foreground_ratio=0.35,
                 selective_update=True, protect_min_hits=10, protect_min_travel=30,
                 ghost_ratio=1.5, history=500, scene_hist_threshold=0.10,
                 scene_sharpness_ratio=2.0):
        """
        min_pixels          : temiz maskede bir hedefin sahip olması gereken min. piksel sayısı
        warmup_frames       : MOG2 arka planı öğrenirken tespit yapılmayan ilk kareler
        max_foreground_ratio: ön plan oranı bunu aşarsa (kamera sarsıntısı, sahne değişimi)
                              o kare tespit için kullanılmaz
        """
        self.min_pixels = min_pixels
        self.selective_update = selective_update
        self.protect_min_hits = protect_min_hits
        self.protect_min_travel = protect_min_travel
        self.history = history
        self.freeze_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        self.ghost_ratio = ghost_ratio
        self.warmup_frames = warmup_frames
        self.max_foreground_ratio = max_foreground_ratio
        self.open_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        self.dilate_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 11))
        self.close_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (40, 20))
        self.scene_hist_threshold = scene_hist_threshold
        self.scene_sharpness_ratio = scene_sharpness_ratio
        self._prev_scene = None
        self.scene_changes = 0
        self._overflow_frames = 0
        self.tracker = None
        self.reset()

    def reset(self):
        # history=500: arka plan modelinin hafızası, varThreshold=50: ön plan eşiği,
        # detectShadows=True: gölgeler 127 değeriyle işaretlenir (sonra atılır)
        self.bg = cv2.createBackgroundSubtractorMOG2(history=self.history, varThreshold=50,
                                                     detectShadows=True)
        next_id = self.tracker.next_id if self.tracker else 0
        self.tracker = CentroidTracker()
        self.tracker.next_id = next_id  # sıfırlamadan sonra da ID'ler tekrar etmesin
        self.frame_idx = 0
        # Kamera hareketi / kare farkı durumu
        self.bg_age = 0               # MOG2 modelinin yaşı (kare)
        self._bg_stale = False        # kamera hareket ettiyse model geçersizdir
        self.camera_moving = False
        self.camera_shift = (0.0, 0.0)
        self._prev_motion = None
        self._hann = None
        self._shift_mags = deque(maxlen=5)
        self._gray_hist = deque(maxlen=2)
        self._last_shift = (0.0, 0.0)

    def _is_scene_change(self, frame):
        """
        Sahne değişimi tespiti (kurgu kesmesi, odak değişimi, pozlama sıçraması).
        Ardışık karelerin parlaklık histogramları (Bhattacharyya mesafesi) çok farklıysa
        ya da görüntü keskinliği (Laplace varyansı) birden katlanırsa arka plan modeli
        geçersiz olmuştur.
        """
        small = cv2.cvtColor(cv2.resize(frame, (256, 144), interpolation=cv2.INTER_AREA),
                             cv2.COLOR_BGR2GRAY)
        hist = cv2.calcHist([small], [0], None, [32], [0, 256])
        sharp = float(cv2.Laplacian(small, cv2.CV_32F).var()) + 1.0
        prev, self._prev_scene = self._prev_scene, (hist, sharp)
        if prev is None:
            return False
        hist_dist = cv2.compareHist(prev[0], hist, cv2.HISTCMP_BHATTACHARYYA)
        sharp_ratio = max(sharp, prev[1]) / min(sharp, prev[1])
        return hist_dist > self.scene_hist_threshold or sharp_ratio > self.scene_sharpness_ratio

    def _protected_regions(self, shape, pad=25):
        """Korunacak bölgeler: yeterince doğrulanmış VE gerçekten yer değiştirmiş izler
        (yerinde sallanan ağaç gibi yanlış alarmlar korunmaz)."""
        if self.bg_age <= self.warmup_frames:
            return []
        H, W = shape[:2]
        regions = []
        for t in self.tracker.tracks.values():
            if t.hits < self.protect_min_hits or t.max_travel < self.protect_min_travel:
                continue
            px, py = t.predicted_position()
            w, h = t.box[2], t.box[3]
            x0 = int(max(0, px - w / 2 - pad))
            y0 = int(max(0, py - h / 2 - pad))
            x1 = int(min(W, px + w / 2 + pad))
            y1 = int(min(H, py + h / 2 + pad))
            if x1 > x0 and y1 > y0:
                regions.append((x0, y0, x1, y1))
        return regions

    @staticmethod
    def _noise_sigma(frame, bg_img):
        """Sensör gürültüsünün sağlam (robust) tahmini: medyan mutlak sapma."""
        d = cv2.absdiff(frame[::4, ::4], bg_img[::4, ::4]).astype(np.float32)
        return float(np.clip(1.4826 * np.median(d), 0.5, 10.0))

    def _remove_ghosts(self, mask, frame, bg_img):
        """
        Hayalet (ghost) bastırma: arka plana karışmış bir nesne yerinden ayrılınca
        eski konumunda sahte ön plan oluşur. Gerçek nesnenin kenarları ŞU ANKİ karede,
        hayaletin kenarları ise yalnızca ARKA PLAN görüntüsünde bulunur.
        Bileşenin kenar enerjisi arka planda belirgin şekilde yüksekse hayalettir.
        """
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        if n <= 1:
            return mask
        H, W = mask.shape[:2]
        cur = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        bg = cv2.cvtColor(bg_img, cv2.COLOR_BGR2GRAY)
        for i in range(1, n):
            x, y, w, h, _ = stats[i]
            x0, y0 = max(0, x - 3), max(0, y - 3)
            x1, y1 = min(W, x + w + 3), min(H, y + h + 3)
            comp = (labels[y0:y1, x0:x1] == i).astype(np.uint8)
            region = cv2.dilate(comp, self.open_kernel, iterations=2).astype(bool)
            e_cur = _gradient(cur[y0:y1, x0:x1])[region].mean()
            e_bg = _gradient(bg[y0:y1, x0:x1])[region].mean()
            if e_bg > 8 and e_bg > self.ghost_ratio * e_cur:
                mask[y0:y1, x0:x1][comp.astype(bool)] = 0
        return mask

    def _estimate_camera_shift(self, gray):
        """
        Kamera hareketi tahmini: ardışık karelerin faz korelasyonu (Fourier uzayında
        çapraz güç spektrumu). Takip edilen hedeflerin bölgesi maskelenir ki kamera yerine
        hedefin hareketi ölçülmesin. Dönen (dx, dy): önceki karedeki içerik bu karede
        (x+dx, y+dy) konumundadır.
        """
        k = MOTION_WIDTH / float(gray.shape[1])
        size = (MOTION_WIDTH, int(round(gray.shape[0] * k)))
        small = cv2.resize(gray, size, interpolation=cv2.INTER_AREA).astype(np.float32)
        small = cv2.GaussianBlur(small, (0, 0), 1.5)
        prev, self._prev_motion = self._prev_motion, small
        if prev is None or prev.shape != small.shape:
            return 0.0, 0.0
        a, b = prev.copy(), small.copy()
        fill_a, fill_b = float(np.median(a)), float(np.median(b))
        for t in self.tracker.tracks.values():
            x, y, w, h = t.box
            x0, y0 = max(0, int((x - 15) * k)), max(0, int((y - 15) * k))
            x1, y1 = int((x + w + 15) * k) + 1, int((y + h + 15) * k) + 1
            a[y0:y1, x0:x1] = fill_a
            b[y0:y1, x0:x1] = fill_b
        if self._hann is None or self._hann.shape != small.shape:
            self._hann = cv2.createHanningWindow(size, cv2.CV_32F)
        (dx, dy), response = cv2.phaseCorrelate(a, b, self._hann)
        if response < 0.05:  # güvenilmez tepe: kayma yok say
            return 0.0, 0.0
        return dx / k, dy / k

    def _frame_difference(self, gray, shift):
        """
        Hareket telafili üç kare farkı: t-1 ve t-2 kareleri kamera kaymasına göre
        hizalanır; |t - (t-1)| VE |t - (t-2)| ikisi de eşiği aşan pikseller hareketlidir.
        (İkisinin kesişimi, nesnenin eski konumundaki "çift görüntüyü" bastırır.)
        """
        if len(self._gray_hist) < 2:
            return np.zeros_like(gray)
        g2, g1 = self._gray_hist
        H, W = gray.shape
        s1 = shift
        s2 = (shift[0] + self._last_shift[0], shift[1] + self._last_shift[1])
        a1 = cv2.warpAffine(g1, np.float32([[1, 0, s1[0]], [0, 1, s1[1]]]), (W, H),
                            borderMode=cv2.BORDER_REPLICATE)
        a2 = cv2.warpAffine(g2, np.float32([[1, 0, s2[0]], [0, 1, s2[1]]]), (W, H),
                            borderMode=cv2.BORDER_REPLICATE)
        d1 = cv2.absdiff(gray, a1)
        d2 = cv2.absdiff(gray, a2)
        sigma = 1.4826 * float(np.median(d1[::4, ::4]))
        thr = max(15.0, 4.0 * sigma)
        fg = cv2.bitwise_and((d1 > thr).astype(np.uint8), (d2 > thr).astype(np.uint8)) * 255
        # Hizalama sonrası geçersiz kalan kenar bandını at
        b = int(math.ceil(max(abs(s1[0]), abs(s1[1]), abs(s2[0]), abs(s2[1])))) + 2
        fg[:b, :] = 0
        fg[-b:, :] = 0
        fg[:, :b] = 0
        fg[:, -b:] = 0
        return fg

    def _mog2_foreground(self, frame):
        """Sabit kamera: MOG2 + seçici arka plan güncellemesi. (fg, bg_img) döndürür."""
        if self._bg_stale:
            # Kamera durdu: eski model geçersiz, yeniden öğren
            self.bg = cv2.createBackgroundSubtractorMOG2(history=self.history, varThreshold=50,
                                                         detectShadows=True)
            self.bg_age = 0
            self._bg_stale = False
        self.bg_age += 1
        # Öğrenme oranı: başta hızlı (1/n), sonra 1/history
        lr = 1.0 / min(self.bg_age, self.history)
        protected = self._protected_regions(frame.shape) if self.selective_update else []
        if not protected:
            return self.bg.apply(frame, learningRate=lr), None
        # 1) Maske, modeli GÜNCELLEMEDEN hesaplanır
        fg = self.bg.apply(frame, learningRate=0)
        # 2) Seçici arka plan güncellemesi: doğrulanmış hedeflerin pikselleri modele
        #    arka plan (+ gerçekçi sensör gürültüsü) olarak verilir. Böylece havada
        #    asılı kalan (hover) drone arka plana karışıp kaybolmaz.
        bg_img = self.bg.getBackgroundImage()
        freeze = np.zeros(fg.shape, np.uint8)
        for (x0, y0, x1, y1) in protected:
            freeze[y0:y1, x0:x1] = fg[y0:y1, x0:x1]
        freeze = cv2.dilate(freeze, self.freeze_kernel)
        learn = frame.copy()
        sel = freeze > 0
        noise = np.empty(frame.shape, np.float32)
        cv2.randn(noise, 0, self._noise_sigma(frame, bg_img))
        learn[sel] = np.clip(bg_img[sel] + noise[sel], 0, 255).astype(np.uint8)
        self.bg.apply(learn, learningRate=lr)
        return fg, bg_img

    def detect(self, frame):
        """Bir kareden tespit listesi ve ara maskeleri döndürür."""
        if self._is_scene_change(frame):
            self.scene_changes += 1
            self.reset()  # arka planı yeniden öğren
        self.frame_idx += 1

        gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (3, 3), 0)
        shift = self._estimate_camera_shift(gray)
        self.camera_shift = shift
        self._shift_mags.append(math.hypot(*shift))
        med = float(np.median(self._shift_mags))
        if not self.camera_moving and med > CAM_MOVE_ON:
            self.camera_moving = True
        elif self.camera_moving and med < CAM_MOVE_OFF:
            self.camera_moving = False

        if self.camera_moving:
            # Hareketli kamera: izleri kamerayla kaydır, MOG2'yi beklet
            self.tracker.shift(*shift)
            self._bg_stale = True
            fg_diff = self._frame_difference(gray, shift)
            fg, bg_img, mode = fg_diff, None, "diff"
        else:
            fg_mog, bg_img = self._mog2_foreground(frame)
            if self.bg_age <= self.warmup_frames:
                # MOG2 henüz ısınıyor: bu sırada kare farkıyla tespit yap
                fg, mode = self._frame_difference(gray, shift), "diff"
            else:
                fg, mode = fg_mog, "mog2"
        self._gray_hist.append(gray)
        self._last_shift = shift

        # Gölgeleri at: sadece kesin ön plan (255) kalsın
        _, fg = cv2.threshold(fg, 254, 255, cv2.THRESH_BINARY)
        # Açma = erosion + dilation: tek tük gürültü piksellerini siler
        clean = cv2.morphologyEx(fg, cv2.MORPH_OPEN, self.open_kernel)
        if mode == "mog2" and cv2.countNonZero(clean):
            if bg_img is None:
                bg_img = self.bg.getBackgroundImage()
            clean = self._remove_ghosts(clean, frame, bg_img)
        # Genişletme + kapanma: aynı nesnenin kopuk parçalarını tek leke yapar
        blob = cv2.dilate(clean, self.dilate_kernel, iterations=1)
        blob = cv2.morphologyEx(blob, cv2.MORPH_CLOSE, self.close_kernel)

        masks = {"clean": clean, "blob": blob, "mode": mode}
        fg_ratio = cv2.countNonZero(clean) / float(clean.size)
        # Üst üste birkaç karede ön planın çok büyük olması: model sahneye uymuyor
        self._overflow_frames = self._overflow_frames + 1 if fg_ratio > self.max_foreground_ratio else 0
        if self._overflow_frames >= 3:
            self._overflow_frames = 0
            self.scene_changes += 1
            self.reset()
            return [], masks
        if fg_ratio > self.max_foreground_ratio:
            return [], masks

        contours, _ = cv2.findContours(blob, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        regions = merge_close_boxes([cv2.boundingRect(c) for c in contours])

        H, W = clean.shape[:2]
        detections = []
        for (x, y, w, h) in regions:
            roi = clean[y:y + h, x:x + w]
            if cv2.countNonZero(roi) < self.min_pixels:
                continue
            # Sıkı kutu: genişletme ile şişmemiş, nesnenin gerçek sınırları
            tx, ty, tw, th = cv2.boundingRect(cv2.findNonZero(roi))
            box = (x + tx, y + ty, tw, th)
            centroid = (box[0] + tw // 2, box[1] + th // 2)
            partial = (box[0] <= 2 or box[1] <= 2 or box[0] + tw >= W - 2
                       or box[1] + th >= H - 2)
            detections.append({"box": box, "centroid": centroid, "partial": partial})
        return detections, masks

    def process(self, frame):
        detections, masks = self.detect(frame)
        tracks = self.tracker.update(detections)
        return tracks, masks


# --------------------------------------------------------------------------- #
#  Çizim
# --------------------------------------------------------------------------- #
def draw_tracks(frame, tracks):
    counts = Counter()
    for t in tracks:
        color = t.color
        counts[t.label] += 1
        x, y, w, h = t.box
        pad = 4
        cv2.rectangle(frame, (x - pad, y - pad), (x + w + pad, y + h + pad), color, 2)

        text = f"#{t.id} {t.label}"
        if t.features:
            text += f"  AR:{t.features['ar']:.2f}"
        ty = y - pad - 8 if y - pad - 8 > 15 else y + h + pad + 18
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(frame, (x - pad, ty - th - 4), (x - pad + tw + 4, ty + 4), (25, 25, 25), -1)
        cv2.putText(frame, text, (x - pad + 2, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1,
                    cv2.LINE_AA)

        trace = list(t.centroids)
        for i in range(1, len(trace)):
            thickness = max(1, int(np.sqrt(64 / float(len(trace) - i + 1)) * 1.5))
            p0 = (int(trace[i - 1][0]), int(trace[i - 1][1]))
            p1 = (int(trace[i][0]), int(trace[i][1]))
            cv2.line(frame, p0, p1, color, thickness)
    return counts


def draw_hud(frame, counts, fps=None, extra=None):
    overlay = frame.copy()
    cv2.rectangle(overlay, (10, 10), (440, 50), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.65, frame, 0.35, 0, frame)
    items = [("DRONE", 20), ("KUS", 135), ("UCAK", 235)]
    for name, x in items:
        cv2.putText(frame, f"{name}: {counts.get(name, 0)}", (x, 37),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLORS[name], 2)
    if fps is not None:
        cv2.putText(frame, f"FPS: {fps:.0f}", (350, 37), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (220, 220, 220), 1)
    if extra:
        cv2.putText(frame, extra, (12, frame.shape[0] - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                    (230, 230, 230), 1)
