"""
Drone / Kuş / Uçak ayrımı: elle tasarlanmış özellikler + ağırlıklı puanlama.

Bir izin son ~3 saniyelik gözleminden yörünge, şekil ve kanat çırpma özellikleri ölçülür.
Bütün özellikler ölçekten bağımsızdır (hız "gövde boyu / saniye" cinsindendir), bu yüzden
uzak-küçük ve yakın-büyük hedefler aynı kuralla değerlendirilir.

Karar, özelliklerin (ve ikili çarpımlarının) ağırlıklı toplamıdır: her sınıf için bir puan
hesaplanır, puanlar softmax ile olasılığa çevrilir. Ağırlıklar train_classifier.py ile gerçek
videolardan bulunup model.json dosyasına yazılır. Sinir ağı ya da derin öğrenme yoktur.
"""
import json
import os

import numpy as np

CLASSES = ["DRONE", "KUS", "UCAK"]
WINDOW = 90        # özelliklerin hesaplandığı en uzun geçmiş (kare, ~3 sn)
MIN_HISTORY = 15   # karar için gereken en kısa geçmiş (kare)
FPS = 30.0

# Pervane ipucu eşikleri (hizalanmış kare farkı, TM_SQDIFF_NORMED)
ROTOR_MIN_MEASUREMENTS = 15
ROTOR_HIGH = 0.012       # bunun üstü: pervane var
ROTOR_LOW = 0.004        # bunun altı: katı gövde

# Sınıflandırmada kullanılan özellikler
FEATURES = [
    "speed",      # hız: log(gövde boyu / sn)
    "linearity",  # doğrusallık: düz mesafe / kat edilen yol
    "speed_cv",   # hızın değişkenlik katsayısı (uçak sabit hızla uçar)
    "turn",       # yön değişimi: log(radyan / kare)
    "vertical",   # hareketin düşey payı
    "aspect",     # log(genişlik / yükseklik)
    "elongation", # log(ana eksen / yan eksen), görüntü momentlerinden
    "solidity",   # doluluk: alan / dışbükey örtü (drone kolları boşluk bırakır)
    "sol_std",    # doluluğun zamanla değişimi
    "ar_std",     # en-boy oranının hızlı değişimi (kanat çırpma)
    "flap",       # 2-13 Hz bandındaki yükseklik salınımının gücü (Fourier)
    "wobble",     # gövde yönünün dağılımı
    "bright",     # parlak piksel oranı (kuş siluetleri gökyüzünden koyudur)
]

_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.json")
_model = None


def _smooth(a, k):
    if len(a) < k:
        return np.full_like(a, a.mean())
    return np.convolve(np.pad(a, k // 2, mode="edge"), np.ones(k) / k, "valid")


def _fast_std(v):
    """Yavaş eğilim (yaklaşma/uzaklaşma) çıkarıldıktan sonra kalan göreli dalgalanma."""
    lv = np.log(np.maximum(v, 1.0))
    return float(np.std(lv - _smooth(lv, 13)))


def _flap_strength(t, v):
    """Fourier analiziyle kanat çırpma: 2-13 Hz'de tek bir frekansta toplanan salınım gücü."""
    grid = np.arange(t[0], t[-1] + 1)
    y = np.log(np.maximum(np.interp(grid, t, v), 1.0))
    y = y - _smooth(y, 13)
    power = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
    freq = np.fft.rfftfreq(len(y), 1.0 / FPS)
    band = power[(freq >= 2) & (freq <= 13)]
    if len(band) < 2 or band.sum() < 1e-9:
        return 0.0
    return float(y.std() * band.max() / band.sum() * np.sqrt(len(band)))


def compute_features(obs):
    """
    obs: her satırı (kare, x, y, genişlik, yükseklik, alan, ana eksen, yan eksen, açı, doluluk,
    tepe karşıtlık, parlak oran, kenar keskinliği, ekran x, ekran y, pervane titreşimi) olan
    gözlem listesi. Özellik sözlüğü döner.
    """
    o = np.asarray(obs, dtype=float)
    t, w, h = o[:, 0], o[:, 3], np.maximum(o[:, 4], 1.0)
    size = max(float(np.median(o[:, 6])), 4.0)
    x, y = _smooth(o[:, 1], 5), _smooth(o[:, 2], 5)

    # Hız, 5 karelik farklarla: tek karelik ölçüm titremesi hızı şişirmesin
    k = 5
    dt = t[k:] - t[:-k]
    vx, vy = (x[k:] - x[:-k]) / dt, (y[k:] - y[:-k]) / dt
    v = np.hypot(vx, vy)
    v_med = float(np.median(v))
    path = float(np.hypot(np.diff(x), np.diff(y)).sum())
    net = float(np.hypot(x[-1] - x[0], y[-1] - y[0]))
    turn = 1.0
    if v_med > 0.15:
        turn = float(np.abs(np.diff(np.unwrap(np.arctan2(vy, vx)))).mean())
    ax, ay = float(np.median(np.abs(vx))), float(np.median(np.abs(vy)))

    return {
        "speed": float(np.log(v_med / size * FPS + 0.05)),
        "linearity": net / (path + 1e-3),
        "speed_cv": float(v.std() / (v.mean() + 0.05)),
        "turn": float(np.log(turn + 0.003)),
        "vertical": ay / (ax + ay + 0.02),
        "aspect": float(np.log(np.median(w / h))),
        "elongation": float(np.log(np.median(o[:, 6] / o[:, 7]))),
        "solidity": float(np.median(o[:, 9])),
        "sol_std": float(o[:, 9].std()),
        "ar_std": _fast_std(10 * w / h),
        "flap": _flap_strength(t, h),
        "wobble": float(1 - abs(np.exp(2j * o[:, 8]).mean())),
        "bright": float(np.median(o[:, 11])),
        # Sınıflandırmada değil, bulut ve mercek lekesi elemesinde kullanılan ölçüler
        "n": len(o),
        "size": float(np.median(o[:, 6])),
        "screen_std": float(np.hypot(o[-60:, 13].std(), o[-60:, 14].std())),
        "scene_std": float(np.hypot(o[-60:, 1].std(), o[-60:, 2].std())),
        "peak": float(np.median(o[:, 10])),
        "sharp": float(np.median(o[:, 12])),
    }


def expand(x, mean, std):
    """Standartlaştırma + kırpma + ikili çarpımlar (ikinci dereceden karar yüzeyi)."""
    z = np.clip((np.atleast_2d(x) - mean) / std, -2.5, 2.5)
    i, j = np.triu_indices(z.shape[1])
    return np.hstack([np.ones((len(z), 1)), z, z[:, i] * z[:, j]])


def predict(x, model):
    """x: (n, özellik) matrisi -> (n, 3) sınıf olasılıkları."""
    s = expand(x, model["mean"], model["std"]) @ model["weights"]
    e = np.exp(s - s.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def load_model(path=_MODEL_PATH):
    with open(path, encoding="utf-8") as fh:
        m = json.load(fh)
    if m["features"] != FEATURES:
        raise ValueError("model.json güncel değil: python train_classifier.py çalıştırın")
    return {k: np.array(m[k]) for k in ("mean", "std", "weights")}


def rotor_state(rotor):
    """
    Pervane ipucu (yalnızca büyük hedeflerde ölçülür): hizalanmış ardışık kareler arasındaki
    normalize fark. Dönen pervaneler bu farkı büyütür, katı gövdeler küçük tutar.
    +1: pervane görüldü, -1: katı gövde, 0: ölçüm yok / belirsiz.
    """
    if rotor is None or len(rotor) < ROTOR_MIN_MEASUREMENTS:
        return 0
    level = float(np.median(rotor))
    return 1 if level >= ROTOR_HIGH else (-1 if level <= ROTOR_LOW else 0)


def apply_rotor(p, state):
    """Pervane ipucunu şekil/yörünge olasılıklarıyla birleştirir."""
    p = np.array(p, dtype=float)
    if state == 1:     # pervane görüldü: dönen pervane yalnızca dronda olur
        p = 0.1 * p + np.array([0.9, 0.0, 0.0])
    elif state == -1:  # büyük ve katı gövde: drone olasılığı düşürülür
        p[0] *= 0.25
    return p / p.sum()


def score(features, rotor=None):
    """Özellik sözlüğünden (ve varsa pervane ipucundan) sınıf olasılıkları."""
    global _model
    if _model is None:
        _model = load_model()
    p = predict(np.array([[features[n] for n in FEATURES]]), _model)[0]
    return apply_rotor(p, rotor_state(rotor))
