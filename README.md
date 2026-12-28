# Sabit Kamera Görüntülerinde Görüntü İşleme ile İHA ve Drone Tespiti

Videodaki hava hedeflerini bulan ve **DRONE / KUŞ / UÇAK** olarak ayıran, derin öğrenme kullanmayan,
klasik sayısal görüntü işleme tabanlı gerçek zamanlı sistem.

Sayısal Görüntü İşleme dersi dönem projesi — Yusuf Mete Kaya (225541058)

## Teslim dosyaları (YMH463)
| Dosya | İçerik |
|---|---|
| `225541058_YMH463_Kodlar.zip` | Kaynak kodlar, eğitilmiş model (`model.json`) ve bu README. Veri seti zip'e konmamıştır. |
| `225541058_YMH463_Rapor.pdf` | Makale formatında rapor |
| `225541058_YMH463_Sunum.pdf` | Sunum |

## Veri seti

Sistem internetteki hazır, açık erişimli bir veri setiyle eğitildi ve ölçüldü. Veri setinin kendisi teslime
eklenmemiştir; aşağıdaki bağlantıdan indirilebilir.

**1. Ana veri seti: Svanström Drone Detection Dataset (GitHub)**
- Bağlantı: https://github.com/DroneDetectionThesis/Drone-detection-dataset
- Kaynak makale: F. Svanström, F. Alonso-Fernandez, C. Englund, "A dataset for multi-sensor drone detection",
  *Data in Brief* 39, 107521, 2021.
- İçerik: Drone, kuş, uçak ve helikopter içeren görünür ışık ve kızılötesi videolar, kare kare etiketli.
- Kullanılan kısım: `Data/Video_V` klasöründeki görünür ışık (renkli) videoları. 224 video: 114 drone, 51 kuş,
  59 uçak; toplam 70.199 kare. Videolar 640×512 çözünürlükte, çoğunlukla sabit kamerayla çekilmiş. Her videonun
  kare kare hedef kutusu ve sınıfı, yanındaki `_LABELS.mat` dosyasındadır.
- Kullanım amacı: Sınıflandırıcının ağırlıklarının hesaplanması (`train_classifier.py`) ve başarının, aynı
  kayıt oturumuna ait videolar hiçbir zaman hem eğitimde hem testte olmayacak şekilde gruplu 8 katlı çapraz
  doğrulama ile ölçülmesi.

**2. Yardımcı veri: Wikimedia Commons serbest lisanslı videolar**
- 44 yakın çekim drone, kuş ve uçak videosu. Her birinin bağlantısı, yazarı ve lisansı
  [egitim_ek_kaynaklar.csv](egitim_ek_kaynaklar.csv) dosyasında listelenmiştir.
- Kullanım amacı: Kameraya yakın, büyük görünen hedeflerde de doğru sınıflandırma için ek eğitim örnekleri.

**Not:** Kendi çektiğimiz birkaç drone videosu canlı demo ve görsel test için kullanıldı. Bunlar ayrı bir veri
seti olarak teslim edilmemiştir; başarı sonuçları yalnızca Svanström veri setinden hesaplanmıştır. Eğitilmiş model `model.json` olarak zip'in içindedir, bu nedenle sistemi
çalıştırmak için veri setini indirmek gerekmez. Veri seti yalnızca modeli yeniden eğitmek/ölçmek için gerekir.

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
| [egitim_ek_kaynaklar.csv](egitim_ek_kaynaklar.csv) | Wikimedia Commons ek eğitim videolarının bağlantı / lisans listesi |
| [sonuclar.json](sonuclar.json) | Çapraz doğrulama sonuçları |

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

## Çalıştırma
```
pip install -r requirements.txt
python main.py --video herhangi_bir_video.mp4
```

## Modeli yeniden eğitme / ölçme (isteğe bağlı)
```
git clone https://github.com/DroneDetectionThesis/Drone-detection-dataset
pip install mcos-decoder
python train_classifier.py --data Drone-detection-dataset/Data/Video_V     # ~10 dk, model.json yazar
python evaluate.py --data Drone-detection-dataset/Data/Video_V --videos V_BIRD_045 V_DRONE_001
```
