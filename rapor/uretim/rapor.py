import json, os, io
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

P = 'C:/Users/kayay/Projects/Drone-Tespiti/'
R = P + 'rapor/'
FIG = R + 'sekiller/'
EQ = R + 'sekiller/denklemler/'
os.makedirs(EQ, exist_ok=True)
plt.rcParams['mathtext.fontset'] = 'stix'
plt.rcParams['font.family'] = 'STIXGeneral'

res = json.load(open(P + 'sonuclar.json', encoding='utf-8'))
C = res['classes']

doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
sec.left_margin = sec.right_margin = Cm(2.2)
sec.top_margin = sec.bottom_margin = Cm(2.2)

st = doc.styles['Normal']
st.font.name = 'Times New Roman'; st.font.size = Pt(11)
st.element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
st.paragraph_format.space_after = Pt(4)
st.paragraph_format.line_spacing = 1.1

# sayfa numarası (alt bilgi)
fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = fp.add_run()
for t, txt in (('begin', None), (None, 'PAGE'), ('end', None)):
    if t:
        e = OxmlElement('w:fldChar'); e.set(qn('w:fldCharType'), t); r._r.append(e)
    else:
        e = OxmlElement('w:instrText'); e.set(qn('xml:space'), 'preserve'); e.text = txt; r._r.append(e)
r.font.size = Pt(9)


def para(text='', bold=False, italic=False, size=None, align=WD_ALIGN_PARAGRAPH.JUSTIFY, after=4, before=0, indent=True):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_after = Pt(after); p.paragraph_format.space_before = Pt(before)
    if indent and align == WD_ALIGN_PARAGRAPH.JUSTIFY:
        p.paragraph_format.first_line_indent = Cm(0.6)
    if text:
        add_runs(p, text, bold, italic, size)
    return p


def add_runs(p, text, bold=False, italic=False, size=None):
    """**kalın** ve _italik_ işaretli basit biçimlendirme."""
    import re
    for part in re.split(r'(\*\*[^*]+\*\*|__[^_]+__|_\{[^}]+\})', text):
        if not part:
            continue
        b, i = bold, italic
        if part.startswith('_{'):
            run = p.add_run(part[2:-1]); run.font.subscript = True; run.bold = b
            if size: run.font.size = Pt(size)
            continue
        if part.startswith('**'):
            part, b = part[2:-2], True
        elif part.startswith('__'):
            part, i = part[2:-2], True
        run = p.add_run(part); run.bold = b; run.italic = i
        if size: run.font.size = Pt(size)


def heading(text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10 if level == 1 else 6)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text); run.bold = True; run.font.size = Pt(12 if level == 1 else 11)
    if level == 3: run.italic = True; run.bold = True
    return p


eq_no = [0]


def equation(tex, name, h=0.36):
    eq_no[0] += 1
    fig = plt.figure(figsize=(0.01, 0.01))
    fig.text(0, 0, f'${tex}$', fontsize=13)
    path = EQ + f'{name}.png'
    fig.savefig(path, dpi=300, bbox_inches='tight', pad_inches=0.03, transparent=False, facecolor='white')
    plt.close(fig)
    from PIL import Image
    w, hh = Image.open(path).size
    t = doc.add_table(rows=1, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    c0, c1 = t.rows[0].cells
    grid_widths(t, [15.4, 1.2])
    p0 = c0.paragraphs[0]; p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    height = Cm(hh / 300 * 2.54 * 0.92)
    p0.add_run().add_picture(path, height=height)
    p1 = c1.paragraphs[0]; p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p1.add_run(f'({eq_no[0]})')
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    c0.vertical_alignment = c1.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    return eq_no[0]


fig_no = [0]


def figure(path, caption, width=16.0):
    fig_no[0] += 1
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True; p.paragraph_format.space_before = Pt(6)
    p.add_run().add_picture(path, width=Cm(width))
    c = doc.add_paragraph(); c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.space_after = Pt(8)
    r = c.add_run(f'Şekil {fig_no[0]}. '); r.bold = True; r.font.size = Pt(10)
    r = c.add_run(caption); r.font.size = Pt(10)
    return fig_no[0]


tab_no = [0]


def grid_widths(t, widths):
    t.autofit = False
    grid = t._tbl.tblGrid
    for gc, w in zip(grid.findall(qn('w:gridCol')), widths):
        gc.set(qn('w:w'), str(int(w * 567)))
    for row in t.rows:
        for c, w in zip(row.cells, widths):
            c.width = Cm(w)


def set_cell_border(cell, **kw):
    tcPr = cell._tc.get_or_add_tcPr()
    b = tcPr.find(qn('w:tcBorders'))
    if b is None:
        b = OxmlElement('w:tcBorders'); tcPr.append(b)
    for edge, val in kw.items():
        e = OxmlElement(f'w:{edge}'); e.set(qn('w:val'), val); e.set(qn('w:sz'), '8'); e.set(qn('w:color'), '000000')
        b.append(e)


def table(caption, header, rows, widths, size=9.5, align_first=WD_ALIGN_PARAGRAPH.LEFT):
    tab_no[0] += 1
    c = doc.add_paragraph(); c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.keep_with_next = True; c.paragraph_format.space_before = Pt(6)
    r = c.add_run(f'Tablo {tab_no[0]}. '); r.bold = True; r.font.size = Pt(10)
    r = c.add_run(caption); r.font.size = Pt(10)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    grid_widths(t, widths)
    for i, row in enumerate([header] + rows):
        for j, val in enumerate(row):
            cell = t.rows[i].cells[j]
            cell.width = Cm(widths[j])
            p = cell.paragraphs[0]
            p.alignment = align_first if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(1)
            add_runs(p, str(val), bold=(i == 0), size=size)
            if i == 0:
                set_cell_border(cell, top='single', bottom='single')
            if i == len(rows):
                set_cell_border(cell, bottom='single')
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return tab_no[0]


def pct(x):
    return f'%{100 * x:.1f}'.replace('.', ',')


def num(x, d=2):
    return f'{x:.{d}f}'.replace('.', ',')


# =============================== BAŞLIK ===================================
p = para('Sabit Kamera Görüntülerinde Görüntü İşleme ile İHA ve Drone Tespiti: Arka Plan Çıkarma, Morfolojik Süzgeçleme ve Yörünge Analiziyle Drone, Kuş ve Uçak Ayrımı',
         bold=True, size=15, align=WD_ALIGN_PARAGRAPH.CENTER, after=10, before=6)
para('Yusuf Mete KAYA', bold=True, size=11.5, align=WD_ALIGN_PARAGRAPH.CENTER, after=1)
para('Öğrenci No: 225541058', size=10, align=WD_ALIGN_PARAGRAPH.CENTER, after=1)
para('Sayısal Görüntü İşleme Dersi Dönem Projesi, Aralık 2026', italic=True, size=10, align=WD_ALIGN_PARAGRAPH.CENTER, after=12)

heading('Öz')
para('İnsansız hava araçlarının (İHA) yaygınlaşması, havaalanı, kritik tesis ve kalabalık alanların güvenliği için '
     'kameradan otomatik drone tespitini gerekli kılmıştır. Gökyüzünde birkaç piksellik bir leke olarak görünen hedefin '
     'drone mu, kuş mu, yoksa uçak mı olduğunu ayırt etmek bu problemin en zor kısmıdır. Bu çalışmada derin öğrenme '
     'kullanmadan, yalnızca klasik sayısal görüntü işleme yöntemleriyle çalışan, gerçek zamanlı bir tespit ve sınıflandırma '
     'sistemi geliştirilmiştir. Gökyüzündeki küçük hedefler iki ölçekli işaretli top-hat/black-hat morfolojik dönüşümüyle, '
     'zemin önündeki hareketli hedefler MOG2 arka plan çıkarma ve kamera hareketi faz korelasyonuyla telafi edilmiş üç kare '
     'farkıyla bulunmuştur. Adaylar morfolojik işlemlerle temizlenip takip edilmiş; her izin son üç saniyelik yörüngesinden '
     've siluetinden ölçekten bağımsız 13 özellik (hız, doğrusallık, yön değişimi, Fourier tabanlı kanat çırpma gücü, '
     'doluluk vb.) çıkarılmıştır. Sınıflandırma, bu özelliklerin ikinci dereceden terimleriyle kurulan çok sınıflı lojistik '
     'regresyon ve büyük hedeflerde pervane titreşimi ipucuyla yapılmıştır. Sistem, 224 videoluk açık Svanström veri setinde '
     f'gruplu 8 katlı çapraz doğrulamayla değerlendirilmiş; video düzeyinde {pct(res["video_accuracy"])}, kare düzeyinde '
     f'{pct(res["frame_accuracy"])} doğruluk ve {pct(res["detection"])} tespit oranına ulaşılmıştır. Sistem, sıradan bir '
     'dizüstü bilgisayarda 1024 piksel genişliğindeki videoları saniyede 35–60 kare hızında işlemektedir.')
p = para('', indent=False); add_runs(p, '**Anahtar kelimeler:** Drone tespiti, arka plan çıkarma, top-hat dönüşümü, morfolojik işlemler, nesne takibi, yörünge analizi')

heading('Abstract')
para('The spread of unmanned aerial vehicles has made automatic camera-based drone detection necessary for the security '
     'of airports, critical facilities and crowded places. The hardest part of the problem is deciding whether a blob of a '
     'few pixels in the sky is a drone, a bird or an airplane. This work presents a real-time detection and classification '
     'system that uses only classical digital image processing, without deep learning. Small targets in the sky are found '
     'with a two-scale signed top-hat/black-hat morphological transform; moving targets in front of the ground are found '
     'with MOG2 background subtraction and a three-frame difference compensated for camera motion by phase correlation. '
     'Candidates are cleaned with morphological operations and tracked, and 13 scale-invariant features (speed, linearity, '
     'turning, Fourier-based wing-flap strength, solidity, etc.) are computed from the last three seconds of each track. '
     'Classification uses a multinomial logistic regression on the quadratic terms of these features, together with a '
     'rotor flicker cue for large targets. Evaluated with grouped 8-fold cross-validation on the public 224-video '
     f'Svanström dataset, the system reaches {100 * res["video_accuracy"]:.1f}% video-level accuracy, '
     f'{100 * res["frame_accuracy"]:.1f}% frame-level accuracy and a {100 * res["detection"]:.1f}% detection rate, '
     'running at 35–60 frames per second on a laptop.', indent=True)
p = para('', indent=False); add_runs(p, '**Keywords:** Drone detection, background subtraction, top-hat transform, morphological operations, object tracking, trajectory analysis')

# =============================== 1. GİRİŞ ===================================
heading('1. Giriş')
para('Ticari dronların ucuzlaması ve kolay erişilebilir olması; havalimanlarında uçuşların durdurulması, cezaevlerine '
     'kaçak malzeme taşınması, mahremiyet ihlali ve kritik tesislerin izinsiz görüntülenmesi gibi yeni güvenlik sorunlarını '
     'beraberinde getirmiştir. Radar ve radyo frekansı tabanlı sistemler pahalıdır ve küçük, plastik gövdeli dronları her '
     'zaman algılayamaz; buna karşın sıradan bir kamera ucuz, pasif ve her yere kurulabilir bir algılayıcıdır [1], [2]. '
     'Kamera tabanlı tespitin temel güçlüğü, hedefin çoğu zaman birkaç ila birkaç düzine piksel büyüklüğünde olması ve '
     'gökyüzündeki tek bir lekenin drone, kuş, uçak ya da rüzgârla sürüklenen bir cisim olabilmesidir. Kuşlar, drone '
     'tespitindeki en sık yanlış alarm kaynağıdır; bu yüzden uluslararası "Drone-vs-Bird" yarışması doğrudan bu ayrımı '
     'hedeflemektedir [3].')
para('Son yıllardaki çalışmaların büyük kısmı evrişimli sinir ağı tabanlı nesne dedektörleri kullanmaktadır [2], [3]. Bu '
     'yöntemler güçlü olmakla birlikte büyük etiketli veri, grafik işlemci ve yüksek hesaplama gücü gerektirir; ayrıca '
     'kararlarının nedeni yorumlanamaz. Klasik görüntü işleme ise küçük hedef tespiti için uzun süredir başarıyla '
     'kullanılmaktadır: morfolojik top-hat dönüşümü kızılötesi görüntülerde sönük küçük hedefleri bulmak için [4], Gauss '
     'karışım modeline dayalı arka plan çıkarma ise sabit kameralarda hareketli nesneleri ayırmak için [5], [6] standart '
     'yöntemlerdir. Uzaktaki bir hedefin şekli çoğu zaman ayırt edilemese de hareketi ayırt edicidir: uçaklar düz ve sabit '
     'hızla uçar, kuşlar kanat çırpar ve süzülürken yön değiştirir, dronlar ise havada asılı kalabilir, ani duruş ve dönüşler '
     'yapar.')
para('Bu çalışmanın amacı, ders kapsamında onaylanan konu doğrultusunda, karmaşık yapay zekâ yöntemlerine başvurmadan, '
     'arka plan çıkarma, morfolojik süzgeçleme ve yörünge/hareket analizine dayanan; herhangi bir drone videosunda çalışan '
     've drone, kuş ile uçağı birbirinden ayıran bir sistem geliştirmektir. Çalışmanın katkıları şunlardır: (i) bulutlu ve '
     'açık gökyüzünde, sabit ve hareketli kamerada çalışan iki kollu (uzamsal + zamansal) bir tespit hattı; (ii) uzak-küçük '
     've yakın-büyük hedefleri aynı kuralla değerlendiren ölçekten bağımsız 13 yörünge ve şekil özelliği; (iii) ağırlıkları '
     'gerçek videolardan öğrenilen, yorumlanabilir ikinci dereceden bir doğrusal sınıflandırıcı; (iv) sistemin 224 videoluk '
     'açık bir veri setinde, eğitimde görülmemiş videolarla dürüstçe ölçülmesi.')

# =============================== 2. MATERYAL VE METOT ======================
heading('2. Materyal ve Metot')
para('Önerilen sistemin genel akışı Şekil 1\'de verilmiştir. Her video karesi önce ortak bir çözünürlüğe getirilir, kamera '
     'hareketi ölçülür ve gökyüzü ile zemin ayrılır. Ardından iki tamamlayıcı kol aday nesneleri üretir: uzamsal kol tek bir '
     'kareden, gökyüzünden belirgin biçimde parlak ya da koyu olan yalıtık nesneleri (havada asılı duran drone dâhil) bulur; '
     'zamansal kol ise zemin önünde hareket eden nesneleri bulur. Adaylar takip edilir, doğrulanan her iz için özellikler '
     'çıkarılır ve sınıf kararı verilir.')
figure(FIG + 'akis.png', 'Önerilen tespit ve sınıflandırma sisteminin akış diyagramı.', 15.5)

heading('2.1. Veri Seti', 2)
para('Sistemin ağırlıklarının bulunması ve ölçülmesi için Svanström ve arkadaşlarının açık erişimli çok algılayıcılı drone '
     'tespit veri seti [1] kullanılmıştır. Veri setinin görünür ışık bölümü 640×512 piksel çözünürlüklü, 30 kare/sn hızında, '
     'yaklaşık 10 saniyelik 224 videodan oluşur: 114 drone, 51 kuş ve 59 uçak videosu (toplam 70 199 kare). Videolar '
     'İsveç\'te üç farklı havaalanı çevresinde, sabit ya da yavaşça çevrilen bir kamerayla, farklı mesafe ve hava '
     'koşullarında çekilmiştir. Her karede hedefin sınır kutusu etiketlidir; bu etiketler yalnızca ölçüm için kullanılmış, '
     'tespit hattına hiçbir zaman verilmemiştir. Svanström verisindeki hedefler çoğunlukla uzak ve küçük olduğu için, yakın '
     'çekim hedefleri de temsil etmek amacıyla Wikimedia Commons\'tan serbest lisanslı ve elle doğrulanmış 44 yakın çekim '
     'videosu ile proje kapsamında kullanılan 3 drone test videosu ek veri olarak alınmıştır (kaynak ve lisans listesi kod '
     'deposundaki egitim_ek_kaynaklar.csv dosyasındadır). Veri setinin özeti Tablo 1\'de verilmiştir.')
table('Kullanılan veri setlerinin özeti.',
      ['Veri seti', 'Drone', 'Kuş', 'Uçak', 'Toplam', 'Özellik'],
      [['Svanström ve ark. [1] (video)', '114', '51', '59', '224', 'uzak/küçük hedef, 640×512'],
       ['Svanström ve ark. [1] (kare)', '35 496', '16 118', '18 585', '70 199', 'her karede kutu etiketi'],
       ['Ek veri: Commons + test (video)', '10', '17', '20', '47', 'yakın/büyük hedef'],
       ['Ek veri (özellik penceresi)', '631', '1 566', '2 011', '4 208', 'elle doğrulanmış izler']],
      [5.4, 1.6, 1.6, 1.6, 1.7, 4.6])

heading('2.2. Ön İşleme ve Kamera Hareketinin Ölçülmesi', 2)
para('Farklı kaynaklardan gelen videolar en-boy oranı korunarak 1024 piksel genişliğe ölçeklenir; en-boy oranının '
     'korunması, sınıflandırmada kullanılan şekil özelliklerinin bozulmaması için gereklidir. El kamerasında ya da '
     'döndürülen kamerada sahnenin tamamı kayar; bu kayma ölçülmeden yapılan kare farkı, tüm kenarları hareketli gösterir. '
     'Ardışık kareler arasındaki öteleme, Fourier dönüşümüne dayanan faz korelasyonu [7] ile 256 piksel genişliğinde '
     'kestirilir. F₁ ve F₂ iki karenin (Hanning penceresi uygulanmış) Fourier dönüşümleri olmak üzere normalize çapraz güç '
     'spektrumu ve kayma şöyle hesaplanır:')
equation(r'R(u,v)=\frac{F_1(u,v)\,F_2^{*}(u,v)}{\left|F_1(u,v)\,F_2^{*}(u,v)\right|},\qquad (\Delta x,\Delta y)=\arg\max_{x,y}\ \mathcal{F}^{-1}\{R\}(x,y)', 'faz')
para('Kestirimde takip edilen hedeflerin bölgesi maskelenir; böylece kameranın değil hedefin hareketinin ölçülmesi '
     'engellenir. Medyan kayma 1,5 piksel/kareyi aşınca sistem "hareketli kamera" kipine geçer, 0,6 piksel/karenin altına '
     'inince geri döner (histerezis). Ölçülen kayma, takip edilen izlerin geçmiş konumlarına da uygulanır; böylece hız ve '
     'rota kameraya göre değil sahneye göre hesaplanır. Ayrıca gri seviye histogramları arasındaki Bhattacharyya uzaklığı '
     '0,25\'i ya da Laplace varyansıyla ölçülen keskinlik oranı 3\'ü aşarsa sahne değişimi kabul edilip arka plan modeli '
     'sıfırlanır.')

heading('2.3. Gökyüzü/Zemin Ayrımı ve Morfolojik Top-hat ile Uzamsal Tespit', 2)
para('Ağaç, bina ve tarla gibi zemin bölgeleri ince ayrıntı (yüksek frekans) bakımından zengindir; gökyüzünde ve bulutlarda '
     'ise ince ayrıntı yoktur. Görüntünün Gauss ile yumuşatılmış (σ = 2) hâlinden mutlak farkı 4 gri seviyeyi aşan '
     'piksellerin 1/8 çözünürlükteki yerel yoğunluğu %13\'ü aşan, kadraj kenarına bağlı geniş bölgeler zemin maskesi '
     'olarak işaretlenir. Zemin içinde kalan boşluklar da doldurulur.')
para('Gökyüzündeki küçük nesneleri bulmak için morfolojik top-hat dönüşümünün işaretli bir biçimi kullanılmıştır [4], [11]. '
     'f gri seviye görüntü, b kare yapı elemanı, ∘ açma ve • kapama işlemi olmak üzere, b\'den küçük parlak ve koyu '
     'nesnelerin silindiği arka plan kestirimi ve işaretli kalıntı şöyledir:')
equation(r'B=\frac{1}{2}\left[(f\circ b)\bullet b+(f\bullet b)\circ b\right],\qquad r(x,y)=f(x,y)-B(x,y)', 'tophat')
para('r > 0 parlak (güneşte parlayan uçak gövdesi), r < 0 koyu (gökyüzüne karşı kuş ya da drone silueti) nesneleri verir; '
     'klasik top-hat (f − f∘b) yalnızca parlak, black-hat (f•b − f) yalnızca koyu nesneleri yakalardı. Dönüşüm iki ölçekte '
     'uygulanır: yarı çözünürlükte 25×25 yapı elemanıyla yaklaşık 50 piksele kadar olan hedefler, çeyrek çözünürlükte '
     '75×75 yapı elemanıyla 44–300 piksel büyüklüğündeki yakın hedefler bulunur. Eşikler her karede gökyüzü gürültüsünden '
     'otomatik belirlenir; gürültünün standart sapması, aykırı değerlere dayanıklı medyan mutlak sapma (MAD) ile kestirilir [12]:')
equation(r'\hat{\sigma}=1.4826\cdot\mathrm{median}\left(|r|\right),\qquad T_{d}=3.5\,\hat{\sigma},\qquad T_{y}=6\,\hat{\sigma}', 'mad')
para('|r| > T_{d} olan pikseller 9×9 kapama ile birleştirilir (drone gövdesi ve pervaneleri tek bir leke olur), bağlı '
     'bileşenler etiketlenir ve tepe değeri T_{y}\'yi aşan, zemine değmeyen bileşenler aday olarak alınır. Bulut kenarları da '
     'top-hat yanıtı üretebildiğinden, komşu pikseller arasındaki en büyük farkın tepe değerine oranı (kenar keskinliği) '
     'küçük olan yumuşak kenarlı lekeler elenir. Top-hat yanıtı gökyüzünün %3\'ünden fazlasını kaplıyorsa gökyüzü bulutlu '
     'kabul edilir ve yalnızca keskin ayrıntıları bırakan yüksek geçiren süzgece (görüntü − Gauss, σ = 3) dayalı bir tespite '
     'geçilir; nesnenin karşıtlığı çevresindeki halkanın medyanına göre ölçülür.')

heading('2.4. Arka Plan Çıkarma ve Kare Farkı ile Zamansal Tespit', 2)
para('Zemin önünde uçan hedefler dokulu bir arka plan üzerinde olduğundan uzamsal kol tarafından bulunamaz; bunlar '
     'hareketlerinden yakalanır. Sabit kamerada her piksel, ağırlıkları ve sayısı uyarlanabilen bir Gauss karışımıyla '
     'modellenir (MOG2) [5], [6]:')
equation(r'p(\mathbf{x}_t)=\sum_{m=1}^{M}\pi_m\,\mathcal{N}\left(\mathbf{x}_t;\,\boldsymbol{\mu}_m,\,\sigma_m^{2}\mathbf{I}\right)', 'mog')
para('Modele uymayan pikseller ön plan olarak işaretlenir; gölge olarak işaretlenen pikseller eşiklemeyle atılır. Kamera '
     'hareket ederken ya da model henüz öğrenme aşamasındayken, kamera kaymasına göre hizalanmış (W) üç kare farkı kullanılır:')
equation(r'M_t(x,y)=\left[\,|I_t-W(I_{t-1})|>T\,\right]\ \wedge\ \left[\,|I_t-W(I_{t-2})|>T\,\right],\qquad T=\max(15,\ 4\hat{\sigma})', 'fark')
para('Her iki farkın birlikte aranması, hareketli nesnenin bir önceki karedeki "hayalet" izini ortadan kaldırır. Elde edilen '
     'ikili maske 3×3 elips yapı elemanıyla morfolojik açma [8] ile tuz-biber gürültüsünden arındırılır, 11×11 kapama ile kopuk parçalar '
     'birleştirilir ve bağlı bileşenler etiketlenir. Büyük bir hareketli lekenin içinde kalan küçük gökyüzü adayları bu '
     'nesnenin parçası sayılarak birleştirilir. Ön plan alanı karenin %35\'ini aşarsa (sarsıntı, ışık değişimi) o kare '
     'atlanır; sabit kamerada 12\'den, hareketli kamerada 3\'ten fazla hareketli leke çıkması rüzgârda sallanan bitki örtüsüne '
     'işaret ettiğinden zamansal adaylar o kare için kullanılmaz.')

heading('2.5. Nesne Ölçümü ve Takip', 2)
para('Her adayın silueti, tepe karşıtlığının yarısında eşiklenerek çıkarılır. Siluetin merkezî momentlerinden [10] ana ve '
     'yan eksen uzunlukları ile yönelim açısı hesaplanır:')
equation(r'\lambda_{1,2}=\frac{\mu_{20}+\mu_{02}\pm\sqrt{4\mu_{11}^{2}+(\mu_{20}-\mu_{02})^{2}}}{2},\quad a=4\sqrt{\lambda_1},\ \ b=4\sqrt{\lambda_2},\quad \theta=\frac{1}{2}\arctan\frac{2\mu_{11}}{\mu_{20}-\mu_{02}}', 'moment')
para('Doluluk (solidity), silüet alanının dışbükey örtü alanına oranıdır; drone kollarının arasındaki boşluklar bu oranı '
     'düşürür. Uzak bir hedefle yakın bir hedefin şeklinin aynı ölçekte karşılaştırılabilmesi için 24 pikselden büyük '
     'nesneler önce 15 piksele küçültülüp yeniden 24 piksele büyütülerek ölçülür (ölçek normalizasyonu). Takipte her iz '
     'için hız kestirilir, bir sonraki konum öngörülür ve tüm (iz, aday) çiftleri öngörülen konuma uzaklığa göre sıralanarak '
     'açgözlü biçimde eşleştirilir; boyutu çok farklı adaylarla eşleşme yapılmaz. İz en az 5 karede ve yaşının yarısından '
     'fazlasında görülmüşse doğrulanır. Yerinde duran, soluk ya da yumuşak kenarlı gökyüzü lekeleri (bulut parçası), yavaş '
     've bulanık lekeler (odak dışı zemin dokusu) ve kamera ne yaparsa yapsın ekranda sabit kalan lekeler (mercek üzerindeki '
     'toz) doğrulama aşamasında elenir.')

heading('2.6. Özellik Çıkarımı', 2)
para('Sınıflandırma, her izin son 90 karelik (yaklaşık 3 sn) gözleminden hesaplanan 13 özelliğe dayanır (Tablo 2). '
     'Bütün özellikler ölçekten bağımsızdır: hız piksel/saniye yerine "gövde boyu/saniye" cinsinden ölçülür, böylece uzak '
     've küçük bir uçak ile yakın ve büyük bir uçak aynı değeri verir. Kanat çırpma, siluet yüksekliğinin logaritmasındaki '
     'hızlı salınımın Fourier spektrumundan ölçülür. Yavaş eğilim 13 karelik hareketli ortalamayla çıkarıldıktan sonra '
     'kalan y(t) sinyalinin Hanning pencereli güç spektrumu P(f) olmak üzere:')
equation(r'\mathrm{flap}=\mathrm{std}(y)\cdot\frac{\max_{2\leq f\leq 13\,\mathrm{Hz}}P(f)}{\sum_{2\leq f\leq 13\,\mathrm{Hz}}P(f)}\cdot\sqrt{N_{bant}}', 'flap')
para('Bu ölçü, salınım gücü tek bir frekansta toplandığında (düzenli kanat çırpma) büyür; rastgele ölçüm gürültüsünde küçük '
     'kalır. Özelliklerin sınıflara göre dağılımı Şekil 2\'de görülmektedir: uçaklar daha doğrusal ve daha düşük göreli hızla '
     'uçar, kuşların kanat çırpma gücü ve yön değişimi daha yüksektir, drone siluetlerinin doluluğu ise daha düşüktür.')
table('Sınıflandırmada kullanılan özellikler.',
      ['Özellik', 'Tanım', 'Ayırdığı durum'],
      [['Hız', 'log(medyan hız / gövde boyu · 30)', 'uçak gövde boyuna göre yavaş'],
       ['Doğrusallık', 'net yer değiştirme / kat edilen yol', 'uçak düz uçar'],
       ['Hız değişkenliği', 'std(v) / ort(v)', 'uçak sabit hızlıdır'],
       ['Yön değişimi', 'log(ort. |Δ yön açısı|)', 'kuş ve drone döner'],
       ['Düşeylik', '|v_{y}| / (|v_{x}| + |v_{y}|)', 'drone dikey yükselir/alçalır'],
       ['En-boy', 'log(genişlik / yükseklik)', 'kanatlı gövde yatayda uzun'],
       ['Uzama', 'log(a / b), momentlerden', 'gövde biçimi'],
       ['Doluluk', 'alan / dışbükey örtü alanı', 'drone kolları boşluk bırakır'],
       ['Doluluk değişimi', 'std(doluluk)', 'kanat çırpma, dönen pervane'],
       ['En-boy değişimi', 'std(log en-boy − eğilim)', 'kanat çırpma'],
       ['Kanat çırpma', 'Denklem 7, 2–13 Hz bandı', 'kuş'],
       ['Yalpalama', '1 − |ort(e^{2iθ})|', 'gövde yönünün kararsızlığı'],
       ['Parlaklık', 'parlak piksel oranı (r > 0)', 'güneşte parlayan uçak gövdesi']],
      [3.4, 6.4, 6.0])
figure(FIG + 'ozellikler.png', 'Seçilmiş özelliklerin Svanström verisinde sınıflara göre dağılımı (kutu: çeyrekler arası aralık, çizgi: medyan).', 15.5)

heading('2.7. Sınıflandırma', 2)
para('Özellik vektörü z, eğitim verisinin ortalaması ve standart sapmasıyla standartlaştırılıp [−2,5, 2,5] aralığına kırpılır '
     've ikinci dereceden terimlerle genişletilir: φ(z) = [1, z_{i}, z_{i}z_{j}] (i ≤ j), toplam 1 + 13 + 91 = 105 terim. Böylece '
     'doğrusal bir model "hızlı VE doğrusal" gibi özellik etkileşimlerini de öğrenebilir. Her sınıfın olasılığı softmax '
     '(çok sınıflı lojistik regresyon) ile hesaplanır [13]:')
equation(r'p_k(\mathbf{z})=\frac{\exp\left(\mathbf{w}_k^{\top}\phi(\mathbf{z})\right)}{\sum_{j=1}^{3}\exp\left(\mathbf{w}_j^{\top}\phi(\mathbf{z})\right)},\qquad k\in\{\mathrm{Drone},\mathrm{Kuş},\mathrm{Uçak}\}', 'softmax')
para('Ağırlıklar, L2 cezalı ve sınıf dengeli çapraz entropi kaybının Newton yöntemiyle en aza indirilmesiyle bulunur. Her '
     'video (ve ek verideki her video) eşit ağırlıkla temsil edilir. Eğitim örnekleri doğru hedefle eşleşen izlerden alınan '
     '20, 45 ve 90 karelik pencerelerdir. Canlı çalışmada tek bir karenin yanılmasının etiketi değiştirmemesi için olasılıklar '
     'sönümlü biçimde biriktirilir ve etiket ancak belirgin bir üstünlükle (0,05) değişir:')
equation(r'\mathbf{E}_t=0.97\,\mathbf{E}_{t-1}+\mathbf{p}_t,\qquad \hat{y}_t=\arg\max_k\ E_{t,k}', 'kanit')
para('**Pervane ipucu.** Kenar uzunluğu 40 pikseli aşan yakın hedeflerde, hedefin bu kareki görüntüsü bir önceki kareyle '
     'şablon eşleştirme ile en iyi biçimde hizalanır ve kalan normalize kare farkı ölçülür:')
equation(r'e_t=\min_{(u,v)}\frac{\sum_{x,y}\left[I_t(x,y)-I_{t-1}(x+u,y+v)\right]^{2}}{\sqrt{\sum I_t^{2}\cdot\sum I_{t-1}^{2}}}', 'rotor')
para('Katı gövdeli uçakta ve kuşta hizalama sonrası fark çok küçüktür (e ≤ 0,01); drone pervaneleri ise her karede farklı '
     'göründüğünden fark belirgindir (deneylerde 0,02–0,13). En az 15 ölçümün medyanı 0,012\'yi aşarsa izin drone olasılığı '
     'güçlü biçimde artırılır, 0,004\'ün altında kalırsa azaltılır.')

heading('2.8. Performans Metrikleri', 2)
para('Sınıflandırma başarısı doğruluk, kesinlik, duyarlılık ve F1-skoru ile ölçülmüştür. Bir sınıf için TP doğru pozitif, '
     'TN doğru negatif, FP yanlış pozitif ve FN yanlış negatif sayısı olmak üzere:')
equation(r'\mathrm{Doğruluk}=\frac{TP+TN}{TP+TN+FP+FN}', 'acc')
equation(r'\mathrm{Kesinlik}=\frac{TP}{TP+FP}', 'prec')
equation(r'\mathrm{Duyarlılık}=\frac{TP}{TP+FN}', 'rec')
equation(r'F1=2\cdot\frac{\mathrm{Kesinlik}\cdot\mathrm{Duyarlılık}}{\mathrm{Kesinlik}+\mathrm{Duyarlılık}}', 'f1')
para('Çok sınıflı durumda doğruluk, karışıklık matrisinin köşegen toplamının tüm örneklere oranıdır. Ayrıca tespit oranı '
     '(etiketli karelerin kaçında gerçek kutunun üzerinde görünür bir iz bulunduğu) ve kare başına etiketsiz iz sayısı '
     'raporlanmıştır. Video düzeyinde karar, videoda hedefle eşleşen karelerde en sık verilen etikettir.')

# =============================== 3. DENEYSEL BULGULAR =======================
heading('3. Deneysel Bulgular')
heading('3.1. Deneysel Kurulumlar', 2)
para('Sistem Python 3.13, OpenCV 5.1 [9] ve NumPy 2.5 ile geliştirilmiştir; derin öğrenme ya da hazır makine öğrenmesi '
     'kütüphanesi kullanılmamıştır (sınıflandırıcının eğitimi de NumPy ile yazılmıştır). Deneyler Intel Core i7-13700H '
     'işlemcili, 32 GB belleğe sahip, ekran kartı kullanılmayan bir dizüstü bilgisayarda yapılmıştır. Değerlendirmede '
     'gruplu 8 katlı çapraz doğrulama kullanılmıştır: aynı çekimden gelen ardışık numaralı videolar (altışar video) aynı '
     'gruba konmuş, her video kendisini ve kardeş videolarını hiç görmemiş ağırlıklarla sınıflandırılmıştır. Bu, aynı '
     'sahnenin hem eğitimde hem testte bulunmasıyla oluşacak iyimser sonuçları önler. Kullanılan parametreler Tablo 3\'te '
     'verilmiştir.')
table('Sistemin hiperparametreleri.',
      ['Parametre', 'Değer'],
      [['Çalışma çözünürlüğü', '1024 piksel genişlik (en-boy korunur), 30 kare/sn'],
       ['Faz korelasyonu', '256 piksel genişlik, Hanning penceresi, en düşük tepe 0,08'],
       ['Hareketli kamera eşiği', '1,5 px/kare (açma), 0,6 px/kare (kapama)'],
       ['Top-hat yapı elemanı', '25×25 (1/2 çözünürlük), 75×75 (1/4 çözünürlük)'],
       ['Uyarlamalı eşikler', 'T_{d} = 3,5σ̂ ∈ [4, 14], T_{y} = 6σ̂ ∈ [9, 28]'],
       ['Bulutlu gökyüzü oranı', '%3 (top-hat yanıtı / gökyüzü alanı)'],
       ['MOG2', 'geçmiş 400 kare, varThreshold 40, gölge tespiti açık'],
       ['Kare farkı eşiği', 'max(15, 4σ̂)'],
       ['Morfolojik işlemler', 'açma 3×3 elips; kapama 9×9, 11×11'],
       ['En küçük hedef', '8 piksel'],
       ['Takip', 'en fazla 12 kare kayıp, doğrulama ≥ 5 isabet'],
       ['Özellik penceresi', '90 kare (karar için en az 15 kare)'],
       ['Sınıflandırıcı', '105 terim, L2 = 0,01, Newton (≤ 60 adım), sınıf dengeli'],
       ['Kanıt biriktirme', 'sönüm 0,97, histerezis 0,05'],
       ['Pervane ipucu', '≥ 40 px, ≥ 15 ölçüm, eşikler 0,012 / 0,004'],
       ['Değerlendirme', 'gruplu 8 katlı çapraz doğrulama']],
      [5.0, 10.6])

heading('3.2. Bulgular', 2)
para('Şekil 3\'te tespit hattının ara adımları, uzaktaki bir dronun zemin hizasında uçtuğu bir Svanström videosu üzerinde '
     'gösterilmiştir. Zemin maskesi ağaç ve tarla bölgelerini doğru biçimde ayırmış, top-hat ve hareket kolları sahnede '
     'yalnızca hedefi bırakmıştır. Şekil 4\'te farklı kaynaklardan videolarda örnek tespitler ve iz rotaları görülmektedir.')
figure(FIG + 'ara_adimlar.jpg', 'Tespit hattının ara adımları (Svanström V_DRONE_001, 150. kare).', 15.5)
figure(FIG + 'ornek_tespitler.jpg', 'Örnek tespit ve sınıflandırma sonuçları. Kutu rengi sınıfı (kırmızı: drone, mavi: kuş, sarı: uçak), çizgi izin rotasını, yüzde değeri sınıf olasılığını gösterir. (e): MKFI, Wikimedia Commons, kamu malı.', 16.0)
para(f'Svanström veri setindeki çapraz doğrulama sonuçları Tablo 4\'te, karışıklık matrisleri Şekil 5\'te verilmiştir. '
     f'Etiketli 220 videonun 211\'inde hedef bulunmuş ve bunların {pct(res["video_accuracy"])}\'ı doğru sınıflandırılmıştır; '
     f'hedefi hiç bulunamayan 9 video da hata sayıldığında video düzeyindeki doğruluk %86,4\'tür (190/220). Hedefle eşleşen '
     f'70 bini aşkın karede kare düzeyindeki doğruluk {pct(res["frame_accuracy"])}, tespit oranı {pct(res["detection"])}\'dir. '
     f'Kare başına ortalama {num(res["false_alarms_per_frame"])} etiketsiz iz görülmüştür; bunların önemli bir kısmı aynı '
     f'sahnedeki etiketlenmemiş diğer kuşlar ve uçaklardır.')
table('Svanström veri setinde gruplu 8 katlı çapraz doğrulama sonuçları (video düzeyi).',
      ['Sınıf', 'Video', 'Tespit oranı', 'Kesinlik', 'Duyarlılık', 'F1-skoru'],
      [[n, str(C[k]['videos']), pct(C[k]['detection']), num(C[k]['precision']), num(C[k]['recall']), num(C[k]['f1'])]
       for k, n in (('DRONE', 'Drone'), ('KUS', 'Kuş'), ('UCAK', 'Uçak'))] +
      [['Genel', '220', pct(res['detection']), '–', '–', f'Doğruluk: {pct(res["video_accuracy"])}']],
      [2.4, 1.6, 2.4, 2.0, 2.2, 3.8])
figure(FIG + 'karisiklik.png', 'Karışıklık matrisleri: (a) video düzeyinde (son sütun hedefin hiç bulunamadığı videolar), (b) kare düzeyinde.', 16.0)
para('Projenin ilk sürümü (MOG2 arka plan çıkarma ve elle belirlenmiş eşiklere dayanan kural tabanlı sınıflandırma) aynı '
     'veri setinde ölçüldüğünde, Tablo 5\'te görüldüğü gibi uzak ve küçük hedeflerin çoğunu bulamamış ve neredeyse her '
     'hedefi drone olarak etiketlemiştir (59 uçak videosunun hiçbiri doğru sınıflandırılamamıştır). İki ölçekli top-hat, '
     'zemin maskesi, ölçekten bağımsız özellikler ve veriden öğrenilen ağırlıklarla video düzeyindeki doğruluk %37,1\'den '
     '%86,4\'e yükselmiştir.')
table('İlk sürümle karşılaştırma (Svanström veri seti; video doğruluğunda bulunamayan videolar hata sayılmıştır).',
      ['Ölçüt', 'İlk sürüm', 'Bu çalışma'],
      [['Tespit oranı – drone', '%56,5', pct(C['DRONE']['detection'])],
       ['Tespit oranı – kuş', '%16,5', pct(C['KUS']['detection'])],
       ['Tespit oranı – uçak', '%47,9', pct(C['UCAK']['detection'])],
       ['Doğru sınıflanan video', '83 / 224 (%37,1)', '190 / 220 (%86,4)'],
       ['Doğru sınıflanan uçak videosu', '0 / 59', '48 / 59']],
      [6.0, 4.0, 4.0])
ex = res['extra']
para('Yakın çekim ek verideki (47 video) çapraz doğrulamada, pencere düzeyindeki ortalama kararla video doğruluğu '
     f'{pct(ex["accuracy"])} olmuştur (drone 6/10, kuş 14/17, uçak 17/20). Bu ölçümde pervane ipucu kullanılmamıştır. Pervane '
     'ipucunun da devrede olduğu canlı sistemde ise üç proje test videosundaki yakın çekim dronlar da doğru '
     'etiketlenmiştir: drone1 videosunda etiket alan 496 iz-karesinin tamamı, drone2 videosunda 197 iz-karesinin 195\'i '
     'DRONE\'dur; bulutlu test videosunda ana hedef DRONE olarak izlenmiş, ancak bulanık zemin dokusundan kaynaklanan kısa '
     'ömürlü yanlış izler de oluşmuştur. Bu üç video son modelin eğitim verisinde de yer aldığından, bu sonuçlar bir genelleme '
     'ölçüsü değil, canlı sistemin işlevsellik kontrolüdür; genelleme başarısı için yukarıdaki çapraz doğrulama sonuçları esas alınmalıdır. İşlem hızı, 1024 piksel '
     'genişlikte tek iş parçacığıyla saniyede 35–60 karedir; bu, 30 kare/sn videoların gerçek zamanlı işlenmesine yeterlidir.')

# =============================== 4. TARTIŞMA VE SONUÇLAR ===================
heading('4. Tartışma ve Sonuçlar')
para('Bu çalışmada yalnızca klasik görüntü işleme yöntemleri kullanılarak, sabit ve hareketli kamera videolarında drone, '
     'kuş ve uçağı ayırt eden gerçek zamanlı bir sistem geliştirilmiştir. Sonuçlar, uzakta birkaç piksellik bir leke olarak '
     'görünen hedeflerde bile hareketin (hız, doğrusallık, yön değişimi) ve zaman içindeki şekil değişiminin (kanat '
     'çırpma) sınıfı belirlemek için yeterli bilgiyi taşıdığını göstermektedir. Sistemin her kararı, hangi özelliğin hangi '
     'yönde etki ettiği görülebilen 105 terimli bir doğrusal modelden gelir; bu, derin öğrenme yöntemlerine kıyasla '
     'yorumlanabilirlik ve düşük donanım gereksinimi avantajı sağlar.')
para('Hataların incelenmesi sistemin sınırlılıklarını ortaya koymaktadır. (i) Süzülen ya da daire çizen kuşlar kanat '
     'çırpmadığında yörüngeleri dronunkine benzer; kuş videolarının yaklaşık %14\'ü bu nedenle drone olarak etiketlenmiştir. '
     '(ii) Çok uzaktaki uçaklar birkaç piksellik nokta olduğunda ve kısa süre görüldüğünde doğrusallık bilgisi yeterince '
     'birikmeden karar verilmektedir. (iii) Dokulu zeminin (ağaç tepeleri, çit) önündeki hedefler yalnızca hareketten '
     'bulunabildiği için havada asılı duran bir dron zemin önünde kaçırılabilir; gökyüzü önündeki asılı dron ise uzamsal kol '
     'sayesinde bulunur. (iv) Onaylanan proje özetinde belirtilen rüzgârla sürüklenen çöp ve poşet gibi cisimler için etiketli '
     'veri bulunamadığından bu sınıf ayrıca eğitilmemiştir; bu tür cisimler yavaş, düzensiz ve yumuşak kenarlı olduklarında '
     'doğrulama aşamasındaki dağınıklık elemesine takılabilir, ancak bu durum sistematik olarak ölçülmemiştir. (v) Ek yakın '
     'çekim verisi 47 video ile sınırlıdır ve yakın hedeflerdeki başarı (%78,7) uzak hedeflerdeki başarının gerisindedir.')
para('Gelecek çalışmalarda daha fazla yakın çekim ve "diğer" (çöp, poşet, böcek) sınıfı verisinin toplanması, kızılötesi '
     'kamera ile birlikte çalışılması ve pervane ipucunun orta mesafedeki hedeflere de genişletilmesi planlanmaktadır. '
     'Geliştirilen sistemin kaynak kodu, eğitilmiş ağırlıkları ve değerlendirme betikleri proje deposunda yer almaktadır; '
     'sistem herhangi bir video dosyası ya da kamera görüntüsü üzerinde tek komutla çalıştırılabilmektedir.')

# =============================== KAYNAKLAR ================================
heading('Kaynaklar')
refs = [
    'F. Svanström, F. Alonso-Fernandez ve C. Englund, "A dataset for multi-sensor drone detection," Data in Brief, c. 39, s. 107521, 2021, doi: 10.1016/j.dib.2021.107521.',
    'F. Svanström, C. Englund ve F. Alonso-Fernandez, "Real-time drone detection and tracking with visible, thermal and acoustic sensors," 25th International Conference on Pattern Recognition (ICPR), 2021, ss. 7265–7272.',
    'A. Coluccia vd., "Drone vs. bird detection: Deep learning algorithms and results from a grand challenge," Sensors, c. 21, sy. 8, s. 2824, 2021, doi: 10.3390/s21082824.',
    'X. Bai ve F. Zhou, "Analysis of new top-hat transformation and the application for infrared dim small target detection," Pattern Recognition, c. 43, sy. 6, ss. 2145–2156, 2010, doi: 10.1016/j.patcog.2009.12.023.',
    'C. Stauffer ve W. E. L. Grimson, "Adaptive background mixture models for real-time tracking," IEEE Conference on Computer Vision and Pattern Recognition (CVPR), 1999, c. 2, ss. 246–252.',
    'Z. Zivkovic, "Improved adaptive Gaussian mixture model for background subtraction," 17th International Conference on Pattern Recognition (ICPR), 2004, c. 2, ss. 28–31.',
    'C. D. Kuglin ve D. C. Hines, "The phase correlation image alignment method," IEEE International Conference on Cybernetics and Society, 1975, ss. 163–165.',
    'R. C. Gonzalez ve R. E. Woods, Digital Image Processing, 4. baskı, Pearson, 2018.',
    'G. Bradski, "The OpenCV Library," Dr. Dobb\'s Journal of Software Tools, 2000.',
    'M.-K. Hu, "Visual pattern recognition by moment invariants," IRE Transactions on Information Theory, c. 8, sy. 2, ss. 179–187, 1962.',
    'J. Serra, Image Analysis and Mathematical Morphology, Academic Press, 1982.',
    'P. J. Rousseeuw ve C. Croux, "Alternatives to the median absolute deviation," Journal of the American Statistical Association, c. 88, sy. 424, ss. 1273–1283, 1993.',
    'C. M. Bishop, Pattern Recognition and Machine Learning, Springer, 2006.',
]
for i, r in enumerate(refs, 1):
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Cm(0.8); p.paragraph_format.first_line_indent = Cm(-0.8)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(f'[{i}]\t{r}'); run.font.size = Pt(10)

out = R + 'Rapor_Drone_Tespiti.docx'
doc.save(out)
print('kaydedildi', out, 'denklem', eq_no[0], 'sekil', fig_no[0], 'tablo', tab_no[0])
