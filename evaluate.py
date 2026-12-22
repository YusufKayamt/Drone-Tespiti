"""
Kayıtlı modeli (model.json) etiketli gerçek videolarda ölçer.

Veri: Svanström ve ark. drone tespit veri seti (görünür ışık videoları + *_LABELS.mat etiketleri)
  git clone https://github.com/DroneDetectionThesis/Drone-detection-dataset
  pip install mcos-decoder

Kullanım:
  python evaluate.py --data Drone-detection-dataset/Data/Video_V                 # tüm videolar
  python evaluate.py --data .../Video_V --videos V_BIRD_045 V_DRONE_001          # seçilen videolar

Not: Bu betik eğitilmiş modeli olduğu gibi kullanır. Modelin görmediği videolardaki (çapraz doğrulama)
başarıyı train_classifier.py ölçer; o sonuçlar sonuclar.json dosyasındadır.

Ölçütler:
  - Tespit oranı      : etiketli karelerin kaçında gerçek kutunun üzerinde görünür bir iz var
  - Kare doğruluğu    : hedefle eşleşen ve etiket almış karelerde doğru sınıf oranı
  - Video doğruluğu   : her videonun en çok verilen etiketi gerçek sınıfla aynı mı
  - Karışıklık matrisi, sınıf bazında kesinlik / duyarlılık / F1
"""
import argparse
import glob
import os
from concurrent.futures import ProcessPoolExecutor

import classifier
import train_classifier as tc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="Video_V klasörü")
    ap.add_argument("--videos", nargs="*", help="yalnızca bu videolar (ör. V_BIRD_045)")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    args = ap.parse_args()

    paths = sorted(p for k in tc.NAMES for p in glob.glob(os.path.join(args.data, f"V_{k}_*.mp4")))
    if args.videos:
        wanted = {v.replace(".mp4", "") for v in args.videos}
        paths = [p for p in paths if os.path.basename(p)[:-4] in wanted]
    if not paths:
        ap.error("video bulunamadı")
    print(f"{len(paths)} video işleniyor...")
    with ProcessPoolExecutor(min(args.workers, len(paths))) as pool:
        records = list(pool.map(tc.collect, paths))

    model = classifier.load_model()
    results = {r["name"]: tc.replay(r, model) for r in records}
    for r in records:
        counts, decision = results[r["name"]]
        label = "-" if decision is None else classifier.CLASSES[decision]
        print(f"  {r['name']:<14} gerçek={classifier.CLASSES[r['cls']]:<6} karar={label:<6} "
              f"kare={counts.tolist()}  tespit={r['found']}/{r['labelled']}  {r['ms']:.0f} ms/kare")
    tc.report(records, results)


if __name__ == "__main__":
    main()
