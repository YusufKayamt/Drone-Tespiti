"""
Sınıflandırma ağırlıklarını gerçek, etiketli videolardan bulur ve sistemi ölçer.

Veri 1: Svanström ve ark., "A dataset for multi-sensor drone detection" (görünür ışık videoları)
  git clone https://github.com/DroneDetectionThesis/Drone-detection-dataset
  pip install mcos-decoder
Veri 2 (egitim_ek.npz): Wikimedia Commons'tan serbest lisanslı, elle doğrulanmış yakın çekim drone,
  kuş ve uçak videolarından çıkarılmış özellik pencereleri (kaynaklar: egitim_ek_kaynaklar.csv).
  Svanström verisindeki hedefler çoğunlukla uzak ve küçüktür; bu ek veri yakın/büyük hedefleri öğretir.

Kullanım:
  python train_classifier.py --data Drone-detection-dataset/Data/Video_V

Adımlar:
  1. Her video tespit + takip hattından geçirilir, izlerin gözlemleri önbelleğe yazılır.
  2. Gruplu 8 katlı çapraz doğrulama: ardışık numaralı videolar (aynı çekim) aynı grupta tutulur,
     her video kendisini hiç görmemiş ağırlıklarla sınıflandırılır.
  3. Son ağırlıklar tüm veriyle hesaplanıp model.json'a, ölçümler sonuclar.json'a yazılır.
"""
import argparse
import glob
import json
import os
import pickle
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

import classifier
from classifier import CLASSES, FEATURES

NAMES = {"DRONE": 0, "BIRD": 1, "AIRPLANE": 2}
FOLDS = 8
EXTRA_WEIGHT = 1.0  # ek verideki her video, Svanström videosuyla aynı ağırlıkta
MARGIN = 15  # px (1024 px ölçeğinde)


# --------------------------------------------------------------------------- #
#  1. Gözlem toplama
# --------------------------------------------------------------------------- #
def collect(path):
    """Bir videoyu işler; her iz için kare kare gözlemi ve gerçek kutuyla eşleşmeyi döndürür."""
    from mcos_decoder import load_groundtruth
    import detector
    cv2.setNumThreads(1)
    gt = load_groundtruth(path[:-4] + "_LABELS.mat")
    cap = cv2.VideoCapture(path)
    pipe = detector.TespitHatti()
    n = labelled = found = false_alarms = 0
    tracks = defaultdict(list)
    start = time.perf_counter()
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        k = detector.HEDEF_GENISLIK / frame.shape[1]
        visible, _ = pipe.isle(detector.oranli_boyutlandir(frame))
        box = gt[n] if n < len(gt) else None
        hit = None
        if box is not None:
            labelled += 1
            x, y, w, h = (v * k for v in box)
            for t in visible:
                cx, cy = t.rota[-1]
                if x - MARGIN <= cx <= x + w + MARGIN and y - MARGIN <= cy <= y + h + MARGIN:
                    hit = t
                    found += 1
                    break
        false_alarms += sum(t is not hit for t in visible)
        for t in pipe.takipci.izler.values():
            if t.kacirilan == 0 and t.gozlemler and t.gozlemler[-1][0] == t.yas:
                tracks[t.kimlik].append((n, t is hit, t.dogrulandi(), t.gozlemler[-1]))
        n += 1
    name = os.path.basename(path)[2:-4]
    return {"name": name, "cls": NAMES[name.split("_")[0]], "frames": n, "labelled": labelled,
            "found": found, "false_alarms": false_alarms, "tracks": dict(tracks),
            "ms": 1000 * (time.perf_counter() - start) / max(n, 1)}


# --------------------------------------------------------------------------- #
#  2. Ağırlıkların bulunması
# --------------------------------------------------------------------------- #
def fit(X, y, sample_weight, l2=0.01, iters=60):
    """Softmax (çok sınıflı lojistik) regresyon; Newton yöntemi, sınıf dengeli, L2 cezalı."""
    mean, std = X.mean(0), X.std(0) + 1e-6
    A = classifier.expand(X, mean, std)
    n, d, c = len(A), A.shape[1], len(CLASSES)
    sw = sample_weight / np.array([sample_weight[y == k].sum() for k in range(c)])[y] / c
    T = np.eye(c)[y]
    W = np.zeros((d, c))
    reg = np.full(d, l2)
    reg[0] = 1e-4
    for _ in range(iters):
        s = A @ W
        p = np.exp(s - s.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        grad = A.T @ ((p - T) * sw[:, None]) + reg[:, None] * W
        step = np.zeros_like(W)
        for k in range(c):  # sınıf sınıf köşegen-blok Newton adımı
            r = np.maximum(sw * p[:, k] * (1 - p[:, k]), 1e-9)
            step[:, k] = np.linalg.solve((A * r[:, None]).T @ A + np.diag(reg), grad[:, k])
        W -= 0.6 * step
        if np.abs(step).max() < 1e-4:
            break
    return {"mean": mean, "std": std, "weights": W}


def windows_of(record):
    """Eğitim örnekleri: doğru eşleşen izlerden farklı uzunlukta (0.7 - 3 sn) pencereler."""
    out = []
    for obs in record["tracks"].values():
        if np.mean([o[1] for o in obs]) < 0.6:
            continue
        rows = [o[3] for o in obs]
        for size in (20, 45, 90):
            for i in range(0, max(1, len(rows) - size + 1), max(10, size // 3)):
                part = rows[i:i + size]
                if len(part) >= 0.7 * size:
                    f = classifier.compute_features(part)
                    out.append([f[k] for k in FEATURES])
    return out


def training_set(records, extra=None):
    X, y, w = [], [], []
    for r in records:
        win = windows_of(r)
        X += win
        y += [r["cls"]] * len(win)
        w += [1.0 / max(len(win), 1)] * len(win)  # her video eşit ağırlıkta
    X, y, w = np.array(X), np.array(y), np.array(w)
    if extra is not None and len(extra["y"]):
        X = np.vstack([X, extra["X"]])
        y = np.concatenate([y, extra["y"]])
        w = np.concatenate([w, EXTRA_WEIGHT * extra["w"]])
    return X, y, w


def load_extra(path):
    if not os.path.exists(path):
        return None
    d = np.load(path)
    if list(d["features"]) != FEATURES:
        raise SystemExit(f"{path} farklı özelliklerle üretilmiş")
    out = {k: d[k] for k in ("X", "y", "w", "video")}
    # pencere başına pervane durumu (1 / 0 / -1); dosyada yoksa "ölçülmedi" (0) kabul edilir
    out["rotor"] = d["rotor"] if "rotor" in d.files else np.zeros(len(out["y"]), int)
    return out


def subset(extra, mask):
    return {k: v[mask] for k, v in extra.items()}


def extra_group(name):
    kind, num = name.split("_")
    if kind == "AIRPLANE" and num.isdigit():
        return f"E{kind}{int(num) // 6}"   # aynı gösteriden çekilmiş uçak videoları birlikte
    return f"E{name}"


# --------------------------------------------------------------------------- #
#  3. Ölçüm
# --------------------------------------------------------------------------- #
def replay(record, model):
    """
    Canlı sistemle aynı kanıt biriktirme yöntemiyle, hedefle eşleşen karelerin etiketlerini üretir.
    (kare karışıklık sayıları, videonun nihai kararı) döner.
    """
    counts = np.zeros(3, int)
    for obs in record["tracks"].values():
        if not any(o[1] for o in obs):
            continue
        feats = []
        idx = []
        rows = [o[3] for o in obs]
        for i in range(classifier.MIN_HISTORY - 1, len(rows)):
            f = classifier.compute_features(rows[max(0, i + 1 - classifier.WINDOW):i + 1])
            feats.append([f[k] for k in FEATURES])
            idx.append(i)
        if not feats:
            continue
        P = classifier.predict(np.array(feats), model)
        evidence, label = np.zeros(3), None
        for i, p in zip(idx, P):
            p = classifier.apply_rotor(p, classifier.rotor_state(rotor_history(rows, i)))
            evidence = 0.97 * evidence + p
            q = evidence / evidence.sum()
            best = int(np.argmax(q))
            if label is None or q[best] > q[label] + 0.05:
                label = best
            if obs[i][1]:
                counts[label] += 1
    return counts, (int(np.argmax(counts)) if counts.sum() else None)


def rotor_history(rows, i):
    """i. gözleme kadar ölçülmüş son 60 pervane titreşimi değeri (gözlemin son sütunu)."""
    vals = [r[15] for r in rows[max(0, i - 120):i + 1] if len(r) > 15 and not np.isnan(r[15])]
    return vals[-60:]


def group_of(record):
    kind, num = record["name"].split("_")
    return NAMES[kind] * 1000 + int(num) // 6


def report(records, results):
    frame_cm, video_cm = np.zeros((3, 3), int), np.zeros((3, 4), int)
    for r in records:
        counts, decision = results[r["name"]]
        frame_cm[r["cls"]] += counts
        if r["labelled"]:
            video_cm[r["cls"], 3 if decision is None else decision] += 1
    out = {"frame_confusion": frame_cm.tolist(), "video_confusion": video_cm.tolist(), "classes": {}}
    print(f"\n{'Sınıf':<8}{'Video':>6}{'Tespit':>9}{'Kesinlik':>10}{'Duyarlılık':>12}{'F1':>7}")
    vc = video_cm[:, :3]
    for k, name in enumerate(CLASSES):
        rs = [r for r in records if r["cls"] == k]
        det = sum(r["found"] for r in rs) / sum(r["labelled"] for r in rs)
        prec = vc[k, k] / max(vc[:, k].sum(), 1)
        rec = vc[k, k] / max(vc[k].sum(), 1)
        f1 = 2 * prec * rec / max(prec + rec, 1e-9)
        out["classes"][name] = {"videos": int(video_cm[k].sum()), "detection": det,
                                "precision": prec, "recall": rec, "f1": f1}
        print(f"{name:<8}{video_cm[k].sum():>6}{det:>9.1%}{prec:>10.2f}{rec:>12.2f}{f1:>7.2f}")
    out["video_accuracy"] = float(np.trace(vc) / vc.sum())
    out["frame_accuracy"] = float(np.trace(frame_cm) / frame_cm.sum())
    out["detection"] = sum(r["found"] for r in records) / sum(r["labelled"] for r in records)
    out["false_alarms_per_frame"] = (sum(r["false_alarms"] for r in records)
                                     / sum(r["frames"] for r in records))
    print(f"\nVideo düzeyinde doğruluk : {out['video_accuracy']:.1%}")
    print(f"Kare düzeyinde doğruluk  : {out['frame_accuracy']:.1%}")
    print(f"Tespit oranı             : {out['detection']:.1%}")
    print(f"Etiketsiz iz / kare      : {out['false_alarms_per_frame']:.2f}")
    print("\nVideo karışıklık matrisi (satır = gerçek; son sütun = tespit yok)")
    print(" " * 8 + "".join(f"{c:>8}" for c in CLASSES + ["YOK"]))
    for k, name in enumerate(CLASSES):
        print(f"{name:<8}" + "".join(f"{v:>8}" for v in video_cm[k]))
    out["errors"] = [[r["name"], CLASSES[results[r["name"]][1]]] for r in records
                     if results[r["name"]][1] not in (None, r["cls"])]
    return out


def cross_validate(records, extra):
    rng = np.random.default_rng(0)
    fold = {}
    groups = sorted({group_of(r) for r in records})
    for kind in range(3):  # katlar her sınıftan dengeli grup içersin
        for i, g in enumerate(rng.permutation([g for g in groups if g // 1000 == kind])):
            fold[int(g)] = i % FOLDS
    egroups = np.array([extra_group(v) for v in extra["video"]]) if extra else np.array([])
    for i, g in enumerate(rng.permutation(sorted(set(egroups)))):
        fold[g] = i % FOLDS
    results, extra_results = {}, {}
    for f in range(FOLDS):
        train_extra = subset(extra, np.array([fold[g] != f for g in egroups])) if extra else None
        model = fit(*training_set([r for r in records if fold[group_of(r)] != f], train_extra))
        for r in records:
            if fold[group_of(r)] == f:
                results[r["name"]] = replay(r, model)
        if extra:
            for v in sorted(set(extra["video"][[fold[g] == f for g in egroups]])):
                m = extra["video"] == v
                p = classifier.predict(extra["X"][m], model)
                p = np.mean([classifier.apply_rotor(q, s) for q, s in zip(p, extra["rotor"][m])], 0)
                extra_results[str(v)] = (int(extra["y"][m][0]), int(np.argmax(p)))
    return results, extra_results


def report_extra(extra_results):
    cm = np.zeros((3, 3), int)
    for true, pred in extra_results.values():
        cm[true, pred] += 1
    print("\nEk veri (yakın çekim, Wikimedia Commons) - video düzeyinde karışıklık matrisi")
    print(" " * 8 + "".join(f"{c:>8}" for c in CLASSES))
    for k, name in enumerate(CLASSES):
        print(f"{name:<8}" + "".join(f"{v:>8}" for v in cm[k]))
    acc = float(np.trace(cm) / max(cm.sum(), 1))
    print(f"Ek veri doğruluğu: {acc:.1%}")
    return {"confusion": cm.tolist(), "accuracy": acc,
            "errors": [[v, CLASSES[p]] for v, (t, p) in extra_results.items() if t != p]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="Video_V klasörü")
    ap.add_argument("--cache", default="gozlemler.pkl", help="tespit çıktılarının önbelleği")
    ap.add_argument("--recompute", action="store_true", help="önbelleği yok say")
    ap.add_argument("--extra", default="egitim_ek.npz", help="ek eğitim verisi")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 4))
    args = ap.parse_args()

    if os.path.exists(args.cache) and not args.recompute:
        with open(args.cache, "rb") as fh:
            records = pickle.load(fh)
    else:
        paths = sorted(p for k in NAMES for p in glob.glob(os.path.join(args.data, f"V_{k}_*.mp4")))
        if not paths:
            ap.error(f"'{args.data}' içinde V_*.mp4 bulunamadı")
        print(f"{len(paths)} video işleniyor (birkaç dakika sürer)...")
        with ProcessPoolExecutor(args.workers) as pool:
            records = list(pool.map(collect, paths))
        with open(args.cache, "wb") as fh:
            pickle.dump(records, fh)

    extra = load_extra(args.extra)
    print("Çapraz doğrulama (her video, kendisini görmemiş ağırlıklarla ölçülür)")
    results, extra_results = cross_validate(records, extra)
    out = report(records, results)
    if extra:
        out["extra"] = report_extra(extra_results)
    with open("sonuclar.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)

    model = fit(*training_set(records, extra))
    with open("model.json", "w", encoding="utf-8") as fh:
        json.dump({"features": FEATURES, "classes": CLASSES,
                   **{k: np.round(v, 5).tolist() for k, v in model.items()}}, fh)
    print("\nYazıldı: model.json, sonuclar.json")


if __name__ == "__main__":
    main()
