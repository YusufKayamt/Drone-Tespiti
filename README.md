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
2. **Sahne değişimi tespiti:** Ardışık karelerin histogram mesafesi (Bhattacharyya) büyükse ya da keskinlik
   (Laplace varyansı) birden 2 katından fazla değişirse (kurgu kesmesi, odak değişimi) arka plan modeli sıfırlanır.
3. **Arka plan çıkarma (MOG2):** Her piksel bir Gauss karışımıyla modellenir, modele uymayan pikseller ön plandır.
   Gölge pikselleri (127) eşikleme ile atılır.
4. **Morfolojik işlemler:**
   - *Açma (erosion + dilation, 3x3):* tuz-biber gürültüsünü siler. Bu **temiz maske**dir.
   - *Genişletme + kapanma:* aynı nesnenin kopuk parçalarını (gövde, pervane) tek lekede birleştirir.
5. **Kontur analizi:** Lekelerden aday bölgeler çıkarılır, yakın kutular birleştirilir.
   Her bölgede temiz maskedeki gerçek piksellerden **sıkı kutu** alınır. Genişletme kutuyu şişirdiği için
   ölçümler şişmiş kutudan değil buradan yapılır.
6. **Seçici arka plan güncellemesi:** Doğrulanmış ve yer değiştirmiş hedeflerin pikselleri modele öğretilmez.
   Böylece **havada asılı kalan (hover) drone arka plana karışıp kaybolmaz**. Bu, arka plan çıkarmanın bilinen zaafıdır.
7. **Hayalet (ghost) bastırma:** Arka plana karışmış bir nesne ayrılınca eski yerinde sahte ön plan oluşur.
   Gerçek nesnenin kenarları (Sobel gradyanı) şu anki karede, hayaletinki ise sadece arka plan görüntüsünde vardır.
   Bu karşılaştırmayla hayaletler silinir.
8. **Takip:** Mesafe tabanlı global açgözlü eşleştirme yapılır, hız ile bir sonraki konum tahmin edilir.
   10 kareye kadar kayıp toleransı vardır, 3 kez doğrulanmamış izler gösterilmez.
9. **Kural tabanlı sınıflandırma** (son 15-20 karenin geçmişinden):

| Sınıf | Kural |
|---|---|
| KUŞ | Kanat çırpma: yükseklikte ≥3 yön değişimi **ve** göreli std ≥ %10, **veya** dar/dikey form (en-boy < 1.2) |
| UÇAK | Doğrusallık ≥ 0.95, hız ≥ 6 px/kare, **sabit hız** (değişkenlik katsayısı ≤ 0.25), en-boy ≥ 1.6 |
| DRONE | Diğer katı gövdeli hedefler (asılı kalabilir, hızlanıp yavaşlar, yön değiştirir) |

   Kararlar son 15 karenin **çoğunluk oylaması** ile verilir, bu da titremeyi önler.
   İlk 8 karede hedef `ANALIZ` (gri) gösterilir. Kadraj kenarında kırpılmış kareler ölçüme katılmaz.

## Değerlendirme (sentetik demo, 900 kare)
`python evaluate.py` çıktısı:

| Sınıf | Tespit oranı | Sınıflandırma doğruluğu |
|---|---|---|
| DRONE | %95.7 | %100.0 |
| KUŞ | %97.2 | %99.5 |
| UÇAK | %92.8 | %100.0 |

Genel sınıflandırma doğruluğu %99.8, yanlış alarm 0. Kaçırılan kareler hedefin ekrana girip çıktığı
ve ilk `ANALIZ` kareleridir. ~30 FPS'de gerçek zamanlı çalışır.

## Gerçek video testi
12 saniyelik, 1080p, elde çekilmiş, flu bulut arka planlı DJI drone videosu (301 kare):
- Drone hareket etmeye başladığı 33. kareden kadrajdan çıktığı 271. kareye kadar kesintisiz takip edildi,
  227 karenin tamamında **DRONE** olarak sınıflandı.
- Videonun sonundaki odak değişimi sahne değişimi olarak yakalandı, yanlış alarm oluşmadı.
- İlk ~1.3 saniyede tespit yok: drone ilk karede asılı durduğu için arka planın parçası sanılıyor.
  Hareket edince yakalanıyor ve geride kalan hayalet bastırılıyor.

## Sınırlamalar
- Sabit ya da yavaş hareket eden kamera varsayılır. Arka plan flu değilse kamera kayması yanlış alarm üretir
  (ön plan oranı %35'i aşan kareler atlanır).
- İlk karede hareketsiz duran hedef, hareket edene kadar görülmez.
- Eşikler piksel/kare cinsindendir ve hedefin uzaklığına bağlıdır. Çok uzak bir uçak yavaş görünüp drone sanılabilir.
- Sentetik test rotaları sabittir. Gerçek videolarda eşiklerin ayarlanması gerekebilir.
- Bulutlu/hareketli arka planda (ağaç, su) yanlış alarm artabilir.
