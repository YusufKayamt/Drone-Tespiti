import sys, json, pickle
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
P = 'C:/Users/kayay/Projects/Drone-Tespiti/'
S = 'C:/Users/kayay/AppData/Local/Temp/claude/s/263869395469/scratchpad/'
sys.path.insert(0, P)
import train_classifier as T
from classifier import FEATURES
OUT = P + 'rapor/sekiller/'
plt.rcParams['font.family'] = 'Times New Roman'
plt.rcParams['font.size'] = 9
COL = ['#d62728', '#1f77b4', '#d4a017']
NAMES = ['Drone', 'Kuş', 'Uçak']

R = pickle.load(open(S + 'w/c3.pkl', 'rb'))
X, y, w = T.training_set(R, None)
print(X.shape, np.bincount(y))
sel = [('speed', 'Hız  log(gövde boyu / sn)'), ('linearity', 'Doğrusallık'), ('flap', 'Kanat çırpma gücü (2–13 Hz)'),
       ('solidity', 'Doluluk (alan / dışbükey örtü)'), ('turn', 'Yön değişimi  log(rad / kare)'), ('bright', 'Parlak piksel oranı')]
fig, axs = plt.subplots(2, 3, figsize=(7.2, 4.4), dpi=200)
for ax, (f, t) in zip(axs.ravel(), sel):
    j = FEATURES.index(f)
    data = [X[y == k, j] for k in range(3)]
    lo, hi = np.percentile(X[:, j], [1, 99])
    bp = ax.boxplot(data, widths=0.55, patch_artist=True, showfliers=False, medianprops=dict(color='k', lw=1.2))
    for b, c in zip(bp['boxes'], COL):
        b.set_facecolor(c); b.set_alpha(0.55)
    ax.set_xticks([1, 2, 3], NAMES)
    ax.set_title(t, fontsize=9)
    ax.grid(axis='y', color='#ddd', lw=0.6); ax.set_axisbelow(True)
    for s in ('top', 'right'): ax.spines[s].set_visible(False)
fig.tight_layout()
fig.savefig(OUT + 'ozellikler.png', bbox_inches='tight'); plt.close(fig)

d = json.load(open(P + 'sonuclar.json', encoding='utf-8'))
fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.0), dpi=200, gridspec_kw=dict(width_ratios=[4, 3]))
for ax, cm, cols, title in [(axs[0], np.array(d['video_confusion']), NAMES + ['Tespit yok'], '(a) Video düzeyi (Svanström, 220 video)'),
                            (axs[1], np.array(d['frame_confusion']), NAMES, '(b) Kare düzeyi (hedefle eşleşen kareler)')]:
    norm = cm / cm.sum(1, keepdims=True)
    ax.imshow(norm, cmap='Blues', vmin=0, vmax=1)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(j, i, f'{cm[i, j]}\n(%{100 * norm[i, j]:.0f})', ha='center', va='center', fontsize=7.5,
                    color='white' if norm[i, j] > 0.6 else 'black')
    ax.set_xticks(range(len(cols)), cols); ax.set_yticks(range(3), NAMES)
    ax.set_xlabel('Tahmin'); ax.set_ylabel('Gerçek'); ax.set_title(title, fontsize=9)
fig.tight_layout()
fig.savefig(OUT + 'karisiklik.png', bbox_inches='tight'); plt.close(fig)
print('ok')

cm = np.array(d['video_confusion']); norm = cm / cm.sum(1, keepdims=True)
fig, ax = plt.subplots(figsize=(4.2, 3.7), dpi=220)
ax.imshow(norm, cmap='Blues', vmin=0, vmax=1)
for i in range(3):
    for j in range(4):
        ax.text(j, i, str(cm[i, j]), ha='center', va='center', fontsize=15, weight='bold', color='white' if norm[i, j] > 0.6 else 'black')
ax.set_xticks(range(4), ['Drone', 'Kuş', 'Uçak', 'Yok'], fontsize=12); ax.set_yticks(range(3), NAMES, fontsize=12)
ax.set_xlabel('Tahmin', fontsize=12); ax.set_ylabel('Gerçek', fontsize=12)
ax.set_title('Video düzeyi karışıklık matrisi', fontsize=12)
fig.tight_layout(); fig.savefig(OUT + 'karisiklik_video.png', bbox_inches='tight'); plt.close(fig)
