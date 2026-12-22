# Sabit Kamera Görüntülerinde Görüntü İşleme ile İHA ve Drone Tespiti

Videodaki hava hedeflerini bulan ve **DRONE / KUŞ / UÇAK** olarak ayıran, derin öğrenme kullanmayan,
klasik sayısal görüntü işleme tabanlı gerçek zamanlı sistem.

Sayısal Görüntü İşleme dersi dönem projesi — Yusuf Mete Kaya (225541058)

| Teslim | Dosya |
|---|---|
| Rapor (makale formatı) | [rapor/Rapor_Drone_Tespiti.pdf](rapor/Rapor_Drone_Tespiti.pdf) (düzenlenebilir: `.docx`) |
| Sunum (≤ 5 dk) | [sunum/Sunum_Drone_Tespiti.pptx](sunum/Sunum_Drone_Tespiti.pptx) (demo videosu gömülü; yedek: `_yedek.pdf`) |
| Demo videosu | [demo_sonuc.mp4](demo_sonuc.mp4) |
| Kod | aşağıdaki dosyalar |

## Kurulum ve çalıştırma
```
pip install -r requirements.txt
python main.py --video videolar/drone1.mp4        # herhangi bir video
python main.py --camera 0                         # web kamerası
python main.py --video ucus.mp4 --save sonuc.mp4  # sonucu kaydet
python create_demo_video.py                       # videolar/ klasöründen demo_sonuc.mp4 üretir
```

Tuşlar: `q`/`ESC` çıkış, `SPACE` duraklat, `n` (duraklatılmışken) tek kare ilerle,
`m` ara adımlar penceresi (aday pikseller, zemin maskesi, hareket maskesi).

Kutu renkleri: **kırmızı** drone, **mavi** kuş, **sarı** uçak, **gri** analiz ediliyor
(izin henüz 15 karelik geçmişi yok). Etiketteki yüzde, sınıf olasılığıdır.

`videolar/` klasöründeki örnekler: `ornek_drone.mp4`, `ornek_kus.mp4`, `ornek_ucak.mp4`
(Svanström veri seti), `ornek_ucak_yakin.webm` (Wikimedia Commons, kamu malı), `drone1.mp4`, `drone2.mp4`.

## Dosyalar
| Dosya | İçerik |
|---|---|
| [detector.py](detector.py) | Tespit hattı: faz korelasyonu, zemin maskesi, top-hat/black-hat, MOG2, kare farkı, morfoloji, takip |
| [classifier.py](classifier.py) | 13 özelliğin hesabı ve sınıflandırma (model.json ağırlıklarıyla) |
| [model.json](model.json) | Eğitilmiş sınıflandırıcı ağırlıkları |
| [main.py](main.py) | Video / kamera üzerinde canlı çalıştırma |
| [create_demo_video.py](create_demo_video.py) | Birden çok videodan işlenmiş demo videosu |
| [train_classifier.py](train_classifier.py) | Ağırlıkların gerçek videolardan bulunması + çapraz doğrulama → `model.json`, `sonuclar.json` |
| [evaluate.py](evaluate.py) | Kayıtlı modeli etiketli videolarda ölçme |
| [egitim_ek.npz](egitim_ek.npz), [egitim_ek_kaynaklar.csv](egitim_ek_kaynaklar.csv) | Yakın çekim ek eğitim verisi (özellikler) ve kaynak/lisans listesi |
| [sonuclar.json](sonuclar.json) | Çapraz doğrulama sonuçları |
| `rapor/uretim/`, `sunum/sunum_uret.js` | Rapor şekillerini, raporu ve sunumu üreten betikler |

## Nasıl çalışır?
1. **Ön işleme:** Kare, en-boy oranı korunarak 1024 px genişliğe getirilir. 30 fps'ten hızlı videolarda kare atlanır.
2. **Kamera hareketi:** Ardışık kareler arası kayma **faz korelasyonu** (Fourier) ile ölçülür; izler kamerayla
   birlikte kaydırılır, hız sahneye göre hesaplanır. Sahne değişimi (kurgu kesmesi) histogram ve keskinlikten bulunur.
3. **Zemin maskesi:** İnce dokunun yoğun olduğu, kadraj kenarına bağlı bölgeler (ağaç, bina, tarla) gökyüzünden ayrılır.
4. **Uzamsal tespit (gökyüzü):** İki ölçekli **işaretli top-hat / black-hat**:
   `r = f − ½[(f∘b)•b + (f•b)∘b]`. Parlak ve koyu küçük nesneler, havada asılı duran drone dahil bulunur.
   Eşikler gürültüden (MAD) otomatik hesaplanır. Bulutlu gökyüzünde yüksek geçiren süzgeçle keskin kenarlı nesneler aranır.
5. **Zamansal tespit (zemin önü):** Sabit kamerada **MOG2** arka plan çıkarma; hareketli kamerada kayma telafili
   **üç kare farkı**. Morfolojik açma (gürültü) ve kapama (parça birleştirme), bağlı bileşen analizi.
6. **Takip:** Hız tahminli, boyut oranı kontrollü açgözlü eşleştirme. Bulut parçası, odak dışı zemin dokusu ve
   mercek tozu (ekranda sabit kalan leke) doğrulama aşamasında elenir.
7. **Sınıflandırma:** Son 90 kareden ölçekten bağımsız 13 özellik (hız, doğrusallık, hız değişkenliği, yön değişimi,
   düşeylik, en-boy, uzama, doluluk, Fourier ile kanat çırpma gücü vb.). İkinci dereceden terimlerle softmax lojistik
   regresyon; olasılıklar sönümle biriktirilir. 40 px'ten büyük hedeflerde **pervane titreşimi** ek ipucudur.

## Sonuçlar (Svanström veri seti, 224 video, gruplu 8 katlı çapraz doğrulama)
| | Drone | Kuş | Uçak |
|---|---|---|---|
| Tespit oranı | %90,8 | %84,0 | %87,5 |
| Kesinlik / Duyarlılık | 0,89 / 0,97 | 0,86 / 0,82 | 0,96 / 0,83 |

Video doğruluğu %90,0 (bulunamayan 9 video hata sayılırsa %86,4), kare doğruluğu %86,5.
İlk kural tabanlı sürüm aynı veride %37,1'de kalıyordu. Hız: dizüstü bilgisayarda 35–60 kare/sn, GPU gerekmez.

**Sınırlılıklar:** süzülen/daire çizen kuşlar drone ile karışabilir; rüzgârla sürüklenen çöp/poşet için etiketli veri
olmadığından ayrı bir sınıf yoktur; dokulu zemin önünde havada asılı duran drone kaçırılabilir.

## Modeli yeniden eğitme / ölçme (isteğe bağlı)
```
git clone https://github.com/DroneDetectionThesis/Drone-detection-dataset
pip install mcos-decoder
python train_classifier.py --data Drone-detection-dataset/Data/Video_V     # ~10 dk, model.json yazar
python evaluate.py --data Drone-detection-dataset/Data/Video_V --videos V_BIRD_045 V_DRONE_001
```

## Kaynak veri
- F. Svanström, F. Alonso-Fernandez, C. Englund, "A dataset for multi-sensor drone detection", *Data in Brief* 39, 107521, 2021.
- Wikimedia Commons serbest lisanslı videolar: [egitim_ek_kaynaklar.csv](egitim_ek_kaynaklar.csv).
