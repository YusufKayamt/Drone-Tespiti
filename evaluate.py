"""
Sistemin doğruluğunu ground-truth (gerçek etiket) dosyasıyla ölçer.

Kullanım:
  python create_demo_video.py      # demo.mp4 + demo_gt.json üretir
  python evaluate.py               # demo.mp4'ü işler ve sonuçları yazdırır

Ölçütler (kare bazında):
  - Tespit oranı (recall)  : gerçek nesnelerin kaçı bir izle eşleşti
  - Yanlış alarm           : hiçbir gerçek nesneyle eşleşmeyen iz sayısı
  - Sınıflandırma doğruluğu: eşleşen ve kararı verilmiş (ANALIZ olmayan) izlerde doğru sınıf oranı
  - Karışıklık matrisi
"""
import argparse
import json

import cv2

from detector import DetectionPipeline, resize_keep_aspect

CLASSES = ["DRONE", "KUS", "UCAK"]


def center_in(box, pt, margin=10):
    x, y, w, h = box
    return x - margin <= pt[0] <= x + w + margin and y - margin <= pt[1] <= y + h + margin


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="demo.mp4")
    ap.add_argument("--gt", default=None, help="varsayılan: <video>_gt.json")
    args = ap.parse_args()
    gt_path = args.gt or args.video.rsplit(".", 1)[0] + "_gt.json"

    with open(gt_path, encoding="utf-8") as fh:
        gt = json.load(fh)
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        print(f"HATA: '{args.video}' açılamadı.")
        return

    pipeline = DetectionPipeline()
    confusion = {g: {p: 0 for p in CLASSES + ["ANALIZ"]} for g in CLASSES}
    gt_total = {c: 0 for c in CLASSES}
    detected = {c: 0 for c in CLASSES}
    false_alarms = 0

    for objects in gt["frames"]:
        ret, frame = cap.read()
        if not ret:
            break
        frame = resize_keep_aspect(frame)
        tracks, _ = pipeline.process(frame)

        if pipeline.frame_idx <= pipeline.warmup_frames:
            continue  # ısınma süresi değerlendirmeye katılmaz

        matched_tracks = set()
        for obj in objects:
            gt_total[obj["cls"]] += 1
            for t in tracks:
                if t.id in matched_tracks:
                    continue
                if center_in(obj["box"], t.centroids[-1]):
                    matched_tracks.add(t.id)
                    detected[obj["cls"]] += 1
                    confusion[obj["cls"]][t.label] += 1
                    break
        false_alarms += sum(1 for t in tracks if t.id not in matched_tracks)

    cap.release()

    print("=" * 60)
    print("  DEĞERLENDİRME:", args.video)
    print("=" * 60)
    print(f"{'Sınıf':<8}{'Gerçek':>8}{'Tespit':>8}{'Recall':>9}{'Doğru':>8}{'Doğruluk':>10}")
    tot_correct = tot_decided = 0
    for c in CLASSES:
        decided = sum(confusion[c][p] for p in CLASSES)
        correct = confusion[c][c]
        tot_correct += correct
        tot_decided += decided
        recall = detected[c] / gt_total[c] if gt_total[c] else 0
        acc = correct / decided if decided else 0
        print(f"{c:<8}{gt_total[c]:>8}{detected[c]:>8}{recall:>9.1%}{correct:>8}{acc:>10.1%}")
    print("-" * 60)
    print(f"Genel sınıflandırma doğruluğu: {tot_correct / max(tot_decided, 1):.1%}")
    print(f"Yanlış alarm (eşleşmeyen iz-kare): {false_alarms}")
    print()
    print("Karışıklık matrisi (satır = gerçek, sütun = tahmin)")
    header = "".join(f"{p:>9}" for p in CLASSES + ["ANALIZ"])
    print(f"{'':<8}{header}")
    for g in CLASSES:
        print(f"{g:<8}" + "".join(f"{confusion[g][p]:>9}" for p in CLASSES + ["ANALIZ"]))


if __name__ == "__main__":
    main()
