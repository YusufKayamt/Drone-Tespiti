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
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.28, w: 9.0, h: 0.75, fontSize: 28, bold: true, color: C.text2, valign: "middle", align: "left", fontFace: THEME.headFontFace, margin: 0 }, text: "" } },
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

function chip(slide, x, y, text, color) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 1.15, h: 0.36, fill: { color }, line: { color }, rectRadius: 0.08, objectName: "sinif " + text });
  slide.addText(text, { x, y, w: 1.15, h: 0.36, fontSize: 13, bold: true, color: "FFFFFF", align: "center", valign: "middle", margin: 0, isTextBox: true });
}

function card(slide, x, y, w, h, head, body, name) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: C.background2 }, line: { color: "D5DEE8", width: 0.75 }, rectRadius: 0.08, objectName: name });
  slide.addText([
    { text: head, options: { bold: true, fontSize: 15, color: C.text2, breakLine: true, paraSpaceAfter: 4 } },
    { text: body, options: { fontSize: 13.5, color: C.text1 } },
  ], { x: x + 0.15, y: y + 0.1, w: w - 0.3, h: h - 0.2, valign: "top", margin: 0, isTextBox: true });
}

// 1 ---------------------------------------------------------------- Başlık
pres.addSection({ title: "Giriş" });
let s = pres.addSlide({ masterName: "BASLIK", sectionTitle: "Giriş" });
s.addText("Sabit Kamera Görüntülerinde Görüntü İşleme ile İHA ve Drone Tespiti", { placeholder: "title" });
s.addText([
  { text: "Drone, kuş ve uçağın klasik görüntü işlemeyle ayrımı", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 8 } },
  { text: "Yusuf Mete Kaya  ·  225541058", options: { bold: true, color: "FFFFFF", breakLine: true } },
  { text: "Sayısal Görüntü İşleme  ·  23 Aralık 2026", options: {} },
], { placeholder: "body" });
chip(s, 0.6, 0.55, "DRONE", "D62728"); chip(s, 1.9, 0.55, "KUŞ", "1F77B4"); chip(s, 3.2, 0.55, "UÇAK", "C99A0E");
s.addNotes("Merhaba, projem sabit kamera görüntülerinde, yapay zekâ kullanmadan, klasik görüntü işlemeyle drone tespiti ve drone, kuş, uçak ayrımı. (15 sn)");

// 2 ---------------------------------------------------------------- Problem
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Giriş" });
s.addText("Problem: gökyüzündeki birkaç piksel ne?", { placeholder: "title" });
img(s, FIG + "ornek_tespitler.jpg", 4.15, 1.2, 5.45, 3.9, { objectName: "örnek tespitler" });
s.addText([
  { text: "Uzak hedef 5–20 piksel: şekli seçilmez", options: { bullet: true, breakLine: true } },
  { text: "Kuşlar en sık yanlış alarm kaynağı", options: { bullet: true, breakLine: true } },
  { text: "Bulut, ağaç, mercek tozu da leke üretir", options: { bullet: true, breakLine: true } },
  { text: "Hedef: derin öğrenme olmadan, her videoda çalışan ve sınıf ayıran sistem", options: { bullet: true, bold: true } },
], { x: 0.5, y: 1.3, w: 3.45, h: 3.6, fontSize: 15, color: C.text1, paraSpaceAfter: 10, valign: "top", margin: 0, isTextBox: true });
s.addText("Fikir: şekil seçilmese de hareket ayırt edicidir — uçak düz gider, kuş kanat çırpar, drone durur ve döner.", { x: 0.5, y: 4.85, w: 3.45, h: 0.6, fontSize: 12, italic: true, color: "1F6FB2", margin: 0, isTextBox: true });
s.addNotes("Uzaktaki hedef birkaç piksel; şekli görünmüyor. Ama hareketi ayırt edici: uçak düz ve sabit hızlı, kuş kanat çırpıyor, drone asılı kalıp ani dönüyor. Bulut ve ağaç gibi yanlış alarmları da elemek gerekiyor. (40 sn)");

// 3 ---------------------------------------------------------------- Yöntem
pres.addSection({ title: "Yöntem" });
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Yöntem" });
s.addText("Yöntem: iki kollu tespit hattı", { placeholder: "title" });
img(s, FIG + "akis.png", 0.4, 1.15, 5.7, 4.2, { objectName: "akış diyagramı" });
card(s, 6.35, 1.2, 3.25, 1.25, "Uzamsal kol", "İki ölçekli top-hat / black-hat: gökyüzündeki yalıtık nesne, asılı drone dahil", "kart uzamsal");
card(s, 6.35, 2.6, 3.25, 1.25, "Zamansal kol", "MOG2 arka plan çıkarma, faz korelasyonuyla hizalı 3 kare farkı", "kart zamansal");
card(s, 6.35, 4.0, 3.25, 1.25, "Morfoloji + takip", "Açma/kapama, bağlı bileşenler, bulut ve zemin elemesi", "kart takip");
s.addNotes("Her kare 1024 piksele ölçekleniyor, faz korelasyonuyla kamera kayması ölçülüyor, dokuya bakarak zemin ayrılıyor. Gökyüzünde top-hat dönüşümü, zemin önünde MOG2 ve hizalı kare farkı adayları buluyor. Morfolojik açma-kapama ile temizleyip takip ediyorum. (50 sn)");

// 4 ---------------------------------------------------------------- Ara adımlar
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Yöntem" });
s.addText("Tespit adımları gerçek bir videoda", { placeholder: "title" });
img(s, FIG + "ara_adimlar.jpg", 0.4, 1.1, 5.4, 4.3, { objectName: "ara adımlar" });
s.addText([
  { text: "Top-hat:  r = f − ½[(f∘b)•b + (f•b)∘b]", options: { bold: true, breakLine: true, color: "0B2540" } },
  { text: "Parlak (r>0) ve koyu (r<0) küçük nesneler birlikte", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 6 } },
  { text: "Eşik gürültüden: σ = 1,4826·median|r|", options: { bold: true, breakLine: true, color: "0B2540" } },
  { text: "Her karede otomatik, elle ayar yok", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 6 } },
  { text: "Zemin maskesi: ince doku yoğunluğu", options: { bold: true, breakLine: true, color: "0B2540" } },
  { text: "Ağaç, tarla, çit adaya dönüşmez", options: {} },
], { x: 6.1, y: 1.3, w: 3.5, h: 3.9, fontSize: 14, color: C.text1, valign: "top", margin: 0, isTextBox: true });
s.addNotes("Bu Svanström veri setinden bir kare. Yeşil bölge zemin maskesi. Top-hat ve hareket kolları sahnede sadece drone'u bırakıyor. Eşikler her karede gürültüden otomatik hesaplanıyor. (35 sn)");

// 5 ---------------------------------------------------------------- Sınıflandırma
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Yöntem" });
s.addText("Sınıflandırma: 13 hareket ve şekil özelliği", { placeholder: "title" });
img(s, FIG + "ozellikler.png", 0.4, 1.1, 5.6, 4.3, { objectName: "özellik dağılımları" });
s.addText([
  { text: "Son 3 sn'lik izden ölçeksiz özellikler", options: { bullet: true, breakLine: true } },
  { text: "Hız (gövde boyu/sn), doğrusallık, dönüş", options: { bullet: { indent: 15 }, indentLevel: 1, breakLine: true } },
  { text: "Fourier ile kanat çırpma (2–13 Hz)", options: { bullet: { indent: 15 }, indentLevel: 1, breakLine: true } },
  { text: "Doluluk: drone kolları boşluk bırakır", options: { bullet: { indent: 15 }, indentLevel: 1, breakLine: true } },
  { text: "Softmax lojistik regresyon, ağırlıklar gerçek videolardan (NumPy, Newton)", options: { bullet: true, breakLine: true } },
  { text: "Yakın hedefte pervane titreşimi ipucu", options: { bullet: true } },
], { x: 6.15, y: 1.25, w: 3.5, h: 4.0, fontSize: 14, color: C.text1, paraSpaceAfter: 6, valign: "top", margin: 0, isTextBox: true });
s.addNotes("Her iz için son üç saniyeden 13 özellik çıkarıyorum. Grafikte görüldüğü gibi uçak daha doğrusal, kuşun kanat çırpma gücü yüksek, drone'un doluluğu düşük. Karar çok sınıflı lojistik regresyonla veriliyor; yakın hedeflerde dönen pervanenin oluşturduğu titreşim ek ipucu. (45 sn)");

// 6 ---------------------------------------------------------------- Sonuçlar
pres.addSection({ title: "Sonuçlar" });
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Sonuçlar" });
s.addText("Sonuçlar: 224 gerçek video, görülmemiş veriyle", { placeholder: "title" });
const stats = [[pct(res.video_accuracy), "video doğruluğu"], [pct(res.frame_accuracy), "kare doğruluğu"], [pct(res.detection), "tespit oranı"]];
stats.forEach(([v, l], i) => {
  const x = 0.5 + i * 1.75;
  s.addText(v, { x, y: 1.2, w: 1.65, h: 0.75, fontSize: 30, bold: true, color: "1F6FB2", fontFace: THEME.headFontFace, margin: 0, isTextBox: true });
  s.addText(l, { x, y: 1.92, w: 1.65, h: 0.35, fontSize: 12, color: "5B6B7C", margin: 0, isTextBox: true });
});
s.addTable([
  [{ text: "Sınıf", options: { bold: true } }, { text: "Kesinlik", options: { bold: true } }, { text: "Duyarlılık", options: { bold: true } }, { text: "F1", options: { bold: true } }],
  ...[["Drone", "DRONE"], ["Kuş", "KUS"], ["Uçak", "UCAK"]].map(([n, k]) => [n, ...["precision", "recall", "f1"].map((m) => res.classes[k][m].toFixed(2).replace(".", ","))]),
], { x: 0.5, y: 2.55, w: 5.0, colW: [1.4, 1.2, 1.2, 1.2], fontSize: 13, color: "14202E", border: { type: "solid", pt: 0.5, color: "D5DEE8" }, fill: { color: "FFFFFF" }, align: "center", rowH: 0.34 });
s.addText([
  { text: "İlk sürüm (kural tabanlı): ", options: { color: "5B6B7C" } },
  { text: "%37,1", options: { bold: true, color: "D62728" } },
  { text: "  →  bu çalışma: ", options: { color: "5B6B7C" } },
  { text: "%86,4", options: { bold: true, color: "2E7D32" } },
  { text: " doğru video (bulunamayanlar hata sayıldı)", options: { color: "5B6B7C" } },
], { x: 0.5, y: 4.15, w: 5.1, h: 0.6, fontSize: 13, margin: 0, isTextBox: true });
s.addText("Gruplu 8 katlı çapraz doğrulama · 35–60 kare/sn, GPU yok", { x: 0.5, y: 4.8, w: 5.1, h: 0.35, fontSize: 11, italic: true, color: "5B6B7C", margin: 0, isTextBox: true });
img(s, FIG + "karisiklik_video.png", 5.85, 1.15, 3.8, 3.95, { objectName: "karışıklık matrisi" });
s.addNotes("Svanström veri setinin 224 videosunda, her video kendini görmemiş ağırlıklarla test edildi. Video düzeyinde yüzde 90, kare düzeyinde yüzde 86,5 doğruluk. İlk kural tabanlı sürüm yüzde 37'de kalıyordu. Ekran kartı olmadan saniyede 35-60 kare. (45 sn)");

// 7 ---------------------------------------------------------------- Demo
s = pres.addSlide({ masterName: "ICERIK", sectionTitle: "Sonuçlar" });
s.addText("Demo", { placeholder: "title" });
s.addMedia({ type: "video", path: P + "demo_sonuc.mp4", cover: "image/jpeg;base64," + fs.readFileSync(P + "sunum/demo_kapak.jpg").toString("base64"), x: 0.5, y: 1.1, w: 6.4, h: 3.6, objectName: "demo videosu" });
s.addText([
  { text: "Kırmızı: drone", options: { color: "D62728", bold: true, breakLine: true } },
  { text: "Mavi: kuş", options: { color: "1F77B4", bold: true, breakLine: true } },
  { text: "Sarı: uçak", options: { color: "B8860B", bold: true, breakLine: true } },
  { text: "Gri: analiz ediliyor", options: { color: "5B6B7C", bold: true, breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 8 } },
  { text: "Çizgi: iz rotası, yüzde: sınıf olasılığı", options: { color: "14202E" } },
], { x: 7.15, y: 1.2, w: 2.5, h: 2.6, fontSize: 14, valign: "top", margin: 0, isTextBox: true });
s.addText("Canlı:  python main.py --video videolar/drone1.mp4", { x: 0.5, y: 4.85, w: 9.0, h: 0.4, fontSize: 13, fontFace: "Courier New", color: "0B2540", margin: 0, isTextBox: true });
s.addNotes("Videoda farklı kaynaklardan altı bölüm var: uzak drone, kuş, uçak, bulutlu gökyüzünde yakın drone, savaş uçağı ve yakın drone. Kutu rengi sınıfı gösteriyor. İstenirse main.py ile canlı çalıştırılabilir. (45 sn)");

// 8 ---------------------------------------------------------------- Sonuç
s = pres.addSlide({ masterName: "BASLIK", sectionTitle: "Sonuçlar" });
s.addText("Sonuç", { placeholder: "title" });
s.addText([
  { text: "Klasik görüntü işleme + hareket analiziyle gerçek zamanlı drone / kuş / uçak ayrımı", options: { bullet: true, breakLine: true, color: "FFFFFF" } },
  { text: "Sınırlar: süzülen kuş drone'a benziyor; rüzgârla sürüklenen çöp için veri yok", options: { bullet: true, breakLine: true } },
  { text: "Gelecek: daha çok yakın çekim veri, \"diğer\" sınıfı, kızılötesi kamera", options: { bullet: true, breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 10 } },
  { text: "Teşekkürler — sorular?", options: { bold: true, color: "FFFFFF", fontSize: 20 } },
], { x: 0.6, y: 3.05, w: 8.8, h: 2.3, fontSize: 16, color: "CADCF0", valign: "top", paraSpaceAfter: 6, margin: 0, isTextBox: true });
s.addNotes("Özetle sistem yapay zekâ olmadan, gerçek zamanlı ayrım yapıyor. Sınırlılıklar: süzülen kuşlar ve çöp için veri olmaması. Teşekkürler. (25 sn)");

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("ok", OUT);
})();
