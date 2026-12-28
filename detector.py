"""
Drone / Kuş / Uçak tespit çekirdeği (klasik sayısal görüntü işleme, derin öğrenme yok).

Her kare için işlem hattı:
  1. Boyut normalizasyonu   : en-boy oranı korunarak genişlik 1024 px yapılır.
  2. Kamera hareketi        : faz korelasyonu (Fourier) ile kareler arası kayma ölçülür.
  3. Zemin maskesi          : dokulu (ağaç, bina, tarla) bölgeler gökyüzünden ayrılır.
  4. Uzamsal tespit         : iki ölçekte morfolojik top-hat / black-hat. Gökyüzünden parlak ya da
                              koyu olan yalıtık nesneleri, hareketsiz (hover) olsalar bile bulur.
  5. Zamansal tespit        : MOG2 arka plan çıkarma (sabit kamera) veya hareket telafili
                              üç kare farkı (hareketli kamera). Zemin önündeki hedefleri bulur.
  6. Takip                  : hız tahminli, mesafe tabanlı global açgözlü eşleştirme.
  7. Sınıflandırma          : yörünge + şekil + kanat çırpma özellikleri (classifier.py).
"""
import math
from collections import Counter, deque

import cv2
import numpy as np

import classifier

HEDEF_GENISLIK = 1024
MAKS_YUKSEKLIK = 1024        # dikey telefon videolarında yükseklik bununla sınırlanır

# BGR renkleri
RENKLER = {
    "DRONE": (0, 0, 255),       # kırmızı
    "KUS": (255, 140, 30),      # mavi
    "UCAK": (0, 215, 255),      # sarı
    "ANALIZ": (200, 200, 200),  # gri: henüz yeterli geçmiş yok
}

BIRLESTIRME_ORANI = 3.0        # hareketli leke, içindeki parçadan bu kadar büyükse bütün sayılır
PERVANE_MIN_BOYUT = 40      # pervane titreşimi bu boydan büyük hedeflerde ölçülür (px)
OLCU_BOYUTU = 24      # şekil özellikleri nesne bu boydayken ölçülür (px)
OLCU_CEKIRDEGI = 15      # ... ve bu kadar gerçek pikselden oluşuyormuş gibi (uzak hedef bulanıklığı)
HAREKET_GENISLIGI = 256       # faz korelasyonu bu genişlikte yapılır (hız için)
KAMERA_HAREKET_ESIK_AC = 1.5        # medyan kayma (px/kare) bunu aşarsa "hareketli kamera" modu
KAMERA_HAREKET_ESIK_KAPA = 0.6       # bunun altına inerse tekrar "sabit kamera" modu

BULUTLU_ORAN = 0.03      # top-hat yanıtı gökyüzünün bu kadarını kaplıyorsa hava bulutludur

# Yerinde duran bir leke ancak belirgin ve keskin kenarlıysa hedeftir (bulut parçası elemesi)
DURGUN_HIZ = -1.0      # log(gövde boyu / sn): saniyede gövdesinin ~1/3'ünden az yol alan
DURGUN_MIN_TEPE = 29.0   # gri seviye
DURGUN_MIN_KESKINLIK = 0.42  # komşu piksel farkı / tepe karşıtlık
YAVAS_HIZ = -0.3        # saniyede gövdesinin ~3/4'ünden az yol alan
YUMUSAK_KESKINLIK = 0.46


def oranli_boyutlandir(kare, hedef_genislik=HEDEF_GENISLIK, maks_yukseklik=MAKS_YUKSEKLIK):
    """En-boy oranını bozmadan genişliği hedef_genislik'e (yüksekliği en çok maks_yukseklik'e) getirir."""
    h, w = kare.shape[:2]
    olcek = min(hedef_genislik / float(w), maks_yukseklik / float(h))
    if abs(olcek - 1.0) < 1e-3:
        return kare
    yontem = cv2.INTER_AREA if olcek < 1 else cv2.INTER_LINEAR
    return cv2.resize(kare, (int(round(w * olcek)), int(round(h * olcek))), interpolation=yontem)


def _dikdortgen(k):
    return cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))


# --------------------------------------------------------------------------- #
#  Leke ölçümü
# --------------------------------------------------------------------------- #
def leke_olc(artik_goruntu, kutu, kaydirma=(0, 0), min_seviye=5.0):
    """
    Bir aday bölgede nesnenin siluetini yarı-tepe eşiğiyle çıkarıp şeklini ölçer.
    artik_goruntu: arka plan farkı (işaretli, float32). Dönen sözlükte kutu, alan, momentlerden
    ana/yan eksen, yön, doluluk ve işaretli karşıtlık bulunur; nesne yoksa None.
    """
    H, W = artik_goruntu.shape
    x, y, w, h = kutu
    x0, y0, x1, y1 = max(0, x - 3), max(0, y - 3), min(W, x + w + 3), min(H, y + h + 3)
    r = artik_goruntu[y0:y1, x0:x1]
    a = np.abs(r)
    tepe = float(a.max()) if a.size else 0.0
    if tepe < min_seviye:
        return None
    m = (a > max(min_seviye * 0.8, 0.3 * tepe)).astype(np.uint8)
    noktalar = cv2.findNonZero(m)
    if noktalar is None:
        return None
    bx, by, bw, bh = cv2.boundingRect(noktalar)
    # [SUNUM-9] GÖRÜNTÜ MOMENTLERİ: 2. dereceden merkezi momentler (mu20, mu02, mu11) lekeye oturan
    # elipsin uzun ekseni (major), kısa ekseni (minor) ve yönünü (angle) verir.
    # Doluluk (solidity) = alan / dışbükey örtü alanı: drone kolları boşluk bırakır -> düşük.
    M = cv2.moments(m, binaryImage=True)
    alan = M["m00"]
    if alan < 1:
        return None
    mu20, mu02, mu11 = M["mu20"] / alan, M["mu02"] / alan, M["mu11"] / alan
    ortak = math.sqrt(4 * mu11 ** 2 + (mu20 - mu02) ** 2)
    ana_eksen = 4 * math.sqrt(max((mu20 + mu02 + ortak) / 2, 0.08))
    yan_eksen = 4 * math.sqrt(max((mu20 + mu02 - ortak) / 2, 0.08))
    aci = 0.5 * math.atan2(2 * mu11, mu20 - mu02)
    ys, xs = np.nonzero(m)
    degerler = r[ys, xs]
    agirliklar = np.abs(degerler)
    agirlik_toplami = float(agirliklar.sum())
    ortu = cv2.contourArea(cv2.convexHull(noktalar)) if len(noktalar) >= 3 else 0.0
    return {
        "box": (int(x0 + bx + kaydirma[0]), int(y0 + by + kaydirma[1]), bw, bh),
        "centroid": (x0 + kaydirma[0] + float((xs * agirliklar).sum()) / agirlik_toplami,
                     y0 + kaydirma[1] + float((ys * agirliklar).sum()) / agirlik_toplami),
        "area": float(alan), "major": ana_eksen, "minor": yan_eksen, "angle": aci,
        "solidity": min(1.0, alan / (ortu + 0.5 * (bw + bh))),
        "peak": tepe,
        "bright": float(degerler[degerler > 0].sum()) / agirlik_toplami,  # 1: tamamen parlak, 0: tamamen koyu
    }


def normalize_olc(artik_goruntu, kutu, olcek, min_seviye=5.0):
    """
    Ölçek normalizasyonu: büyük (yakın) nesneler, uzak nesnelerle aynı çözünürlüğe indirilip
    öyle ölçülür. Aksi halde yakındaki dronun ince kolları ile uzaktaki dronun bulanık silueti
    çok farklı doluluk/uzama değerleri verir ve aynı kurallar ikisinde birden çalışmaz.
    olcek: artik_goruntu'nun tam (1024 px) çözünürlüğe oranı. Sonuç tam çözünürlük cinsindendir.
    """
    H, W = artik_goruntu.shape
    x, y, w, h = kutu
    dogal = leke_olc(artik_goruntu, kutu, min_seviye=min_seviye)
    if dogal is None:
        return None
    en_uzun = max(dogal["box"][2:])
    cikti = _lekeyi_olcekle(dogal, olcek) if olcek != 1.0 else dogal
    if en_uzun * olcek <= OLCU_BOYUTU:
        return cikti
    m = max(4, en_uzun // 4)
    x0, y0, x1, y1 = max(0, x - m), max(0, y - m), min(W, x + w + m), min(H, y + h + m)
    bolge = artik_goruntu[y0:y1, x0:x1]
    f = OLCU_CEKIRDEGI / en_uzun
    boyut = (max(4, round(bolge.shape[1] * f)), max(4, round(bolge.shape[0] * f)))
    kucuk = cv2.resize(bolge, boyut, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_LINEAR)
    buyutme = OLCU_BOYUTU / OLCU_CEKIRDEGI
    kucuk = cv2.resize(kucuk, None, fx=buyutme, fy=buyutme, interpolation=cv2.INTER_LINEAR)
    c = leke_olc(kucuk, (0, 0, kucuk.shape[1], kucuk.shape[0]), min_seviye=0.5 * min_seviye)
    if c is None:
        return cikti
    c = _lekeyi_olcekle(c, olcek * en_uzun / OLCU_BOYUTU)
    for anahtar in ("area", "major", "minor", "angle", "solidity", "bright"):
        cikti[anahtar] = c[anahtar]
    cikti["shape"] = c["box"][2:]
    return cikti


def _lekeyi_olcekle(b, k):
    """Küçültülmüş görüntüde ölçülen lekeyi tam çözünürlüğe taşır."""
    x, y, w, h = b["box"]
    b = dict(b)
    b["box"] = (int(x * k), int(y * k), int(round(w * k)), int(round(h * k)))
    b["centroid"] = ((b["centroid"][0] + 0.5) * k, (b["centroid"][1] + 0.5) * k)
    b["area"] *= k * k
    b["major"] *= k
    b["minor"] *= k
    return b


def _halkaya_gore_olc(gri, etiketler, indeks, istat, olcek, m=4):
    """
    Maskesi bilinen bir lekeyi, hemen çevresindeki halkanın medyan parlaklığına göre ölçer.
    (Arka plan tahmini gerektirmez: bulut ya da zemin önündeki nesnelerde de çalışır.)
    """
    H, W = gri.shape
    x, y, w, h, _ = istat
    x0, y0, x1, y1 = max(0, x - m), max(0, y - m), min(W, x + w + m), min(H, y + h + m)
    ic = etiketler[y0:y1, x0:x1] == indeks
    g = gri[y0:y1, x0:x1].astype(np.float32)
    halka = g[~cv2.dilate(ic.astype(np.uint8), _dikdortgen(3)).astype(bool)]
    fark = np.where(ic, g - (float(np.median(halka)) if halka.size else 0.0), 0.0)
    fark = fark.astype(np.float32)
    b = normalize_olc(fark, (0, 0, x1 - x0, y1 - y0), olcek)
    if b is None:
        return None
    ox, oy = x0 * olcek, y0 * olcek
    bx, by, bw, bh = b["box"]
    b["box"] = (int(bx + ox), int(by + oy), bw, bh)
    b["centroid"] = (b["centroid"][0] + ox, b["centroid"][1] + oy)
    kenar = max(np.abs(np.diff(g, axis=1)).max(initial=0), np.abs(np.diff(g, axis=0)).max(initial=0))
    b["sharp"] = float(kenar / b["peak"])
    return b


def _icinde(nokta, kutu, pay=0):
    x, y, w, h = kutu
    return x - pay <= nokta[0] <= x + w + pay and y - pay <= nokta[1] <= y + h + pay


# --------------------------------------------------------------------------- #
#  Takip
# --------------------------------------------------------------------------- #
class Iz:
    def __init__(self, iz_kimlik, tespit, maks_rota):
        self.kimlik = iz_kimlik
        self.rota = deque(maxlen=maks_rota)        # ekranda çizilen rota (kamera telafili)
        self.gozlemler = deque(maxlen=classifier.WINDOW)  # özellik geçmişi: tam görünen kareler
        self.kamera = np.zeros(2)                      # birikmiş kamera kayması
        self.hiz = np.zeros(2)
        self.etiket = "ANALIZ"
        self.puanlar = {}
        self.kanit = np.zeros(len(classifier.CLASSES))
        self.ozellikler = None
        self.kacirilan = 0
        self.isabet = 0
        self.yas = 0
        self.baslangic = tespit["centroid"]
        self.maks_yol = 0.0
        self.gokyuzu_isabet = 0
        self.pervane = deque(maxlen=60)   # pervane titreşimi ölçümleri (büyük hedeflerde)
        self._parca = None
        self.ekle(tespit)

    @property
    def renk(self):
        return RENKLER[self.etiket]

    def tahmini_konum(self):
        """Son hıza göre bir sonraki konum tahmini (hızlı hedefleri kaçırmamak için)."""
        x, y = self.rota[-1]
        k = min(self.kacirilan + 1, 6)
        return x + self.hiz[0] * k, y + self.hiz[1] * k

    def kaydir(self, dx, dy):
        """Kamera hareketini telafi et: geçmiş konumları kamerayla birlikte kaydır."""
        self.rota = deque(((x + dx, y + dy) for x, y in self.rota), maxlen=self.rota.maxlen)
        self.baslangic = (self.baslangic[0] + dx, self.baslangic[1] + dy)
        self.kamera += (dx, dy)
        x, y, w, h = self.kutu
        self.kutu = (int(round(x + dx)), int(round(y + dy)), w, h)

    def ekle(self, tespit):
        c = tespit["centroid"]
        if self.rota:
            adim = (np.array(c) - self.rota[-1]) / (self.kacirilan + 1)
            alfa = 0.5 if self.isabet < 4 else 0.3
            self.hiz = (1 - alfa) * self.hiz + alfa * adim
        self.kutu = tespit["box"]
        self.rota.append(c)
        self.kacirilan = 0
        self.isabet += 1
        self.gokyuzu_isabet += tespit["source"] == "sky"
        self.maks_yol = max(self.maks_yol, math.hypot(c[0] - self.baslangic[0],
                                                          c[1] - self.baslangic[1]))
        if tespit["partial"]:
            return  # kadraj kenarında kırpılmış nesne: şekil ölçümü güvenilmez
        w, h = tespit.get("shape", tespit["box"][2:])
        self.gozlemler.append((self.yas, c[0] - self.kamera[0], c[1] - self.kamera[1], w, h, tespit["area"], tespit["major"], tespit["minor"], tespit["angle"],
                         tespit["solidity"], tespit["peak"], tespit["bright"], tespit["sharp"],
                         c[0], c[1], self.pervane[-1] if self.pervane else np.nan))
        if len(self.gozlemler) >= classifier.MIN_HISTORY:
            self._siniflandir()

    # [SUNUM-13] PERVANE İPUCU: hedefin bu kareki görüntüsü öncekiyle matchTemplate ile hizalanır,
    # kalan fark ölçülür. Dönen pervane her karede farklı görünür -> fark büyük -> DRONE lehine.
    def pervane_olc(self, gri):
        """
        Pervane titreşimi: hedefin bu kareki görüntüsü bir önceki kareyle en iyi biçimde hizalanır
        (şablon eşleştirme), kalan normalize kare farkı ölçülür. Katı gövdeli uçakta ve kuşta fark
        küçüktür; dronun dönen pervaneleri ise her karede farklı göründüğü için fark büyüktür.
        Yalnızca yeterince büyük (>= PERVANE_MIN_BOYUT px) hedeflerde anlamlıdır.
        """
        x, y, w, h = self.kutu
        if max(w, h) < PERVANE_MIN_BOYUT or self.kacirilan:
            self._parca = None
            return
        m = 6
        parca = gri[max(0, y - m):y + h + m, max(0, x - m):x + w + m]
        onceki, self._parca = self._parca, parca
        if onceki is None or parca.shape[0] < 12 or parca.shape[1] < 12:
            return
        onceki = cv2.resize(onceki, (parca.shape[1], parca.shape[0]), interpolation=cv2.INTER_AREA)
        arama = cv2.copyMakeBorder(onceki, 4, 4, 4, 4, cv2.BORDER_REPLICATE)
        skor = cv2.matchTemplate(arama, parca[2:-2, 2:-2], cv2.TM_SQDIFF_NORMED)
        self.pervane.append(float(skor.min()))

    # [SUNUM-12] SINIFLANDIRMA: son ~3 sn gözlemden 13 özellik (classifier.py) -> 3 sınıf olasılığı.
    # Kanıt biriktirme: eski kanıt 0.97 ile sönümlenip yenisi eklenir; etiket ancak 0.05'ten fazla
    # üstünlükle değişir (histerezis) -> etiket kareden kareye titremez.
    def _siniflandir(self):
        self.ozellikler = classifier.compute_features(self.gozlemler)
        # Kanıt biriktirme: tek bir karenin yanılması kararı değiştirmesin
        self.kanit = 0.97 * self.kanit + classifier.score(self.ozellikler, self.pervane)
        p = self.kanit / self.kanit.sum()
        self.puanlar = dict(zip(classifier.CLASSES, map(float, p)))
        en_iyi = classifier.CLASSES[int(np.argmax(p))]
        # Histerezis: etiket ancak belirgin bir üstünlükte değişir (titremeyi önler)
        if self.etiket == "ANALIZ" or self.puanlar[en_iyi] > self.puanlar[self.etiket] + 0.05:
            self.etiket = en_iyi

    # [SUNUM-11] DOĞRULAMA: en az 5 kare görülmeli. Gökyüzündeyse bulut/mercek lekesi elemesinden
    # geçmeli; zemin önündeyse en az 30 px gerçekten yer değiştirmeli (sallanan dal elenir).
    def dogrulandi(self):
        """
        Hedef sayılma koşulu: gökyüzünde yalıtık duran nesne kısa bir doğrulama süresi sonunda;
        zemin önündeki hareketli leke ise ancak gerçekten yer değiştirdiyse gösterilir
        (yerinde sallanan ağaç dalları böylece elenir).
        """
        if self.isabet < 5 or self.isabet < 0.5 * self.yas:
            return False
        if self.gokyuzu_isabet >= 0.6 * self.isabet:
            if self.ozellikler and self._parazit_mi(self.ozellikler):
                return False
            return self.maks_yol > 6 or self.isabet >= 12
        return self.maks_yol > max(30, 0.8 * max(self.kutu[2], self.kutu[3]))


    @staticmethod
    def _parazit_mi(f):
        """Uçan nesne olmayan gökyüzü lekeleri: bulut parçası, uzak zemin dokusu, mercek lekesi."""
        if f["size"] > 30 and f["peak"] < 15:
            return True  # büyük ve çok soluk: bulut
        if f["speed"] < DURGUN_HIZ and (
                f["peak"] < DURGUN_MIN_TEPE or f["sharp"] < DURGUN_MIN_KESKINLIK
                or (f["peak"] < 1.4 * DURGUN_MIN_TEPE and f["sharp"] < 1.25 * DURGUN_MIN_KESKINLIK)):
            return True  # yerinde duran, soluk ya da yumuşak kenarlı: bulut parçası / zemin
        if f["speed"] < YAVAS_HIZ and f["sharp"] < YUMUSAK_KESKINLIK and f["peak"] < 1.4 * DURGUN_MIN_TEPE:
            return True  # yavaş ve bulanık: odak dışı zemin dokusu (titreyen el kamerası)
        # Mercek üzerindeki toz: kamera ne yaparsa yapsın ekranda aynı noktada, aynı biçimde kalır
        return (f["n"] >= 45 and f["size"] < 18
                and (f["screen_std"] < 0.3 or (f["screen_std"] < 0.6 and f["scene_std"] > 4)))


class MerkezTakipci:
    """
    Mesafe tabanlı çoklu nesne takibi. Tüm (iz, tespit) çiftleri mesafeye göre sıralanıp en
    yakından başlanarak eşleştirilir; eşleşmeyen iz maks_kacirma kare boyunca hayatta tutulur.
    """

    def __init__(self, maks_kacirma=12, maks_rota=90):
        self.izler = {}
        self.sonraki_kimlik = 0
        self.maks_kacirma = maks_kacirma
        self.maks_rota = maks_rota

    # [SUNUM-10] TAKİP: her izin bir sonraki konumu hızından tahmin edilir; tahmine yakın (kapı
    # mesafesi içinde) ve boyu benzer tespitlerle çiftler kurulur, en yakın çiftten başlanarak
    # eşleştirilir. Eşleşmeyen tespit yeni iz açar, eşleşmeyen iz 12 kareye kadar yaşatılır.
    def guncelle(self, tespitler):
        ciftler = []
        for iz_no, iz in self.izler.items():
            iz.yas += 1
            px, py = iz.tahmini_konum()
            boyut = max(iz.kutu[2], iz.kutu[3])
            kapi = 18 + 0.6 * boyut + 0.7 * math.hypot(*iz.hiz) + 3 * iz.kacirilan
            if iz.isabet < 3:
                kapi += 15  # hızı henüz bilinmeyen yeni iz
            for di, tespit in enumerate(tespitler):
                d = math.hypot(tespit["centroid"][0] - px, tespit["centroid"][1] - py)
                ds = max(tespit["box"][2], tespit["box"][3])
                oran = max(boyut, ds, 8) / max(min(boyut, ds), 8)
                if d < kapi and oran < 4:
                    ciftler.append((d + 4 * (oran - 1) - 0.3 * min(iz.isabet, 20), iz_no, di))
        ciftler.sort()

        kullanilan_izler, kullanilan_tespitler = set(), set()
        for _, iz_no, di in ciftler:
            if iz_no in kullanilan_izler or di in kullanilan_tespitler:
                continue
            self.izler[iz_no].ekle(tespitler[di])
            kullanilan_izler.add(iz_no)
            kullanilan_tespitler.add(di)

        for iz_no in list(self.izler):
            iz = self.izler[iz_no]
            if iz_no not in kullanilan_izler:
                iz.kacirilan += 1
                if iz.kacirilan > (self.maks_kacirma if iz.isabet > 8 else 3):
                    del self.izler[iz_no]
        for di, tespit in enumerate(tespitler):
            if di not in kullanilan_tespitler:
                self.izler[self.sonraki_kimlik] = Iz(self.sonraki_kimlik, tespit, self.maks_rota)
                self.sonraki_kimlik += 1
        return self.gorunen_izler()

    def kaydir(self, dx, dy):
        for t in self.izler.values():
            t.kaydir(dx, dy)

    def gorunen_izler(self):
        """Doğrulanmış ve bu karede (ya da en çok 2 kare önce) görülmüş izler."""
        return [t for t in self.izler.values() if t.kacirilan <= 2 and t.dogrulandi()]


# --------------------------------------------------------------------------- #
#  Tespit hattı
# --------------------------------------------------------------------------- #
class TespitHatti:
    def __init__(self, min_piksel=8, isinma_kareleri=15, maks_on_plan_orani=0.35, gecmis=400,
                 sahne_hist_esigi=0.25, sahne_keskinlik_orani=3.0):
        """
        min_piksel          : bir hedefin sahip olması gereken min. piksel sayısı (1024 px ölçeğinde)
        isinma_kareleri     : MOG2 arka planı öğrenirken kare farkının kullanıldığı ilk kareler
        maks_on_plan_orani  : zamansal ön plan bunu aşarsa (sarsıntı, sahne değişimi) o kare atlanır
        """
        self.min_piksel = min_piksel
        self.isinma_kareleri = isinma_kareleri
        self.maks_on_plan_orani = maks_on_plan_orani
        self.gecmis = gecmis
        self.sahne_hist_esigi = sahne_hist_esigi
        self.sahne_keskinlik_orani = sahne_keskinlik_orani
        self.cekirdek3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        self._onceki_sahne = None
        self.sahne_degisimleri = 0
        self.takipci = None
        self.sifirla()

    def sifirla(self):
        self.arka_plan = self._yeni_arka_plan_modeli()
        sonraki_kimlik = self.takipci.sonraki_kimlik if self.takipci else 0
        self.takipci = MerkezTakipci()
        self.takipci.sonraki_kimlik = sonraki_kimlik  # sıfırlamadan sonra da ID'ler tekrar etmesin
        self.kare_no = 0
        self.arka_plan_yasi = 0
        self._arka_plan_eskidi = False
        self._tasma_kareleri = 0
        self.kamera_hareketli = False
        self.kamera_kaymasi = (0.0, 0.0)
        self._onceki_hareket = None
        self._hann_penceresi = None
        self._kayma_buyuklukleri = deque(maxlen=5)
        self._gri_gecmis = deque(maxlen=2)
        self._son_kayma = (0.0, 0.0)

    # [SUNUM-7a] MOG2: her piksel için birkaç Gauss dağılımıyla "normal" renkleri öğrenir.
    # history=400 kare hafıza, varThreshold=40 ön plan sayılma uzaklığı, gölgeler 127 ile işaretlenir.
    def _yeni_arka_plan_modeli(self):
        # detectShadows=True: gölgeler 127 ile işaretlenir ve sonra eşiklenerek atılır
        return cv2.createBackgroundSubtractorMOG2(history=self.gecmis, varThreshold=40,
                                                  detectShadows=True)

    # ---- sahne ve kamera ---------------------------------------------------- #
    def _sahne_degisti_mi(self, gri):
        """Kurgu kesmesi / ani odak değişimi: histogram (Bhattacharyya) ve keskinlik (Laplace)."""
        kucuk = cv2.resize(gri, (256, 144), interpolation=cv2.INTER_AREA)
        histogram = cv2.calcHist([kucuk], [0], None, [32], [0, 256])
        histogram = cv2.GaussianBlur(histogram, (1, 5), 0)
        keskin = float(cv2.Laplacian(kucuk, cv2.CV_32F).var()) + 5.0
        onceki, self._onceki_sahne = self._onceki_sahne, (histogram, keskin)
        if onceki is None:
            return False
        uzaklik = cv2.compareHist(onceki[0], histogram, cv2.HISTCMP_BHATTACHARYYA)
        oran = max(keskin, onceki[1]) / min(keskin, onceki[1])
        return uzaklik > self.sahne_hist_esigi or oran > self.sahne_keskinlik_orani

    def _kamera_kaymasi_tahmini(self, gri):
        """
        Ardışık karelerin faz korelasyonu (Fourier uzayında çapraz güç spektrumu).
        Takip edilen hedefler maskelenir ki kamera yerine hedefin hareketi ölçülmesin.
        """
        k = HAREKET_GENISLIGI / float(gri.shape[1])
        boyut = (HAREKET_GENISLIGI, int(round(gri.shape[0] * k)))
        kucuk = cv2.resize(gri, boyut, interpolation=cv2.INTER_AREA).astype(np.float32)
        kucuk = cv2.GaussianBlur(kucuk, (0, 0), 1.2)
        onceki, self._onceki_hareket = self._onceki_hareket, kucuk
        if onceki is None or onceki.shape != kucuk.shape:
            return 0.0, 0.0
        a, b = onceki.copy(), kucuk.copy()
        for t in self.takipci.izler.values():
            if t.isabet < 3:
                continue
            x, y, w, h = t.kutu
            x0, y0 = max(0, int((x - 15) * k)), max(0, int((y - 15) * k))
            x1, y1 = max(0, int((x + w + 15) * k) + 1), max(0, int((y + h + 15) * k) + 1)
            if b[y0:y1, x0:x1].size:
                dolgu = float(np.median(b[y0:y1, x0:x1]))
                a[y0:y1, x0:x1] = dolgu
                b[y0:y1, x0:x1] = dolgu
        if float(cv2.Laplacian(b, cv2.CV_32F).std()) < 0.35:
            return 0.0, 0.0  # dokusuz gökyüzü: kayma ölçülemez
        if self._hann_penceresi is None or self._hann_penceresi.shape != kucuk.shape:
            self._hann_penceresi = cv2.createHanningWindow(boyut, cv2.CV_32F)
        # [SUNUM-3] FAZ KORELASYONU: iki karenin Fourier dönüşümünden kayma (dx, dy) bulunur.
        # Hanning penceresi kenar süreksizliğinin sahte frekans üretmesini önler. response = tepe güveni.
        (dx, dy), yanit = cv2.phaseCorrelate(a, b, self._hann_penceresi)
        if yanit < 0.08 or math.hypot(dx, dy) > HAREKET_GENISLIGI / 6:
            return 0.0, 0.0  # güvenilmez tepe: kayma yok say
        return dx / k, dy / k

    # ---- uzamsal tespit (gökyüzü) -------------------------------------------- #
    # [SUNUM-4] ZEMİN MASKESİ: görüntü - bulanık görüntü = ince ayrıntı. Ayrıntının yoğun olduğu ve
    # kadraj kenarına değen geniş bölgeler (ağaç, bina) zemindir; gökyüzü tespiti buralara bakmaz.
    def _zemin_maskesi(self, yarim):
        """
        Dokulu zemin maskesi (1/8 çözünürlük): ince ayrıntının (yüksek frekans) yoğun olduğu ve
        kadraj kenarına bağlı geniş bölgeler (ağaç, bina, tarla). Bulutlarda ince ayrıntı yoktur;
        gökyüzündeki yalıtık hedefler ise kenara bağlı geniş bir bölge oluşturmaz.
        """
        a = (cv2.absdiff(yarim, cv2.GaussianBlur(yarim, (0, 0), 2)) > 4).astype(np.uint8) * 255
        kucuk = cv2.resize(a, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
        yogunluk = cv2.blur(kucuk, (7, 7))
        doku = (yogunluk > 0.13 * 255).astype(np.uint8)
        doku = cv2.morphologyEx(doku, cv2.MORPH_CLOSE, _dikdortgen(9))
        n, etk, st, _ = cv2.connectedComponentsWithStats(doku)
        cikti = np.zeros_like(doku)
        H, W = doku.shape
        for i in range(1, n):
            x, y, w, h, alan = st[i]
            kenarda = x <= 1 or y <= 1 or x + w >= W - 1 or y + h >= H - 1
            if (kenarda and alan > 0.012 * H * W) or alan > 0.12 * H * W:
                cikti[etk == i] = 1
        cikti = cv2.dilate(cikti, _dikdortgen(3))
        # Gökyüzü üst kenara ulaşır: zeminin içinde/altında kalan boşluklar da zemindir
        n, etk, st, _ = cv2.connectedComponentsWithStats((cikti == 0).astype(np.uint8), connectivity=4)
        for i in range(1, n):
            x, y, w, h, alan = st[i]
            if y > 1 and (alan < 0.05 * H * W or (y + h >= H - 1 and y > 0.4 * H)):
                cikti[etk == i] = 1
        return cikti

    @staticmethod
    def _arka_plan_tahmini(gri, k):
        """
        k pikselden küçük nesneleri silinmiş gökyüzü. Açılış parlak, kapanış koyu nesneyi siler;
        ikisinin iki sıradaki zincirinin ortalaması her iki türü de temizler. Bu tahminin
        görüntüden farkı, işaretli bir top-hat (+) / black-hat (-) dönüşümüdür.
        """
        # [SUNUM-5] TOP-HAT / BLACK-HAT (morfolojik filtreleme):
        #   açma (aşınma->genişleme) k px'den küçük PARLAK nesneyi siler,
        #   kapama (genişleme->aşınma) k px'den küçük KOYU nesneyi siler.
        #   İki sıranın ortalaması = nesnesiz gökyüzü. Görüntü - bu = sadece küçük nesneler kalır.
        #   (+) değer parlak nesne (top-hat), (-) değer koyu nesne (black-hat).
        cekirdek = _dikdortgen(k)
        oc = cv2.morphologyEx(cv2.morphologyEx(gri, cv2.MORPH_OPEN, cekirdek), cv2.MORPH_CLOSE, cekirdek)
        co = cv2.morphologyEx(cv2.morphologyEx(gri, cv2.MORPH_CLOSE, cekirdek), cv2.MORPH_OPEN, cekirdek)
        s = k // 2 | 1
        return cv2.blur(cv2.addWeighted(oc, 0.5, co, 0.5, 0).astype(np.float32), (s, s))

    def _uzamsal_adaylar(self, gri):
        """İki ölçekli top-hat / black-hat ile gökyüzündeki yalıtık nesneler."""
        H, W = gri.shape
        yarim = cv2.resize(gri, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
        taban = self._arka_plan_tahmini(yarim, 25)
        zemin = self._zemin_maskesi(yarim)
        artik = gri - cv2.resize(taban, (W, H), interpolation=cv2.INTER_LINEAR)
        zemin_tam = cv2.resize(zemin, (W, H), interpolation=cv2.INTER_NEAREST)
        gokyuzu = zemin_tam == 0
        if gokyuzu.mean() < 0.02:
            return [], zemin_tam, np.zeros((H, W), np.uint8)
        # [SUNUM-6] OTOMATİK EŞİK (MAD): sigma = 1.4826 * medyan(|r|) gürültünün sağlam tahmini.
        # Medyan kullanıldığı için nesnenin kendisi tahmini bozmaz. Alt eşik 3.5σ (aday piksel),
        # üst eşik 6σ (lekenin tepesi bunu geçmeli) -> Canny'deki gibi çift (histerezis) eşik.
        sigma = 1.4826 * float(np.median(np.abs(artik[::4, ::4][gokyuzu[::4, ::4]])))
        alcak_esik = float(np.clip(3.5 * sigma, 4.0, 14.0))
        yuksek_esik = float(np.clip(6.0 * sigma, 9.0, 28.0))

        maske = ((np.abs(artik) > alcak_esik) & gokyuzu).astype(np.uint8) * 255
        if cv2.countNonZero(maske) > BULUTLU_ORAN * np.count_nonzero(gokyuzu):
            # Bulutlu gökyüzü: top-hat bulut lekelerine de yanıt verir, kenar keskinliğine geç
            adaylar, keskin_maske = self._keskin_adaylar(yarim, zemin)
            return adaylar, zemin_tam, cv2.resize(keskin_maske, (W, H), interpolation=cv2.INTER_NEAREST)
        # --- küçük ölçek: ~50 px'e kadar nesneler ---
        birlesik = cv2.morphologyEx(maske, cv2.MORPH_CLOSE, _dikdortgen(9))  # gövde + pervane parçaları
        kucuk = self._bilesenler(birlesik, artik, yuksek_esik, alcak_esik, zemin_tam, 1.0, 64)
        # --- büyük ölçek: ~50-300 px nesneler (1/4 çözünürlük) ---
        q = cv2.resize(gri, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        p = 40
        qp = cv2.copyMakeBorder(q, p, p, p, p, cv2.BORDER_REPLICATE)
        rq = (qp - self._arka_plan_tahmini(qp, 75))[p:-p, p:-p]
        gq = cv2.resize(zemin, (rq.shape[1], rq.shape[0]), interpolation=cv2.INTER_NEAREST)
        mq = ((np.abs(rq) > max(12.0, alcak_esik)) & (gq == 0)).astype(np.uint8) * 255
        mq = cv2.morphologyEx(mq, cv2.MORPH_CLOSE, _dikdortgen(5))
        buyukler = [b for b in self._bilesenler(mq, rq, max(25.0, yuksek_esik), 12.0, gq, 4.0, 400)
               if max(b["box"][2:]) >= 44]
        adaylar = buyukler + [d for d in kucuk if not any(_icinde(d["centroid"], b["box"], 12) for b in buyukler)]
        return adaylar, zemin_tam, maske

    def _keskin_adaylar(self, yarim, zemin):
        """
        Bulutlu gökyüzünde tespit (1/2 çözünürlük): bulutlar yumuşak, uçan nesneler keskin kenarlıdır.
        Yüksek geçiren süzgeçle (görüntü - Gauss) yalnızca keskin ayrıntılar bırakılır, kapanışla
        birleştirilir; nesne, hemen çevresindeki halkanın medyanına göre ölçülür.
        """
        H, W = yarim.shape
        ayrinti = cv2.absdiff(yarim, cv2.GaussianBlur(yarim, (0, 0), 3))
        gokyuzu = cv2.resize(zemin, (W, H), interpolation=cv2.INTER_NEAREST) == 0
        gurultu = 1.4826 * float(np.median(ayrinti[gokyuzu]))
        maske = ((ayrinti > max(9.0, 6 * gurultu)) & gokyuzu).astype(np.uint8) * 255
        leke = cv2.morphologyEx(maske, cv2.MORPH_CLOSE, _dikdortgen(9))
        n, etk, st, _ = cv2.connectedComponentsWithStats(leke, connectivity=8)
        cikti = []
        for i in np.argsort(-st[1:, cv2.CC_STAT_AREA])[:60] + 1:
            x, y, w, h, alan = st[i]
            if alan * 4 < self.min_piksel or max(w, h) > 0.5 * max(W, H):
                continue
            if not gokyuzu[max(0, y - 1):y + h + 1, max(0, x - 1):x + w + 1].all():
                continue
            b = _halkaya_gore_olc(yarim, etk, i, st[i], 2.0)
            if b is None or b["peak"] < 25 or b["sharp"] < 0.3 or b["area"] < self.min_piksel:
                continue
            b["partial"] = bool(x <= 1 or y <= 1 or x + w >= W - 1 or y + h >= H - 1)
            b["source"] = "sky"
            cikti.append(b)
        return cikti, maske

    def _bilesenler(self, maske, artik, yuksek_esik, alcak_esik, zemin, olcek, maks_boyut):
        """İkili maskedeki bileşenlerden nesne ölçütlerini sağlayanları ölçer."""
        n, _, st, _ = cv2.connectedComponentsWithStats(maske, connectivity=8)
        H, W = maske.shape
        sira = np.argsort(-st[1:, cv2.CC_STAT_AREA])[:300] + 1
        cikti = []
        for i in sira:
            x, y, w, h, alan = st[i]
            if max(w, h) * olcek > maks_boyut or alan * olcek * olcek < self.min_piksel * 0.5:
                continue
            # zemine değen parça (direk ucu, dal) yalıtık değildir
            if zemin[max(0, y - 2):y + h + 2, max(0, x - 2):x + w + 2].any():
                continue
            b = normalize_olc(artik, (x, y, w, h), olcek, min_seviye=alcak_esik)
            if b is None or b["peak"] < yuksek_esik or b["area"] < self.min_piksel:
                continue
            # Bulut kenarı elemesi: gerçek nesnenin kenarı keskin, bulutunki yumuşaktır
            bolge = artik[max(0, y - 2):y + h + 2, max(0, x - 2):x + w + 2]
            kenar = max(np.abs(np.diff(bolge, axis=1)).max(initial=0),
                       np.abs(np.diff(bolge, axis=0)).max(initial=0))
            if kenar < (0.16 if olcek == 1.0 else 0.35) * b["peak"]:
                continue
            b["sharp"] = float(kenar / b["peak"])
            m = 1 if olcek == 1.0 else 0
            b["partial"] = bool(x <= m or y <= m or x + w >= W - m or y + h >= H - m)
            b["source"] = "sky"
            cikti.append(b)
        return cikti

    # ---- zamansal tespit ------------------------------------------------------ #
    # [SUNUM-8] ÜÇ KARE FARKI: |t-(t-1)| VE |t-(t-2)| ikisi birden eşiği aşmalı; tek farkta nesnenin
    # eski yerinde "hayalet" kalırdı. Kamera kaymışsa eski kareler warpAffine ile önce hizalanır.
    def _kare_farki(self, gri, kayma):
        """
        Hareket telafili üç kare farkı: t-1 ve t-2 kamera kaymasına göre hizalanır;
        |t-(t-1)| VE |t-(t-2)| birlikte eşiği aşan pikseller hareketlidir.
        """
        if len(self._gri_gecmis) < 2:
            return np.zeros_like(gri)
        g2, g1 = self._gri_gecmis
        H, W = gri.shape
        s1 = kayma
        s2 = (kayma[0] + self._son_kayma[0], kayma[1] + self._son_kayma[1])
        d = []
        for g, s in ((g1, s1), (g2, s2)):
            m = np.float32([[1, 0, s[0]], [0, 1, s[1]]])
            d.append(cv2.absdiff(gri, cv2.warpAffine(g, m, (W, H),
                                                      borderMode=cv2.BORDER_REPLICATE)))
        sigma = 1.4826 * float(np.median(d[0][::4, ::4]))
        esik = max(15.0, 4.0 * sigma)
        on_plan = ((d[0] > esik) & (d[1] > esik)).astype(np.uint8) * 255
        b = int(math.ceil(max(map(abs, s1 + s2)))) + 2  # hizalama sonrası geçersiz kenar bandı
        on_plan[:b], on_plan[-b:], on_plan[:, :b], on_plan[:, -b:] = 0, 0, 0, 0
        return on_plan

    def _mog2_on_plan(self, kare):
        if self._arka_plan_eskidi:  # kamera durdu: eski model geçersiz, yeniden öğren
            self.arka_plan = self._yeni_arka_plan_modeli()
            self.arka_plan_yasi = 0
            self._arka_plan_eskidi = False
        self.arka_plan_yasi += 1
        return self.arka_plan.apply(kare, learningRate=1.0 / min(self.arka_plan_yasi, self.gecmis))

    # [SUNUM-7] ARKA PLAN ÇIKARMA + MORFOLOJİK FİLTRELEME (proje başlığının tam karşılığı):
    #   1) ön plan maskesi: sabit kamerada MOG2, hareketli kamerada hizalanmış 3 kare farkı
    #   2) eşik 254: MOG2'nin gölge olarak işaretlediği (127) pikseller atılır
    #   3) AÇMA 3x3: tek piksellik tuz-biber gürültüsü silinir
    #   4) KAPAMA 11x11: drone gövdesi ile pervaneler gibi kopuk parçalar tek lekede birleşir
    #   5) bağlı bileşenler: her beyaz leke bir aday nesne olur, kutusu ve şekli ölçülür
    def _zamansal_adaylar(self, yarim_kare, kayma):
        gri = cv2.cvtColor(yarim_kare, cv2.COLOR_BGR2GRAY)
        s = (kayma[0] / 2, kayma[1] / 2)
        if self.kamera_hareketli:
            self._arka_plan_eskidi = True
            on_plan = self._kare_farki(gri, s)
        else:
            on_plan = self._mog2_on_plan(yarim_kare)
            if self.arka_plan_yasi <= self.isinma_kareleri:
                on_plan = self._kare_farki(gri, s)
        self._gri_gecmis.append(gri)
        self._son_kayma = s
        _, on_plan = cv2.threshold(on_plan, 254, 255, cv2.THRESH_BINARY)       # gölgeleri (127) at
        temiz = cv2.morphologyEx(on_plan, cv2.MORPH_OPEN, self.cekirdek3)        # tuz-biber gürültüsü
        if cv2.countNonZero(temiz) > self.maks_on_plan_orani * temiz.size:
            self._tasma_kareleri += 1
            if self._tasma_kareleri >= 5:
                self._arka_plan_eskidi = True  # model sahneye uymuyor: yeniden öğren
                self._tasma_kareleri = 0
            return [], temiz
        self._tasma_kareleri = 0
        leke = cv2.morphologyEx(temiz, cv2.MORPH_CLOSE, _dikdortgen(11))   # kopuk parçaları birleştir
        n, etk, st, _ = cv2.connectedComponentsWithStats(leke, connectivity=8)
        H, W = temiz.shape
        adaylar = []
        for i in np.argsort(-st[1:, cv2.CC_STAT_AREA])[:40] + 1:
            x, y, w, h, alan = st[i]
            if alan < self.min_piksel or max(w, h) > 0.7 * W:
                continue
            b = _halkaya_gore_olc(gri, etk, i, st[i], 2.0)
            if b is None:
                continue
            b["partial"] = bool(x <= 1 or y <= 1 or x + w >= W - 1 or y + h >= H - 1)
            b["source"] = "motion"
            adaylar.append(b)
        return adaylar, temiz

    # ---- ana döngü ------------------------------------------------------------ #
    # [SUNUM-2] TESPİT AKIŞI (her kare): gri ton -> sahne değişimi -> kamera kayması ->
    #   uzamsal tespit (top-hat, gökyüzü) + zamansal tespit (arka plan çıkarma, hareket) -> birleştir
    def tespit_et(self, kare):
        """Bir kareden tespit listesi ve ara maskeleri döndürür."""
        gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY)  # renk gerekmiyor, parlaklık yeterli
        if self._sahne_degisti_mi(gri):
            self.sahne_degisimleri += 1
            self.sifirla()
        self.kare_no += 1

        kayma = self._kamera_kaymasi_tahmini(gri)
        self.kamera_kaymasi = kayma
        self._kayma_buyuklukleri.append(math.hypot(*kayma))
        medyan = float(np.median(self._kayma_buyuklukleri))
        if not self.kamera_hareketli and medyan > KAMERA_HAREKET_ESIK_AC:
            self.kamera_hareketli = True
        elif self.kamera_hareketli and medyan < KAMERA_HAREKET_ESIK_KAPA:
            self.kamera_hareketli = False
        if math.hypot(*kayma) > 0.05:
            self.takipci.kaydir(*kayma)

        # Kamera 1.5 px/kare'den fazla kayıyorsa "hareketli kamera" modu (histerezisli: 1.5 aç / 0.6 kapat)
        gokyuzu, zemin, gokyuzu_maske = self._uzamsal_adaylar(gri)       # yol 1: top-hat (hareketsiz hedefi de bulur)
        H, W = gri.shape
        yarim_kare = cv2.resize(kare, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
        hareket, on_plan = self._zamansal_adaylar(yarim_kare, kayma)    # yol 2: arka plan çıkarma (yarı çözünürlük, hız için)
        if len(hareket) > (3 if self.kamera_hareketli else 12):
            hareket = []  # kamera kayması/rüzgâr: sahnenin kendisi kıpırdıyor, hedef değil
        # Büyük bir hareketli nesnenin içindeki küçük gökyüzü adayları onun parçalarıdır
        for m in hareket:
            if not m["partial"] or m["box"][2] > 60:
                gokyuzu = [s for s in gokyuzu if not (_icinde(s["centroid"], m["box"], 6)
                                              and m["box"][2] * m["box"][3] > BIRLESTIRME_ORANI
                                              * s["box"][2] * s["box"][3])]
        # Gökyüzü adayının ölçümü daha hassastır; hareket adayı yalnızca kalanları tamamlar
        hareket = [m for m in hareket
                  if not any(_icinde(s["centroid"], m["box"], 10)
                             or _icinde(m["centroid"], s["box"], 14) for s in gokyuzu)]
        # [SUNUM-M] 'm' penceresindeki görüntüler BURADA oluşur: ara maskeler sözlüğe konup döndürülür,
        # main.py'deki mask_panel() bunları 2x2 ızgaraya dizer. "clean" = hareket maskesi VEYA top-hat maskesi.
        on_plan_tam = cv2.resize(on_plan, (W, H), interpolation=cv2.INTER_NEAREST)
        maskeler = {"clean": cv2.bitwise_or(on_plan_tam, gokyuzu_maske), "sky": gokyuzu_maske, "motion": on_plan_tam,
                 "ground": zemin * 255}
        return gokyuzu + hareket, maskeler

    # [SUNUM-1] GİRİŞ NOKTASI: main.py her karede bunu çağırır.
    #   tespit_et()        -> bu karedeki aday nesneler + ara maskeler
    #   takipci.guncelle() -> adaylar önceki karelerdeki izlerle eşleşir, izler sınıflandırılır
    #   pervane_olc()      -> büyük hedeflerde pervane titreşimi ölçülür
    def isle(self, kare):
        tespitler, maskeler = self.tespit_et(kare)
        izler = self.takipci.guncelle(tespitler)
        gri = cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY).astype(np.float32)
        for t in self.takipci.izler.values():
            if t.isabet >= 3:
                t.pervane_olc(gri)
        return izler, maskeler


# --------------------------------------------------------------------------- #
#  Çizim
# --------------------------------------------------------------------------- #
def izleri_ciz(kare, izler):
    sayilar = Counter()
    for t in izler:
        renk = t.renk
        sayilar[t.etiket] += 1
        noktalar = [(int(x), int(y)) for x, y in t.rota]
        for i in range(1, len(noktalar)):   # rota: eskiden yeniye kalınlaşan çizgi
            cv2.line(kare, noktalar[i - 1], noktalar[i], renk, 1 + (3 * i) // len(noktalar), cv2.LINE_AA)
        x, y, w, h = t.kutu
        bosluk = 6
        cv2.rectangle(kare, (x - bosluk, y - bosluk), (x + w + bosluk, y + h + bosluk), renk, 2)
        yazi = f"#{t.kimlik} {t.etiket}"
        if t.puanlar:
            yazi += f" %{100 * t.puanlar[t.etiket]:.0f}"
        (tw, th), _ = cv2.getTextSize(yazi, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
        tx = int(np.clip(x - bosluk, 0, max(0, kare.shape[1] - tw - 6)))
        ty = y - bosluk - 8 if y - bosluk - 8 > 15 else y + h + bosluk + 18
        cv2.rectangle(kare, (tx, ty - th - 4), (tx + tw + 4, ty + 5), (25, 25, 25), -1)
        cv2.putText(kare, yazi, (tx + 2, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.55, renk, 1,
                    cv2.LINE_AA)
    return sayilar


def bilgi_paneli_ciz(kare, sayilar, fps=None, ek=None):
    panel = kare[10:50, 10:440]
    panel[:] = (panel * 0.35 + 13).astype(np.uint8)  # yarı saydam koyu şerit
    for ad, x in (("DRONE", 20), ("KUS", 135), ("UCAK", 235)):
        cv2.putText(kare, f"{ad}: {sayilar.get(ad, 0)}", (x, 37),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, RENKLER[ad], 2)
    if fps is not None:
        cv2.putText(kare, f"FPS: {fps:.0f}", (350, 37), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (220, 220, 220), 1)
    if ek:
        cv2.putText(kare, ek, (12, kare.shape[0] - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                    (230, 230, 230), 1)
