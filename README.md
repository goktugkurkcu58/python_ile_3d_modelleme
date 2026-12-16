# 🏗️ Krokiden 3B Bina Üretici

**Krokiden 3B Bina Üretici**, 2 boyutlu mimari krokileri ve **DXF kat planlarını** saniyeler içinde 3 boyutlu bina modellerine dönüştüren, tamamen **saf Python ve Tkinter** ile geliştirilmiş hafif ve bağımsız bir masaüstü CAD/modelleme aracıdır.

Harici hiçbir 3B veya matematik kütüphanesine (`numpy`, `pyopengl`, `trimesh` vb.) ihtiyaç duymaz; poligon üçgenleme (ear-clipping), DXF ayrıştırma, açık çizgileri kapalı şekle dönüştürme, gerçek zamanlı 3B önizleme ve binary `.glb` paketleme işlemleri sıfırdan Python'ın standart kütüphaneleriyle yazılmıştır.

---

## ✨ Öne Çıkan Özellikler

* **Sıfır Bağımlılık:** Ekstra paket kurulumu (`pip install`) gerektirmez. Sadece Python ve dahili `tkinter` modülü yeterlidir.
* **5 Katmanlı Çizim Sistemi:**
  * 🔵 **Kat Planı:** Temel (su basman), kat duvarları ve katlar arası döşemeleri otomatik oluşturur.
  * 🟣 **İç Duvar:** Bölme duvarlarını dış duvarlarla aynı kat yüksekliğinde üretir. DXF'teki tek çizgili duvar merkez hatlarını kalınlıklı duvara çevirir.
  * 🟢 **Merdiven:** Çizilen alana ve kat yüksekliğine göre basamak sayısı, rıht yüksekliği ve basamak derinliğini otomatik hesaplar (yönü binaya göre otomatik ayarlar veya ters çevirebilir).
  * 🔴 **Çatı:** **Beşik (iki eğimli)**, **Kırma (piramit)**, **Tek eğimli** ve **Düz** çatı tiplerini otomatik modeller.
  * 🟤 **Zemin:** Her yerde z=0 olan düz zemin. Bina bu zeminin üstüne oturur.
* **DXF İçe Aktarma:**
  * Katman eşleştirme penceresi: DXF katmanlarını hedef katmanlara (Kat Planı, İç Duvar, Merdiven, Çatı, Zemin) atayın. Katman adlarından otomatik öneri yapılır, seçili katman önizlemede görünür.
  * Çizgi (LINE), polyline, yay (ARC) ve daire (CIRCLE) okunur. Tarama (HATCH) ve elips desteklenmez, atlanan varlıklar içe aktarma sonunda bildirilir.
  * Birim otomatik algılanır (`$INSUNITS`) veya elle seçilir; çizim `(0;0)` noktasına taşınabilir; hedef katmandaki mevcut çizimler isteğe bağlı olarak değiştirilir.
* **Akıllı Çokgen Birleştirme:** İki DXF katmanını aynı hedefe atadığınızda, tek tek açık kalan çizgiler üst üste geldiklerinde kapalı şekle dönüşür (ayrıntılar aşağıda).
* **Canlı 3B Önizleme Penceresi:**
  * Çizim yaparken veya bina parametrelerini değiştirirken modeli anlık olarak yan panelde 3B görüntüleyin.
  * **X-Ray (Tel Kafes)** ve **Dolu (Gölgelendirmeli)** görünüm modları arasında geçiş yapın, fare ile döndürün ve yakınlaştırın.
  * **Kuş Bakışı** düğmesiyle tam tepeden görünüme geçin (yön, 2B çizimle aynıdır).
* **CAD Tarzı Hassas Çizim & Komut Satırı:**
  * **Ortho Modu** (yatay/dikey kilitleme), **Köşelere Yakalama (OSNAP)** ve ayarlanabilir **Izgaraya Yakalama (Grid Snap)**.
  * Birimli ölçü desteği (`cm`, `m`, `mm`), açı girişi, göreli koordinatlar ve tek komutla dikdörtgen çizimi.
* **Oyun Motoru ve 3B Yazılım Uyumlu Çıktı:**
  * **`.glb` (glTF 2.0 Binary - Önerilen):** Santimetreden metreye otomatik ölçeklenir, materyal renkleri gömülü olarak **Blender, Unreal Engine, Unity ve Godot** gibi yazılımlara doğrudan aktarılır.
  * **`.obj` + `.mtl`:** Standart Wavefront OBJ formatında dışa aktarım sağlar.
* **Proje Kaydet / Aç (`.json`):** Çizimlerinizi ve tüm bina parametrelerinizi `.json` formatında kaydedip daha sonra kaldığınız yerden devam edebilirsiniz.

---

## 🚀 Kurulum ve Çalıştırma

Herhangi bir sanal ortam veya kütüphane kurmanıza gerek yoktur.

1. Depoyu bilgisayarınıza indirin veya klonlayın:
   ```bash
   git clone https://github.com/goktugkurkcu58/python_ile_3d_modelleme.git
   cd python_ile_3d_modelleme
   ```
2. Uygulamayı başlatın:
   ```bash
   python Prototip.py
   ```
*(Not: Linux dağıtımlarında `tkinter` yüklü değilse `sudo apt install python3-tk` komutuyla kurabilirsiniz.)*

---

## 📥 DXF İçe Aktarma

Sağ paneldeki **DXF İçe Aktar…** düğmesiyle bir `.dxf` dosyası seçin. Açılan pencerede:

1. Soldaki listeden bir veya birkaç DXF katmanı seçip **"Seçili katmanları şuraya ata"** ile hedef katmanı belirleyin. Önerilen eşleşmeler hazır gelir, kontrol edin.
2. Ayarları gözden geçirin:

| Ayar | Açıklama |
| :--- | :--- |
| **Çizim birimi** | Otomatik (dosyadaki birim bilgisi) veya elle seçim. Hepsi cm'ye çevrilir. |
| **(0;0) noktasına taşı** | Çizimi sol-alt köşeye taşır. |
| **Mevcut çizimleri sil** | Hedef katmanlardaki eski çizimleri yenisiyle değiştirir. |
| **Çizgi uçlarını birleştirme toleransı (cm)** | Uçların birbirine yapışacağı en büyük mesafe (varsayılan 1 cm). |
| **Tek yollu açık çizimin iki serbest ucunu düz çizgiyle kapat** | Açık kalan U/C şeklindeki çizimleri son bir doğruyla kapatır. |
| **İç duvar kalınlığı (cm)** | İç Duvar katmanındaki tek çizgilerin kalınlığı (varsayılan 10 cm). |

### Örnek: tipik bir kat planı için eşleştirme

| DXF katmanı | Hedef | Neden |
| :--- | :--- | :--- |
| `WALL` (çift çizgili kalın duvarlar) | **Kat Planı** | Çizgiler arası alan duvar çokgeni olur. |
| `ROOM` (tek çizgili bölme duvarlar) | **İç Duvar** | Merkez hatlar kalınlıklı duvara çevrilir. |
| `HATCH`, `GRID`, `DIM`, `TEXT`, `FURNITURE`, `DOOR`, `WINDOW` … | **— Yoksay —** | Duvar geometrisi değiller. Karo deseni (HATCH) gibi katmanlar zemin yerine geçmez. |

> **Not:** Bölme çizgilerini (`ROOM`) Kat Planı'na atamayın. Duvar çokgenlerine değerek onları parçalarlar. Bunun için İç Duvar katmanı vardır.

### Açık çizgiler nasıl kapalı şekle dönüşür?

DXF'te çokgenler çoğu zaman kapalı çizilmez; ya da iki katman üst üste geldiğinde kapalı görünür ama her katman tek başına açıktır. Program, aynı hedefe atanan tüm açık parçaları birlikte işler:

* **Uç birleştirme:** Toleransın içindeki uçlar birbirine yapıştırılır.
* **T birleşimi:** Bir çizginin ucu başka bir çizginin ortasına denk gelirse (toleransta) o çizgi orada bölünür.
* **Kesişim:** Kesişen çizgiler kesişim noktasından bölünür; köşede taşan uçlar atılır.
* **Çakışan çizgiler:** Aynı yerdeki çift çizgiler tek kenar sayılır, iki katmanda aynı şekil tek şekil olur.
* **Kapalı bölgeler:** Elde edilen çizgi ağından kapalı bölgeler çıkarılır. Birbirine çok yakın iki çizgi arasındaki ince şeritler (genişlik < tolerans) şekil sayılmaz.
* **Serbest uçları kapatma:** Tolerans içinde kapanmayan, ancak tek bir yoldan oluşan ve iki serbest ucu olan çizim (ör. `a-b-c`, `a-d`, `d-e-f`) uçlarının birleştirilmesiyle kapatılır ve dikdörtgen olur. Tek çizgiler ve düz hatlar kapatılmaz.

Kapatılamayan parçalar içe aktarma sonunda uyarı olarak sayılır.

### İç Duvarlar

İç Duvar katmanına atanan çizgiler duvar **merkez hattı** kabul edilir:

* Aynı doğrultudaki üst üste çizgiler (iki odanın ortak duvarı) tek duvara indirilir.
* Tolerans üstü boşluklar (kapı) açık kalır.
* Duvar uçları yarım kalınlık uzatılır (L ve T köşeler dolsun); dış duvarın (Kat Planı) içinde kalan kısımlar kesilir.
* Kalınlıktan kısa kırıntılar atılır.

İç duvarlar dış duvarlarla aynı kat yüksekliğinde, aynı temel ve döşeme sistemiyle üretilir.

---

## 🟤 Zemin Katmanı

* **Zemin** katmanına çizilen (veya DXF'ten eşlenen) çokgenler, her yerde **z=0** olan düz bir zemin oluşturur; binanın tabanı da z=0'da olduğu için zeminin üstüne oturur.
* **Zemin kalınlığı** parametresi zemini aşağı doğru kalınlaştırır; `0` yazarsanız tek bir düz yüzey olur.
* Zemin katmanı **boşsa**, **Otomatik zemin payı** kadar genişletilmiş bina sınırı çevresinde otomatik düz bir zemin eklenir (`0` yazarsanız kapanır).
* Zemin önizlemede ve `.glb`/`.obj` çıktısında ayrı bir materyal (yeşilimsi) olarak yer alır.

---

## 🦅 Kuş Bakışı

3B önizleme başlığındaki **Kuş bakışı** düğmesi modeli tam tepeden gösterir ve görünümü "Dolu" moda alır. Yön, 2B çizimle aynıdır (x sağa, y yukarı). Fareyle sürükleyerek tam tepeye kadar inebilirsiniz; **Sıfırla** ile varsayılan görünüme dönersiniz.

---

## ⌨️ Çizim ve Komut Satırı Rehberi

Sol ekranda fare ile tıklayarak çizim yapabileceğiniz gibi, sağ paneldeki **Komut Satırı**nı kullanarak milimetrik çizimler de yapabilirsiniz (komut özeti için **Komut yardımı…** düğmesi):

| Komut Örneği | Açıklama |
| :--- | :--- |
| `0;0` | Başlangıç noktasını `(0, 0)` mutlak koordinatına yerleştirir. |
| `555` | İmlecin gösterdiği yönde `555 cm` uzunluğunda çizgi çizer. |
| `5,55m` veya `40mm` | Birimli uzunluk girer (otomatik olarak `cm`'ye çevrilir). |
| `300<90` | Son noktadan `90°` açıyla `300 cm` uzunluğunda çizgi çizer. |
| `@100;50` | Son noktaya göre göreli (relative) `X: +100 cm`, `Y: +50 cm` ilerler. |
| `d 800;600` | İmlecin bulunduğu noktadan itibaren `800x600 cm` boyutlarında kapalı bir dikdörtgen oluşturur. |
| `Boş Enter` veya `c` | Çizimi tamamlar ve çokgeni kapatır. |

### Fare Kısayolları
* **Sol Tık:** Nokta ekle (ilk noktaya tekrar tıklanırsa şekli kapatır).
* **Sağ / Orta Tuş Sürükle:** Çalışma alanını kaydır (Pan).
* **Fare Tekerleği:** Yakınlaştır / Uzaklaştır (Zoom).
* **`Ctrl + Z`:** Son noktayı veya son şekli geri al.
* **`ESC`:** Mevcut yarım kalan çizimi iptal et.

---

## 📐 Bina Parametreleri

Sağ panelden yapının ölçülerini anlık olarak özelleştirebilirsiniz:

| Parametre | Varsayılan |
| :--- | :--- |
| Kat adedi | 2 |
| Kat yüksekliği (cm) | 280 |
| Katlar arası döşeme (cm) | 35 |
| Su basman yüksekliği (cm) | 40 |
| Çatı yüksekliği (cm) & Çatı tipi | 150, Beşik (Beşik / Kırma / Tek eğimli / Düz) |
| Basamak yüksekliği (rıht) (cm) | 17 |
| Basamak genişliği / derinliği (cm) | 28 |
| Merdiven toplam yüksekliği (cm, `0` = otomatik) | 0 |
| Zemin kalınlığı (cm, `0` = düz yüzey) | 20 |
| Otomatik zemin payı (cm, `0` = yok) | 300 |
| Merdiven yönünü ters çevir | kapalı |

---

## 📜 Lisans

Bu proje tamamen açık ve özgürdür. Kaynak kodlarını **dilediğiniz gibi kopyalayabilir, değiştirebilir, dağıtabilir ve ticari veya kişisel projelerinizde ücretsiz olarak kullanabilirsiniz.**
