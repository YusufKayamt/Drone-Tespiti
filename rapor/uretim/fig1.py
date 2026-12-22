import sys, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import numpy as np, cv2
P = 'C:/Users/kayay/Projects/Drone-Tespiti/'
sys.path.insert(0, P)
OUT = P + 'rapor/sekiller/'
os.makedirs(OUT, exist_ok=True)
plt.rcParams['font.family'] = 'Times New Roman'

# ---------- Şekil: akış diyagramı ----------
fig, ax = plt.subplots(figsize=(7.2, 4.3), dpi=200)
ax.set_xlim(0, 100); ax.set_ylim(-9, 62); ax.axis('off')
def box(x, y, w, h, t, fc='#eef3f8', ec='#2b4c6f', fs=8.6, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.4,rounding_size=1.2', fc=fc, ec=ec, lw=1))
    ax.text(x + w / 2, y + h / 2, t, ha='center', va='center', fontsize=fs, weight='bold' if bold else 'normal', linespacing=1.15)
def arr(x1, y1, x2, y2):
    ax.annotate('', (x2, y2), (x1, y1), arrowprops=dict(arrowstyle='-|>', color='#333', lw=0.9, shrinkA=0, shrinkB=0))
# satır 1
box(1, 50, 16, 9, 'Video karesi\n(1024 px genişlik)', fc='#fff', bold=True)
box(22, 50, 22, 9, 'Kamera kayması\n(faz korelasyonu)')
box(49, 50, 22, 9, 'Sahne değişimi\n(histogram, keskinlik)')
box(76, 50, 22, 9, 'Zemin maskesi\n(ince doku yoğunluğu)')
arr(17.8, 54.5, 21.2, 54.5); arr(44.8, 54.5, 48.2, 54.5); arr(71.8, 54.5, 75.2, 54.5)
# satır 2: iki kol
ax.text(26.5, 43.6, 'Uzamsal kol (gökyüzü)', ha='left', fontsize=8.6, style='italic')
ax.text(76.5, 43.6, 'Zamansal kol (hareket)', ha='left', fontsize=8.6, style='italic')
box(4, 33, 42, 9, 'İki ölçekli işaretli top-hat / black-hat\n+ MAD uyarlamalı eşik, kenar keskinliği testi')
box(54, 33, 42, 9, 'MOG2 arka plan çıkarma (sabit kamera)\nhizalanmış 3 kare farkı (hareketli kamera)')
ax.plot([87, 87, 25], [49.2, 46.5, 46.5], color='#333', lw=0.9); arr(75, 46.5, 75, 42.8); arr(25, 46.5, 25, 42.8)
box(4, 21, 42, 9, 'Morfolojik açma/kapama, bağlı bileşenler\nmomentler → boyut, en-boy, katılık, parlaklık')
box(54, 21, 42, 9, 'Morfolojik temizleme, kopuk parça birleştirme\nhalka referanslı işaretli ölçüm')
arr(25, 32.2, 25, 30.8); arr(75, 32.2, 75, 30.8)
# satır 3: birleşim
box(22, 9, 56, 8.5, 'Aday birleştirme  →  Takip (hız tahminli kapı, boyut oranı)\nİz doğrulama: bulut / zemin dokusu / lens lekesi elemesi')
arr(25, 20.2, 35, 17.8); arr(75, 20.2, 65, 17.8)
box(2, -8, 46, 8, '13 yörünge + şekil özelliği (90 kare penceresi)\nikinci dereceden lojistik regresyon + pervane ipucu', fc='#fdf1e6', ec='#a0522d')
box(54, -8, 44, 8, 'Kanıt biriktirme (0,97 sönüm, histerezis)\nDRONE / KUŞ / UÇAK etiketi', fc='#e8f5e9', ec='#2e7d32', bold=False)
arr(36, 8.2, 25, 0.8); arr(48.8, -4, 53.2, -4)
fig.savefig(OUT + 'akis.png', bbox_inches='tight', pad_inches=0.05); plt.close(fig)
print('akis ok')
