"""
Drone / Kuş / Uçak tespiti - ana program.

Kullanım:
  python main.py                                 # test.mp4 (yoksa videolar/ içindeki ilk video)
  python main.py --video ucus.mp4                # herhangi bir video
  python main.py --camera 0                      # web kamerası
  python main.py --video ucus.mp4 --save sonuc.mp4
  python main.py --video ucus.mp4 --no-display --save sonuc.mp4   # pencere açmadan işle

Tuşlar: q / ESC = çıkış, SPACE = duraklat / devam, m = maske penceresi aç / kapa,
        n = (duraklatılmışken) bir kare ilerle
"""
import argparse
import collections
import glob
import os
import sys
import time

import cv2
import numpy as np

from detector import TespitHatti, bilgi_paneli_ciz, izleri_ciz, oranli_boyutlandir

PROCESS_FPS = 30.0  # sınıflandırıcı 30 kare/sn'ye göre eğitildi; daha hızlı videolarda kare atlanır


def default_video():
    if os.path.exists("test.mp4"):
        return "test.mp4"
    vids = sorted(glob.glob(os.path.join("videolar", "*.mp4")))
    if vids:
        return vids[0]
    return "demo.mp4"


def open_source(args):
    if args.camera is not None:
        cap = cv2.VideoCapture(args.camera)
        name = f"kamera {args.camera}"
    else:
        path = args.video or default_video()
        if not os.path.exists(path):
            print(f"HATA: '{path}' bulunamadı.")
            return None, path
        cap = cv2.VideoCapture(path)
        name = path
    if not cap.isOpened():
        print(f"HATA: '{name}' açılamadı.")
        return None, name
    return cap, name


def mask_panel(frame, masks):
    """
    [SUNUM-M] 'm' tuşuyla açılan "Ara adimlar" penceresi.
    Ayrı bir hesaplama YAPMAZ: detector.py'deki tespit_et() fonksiyonu her karede ara maskeleri
    zaten bir sözlükte (masks) döndürüyor; burada sadece bunlar 2x2 ızgaraya dizilir:
        sol üst : orijinal kare             sağ üst : birleşik aday maske (top-hat VEYA hareket)
        sol alt : zemin maskesi (beyaz=zemin) sağ alt : hareket maskesi (MOG2 / 3 kare farkı)
    Maskeler ikili (0/255) gri görüntüdür; yan yana koyabilmek için 3 kanala (BGR) çevrilir,
    yarı boyuta küçültülür, np.hstack (yatay) ve np.vstack (dikey) ile birleştirilir.
    """
    h, w = frame.shape[:2]
    tiles = []
    for key, title in (("clean", "Aday pikseller (top-hat + hareket)"), ("ground", "Zemin maskesi"),
                       ("motion", "Hareket (MOG2 / kare farki)")):
        m = masks.get(key)
        if m is None:
            m = np.zeros((h, w), np.uint8)
        m = cv2.resize(m, (w // 2, h // 2), interpolation=cv2.INTER_NEAREST)
        tile = cv2.cvtColor(m, cv2.COLOR_GRAY2BGR)
        cv2.putText(tile, title, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        tiles.append(tile)
    small = cv2.resize(frame, (w // 2, h // 2))
    top = np.hstack([small, tiles[0]])
    bottom = np.hstack([tiles[1], tiles[2]])
    return np.vstack([top, bottom])


def main():
    parser = argparse.ArgumentParser(description="Klasik görüntü işleme ile Drone / Kuş / Uçak tespiti")
    parser.add_argument("--video", help="video dosyası (varsayılan: test.mp4)")
    parser.add_argument("--camera", type=int, help="kamera indeksi (ör. 0)")
    parser.add_argument("--save", help="işlenmiş videonun kaydedileceği dosya (.mp4)")
    parser.add_argument("--no-display", action="store_true", help="pencere açma")
    parser.add_argument("--min-pixels", type=int, default=8,
                        help="hedef için gereken en az piksel (çok uzak hedefler için düşür)")
    args = parser.parse_args()

    cap, name = open_source(args)
    if cap is None:
        return 1

    fps_in = cap.get(cv2.CAP_PROP_FPS) or 30.0
    if fps_in <= 1 or fps_in > 240:
        fps_in = 30.0
    step = max(1, int(round(fps_in / PROCESS_FPS)))  # 60 fps video -> her 2. kare
    fps_out = fps_in / step
    delay = max(1, int(1000 / fps_out))

    pipeline = TespitHatti(min_piksel=args.min_pixels)
    writer = None
    show_mask = False
    paused = False
    frame_count = 0
    read_count = 0
    fps = None
    t_prev = time.perf_counter()
    label_frames = collections.Counter()  # özet için: hangi sınıf kaç karede görüldü
    tracks_seen = {}

    print(f"Kaynak: {name}  ({fps_in:.0f} fps, her {step}. kare işleniyor)")
    print("q: çıkış, SPACE: duraklat, n: tek kare, m: ara adım maskeleri")
    frame = None
    advance = False
    while True:
        if not paused or advance:
            advance = False
            ret = True
            for _ in range(step):
                ret, raw = cap.read()
                read_count += 1
                if not ret:
                    break
            if not ret:
                print("Video bitti.")
                break
            frame = oranli_boyutlandir(raw)
            tracks, masks = pipeline.isle(frame)
            counts = izleri_ciz(frame, tracks)
            for t in tracks:
                label_frames[t.etiket] += 1
                tracks_seen[t.kimlik] = t.etiket

            now = time.perf_counter()
            inst = 1.0 / max(now - t_prev, 1e-6)
            fps = inst if fps is None else 0.9 * fps + 0.1 * inst
            t_prev = now
            mode = "HAREKETLI" if pipeline.kamera_hareketli else "SABIT"
            bilgi_paneli_ciz(frame, counts, fps, ek=f"Kare: {read_count}  |  Kamera: {mode}")
            frame_count += 1

            if args.save:
                if writer is None:
                    h, w = frame.shape[:2]
                    writer = cv2.VideoWriter(args.save, cv2.VideoWriter_fourcc(*"mp4v"), fps_out, (w, h))
                writer.write(frame)
        elif args.no_display:
            break

        if args.no_display:
            continue

        cv2.imshow("Drone Tespiti", frame)
        if show_mask:
            cv2.imshow("Ara adimlar", mask_panel(frame, masks))
        key = cv2.waitKey(0 if paused else delay) & 0xFF
        if key in (ord("q"), 27):
            print("Kullanıcı tarafından çıkış yapıldı.")
            break
        if key == ord(" "):
            paused = not paused
        elif key == ord("n"):
            advance = True
        elif key == ord("m"):  # [SUNUM-M] maskeler pipeline.isle() dönüşünde hazır geliyor
            show_mask = not show_mask
            if not show_mask:
                cv2.destroyWindow("Ara adimlar")

    cap.release()
    if writer is not None:
        writer.release()
        print(f"Kaydedildi: {args.save} ({frame_count} kare)")
    cv2.destroyAllWindows()

    final = collections.Counter(tracks_seen.values())
    print(f"İşlenen kare: {frame_count}")
    print("Hedef görülen kare sayısı :", dict(label_frames))
    print("İzlerin son etiketleri    :", dict(final))
    return 0


if __name__ == "__main__":
    sys.exit(main())
