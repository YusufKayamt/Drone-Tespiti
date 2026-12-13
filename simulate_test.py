"""
Test / simülasyon modu: gerçek videonun üzerine yapay KUŞ ve UÇAK ekler.
Böylece elinde sadece drone videosu olsa bile sistemin üç sınıfı nasıl
ayırdığını canlı gösterebilirsin.

Kullanım: python simulate_test.py [--video test.mp4]
Tuşlar  : b = kuş aç/kapa, a = uçak aç/kapa, SPACE = duraklat, q = çıkış
"""
import argparse
import math
import os
import sys

import cv2
import numpy as np

from detector import DetectionPipeline, draw_hud, draw_tracks, resize_keep_aspect

class SimulationScenario:
    """
    Test amacıyla videoya yapay ve gerçekçi Kuş ve Uçak hedefleri enjekte eder.
    Böylece harici bir video aramaya gerek kalmadan sistemin 3 farklı hedefi
    (Drone, Kuş, Uçak) nasıl ayırt ettiğini canlı olarak görebilirsiniz.
    """
    def __init__(self):
        # Kuş parametreleri
        self.bird_x = 50.0
        self.bird_y = 180.0
        self.bird_speed_x = 3.5
        self.bird_speed_y = 0.5
        self.bird_wing_phase = 0.0
        self.bird_active = True
        
        # Uçak parametreleri (Yüksek irtifa, doğrusal, yüksek hız)
        self.plane_x = 980.0
        self.plane_y = 75.0
        self.plane_speed = 9.0
        self.plane_active = True

    def inject_objects(self, frame, frame_idx):
        h, w = frame.shape[:2]
        
        # 1. KANAT ÇIRPAN KUŞ ÇİZİMİ VE HAREKETİ
        if self.bird_active:
            self.bird_x += self.bird_speed_x
            self.bird_y += math.sin(frame_idx * 0.05) * 1.2
            self.bird_wing_phase += 0.45
            
            # Ekrandan çıkarsa başa sar
            if self.bird_x > w + 50:
                self.bird_x = -30
                self.bird_y = 180.0
                
            bx = int(self.bird_x)
            by = int(self.bird_y)
            
            # Kanat çırpma yüksekliği (dikey kanat çırpma osilasyonu)
            wing_span_y = int(math.sin(self.bird_wing_phase) * 32)
            
            # Kuş gövdesi (koyu gri silüet)
            cv2.ellipse(frame, (bx, by), (18, 10), 0, 0, 360, (25, 25, 25), -1)
            # Sol kanat (dikey yukarı-aşağı çırpma)
            wing_pts_left = np.array([
                [bx - 6, by],
                [bx - 12, by + wing_span_y],
                [bx + 4, by]
            ], np.int32)
            cv2.fillPoly(frame, [wing_pts_left], (20, 20, 20))
            # Sağ kanat (dikey yukarı-aşağı çırpma)
            wing_pts_right = np.array([
                [bx - 2, by],
                [bx + 10, by + wing_span_y],
                [bx + 8, by]
            ], np.int32)
            cv2.fillPoly(frame, [wing_pts_right], (20, 20, 20))

        # 2. DOĞRUSAL VE HIZLI UÇAN UÇAK ÇİZİMİ VE HAREKETİ
        if self.plane_active:
            self.plane_x -= self.plane_speed
            # Ekrandan çıkarsa başa sar
            if self.plane_x < -80:
                self.plane_x = w + 60
                
            px = int(self.plane_x)
            py = int(self.plane_y)
            
            # Uçak gövdesi (İnce ve uzun yatay form)
            cv2.ellipse(frame, (px, py), (32, 6), 0, 0, 360, (50, 50, 50), -1)
            # Kanatlar (Geniş delta form)
            plane_wings = np.array([
                [px - 5, py - 18],
                [px + 8, py],
                [px - 5, py + 18],
                [px - 2, py]
            ], np.int32)
            cv2.fillPoly(frame, [plane_wings], (45, 45, 45))
            # Kuyruk
            plane_tail = np.array([
                [px + 22, py - 12],
                [px + 28, py],
                [px + 20, py]
            ], np.int32)
            cv2.fillPoly(frame, [plane_tail], (45, 45, 45))

        return frame

def main():
    parser = argparse.ArgumentParser(description="Yapay kuş/uçak eklenmiş test modu")
    parser.add_argument("--video", help="video dosyası (varsayılan: test.mp4, yoksa demo.mp4)")
    args = parser.parse_args()

    video_path = args.video or ("test.mp4" if os.path.exists("test.mp4") else "demo.mp4")
    if not os.path.exists(video_path):
        print(f"HATA: '{video_path}' bulunamadı. (python create_demo_video.py ile demo üretebilirsin)")
        return 1
    cap = cv2.VideoCapture(video_path)
    ok, first = cap.read()
    if not ok:
        print(f"HATA: '{video_path}' okunamadı.")
        return 1
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    pipeline = DetectionPipeline(min_pixels=20)
    sim = SimulationScenario()

    print("=" * 65)
    print("      DRONE / KUS / UCAK AYRIMI TEST VE SIMULASYON MODU")
    print("=" * 65)
    print(f"Video: {video_path}")
    print("  'b' : Yapay kuşu aç / kapat")
    print("  'a' : Yapay uçağı aç / kapat")
    print("  SPACE: duraklat,  'q': çıkış")
    print("=" * 65)

    frame_idx = 0
    paused = False
    while True:
        if not paused:
            ret, frame = cap.read()
            if not ret:
                # Döngüsel test: başa sar ve arka plan modelini sıfırla
                # (aksi halde atlama anında tüm kare "hareketli" görünür)
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                pipeline.reset()
                continue
            frame_idx += 1
            frame = resize_keep_aspect(frame, 1024)
            frame = sim.inject_objects(frame, frame_idx)
            tracks, masks = pipeline.process(frame)
            counts = draw_tracks(frame, tracks)
            mode = "HAREKETLI" if pipeline.camera_moving else "SABIT"
            draw_hud(frame, counts, extra=f"[B: Kus | A: Ucak | SPACE: Duraklat | Q: Cikis]  Kamera: {mode}")

        cv2.imshow("Drone / Kus / Ucak - Simulasyon", frame)
        cv2.imshow("On Plan Maskesi", masks["clean"])
        key = cv2.waitKey(0 if paused else 25) & 0xFF
        if key in (ord("q"), 27):
            break
        if key == ord(" "):
            paused = not paused
        elif key == ord("b"):
            sim.bird_active = not sim.bird_active
            print(f"Kuş: {'Aktif' if sim.bird_active else 'Devre dışı'}")
        elif key == ord("a"):
            sim.plane_active = not sim.plane_active
            print(f"Uçak: {'Aktif' if sim.plane_active else 'Devre dışı'}")

    cap.release()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
