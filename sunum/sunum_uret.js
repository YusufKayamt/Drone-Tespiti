const pptxgen = require("pptxgenjs");
const sizeOf = require("image-size").default || require("image-size");
const fs = require("fs");
const { applyTheme } = require("C:/Users/kayay/.claude/skills/synced/bae00b57-1803-4e5d-ad4c-fbd10fcdb6ae_af5993e7-5c57-40b6-a5a2-a2df372fe73c/pptx/scripts/apply_theme.js");

const P = "C:/Users/kayay/Projects/Drone-Tespiti/";
const FIG = P + "rapor/sekiller/";
const OUT = P + "sunum/Sunum_Drone_Tespiti.pptx";
const res = JSON.parse(fs.readFileSync(P + "sonuclar.json", "utf8"));
const pct = (x) => "%" + (100 * x).toFixed(1).replace(".", ",");

const THEME = {
  name: "Gokyuzu",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "14202E", lt1: "FFFFFF", dk2: "0B2540", lt2: "EEF3F8",
    accent1: "1F6FB2", accent2: "D62728", accent3: "D4A017", accent4: "2E8BC0",
    accent5: "5B6B7C", accent6: "2E7D32", hlink: "1F6FB2", folHlink: "5B6B7C",
  },
};
const RED = "D62728", BLUE = "1F77B4", GOLD = "B8860B", NAVY = "0B2540", GREY = "5B6B7C", INK = "14202E";

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.author = "Yusuf Mete Kaya";
pres.title = "Sabit Kamera Görüntülerinde İHA ve Drone Tespiti";
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "BASLIK",
  background: { color: THEME.colors.dk2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.25, w: 8.8, h: 1.6, fontSize: 34, bold: true, color: C.background1, valign: "bottom", align: "left", fontFace: THEME.headFontFace }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 3.05, w: 8.8, h: 1.6, fontSize: 16, color: "CADCF0", valign: "top" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "ICERIK",
  background: { color: THEME.colors.lt1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.25, w: 9.0, h: 0.7, fontSize: 26, bold: true, color: C.text2, valign: "middle", align: "left", fontFace: THEME.headFontFace, margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 9.2, y: 5.2, w: 0.5, h: 0.3, fontSize: 10, color: "5B6B7C" },
});

function img(slide, path, x, y, maxW, maxH, extra = {}) {
  const d = sizeOf(fs.readFileSync(path));
  const k = Math.min(maxW / d.width, maxH / d.height);
  const w = d.width * k, h = d.height * k;
  slide.addImage({ path, x: x + (maxW - w) / 2, y: y + (maxH - h) / 2, w, h, ...extra });
  return { w, h };
}

function chip(slide, x, y, text, color, w = 1.15) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 0.36, fill: { color }, line: { color }, rectRadius: 0.08, objectName: "etiket " + text });
  slide.addText(text, { x, y, w, h: 0.36, fontSize: 13, bold: true, color: "FFFFFF", align: "center", valign: "middle", margin: 0, isTextBox: true });
}

function box(slide, x, y, w, h, name, fill = "EEF3F8") {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: "D5DEE8", width: 0.75 }, rectRadius: 0.08, objectName: name });
}

function num(slide, x, y, n, color = NAVY) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: 0.42, h: 0.42, fill: { color }, line: { color }, objectName: "numara " + n });
  slide.addText(String(n), { x, y, w: 0.42, h: 0.42, fontSize: 15, bold: true, color: "FFFFFF", align: "center", valign: "middle", margin: 0, isTextBox: true });
}

// 1 ---------------------------------------------------------------- Başlık
pres.addSection({ title: "Giriş" });
let s = pres.addSlide({ masterName: "BASLIK", sectionTitle: "Giriş" });
s.addText("Sabit Kamera Görüntülerinde Görüntü İşleme ile İHA ve Drone Tespiti", { placeholder: "title" });
s.addText([
  { text: "Arka plan çıkarma, morfolojik filtreleme ve hareket analiziyle drone / kuş / uçak ayrımı", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 8 } },
  { text: "Yusuf Mete Kaya  ·  225541058", options: { bold: true, color: "FFFFFF", breakLine: true } },
  { text: "Sayısal Görüntü İşleme  ·  23 Aralık 2026", options: {} },
], { placeholder: "body" });
chip(s, 0.6, 0.55, "DRONE", RED); chip(s, 1.9, 0.55, "KUŞ", BLUE); chip(s, 3.2, 0.55, "UÇAK", "C99A0E");
s.addNotes("Merhaba. Projemde sabit bir kameranın görüntüsünde uçan nesneleri buluyorum ve bunların drone mu, kuş mu, uçak mı olduğunu ayırt ediyorum. Derin öğrenme kullanmadım; arka plan çıkarma, morfolojik filtreleme ve hareket analizi gibi klasik görüntü işleme yöntemleriyle yaptım. (15 sn)");

// 2 ---------------------------------------------------------------- Problem
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Giriş" });
s.addText("Problem: gökyüzündeki birkaç piksel ne?", { placeholder: "title" });
img(s, FIG + "ornek_tespitler.jpg", 4.25, 1.1, 5.35, 3.95, { objectName: "örnek tespitler" });
s.addText([
  { text: "Uzaktaki drone sadece 5–20 piksel; şekli seçilmiyor", options: { bullet: true, breakLine: true } },
  { text: "Kuşlar en sık yanlış alarm sebebi", options: { bullet: true, breakLine: true } },
  { text: "Bulut, sallanan ağaç ve mercek tozu da leke oluşturur", options: { bullet: true, breakLine: true } },
  { text: "Amaç: derin öğrenme olmadan, her videoda çalışan ve sınıfı ayırt eden sistem", options: { bullet: true, bold: true } },
], { x: 0.5, y: 1.15, w: 3.55, h: 3.0, fontSize: 15, color: C.text1, paraSpaceAfter: 8, valign: "top", margin: 0, isTextBox: true });
box(s, 0.5, 4.2, 3.55, 0.95, "fikir kutusu");
s.addText([
  { text: "Temel fikir: ", options: { bold: true, color: NAVY } },
  { text: "şekil görünmese de hareket farklıdır. Uçak düz gider, kuş kanat çırpar, drone havada durur ve yön değiştirir.", options: { color: INK } },
], { x: 0.62, y: 4.25, w: 3.33, h: 0.85, fontSize: 13, valign: "middle", margin: 0, isTextBox: true });
s.addNotes("Uzaktaki bir drone görüntüde sadece birkaç piksel; şeklinden ne olduğu anlaşılmıyor. Kuşlar, bulutlar ve sallanan ağaçlar da yanlış alarm üretiyor. Ama nesnelerin hareketi farklı: uçak dümdüz gider, kuş kanat çırpar, drone havada durabilir ve ani yön değiştirir. Sistemim bu farktan yararlanıyor. (25 sn)");

// 3 ---------------------------------------------------------------- Kullanılan yöntemler
pres.addSection({ title: "Yöntem" });
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Yöntem" });
s.addText("Kullanılan görüntü işleme yöntemleri", { placeholder: "title" });
const H = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: NAVY } } });
const K = (t) => ({ text: t, options: { bold: true, color: NAVY, fill: { color: "E3ECF6" } } });
const N = (t, hl) => ({ text: t, options: hl ? { fill: { color: "E3ECF6" } } : {} });
const F = (t, hl) => ({ text: t, options: { fontFace: "Courier New", fontSize: 10.5, color: GREY, ...(hl ? { fill: { color: "E3ECF6" } } : {}) } });
const rows = [
  ["Gri tona çevirme, boyutlandırma", "Hızlandırır; her video aynı ölçüde (1024 px) işlenir", "tespit_et", false],
  ["Arka plan çıkarma (MOG2)", "Sabit kamerada hareket eden pikselleri bulur", "_zamansal_adaylar", true],
  ["Morfolojik açma (3×3)", "Tek piksellik gürültü noktalarını siler", "_zamansal_adaylar", true],
  ["Morfolojik kapama (11×11)", "Drone gövdesi ile pervaneleri tek lekede birleştirir", "_zamansal_adaylar", true],
  ["Top-hat / black-hat", "Havada duran (hareketsiz) küçük nesneyi bulur", "_arka_plan_tahmini", true],
  ["Otomatik eşikleme (MAD)", "Eşiği her karede gürültüden kendisi hesaplar", "_uzamsal_adaylar", false],
  ["Bağlı bileşenler, momentler", "Her lekeyi ayrı nesne yapar, boyunu ve şeklini ölçer", "leke_olc", false],
  ["Faz korelasyonu (Fourier)", "Kamera titremesini ölçüp telafi eder", "_kamera_kaymasi_tahmini", false],
  ["Hızlı Fourier dönüşümü (FFT)", "Kuşun kanat çırpma frekansını bulur", "classifier.py", false],
];
s.addTable([
  [H("Yöntem"), H("Ne işe yarıyor?"), H("Kodda nerede?")],
  ...rows.map(([a, b, c, hl]) => [hl ? K(a) : { text: a, options: { bold: true, color: NAVY } }, N(b, hl), F(c, hl)]),
], { x: 0.5, y: 1.05, w: 9.0, colW: [2.6, 4.0, 2.4], fontSize: 12.5, color: INK, border: { type: "solid", pt: 0.5, color: "D5DEE8" }, fill: { color: "FFFFFF" }, rowH: 0.36, valign: "middle", margin: [0.03, 0.08, 0.03, 0.08] });
s.addText("Mavi satırlar: proje konusundaki \"arka plan çıkarma + morfolojik filtreleme\". Hepsi OpenCV ve NumPy ile; derin öğrenme yok.", { x: 0.5, y: 4.85, w: 8.6, h: 0.35, fontSize: 11, italic: true, color: GREY, margin: 0, isTextBox: true });
s.addNotes("Bu tabloda kullandığım yöntemler, ne işe yaradıkları ve kodda nerede oldukları var. Projenin kalbi mavi satırlar: MOG2 ile arka plan çıkarma hareket eden nesneyi buluyor; morfolojik açma gürültüyü siliyor, kapama drone'un parçalarını birleştiriyor; top-hat dönüşümü de havada hareketsiz duran drone'u buluyor. Fourier dönüşümü de kuşun kanat çırpmasını buluyor. Hepsi OpenCV ve NumPy ile yazıldı. (35 sn)");

// 4 ---------------------------------------------------------------- Akış
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Yöntem" });
s.addText("Sistem adım adım nasıl çalışıyor?", { placeholder: "title" });
const steps = [
  ["Kareyi hazırla", "Gri tona çevrilir, 1024 piksele ölçeklenir. Kamera titremesi faz korelasyonuyla ölçülür."],
  ["Adayları bul", "MOG2 hareket eden pikselleri, top-hat gökyüzünde duran küçük nesneleri bulur."],
  ["Maskeyi temizle", "Açma gürültü noktalarını siler, kapama kopuk parçaları birleştirir."],
  ["Nesneleri ayır", "Bağlı bileşenler: her beyaz leke bir aday. Zemin, bulut ve mercek tozu elenir."],
  ["Takip et", "Her nesne kareden kareye eşleştirilir, rotası çıkarılır."],
  ["Sınıflandır", "3 saniyelik hareketten 13 özellik çıkarılır: DRONE, KUŞ ya da UÇAK."],
];
steps.forEach(([h, b], i) => {
  const col = i % 3, row = Math.floor(i / 3);
  const x = 0.5 + col * 3.05, y = 1.15 + row * 2.05;
  box(s, x, y, 2.8, 1.8, "adım " + (i + 1));
  num(s, x + 0.15, y + 0.15, i + 1, i < 4 ? NAVY : "1F6FB2");
  s.addText(h, { x: x + 0.68, y: y + 0.15, w: 2.0, h: 0.42, fontSize: 15, bold: true, color: NAVY, valign: "middle", margin: 0, isTextBox: true });
  s.addText(b, { x: x + 0.15, y: y + 0.68, w: 2.5, h: 1.02, fontSize: 13, color: INK, valign: "top", margin: 0, isTextBox: true });
  if (col < 2) s.addText("→", { x: x + 2.8, y: y + 0.65, w: 0.25, h: 0.4, fontSize: 18, bold: true, color: GREY, align: "center", valign: "middle", margin: 0, isTextBox: true });
});
s.addNotes("Sistem her karede bu altı adımı uyguluyor: kareyi hazırla, adayları bul, maskeyi temizle, nesneleri ayır, takip et ve sınıflandır. İlk dört adım tespit, son ikisi ayırt etme. Önemli adımları sonraki slaytlarda anlatacağım. (25 sn)");

// 5 ---------------------------------------------------------------- Arka plan çıkarma + morfoloji
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Yöntem" });
s.addText("Arka plan çıkarma ve morfolojik filtreleme", { placeholder: "title" });
img(s, FIG + "ara_adimlar.jpg", 0.4, 1.05, 4.6, 3.75, { objectName: "ara adımlar" });
s.addText("(a) giriş  (b) zemin maskesi  (c) aday pikseller  (d) sonuç", { x: 0.4, y: 4.85, w: 4.6, h: 0.3, fontSize: 10.5, italic: true, color: GREY, align: "center", margin: 0, isTextBox: true });
const expl = [
  ["Arka plan çıkarma (MOG2)", "Son 400 karede her pikselin normal değeri öğrenilir. Buna uymayan piksel = hareketli nesne. Gölgeler ayrıca atılır."],
  ["Açma = aşınma → genişleme", "Aşınma küçük gürültüyü tamamen siler, genişleme nesneyi eski boyutuna getirir."],
  ["Kapama = genişleme → aşınma", "Gövde ile pervane arasındaki boşluğu kapatır; drone tek leke olur."],
  ["Bağlı bileşenler", "Birbirine değen beyaz pikseller gruplanır; her grup bir aday nesnedir."],
];
expl.forEach(([h, b], i) => {
  const y = 1.05 + i * 1.02;
  num(s, 5.25, y + 0.02, i + 1);
  s.addText([
    { text: h, options: { bold: true, color: NAVY, fontSize: 14, breakLine: true } },
    { text: b, options: { color: INK, fontSize: 12.5 } },
  ], { x: 5.8, y, w: 3.85, h: 0.95, valign: "top", margin: 0, isTextBox: true });
});
s.addNotes("Proje konusunun kalbi bu slayt. Arka plan çıkarmada MOG2 yöntemi son 400 karede her pikselin normal değerini öğreniyor; buna uymayan pikseller hareketli nesne oluyor. Bu maskede gürültü var. Açma işlemi, yani önce aşınma sonra genişleme, küçük gürültü noktalarını siliyor. Kapama işlemi, önce genişleme sonra aşınma, drone'un gövdesi ile pervaneleri arasındaki boşluğu kapatıp tek leke yapıyor. Son olarak bağlı bileşen analiziyle her leke ayrı bir aday nesne oluyor. Soldaki resimde temizlenmiş maskede sadece drone kalıyor. (40 sn)");

// 6 ---------------------------------------------------------------- Top-hat
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Yöntem" });
s.addText("Neden ikinci bir yol: top-hat dönüşümü", { placeholder: "title" });
s.addText("Sorun: havada duran (hover) drone hareket etmez. MOG2 onu bir süre sonra arka plan sanar ve kaybeder.", { x: 0.5, y: 1.05, w: 9.0, h: 0.5, fontSize: 15, color: RED, bold: true, margin: 0, isTextBox: true });
const cmp = [
  ["", "Arka plan çıkarma (MOG2)", "Top-hat / black-hat"],
  ["Neye bakar?", "Zaman içindeki değişime", "Tek bir kareye"],
  ["Ne bulur?", "Hareket eden nesneyi", "Gökyüzünden ayrışan küçük nesneyi"],
  ["Güçlü yanı", "Ağaç ve bina önündeki hedef", "Havada duran drone"],
  ["Zayıf yanı", "Hareketsiz nesneyi kaybeder", "Dokulu zeminde çalışmaz"],
];
s.addTable(cmp.map((r, i) => r.map((t, j) => ({ text: t, options: (i === 0 || j === 0) ? { bold: true, color: i === 0 && j > 0 ? "FFFFFF" : NAVY, fill: { color: i === 0 && j > 0 ? NAVY : "E3ECF6" } } : {} }))),
  { x: 0.5, y: 1.7, w: 5.6, colW: [1.4, 2.1, 2.1], fontSize: 13, color: INK, border: { type: "solid", pt: 0.5, color: "D5DEE8" }, fill: { color: "FFFFFF" }, rowH: 0.5, valign: "middle", margin: [0.03, 0.08, 0.03, 0.08] });
s.addText("İkisi birlikte kullanılınca birbirinin eksiğini kapatır.", { x: 0.5, y: 4.4, w: 5.6, h: 0.4, fontSize: 13.5, italic: true, color: "1F6FB2", margin: 0, isTextBox: true });
box(s, 6.4, 1.7, 3.2, 2.85, "formül kutusu");
s.addText([
  { text: "Top-hat", options: { bold: true, color: NAVY, fontSize: 15, breakLine: true } },
  { text: "f − açma(f)", options: { fontFace: "Cambria", fontSize: 15, color: INK, breakLine: true } },
  { text: "küçük parlak nesne (uçak)", options: { fontSize: 12.5, color: GREY, breakLine: true } },
  { text: " ", options: { fontSize: 8, breakLine: true } },
  { text: "Black-hat", options: { bold: true, color: NAVY, fontSize: 15, breakLine: true } },
  { text: "kapama(f) − f", options: { fontFace: "Cambria", fontSize: 15, color: INK, breakLine: true } },
  { text: "küçük koyu nesne (drone, kuş)", options: { fontSize: 12.5, color: GREY, breakLine: true } },
  { text: " ", options: { fontSize: 8, breakLine: true } },
  { text: "Açma küçük nesneyi siler; görüntüden çıkarınca geriye sadece o küçük nesne kalır.", options: { fontSize: 12.5, color: INK } },
], { x: 6.6, y: 1.85, w: 2.85, h: 2.6, valign: "top", margin: 0, isTextBox: true });
s.addNotes("Arka plan çıkarmanın bir zayıflığı var: havada duran drone hareket etmediği için MOG2 onu bir süre sonra arka plan sanıyor. Bu yüzden ikinci bir yol olarak top-hat dönüşümü kullandım. Top-hat tek bir kareye bakıyor: açma işlemi küçük nesneleri siliyor, bunu görüntüden çıkarınca geriye sadece küçük nesne kalıyor. Koyu nesneler için black-hat kullanılıyor. Top-hat da dokulu zeminde çalışmıyor; orada arka plan çıkarma devreye giriyor. İkisi birbirini tamamlıyor. (30 sn)");

// 7 ---------------------------------------------------------------- Sınıflandırma
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Yöntem" });
s.addText("Drone, kuş ve uçak nasıl ayırt ediliyor?", { placeholder: "title" });
const cls = [
  ["DRONE", RED, ["Havada durabilir, ani yön değiştirir", "Kolları arasında boşluk: doluluğu düşük", "Kanat çırpma sinyali yok", "Yakında: dönen pervane titreşimi"]],
  ["KUŞ", BLUE, ["Kanat çırpar: leke yüksekliği 2\u2060–\u206013\u00A0Hz'de salınır (Fourier)", "Gövde boyuna göre en hızlısı", "Silueti dolu ve koyu"]],
  ["UÇAK", "C99A0E", ["Dümdüz uçar: doğrusallık ≈ 1", "Hızı sabittir", "Güneşi yansıtır: çoğu zaman parlak"]],
];
cls.forEach(([name, color, items], i) => {
  const x = 0.5 + i * 3.05;
  box(s, x, 1.1, 2.85, 2.95, "kart " + name);
  chip(s, x + 0.15, 1.25, name, color, 1.3);
  s.addText(items.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < items.length - 1 } })),
    { x: x + 0.15, y: 1.78, w: 2.6, h: 2.2, fontSize: 13, color: INK, paraSpaceAfter: 5, valign: "top", margin: 0, isTextBox: true });
});
box(s, 0.5, 4.2, 8.95, 0.95, "karar kutusu", "E3ECF6");
s.addText([
  { text: "Karar: ", options: { bold: true, color: NAVY } },
  { text: "Her nesne 3 saniye takip edilir, hareketinden ve şeklinden 13 özellik ölçülür. Özelliklerin ağırlıklı toplamı her sınıf için bir olasılık verir. Kanıt zamanla birikir; tek bir kare kararı değiştiremez.", options: { color: INK } },
], { x: 0.65, y: 4.25, w: 8.65, h: 0.85, fontSize: 13, valign: "middle", margin: 0, isTextBox: true });
s.addNotes("Tek karede 15 piksellik bir leke drone da olabilir kuş da. Bu yüzden her nesneyi 3 saniye takip edip davranışına bakıyorum. Kuş kanat çırpıyor: lekenin yüksekliği düzenli büyüyüp küçülüyor, bunu Fourier dönüşümüyle 2-13 Hz arasında ölçüyorum. Uçak dümdüz ve sabit hızla gidiyor. Drone havada durabiliyor, kollarının arasında boşluk olduğu için silueti daha az dolu. Bu 13 özelliğin ağırlıklı toplamı her sınıf için bir olasılık veriyor; ağırlıkları gerçek videolardan hesapladım. (35 sn)");

// 8 ---------------------------------------------------------------- Sonuçlar
pres.addSection({ title: "Sonuçlar" });
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Sonuçlar" });
s.addText("Sonuçlar: 224 gerçek video", { placeholder: "title" });
const stats = [[pct(res.video_accuracy), "video doğruluğu"], [pct(res.frame_accuracy), "kare doğruluğu"], [pct(res.detection), "tespit oranı"]];
stats.forEach(([v, l], i) => {
  const x = 0.5 + i * 1.75;
  s.addText(v, { x, y: 1.0, w: 1.65, h: 0.7, fontSize: 30, bold: true, color: "1F6FB2", fontFace: THEME.headFontFace, margin: 0, isTextBox: true });
  s.addText(l, { x, y: 1.68, w: 1.65, h: 0.3, fontSize: 12, color: GREY, margin: 0, isTextBox: true });
});
s.addTable([
  [{ text: "Sınıf", options: { bold: true } }, { text: "Kesinlik", options: { bold: true } }, { text: "Duyarlılık", options: { bold: true } }, { text: "F1", options: { bold: true } }],
  ...[["Drone", "DRONE"], ["Kuş", "KUS"], ["Uçak", "UCAK"]].map(([n, k]) => [n, ...["precision", "recall", "f1"].map((m) => res.classes[k][m].toFixed(2).replace(".", ","))]),
], { x: 0.5, y: 2.15, w: 5.0, colW: [1.4, 1.2, 1.2, 1.2], fontSize: 13, color: INK, border: { type: "solid", pt: 0.5, color: "D5DEE8" }, fill: { color: "FFFFFF" }, align: "center", rowH: 0.32 });
box(s, 0.5, 3.6, 5.1, 1.3, "ölçüm kutusu");
s.addText([
  { text: "Nasıl ölçüldü? ", options: { bold: true, color: NAVY } },
  { text: "224 video 8 gruba bölündü. 7 grupla ağırlıklar hesaplandı, sistemin hiç görmediği 8. grupla test edildi; bu 8 kez tekrarlandı (çapraz doğrulama). Böylece ezber yok.", options: { color: INK, breakLine: true } },
  { text: "İlk sürüm: ", options: { color: GREY } },
  { text: "%37,1", options: { bold: true, color: RED } },
  { text: "  →  son sürüm: ", options: { color: GREY } },
  { text: "%86,4", options: { bold: true, color: "2E7D32" } },
  { text: " (bulunamayanlar hata sayıldı)", options: { color: GREY } },
], { x: 0.62, y: 3.67, w: 4.88, h: 1.18, fontSize: 12, valign: "top", paraSpaceAfter: 4, margin: 0, isTextBox: true });
img(s, FIG + "karisiklik_video.png", 5.85, 1.0, 3.8, 3.85, { objectName: "karışıklık matrisi" });
s.addText("Karışıklık matrisi: satır gerçek sınıf, sütun tahmin", { x: 5.85, y: 4.88, w: 3.8, h: 0.3, fontSize: 10.5, italic: true, color: GREY, align: "center", margin: 0, isTextBox: true });
s.addNotes("Sistemi açık bir veri setindeki 224 gerçek videoyla test ettim. Videoları 8 gruba ayırdım; 7 grupla ağırlıkları hesaplayıp hiç görmediği 8. grupla test ettim ve bunu 8 kez tekrarladım. Böylece ezber olmadan ölçtüm. Video düzeyinde yüzde 90 doğruluk elde ettim. Sağdaki karışıklık matrisinde en çok hata, kuşların drone sanılması. Ekran kartı olmadan saniyede 35-60 kare işleniyor. (30 sn)");

// 9 ---------------------------------------------------------------- Demo
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Sonuçlar" });
s.addText("Demo", { placeholder: "title" });
s.addMedia({ type: "video", path: P + "demo_sonuc.mp4", cover: "image/jpeg;base64," + fs.readFileSync(P + "sunum/demo_kapak.jpg").toString("base64"), x: 0.5, y: 1.05, w: 6.4, h: 3.6, objectName: "demo videosu" });
s.addText([
  { text: "Kırmızı: drone", options: { color: RED, bold: true, breakLine: true } },
  { text: "Mavi: kuş", options: { color: BLUE, bold: true, breakLine: true } },
  { text: "Sarı: uçak", options: { color: GOLD, bold: true, breakLine: true } },
  { text: "Gri: analiz ediliyor", options: { color: GREY, bold: true, breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 8 } },
  { text: "Çizgi: nesnenin rotası", options: { color: INK, breakLine: true } },
  { text: "Yüzde: sınıf olasılığı", options: { color: INK } },
], { x: 7.15, y: 1.1, w: 2.5, h: 2.4, fontSize: 14, valign: "top", margin: 0, isTextBox: true });
box(s, 7.15, 3.55, 2.45, 1.1, "tuş kutusu");
s.addText([
  { text: "Canlıda ", options: { color: INK } },
  { text: "m", options: { bold: true, fontFace: "Courier New", color: NAVY } },
  { text: " tuşu: ara adım maskeleri (zemin, hareket, aday pikseller)", options: { color: INK } },
], { x: 7.27, y: 3.6, w: 2.25, h: 1.0, fontSize: 12, valign: "middle", margin: 0, isTextBox: true });
s.addText("Canlı:  python main.py --video videolar/drone1.mp4", { x: 0.5, y: 4.85, w: 9.0, h: 0.4, fontSize: 13, fontFace: "Courier New", color: NAVY, margin: 0, isTextBox: true });
s.addNotes("Demoda drone, kuş ve uçak videoları var. Kutunun rengi sınıfı, yüzde olasılığı, çizgi rotayı gösteriyor. Canlı çalıştırırsam m tuşuyla ara adım maskelerini de gösterebilirim. (30 sn)");

// 10 --------------------------------------------------------------- Sonuç
s = pres.addSlide({ masterName: "BASLIK", sectionTitle: "Sonuçlar" });
s.addText("Sonuç", { placeholder: "title" });
s.addText([
  { text: "Arka plan çıkarma, morfoloji ve hareket analiziyle, ekran kartı olmadan gerçek zamanlı drone / kuş / uçak ayrımı", options: { bullet: true, breakLine: true, color: "FFFFFF" } },
  { text: "Sınırlılıklar: kanat çırpmadan süzülen kuş drone'a benziyor; rüzgârla uçan çöp için veri bulunamadı", options: { bullet: true, breakLine: true } },
  { text: "Gelecek: daha fazla yakın çekim veri, \"diğer\" sınıfı, kızılötesi kamera", options: { bullet: true, breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 10 } },
  { text: "Teşekkürler. Sorularınız?", options: { bold: true, color: "FFFFFF", fontSize: 20 } },
], { x: 0.6, y: 3.0, w: 8.8, h: 2.4, fontSize: 16, color: "CADCF0", valign: "top", paraSpaceAfter: 6, margin: 0, isTextBox: true });
s.addNotes("Özetle, derin öğrenme kullanmadan, klasik görüntü işlemeyle gerçek zamanlı çalışan bir sistem geliştirdim. Sınırlılıkları da belirteyim: kanat çırpmadan süzülen kuşlar drone ile karışabiliyor, rüzgârla uçan çöp için de veri bulamadığım için bunu ölçemedim. Dinlediğiniz için teşekkür ederim. (20 sn)");

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("ok", OUT);
})();
