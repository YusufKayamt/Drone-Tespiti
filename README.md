# Drone Tespiti

OpenCV ile videodaki hareketli hava hedeflerini bulan ve **DRONE / KUŞ / UÇAK** olarak ayıran,
derin öğrenme kullanmayan, klasik sayısal görüntü işleme tabanlı bir proje.

## Kurulum ve çalıştırma
```
pip install -r requirements.txt
python create_demo_video.py   # demo.mp4 + demo_gt.json (gerçek etiketler) üretir
python main.py                # test.mp4 varsa onu, yoksa demo.mp4'ü işler
python evaluate.py            # demo.mp4 üzerinde doğruluk / karışıklık matrisi
python simulate_test.py       # videoya yapay kuş ve uçak ekleyen test modu
```

`main.py` seçenekleri:

| Seçenek | Açıklama |
|---|---|
| `--video dosya.mp4` | İşlenecek video (varsayılan `test.mp4`, yoksa `demo.mp4`) |
| `--camera 0` | Web kamerası |
| `--save sonuc.mp4` | İşlenmiş görüntüyü video olarak kaydet |
| `--no-display` | Pencere açmadan işle (`--save` ile birlikte) |
| `--min-pixels N` | Hedef için min. ön plan pikseli (çok uzak/küçük hedefler için düşür) |

Tuşlar: `q`/`ESC` çıkış, `SPACE` duraklat, `m` maske penceresi. Simülasyonda ek olarak `b` kuş, `a` uçak.

## Nasıl çalışır?
Kod: [detector.py](detector.py)

1. **Boyut normalizasyonu:** Genişlik 1024 px yapılır, **en-boy oranı korunur**
   (oran bozulsaydı sınıflandırmanın ana özelliği olan en-boy oranı da bozulurdu).
2. **Sahne değişimi tespiti:** Görüntü keskinliği (Laplace varyansı) birden 2 katından fazla değişirse
   (odak değişimi), histogram mesafesi (Bhattacharyya) çok büyükse (kurgu kesmesi) ya da 3 kare üst üste
   ekranın %35'inden fazlası hareketli görünürse arka plan modeli sıfırlanır.
3. **Kamera hareketi tahmini:** Ardışık kareler arasındaki kayma **faz korelasyonu** ile
   (Fourier uzayında çapraz güç spektrumu) ölçülür. Takip edilen hedeflerin bölgesi maskelenir ki
   kamera yerine hedefin hareketi ölçülmesin. Medyan kayma 1.5 px/kareyi aşarsa **hareketli kamera** moduna geçilir.
4. **Ön plan çıkarma** (iki mod):
   - *Sabit kamera: MOG2 arka plan çıkarma.* Her piksel bir Gauss karışımıyla modellenir, modele uymayan
     pikseller ön plandır. Gölge pikselleri (127) eşikleme ile atılır.
   - *Hareketli kamera: hareket telafili üç kare farkı.* t-1 ve t-2 kareleri kamera kaymasına göre hizalanır.
     `|t - (t-1)|` ve `|t - (t-2)|` farklarının ikisi de eşiği aşan pikseller hareketlidir.
     Eşik, gürültüden (medyan mutlak sapma) otomatik hesaplanır. Bu mod MOG2 ısınırken de kullanılır.
     Ayrıca izler kamera kaymasıyla birlikte kaydırılır, böylece hız ve rota sahneye göre ölçülür.
5. **Morfolojik işlemler:**
   - *Açma (erosion + dilation, 3x3):* tuz-biber gürültüsünü siler. Bu **temiz maske**dir.
   - *Genişletme + kapanma:* aynı nesnenin kopuk parçalarını (gövde, pervane) tek lekede birleştirir.
6. **Kontur analizi:** Lekelerden aday bölgeler çıkarılır, yakın kutular birleştirilir.
   Her bölgede temiz maskedeki gerçek piksellerden **sıkı kutu** alınır. Genişletme kutuyu şişirdiği için
   ölçümler şişmiş kutudan değil buradan yapılır.
7. **Seçici arka plan güncellemesi:** Doğrulanmış ve yer değiştirmiş hedeflerin pikselleri MOG2'ye öğretilmez.
   Böylece **havada asılı kalan (hover) drone arka plana karışıp kaybolmaz**. Bu, arka plan çıkarmanın bilinen zaafıdır.
8. **Hayalet (ghost) bastırma:** Arka plana karışmış bir nesne ayrılınca eski yerinde sahte ön plan oluşur.
   Gerçek nesnenin kenarları (Sobel gradyanı) şu anki karede, hayaletinki ise sadece arka plan görüntüsünde vardır.
   Bu karşılaştırmayla hayaletler silinir.
9. **Takip:** Mesafe tabanlı global açgözlü eşleştirme yapılır, hız ile bir sonraki konum tahmin edilir.
   10 kareye kadar kayıp toleransı vardır, 3 kez doğrulanmamış izler gösterilmez.
10. **Kural tabanlı sınıflandırma** (son 15-20 karenin geçmişinden):

| Sınıf | Kural |
|---|---|
| KUŞ | Kanat çırpma: kutu yüksekliğinde ≥3 yön değişimi **ve** göreli std ≥ %15 |
| UÇAK | Doğrusallık ≥ 0.95, hız ≥ 6 px/kare, **sabit hız** (değişkenlik katsayısı ≤ 0.25), en-boy ≥ 1.6 |
| DRONE | Diğer katı gövdeli hedefler (asılı kalabilir, hızlanıp yavaşlar, yön değiştirir) |

   Yalnızca en-boy oranına bakarak kuş denmez, çünkü alttan görülen drone da kare görünür.
   Kararlar son 15 karenin **çoğunluk oylaması** ile verilir, bu da titremeyi önler.
   İlk 8 karede hedef `ANALIZ` (gri) gösterilir. Kadraj kenarında kırpılmış kareler ölçüme katılmaz.

## Değerlendirme

### Sentetik demo (900 kare, gerçek etiketli)
`python evaluate.py` çıktısı:

| Sınıf | Tespit oranı | Sınıflandırma doğruluğu |
|---|---|---|
| DRONE | %95.7 | %100.0 |
| KUŞ | %97.5 | %97.8 |
| UÇAK | %92.8 | %100.0 |

Genel sınıflandırma doğruluğu %99.1, yanlış alarm 0. Kaçırılan kareler hedefin ekrana girip çıktığı
ve ilk `ANALIZ` kareleridir.

### Gerçek videolar (stok drone videoları, videolar depoda yoktur)

| Video | Özellik | Sonuç |
|---|---|---|
| test.mp4 (301 kare) | Elde çekim, flu bulut arka plan, sonda odak değişimi | 254 kare DRONE, hiç yanlış sınıf yok. Odak değişimi yakalandı |
| drone1.mp4 (503 kare) | Sabit kamera, mavi gökyüzü, hover | 487 kare DRONE, hiç yanlış sınıf yok |
| drone2.mp4 (256 kare) | **Dikey telefon videosu, kamera hareketli**, alttan görünüm | 247 kare DRONE, tek iz, yanlış alarm yok |

İşleme hızı 1080p videolarda ~20-25 FPS'dir (video çözme dahil).

## Sınırlamalar
- Kamera hareketi yalnızca **öteleme** olarak modellenir. Hızlı dönme ya da zoom'da kare farkı modu yanlış alarm üretebilir.
- Hareketli kamera modunda kameranın takip ettiği ve görüntüde hiç kıpırdamayan bir hedef zayıf görünür
  (pervane hareketi ve küçük kaymalar sayesinde pratikte yakalanır).
- İlk karede hareketsiz duran hedef, hareket edene kadar görülmez.
- Eşikler piksel/kare cinsindendir ve hedefin uzaklığına bağlıdır. Çok uzak bir uçak yavaş görünüp drone sanılabilir.
- Gerçek kuş ve uçak videolarıyla henüz test edilmedi. Bu sınıflar sentetik demo ve simülasyon modunda gösterilir.
- Hareketli arka planda (ağaç, su) yanlış alarm artabilir.
