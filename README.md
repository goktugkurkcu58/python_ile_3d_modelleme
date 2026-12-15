# 🏗️ Krokiden 3B Bina Üretici (Test1)

**Krokiden 3B Bina Üretici**, 2 boyutlu mimari krokileri saniyeler içinde 3 boyutlu bina modellerine dönüştüren, tamamen **saf Python ve Tkinter** ile geliştirilmiş hafif ve bağımsız bir masaüstü CAD/modelleme aracıdır. 

Harici hiçbir 3B veya matematik kütüphanesine (`numpy`, `pyopengl`, `trimesh` vb.) ihtiyaç duymaz; tüm poligon üçgenleme (ear-clipping), kesme, döndürme, gerçek zamanlı 3B önizleme ve binary `.glb` paketleme işlemleri sıfırdan Python'ın standart kütüphaneleriyle yazılmıştır.

---

## ✨ Öne Çıkan Özellikler

* **Sıfır Bağımlılık:** Ekstra paket kurulumu (`pip install`) gerektirmez. Sadece Python ve dahili `tkinter` modülü yeterlidir.
* **3 Katmanlı Mimari Çizim Sistemi:**
  * 🔵 **Kat Planı:** Temel (su basman), kat duvarları ve katlar arası döşemeleri otomatik oluşturur.
  * 🟢 **Merdiven:** Çizilen alana ve kat yüksekliğine göre basamak sayısı, rıht yüksekliği ve basamak derinliğini otomatik hesaplar (yönü binaya göre otomatik ayarlar veya ters çevirebilir).
  * 🔴 **Çatı:** **Beşik (iki eğimli)**, **Kırma (piramit)**, **Tek eğimli** ve **Düz** çatı tiplerini otomatik modeller.
* **Canlı 3B Önizleme Penceresi:**
  * Çizim yaparken veya bina parametrelerini değiştirirken modeli anlık olarak yan panelde 3B görüntüleyin.
  * **X-Ray (Tel Kafes)** ve **Dolu (Gölgelendirmeli)** görünüm modları arasında geçiş yapın, fare ile döndürün ve yakınlaştırın.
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
   git clone https://github.com
   cd REPO_ADIN
   ```
2. Uygulamayı başlatın:
   ```bash
   python test1_yJCIFK.py
   ```
*(Not: Linux dağıtımlarında `tkinter` yüklü değilse `sudo apt install python3-tk` komutuyla kurabilirsiniz.)*

---

## ⌨️ Çizim ve Komut Satırı Rehberi

Sol ekranda fare ile tıklayarak çizim yapabileceğiniz gibi, alt/sağ paneldeki **Komut Satırı**nı kullanarak milimetrik çizimler de yapabilirsiniz:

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

Sağ panelden yapının tüm dikey ölçülerini anlık olarak özelleştirebilirsiniz:
* **Kat adedi & Kat yüksekliği** (Varsayılan: 2 kat, 280 cm)
* **Katlar arası döşeme kalınlığı** (Varsayılan: 35 cm)
* **Su basman (temel) yüksekliği** (Varsayılan: 40 cm)
* **Çatı yüksekliği & Çatı tipi** (Beşik, Kırma, Tek eğimli, Düz)
* **Basamak yüksekliği (rıht) & derinliği (basış)**

---

## 📜 Lisans

Bu proje tamamen açık ve özgürdür. Kaynak kodlarını **dilediğiniz gibi kopyalayabilir, değiştirebilir, dağıtabilir ve ticari veya kişisel projelerinizde ücretsiz olarak kullanabilirsiniz.**
