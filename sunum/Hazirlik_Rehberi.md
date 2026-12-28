# Sunum Hazırlık Rehberi

**Kodda gezinme:** `detector.py` dosyasında **Ctrl+F → "SUNUM"** ara. Her önemli yerde `[SUNUM-n]` etiketli bir açıklama var; numaralar anlatım sırasıyla aynı.

**Adlar Türkçe:** `detector.py` içindeki bütün sınıf, fonksiyon, sabit ve değişken adları Türkçe. Örnekler: `TespitHatti` (tespit hattı), `Iz` (iz), `MerkezTakipci`, `tespit_et`, `isle`, `_zamansal_adaylar`, `YAVAS_HIZ`. OpenCV ve NumPy fonksiyonları (`cv2.morphologyEx`, `np.median` gibi) kütüphaneye ait oldukları için İngilizce kalır.

## 1. Ezberle: 30 saniyelik özet

> "Sabit kamera videosunda uçan nesneleri bulup drone, kuş veya uçak olarak ayırıyorum; derin öğrenme yok. Tespit iki yoldan yapılıyor: **arka plan çıkarma** (MOG2) hareket edeni, **morfolojik top-hat** ise havada asılı duran nesneyi de buluyor. Maskeyi **açma ve kapama** ile temizliyorum, lekeleri karelerden karelere **takip** ediyorum. Her izin 3 saniyelik **yörüngesinden ve şeklinden** 13 özellik çıkarıyorum; bunların ağırlıklı toplamı kararı veriyor. 224 gerçek videoda doğruluk **%90**."

## 2. "Hangi yöntemleri nerede kullandın?"

- **MOG2 arka plan çıkarmayı** hareket eden nesneyi bulmak için `_zamansal_adaylar` fonksiyonunda kullandım.
- **Açma ve kapamayı** gürültüyü silip drone parçalarını birleştirmek için yine `_zamansal_adaylar` fonksiyonunda kullandım.
- **Top-hat dönüşümünü** havada duran drone'u bulmak için `_arka_plan_tahmini` fonksiyonunda kullandım.
- **Fourier dönüşümünü** kuşun kanat çırpmasını bulmak için `classifier.py` dosyasında kullandım.

## 3. Akış: kodda nerede?

| Etiket | Adım | Tek cümle |
|---|---|---|
| SUNUM-1 | `isle` | Her kare: tespit et, takip et, pervaneyi ölç |
| SUNUM-2 | `tespit_et` | Gri ton, kamera kayması, iki tespit yolu, birleştirme |
| SUNUM-3 | Faz korelasyonu | Fourier ile kameranın kaç piksel kaydığı |
| SUNUM-4 | Zemin maskesi | Ağaç ve bina gibi dokulu bölgeler dışarıda bırakılır |
| SUNUM-5 | Top-hat / black-hat | Gökyüzünde küçük parlak/koyu nesneyi bulur (hareketsiz olsa da) |
| SUNUM-6 | MAD eşiği | Eşik, gürültüden her karede otomatik hesaplanır |
| **SUNUM-7** | **Arka plan çıkarma + morfoloji** | **MOG2, gölge atma, açma 3×3, kapama 11×11, bağlı bileşenler** |
| SUNUM-8 | Üç kare farkı | Kamera hareket ederken MOG2 yerine kullanılır |
| SUNUM-9 | Momentler | Lekenin eksenleri, yönü ve doluluğu |
| SUNUM-10 | Takip | Hızla konum tahmini, en yakın eşleştirme |
| SUNUM-11 | Doğrulama | Yerinde sallanan dal hedef sayılmaz |
| SUNUM-12 | Sınıflandırma | 13 özellik, olasılık, kanıt biriktirme |
| SUNUM-13 | Pervane ipucu | Büyük hedefte dönen pervane farkı |

**SUNUM-7 en önemlisi:** proje başlığındaki "arka plan çıkarma + morfolojik filtreleme" tam olarak orası.

## 4. Temel kavramlar (kısa)

- **MOG2:** Her piksel için birkaç Gauss dağılımıyla "normal" renkleri öğrenir; uymayan piksel ön plandır. Sallanan yaprak gibi iki renkli arka planlara bu sayede uyum sağlar.
- **Açma** (aşınma, sonra genişleme): küçük gürültüyü siler. **Kapama** (genişleme, sonra aşınma): kopuk parçaları birleştirir.
- **Top-hat** = f − açma(f), küçük parlak nesne. **Black-hat** = kapama(f) − f, küçük koyu nesne.
- **Neden iki tespit yolu?** Havada duran (hover) drone hareket etmez; arka plan çıkarma onu göremez, top-hat görür.
- **MAD:** σ = 1,4826·medyan|r|. Medyan, nesneden etkilenmez. Alt eşik 3,5σ, üst eşik 6σ (Canny'deki çift eşik mantığı).
- **Faz korelasyonu:** İki karenin Fourier dönüşümünden kayma tepesi bulunur; kamera titreşimi telafi edilir.
- **Kanat çırpma:** Kuşun yüksekliği periyodik olarak değişir; FFT ile 2–13 Hz bandında güç aranır.
- **Ölçekten bağımsızlık:** Hız "gövde boyu/saniye" cinsinden; uzaktaki küçük ve yakındaki büyük kuş aynı değeri verir.

| Özellik | Drone | Kuş | Uçak |
|---|---|---|---|
| Doğrusallık | düşük (zikzak) | orta | çok yüksek |
| Hız değişkenliği | yüksek | orta | çok düşük |
| Kanat çırpma | yok | **var** | yok |
| Doluluk | düşük (kollar) | orta | yüksek |
| Düşey hareket | yüksek | orta | düşük |

## 5. "m" tuşundaki pencereyi nasıl oluşturduk?

Bu soru gelecek. Cevap:

> "Ayrı bir hesaplama yok hocam. Tespit fonksiyonu (`tespit_et`, **SUNUM-M** etiketi) her karede ara maskeleri zaten bir sözlükte döndürüyor. `main.py`'deki `mask_panel` fonksiyonu bunları 2×2 ızgaraya diziyor."

| Sol üst: **Orijinal kare** | Sağ üst: **Birleşik aday maske** (top-hat VEYA hareket, `bitwise_or`) |
|---|---|
| Sol alt: **Zemin maskesi** (beyaz = zemin, buraya gökyüzü tespiti bakmaz) | Sağ alt: **Hareket maskesi** (MOG2 veya 3 kare farkı, açma uygulanmış) |

- **Teknik ayrıntı:** Maskeler siyah-beyaz (0/255) tek kanallı görüntüler. Renkli kareyle yan yana koyabilmek için `cvtColor(GRAY2BGR)` ile 3 kanala çevriliyor, yarı boyuta küçültülüyor. Sonra `np.hstack` ile yatay, `np.vstack` ile dikey birleştiriliyor. Başlıklar `cv2.putText` ile yazılıyor.
- **Gösterirken:** `SPACE` ile duraklat, `n` ile kare kare ilerlet. Sağ alt panelde drone'un beyaz bir leke olarak çıktığını göster; "bu, arka plan çıkarma ve morfoloji sonrası maske" de.

## 6. "Yapay zeka kullanmadın mı?" (kritik soru)

> "Sinir ağı yok hocam. Tespit, morfoloji, takip ve Fourier tamamen klasik görüntü işleme. Karar aşamasında 13 özelliğin ağırlıklı toplamını alıyorum: lojistik regresyon, en temel doğrusal istatistik modeli. 'Doğrusallık şundan büyükse uçak' gibi eşikleri elle denemek yerine ağırlıkları videolardan hesapladım. Toplam 315 ağırlık var, hepsi `model.json` dosyasında okunabilir; bir CNN'de milyonlarca parametre olur. Özellikleri ise ben tasarladım, her birinin fiziksel bir anlamı var."

(315 = 3 sınıf × 105 terim; 105 = 1 sabit + 13 özellik + 91 ikili çarpım.)

## 7. Olası sorular

- **Neden derin öğrenme yok?** Konu klasik görüntü işleme. Ayrıca uzaktaki drone 10–20 piksel; o boyutta doku yoktur ama hareket deseni vardır. GPU olmadan saniyede 35–60 kare çalışıyor.
- **Drone ile kuşu nasıl ayırıyorsun?** Kuş kanat çırpar (Fourier ile ölçülür) ve silueti değişir; drone durabilir, dik inip kalkabilir.
- **Uçağı nasıl ayırıyorsun?** Dümdüz ve sabit hızla gider; gövdesi uzun ve doludur.
- **Neden 3×3 açma, 11×11 kapama?** Açma çekirdeği büyük olsaydı küçük drone'u da silerdi. Kapama ise gövde ile pervaneler arasındaki birkaç piksellik boşluğu kapatmalı. Değerleri deneyerek seçtim.
- **Bulutlar?** Bulut kenarı yumuşak, nesne kenarı keskin; kenar keskinliğiyle eleniyor. Çok bulutlu havada ayrı bir mod var.
- **Kamera oynarsa?** Faz korelasyonuyla kayma ölçülüyor; kamera hareket ederken MOG2 yerine hizalanmış üç kare farkı kullanılıyor.
- **Rüzgârla uçan çöp?** Sallanan dal ve yaprak doğrulama adımında eleniyor (SUNUM-11). Dürüst cevap: "Çöp için etiketli veri bulamadım, ölçemedim; raporda sınırlılık olarak yazdım."
- **Ezber (overfitting) yok mu?** Gruplu 8 katlı çapraz doğrulama: her video, kendisini görmemiş bir modelle test edildi. Art arda numaralı benzer videolar hep aynı katta tutuldu. **Dikkat:** drone1, drone2 ve test.mp4 son modelin eğitiminde var; bunları "hiç görmedi" diye sunma.
- **Kesinlik / duyarlılık / F1?** Kesinlik: "drone dediklerimin kaçı drone?" Duyarlılık: "dronların kaçını buldum?" F1: ikisinin harmonik ortalaması.
- **Kanıt biriktirme neden?** Tek bir karenin hatası kararı değiştirmesin; eski kanıt 0,97 ile sönümleniyor.

## 8. Sonuçlar ve zayıf noktalar

**Sonuçlar:**

- Video doğruluğu **%90,0** (bulunamayan 9 video hata sayılırsa %86,4).
- F1: drone 0,93; kuş 0,84; uçak 0,89.
- İlk sürüm %37,1'de kalıyordu.

**Zayıf noktaları önce sen söyle:**

- Süzülen kuş drone ile karışabiliyor (7 kuş videosu).
- Çöp için veri yoktu.
- 5 pikselden küçük hedefler bulunamıyor.

**Bilmediğin bir şey sorulursa uydurma:** "Detayı tam hatırlamıyorum hocam, mantığı şöyle..." deyip prensibi anlat.

## 9. Sunumdan önce kontrol listesi

1. Sunum bilgisayarında `python -m pip install -r requirements.txt` çalıştır.
2. `python main.py --video videolar/drone1.mp4` komutunu dene, `m` tuşuyla maske penceresini aç.
3. VS Code'da `detector.py` açık dursun, "SUNUM" aramasına hazır.
4. Sunumu kronometreyle bir kez prova et (en fazla 5 dakika).

## 10. Temel sorular: OpenCV ve Python

**OpenCV nedir?** Açık kaynaklı bir görüntü işleme kütüphanesi. Filtreleme, morfoloji ve video okuma gibi işlemler hazır fonksiyon olarak gelir; altında hızlı C++ kodu çalışır.

**Nasıl kurdun?** `pip install opencv-python numpy`. Gerekli paketler `requirements.txt` dosyasında yazılı; başka bir bilgisayarda `pip install -r requirements.txt` ile tek komutla kurulur.

**Koda nasıl entegre ettin?** Dosyanın başında `import cv2` ve `import numpy as np` var. Sonra bütün fonksiyonlar `cv2.` önekiyle çağrılır: `cv2.morphologyEx(...)` gibi.

**OpenCV ile NumPy'nin ilişkisi?** OpenCV'de bir görüntü aslında bir NumPy dizisidir. Gri görüntü (yükseklik × genişlik) boyutunda bir matristir; her eleman 0–255 arası bir parlaklık değeridir. Renkli görüntüde 3 kanal vardır. Bu yüzden maskeleri `np.median`, `np.hstack` gibi NumPy işlemleriyle de kullanabiliyorum.

**Renk sırası:** OpenCV renkleri **BGR** sırasıyla tutar (RGB değil). Kırmızı `(0, 0, 255)` olarak yazılır.

**Video döngüsü (main.py):**

| Ne | OpenCV fonksiyonu |
|---|---|
| Video veya kamera açma | `cv2.VideoCapture(dosya)` / `cv2.VideoCapture(0)` |
| Kare okuma | `ret, kare = cap.read()` (video bitince `ret` False döner) |
| Ekranda gösterme | `cv2.imshow("pencere adı", kare)` |
| Tuş bekleme | `cv2.waitKey(ms)`: hem kareyi ekrana çizer hem basılan tuşu verir |
| Sonucu kaydetme | `cv2.VideoWriter(...)` |
| Kapatma | `cap.release()`, `cv2.destroyAllWindows()` |

**Projede kullandığım başlıca OpenCV fonksiyonları:**

| Adım | Fonksiyon |
|---|---|
| Boyutlandırma, gri ton | `cv2.resize`, `cv2.cvtColor(..., COLOR_BGR2GRAY)` |
| Arka plan çıkarma | `cv2.createBackgroundSubtractorMOG2`, `.apply(kare)` |
| Eşikleme | `cv2.threshold` |
| Morfoloji | `cv2.getStructuringElement` (yapı elemanı), `cv2.morphologyEx` (açma, kapama), `cv2.dilate` |
| Nesne ayırma | `cv2.connectedComponentsWithStats` |
| Kare farkı, hizalama | `cv2.absdiff`, `cv2.warpAffine` |
| Kamera kayması | `cv2.phaseCorrelate`, `cv2.createHanningWindow` |
| Şekil ölçümü | `cv2.moments`, `cv2.convexHull`, `cv2.contourArea`, `cv2.boundingRect` |
| Bulanıklaştırma, kenar | `cv2.GaussianBlur`, `cv2.blur`, `cv2.Laplacian` |
| Sahne değişimi | `cv2.calcHist`, `cv2.compareHist` |
| Pervane ipucu | `cv2.matchTemplate` |
| Çizim | `cv2.rectangle`, `cv2.line`, `cv2.putText` |

**`cv2.morphologyEx` nasıl kullanılır?** `cv2.morphologyEx(maske, cv2.MORPH_OPEN, cekirdek)`. İkinci parametre işlemi seçer: `MORPH_OPEN` açma, `MORPH_CLOSE` kapama. Çekirdek `cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))` ile üretilir.

**Kod nasıl çalıştırılıyor?** `python main.py --video videolar/drone1.mp4`. Komut satırı parametreleri Python'un `argparse` modülüyle okunuyor.

**Dosyalar:** `main.py` video okur, gösterir, tuşları dinler · `detector.py` tespit ve takip · `classifier.py` özellikler ve karar · `train_classifier.py` ağırlıkları hesaplar · `model.json` hesaplanmış ağırlıklar.
