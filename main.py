"""
Drone / Kuş / Uçak tespiti - ana program.

Kullanım:
  python main.py                       # test.mp4 (yoksa demo.mp4) üzerinde çalışır
  python main.py --video ucus.mp4      # başka bir video
  python main.py --camera 0            # web kamerası
  python main.py --save sonuc.mp4      # işlenmiş videoyu kaydet
  python main.py --no-display --save sonuc.mp4   # pencere açmadan işle

Tuşlar: q / ESC = çıkış, SPACE = duraklat / devam, m = maske penceresi aç / kapa
"""
import argparse
import os
import sys
import time

import cv2

from detector import DetectionPipeline, draw_hud, draw_tracks, resize_keep_aspect


def open_source(args):
    if args.camera is not None:
        cap = cv2.VideoCapture(args.camera)
        name = f"kamera {args.camera}"
    else:
        path = args.video
        if path is None:
            path = "test.mp4" if os.path.exists("test.mp4") else "demo.mp4"
        if not os.path.exists(path):
            print(f"HATA: '{path}' bulunamadı.")
            print("Kendi videonu test.mp4 adıyla koy ya da demo videosu üret:")
            print("  python create_demo_video.py")
            return None, path
        cap = cv2.VideoCapture(path)
        name = path
    if not cap.isOpened():
        print(f"HATA: '{name}' açılamadı.")
        return None, name
    return cap, name


def main():
    parser = argparse.ArgumentParser(description="OpenCV ile Drone / Kuş / Uçak tespiti")
    parser.add_argument("--video", help="video dosyası (varsayılan: test.mp4, yoksa demo.mp4)")
    parser.add_argument("--camera", type=int, help="kamera indeksi (ör. 0)")
    parser.add_argument("--save", help="işlenmiş videonun kaydedileceği dosya (.mp4)")
    parser.add_argument("--no-display", action="store_true", help="pencere açma")
    parser.add_argument("--min-pixels", type=int, default=25,
                        help="hedef için gereken min. ön plan pikseli (küçük/uzak hedefler için düşür)")
    args = parser.parse_args()

    cap, name = open_source(args)
    if cap is None:
        return 1

    fps_in = cap.get(cv2.CAP_PROP_FPS) or 30.0
    if fps_in <= 1 or fps_in > 240:
        fps_in = 30.0
    delay = max(1, int(1000 / fps_in))

    pipeline = DetectionPipeline(min_pixels=args.min_pixels)
    writer = None
    show_mask = True
    paused = False
    frame_count = 0
    fps = None
    t_prev = time.perf_counter()

    print(f"Kaynak: {name}  |  q: çıkış, SPACE: duraklat, m: maske")
    while True:
        if not paused:
            ret, frame = cap.read()
            if not ret:
                print("Video bitti.")
                break
            frame = resize_keep_aspect(frame)
            tracks, masks = pipeline.process(frame)
            counts = draw_tracks(frame, tracks)

            now = time.perf_counter()
            inst = 1.0 / max(now - t_prev, 1e-6)
            fps = inst if fps is None else 0.9 * fps + 0.1 * inst
            t_prev = now
            mode = "HAREKETLI (kare farki)" if pipeline.camera_moving else "SABIT (MOG2)"
            draw_hud(frame, counts, fps, extra=f"Kare: {frame_count}  |  Kamera: {mode}")
            frame_count += 1

            if args.save:
                if writer is None:
                    h, w = frame.shape[:2]
                    writer = cv2.VideoWriter(args.save, cv2.VideoWriter_fourcc(*"mp4v"),
                                             fps_in, (w, h))
                writer.write(frame)

        if args.no_display:
            continue

        cv2.imshow("Drone Tespiti - Takip", frame)
        if show_mask:
            cv2.imshow("On Plan Maskesi", masks["clean"])
        key = cv2.waitKey(0 if paused else delay) & 0xFF
        if key in (ord("q"), 27):
            print("Kullanıcı tarafından çıkış yapıldı.")
            break
        if key == ord(" "):
            paused = not paused
        elif key == ord("m"):
            show_mask = not show_mask
            if not show_mask:
                cv2.destroyWindow("On Plan Maskesi")

    cap.release()
    if writer is not None:
        writer.release()
        print(f"Kaydedildi: {args.save} ({frame_count} kare)")
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
