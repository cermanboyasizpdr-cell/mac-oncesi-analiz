# Maç Öncesi Analiz Masası (Tauri + React + Python + Groq BYOK)

**Futbol** ve **Basketbol** için çoklu kaynaklardan veri toplayan, geriye dönük maç sonuçları ile oran hareketlerini yerel SQLite veritabanında biriktirerek **Son 3 / 7 / 30 Gün Pattern Uyumu**, **Ters Sonuç Denklemi** ve **Tahmin Skalası** üreten, her kullanıcının **kendi Groq.com API anahtarını (`BYOK`)** bağlayarak çalıştırdığı açık kaynak masaüstü analiz uygulaması.

> **Önemli Uyarı:** Bu yazılım yalnızca istatistiksel veri analizi ve karar destek aracıdır. Hiçbir tahmin kesin kazanç garantisi vermez; yatırım veya bahis tavsiyesi değildir.

---

## Hangi Amaçlarla Kullanılır?

- **Maç Öncesi Karar Destek:** Sakatlık, ceza, son form, hava durumu, puan ihtiyacı ve oran hareketlerini tek ekranda görüp maç önü değerlendirme yapmak.
- **Tuzak & Sürpriz Maç Eleme:** Düşük oranlı favorilerin ters takım, milli maç dönüşü veya hava koşulları yüzünden riskli olduğu maçları önceden fark edip pas geçmek.
- **Tarihsel Pattern & İstatistik Araştırması:** Son 3 / 7 / 14 / 30 günde benzer oran ve form profillerinde gerçekleşen sonuçları (`MS`, `2.5 A/Ü`, `İY/MS`, `KG Var`) analiz etmek.
- **AI Haber & Kadro Özeti + Canlı Takip:** Dağınık spor haberlerini kendi Groq API anahtarınızla özetletmek ve canlı maçları dakika/kart/olay akışıyla takip etmek.

*Not: Otomatik kupon/bahis oynama botu değildir; kesin kazanç iddiası taşımaz.*

---

## Öne Çıkan Özellikler

- **Çoklu Kaynak Veri Toplama:**
  - **Mackolik:** Günlük/geçmiş futbol & basketbol bültenleri, İY/MS skorları, kırmızı kartlar, `1X2 / ML / 2.5 Alt-Üst` oranları ve canlı dakika/periyot akışı.
  - **ESPN:** Avrupa ligleri & NBA istatistikleri (şut, isabetli şut, korner, topla oynama, periyot skorları), lig puan durumları ve NBA resmi sakatlık listesi.
  - **Google News TR & Transfermarkt & Özel RSS:** Son 14 gün sakatlık, ceza ve kadro haberleri.
  - **Open-Meteo Hava Durumu:** API anahtarsız maç saati sıcaklık, yağış ve rüzgar tahmini.
- **Geriye Dönük Pattern Motoru (`3G / 7G / 30G / Tümü`):**
  - Benzer oran bandı, alt/üst beklentisi, form farkı ve lig profiline sahip bitmiş maçları tarayıp deneysel gerçekleşme yüzdelerini çıkarır.
  - **İstatistik Şöleni:** Takım bazlı İY/2Y gol ortalamaları, `1.5Ü / 2.5Ü / 3.5Ü / KG Var / Clean Sheet` oranları, şut/korner/topla oynama karşılaştırmaları ve son 10 maç karnesi.
- **Ters Sonuç Denklemi (5 Faktör):**
  - Ters Takım / H2H (`%28`), Milli Maç Dönüşü & Milli Oyuncu Sayısı (`%22`), Puana İhtiyaç / Motivasyon (`%20`), Hava Koşullarının Favoriye Etkisi (`%16`), Sakatlık Asimetrisi (`%14`).
- **Günlük Öğrenme & Tahmin Karnesi:**
  - Kriterleri (`@1.50–2.50`, pozitif değer farkı, olasılık ve sürpriz riski eşiği) geçen maçları kaydeder, maçlar bitince `TUTTU / YATTI` olarak puanlar, `1` birim ROI hesaplar ve ağırlıkları Brier Skoru ile otomatik kalibre eder.
- **Canlı Takip (`Oto-Canlı 20sn`):**
  - Canlı oynanan maçların dakikası, periyodu, kırmızı kartları ve gol/olay şeridi otomatik güncellenir.
- **Groq.com API Entegrasyonu (`BYOK`):**
  - Her kullanıcı **Ayarlar** sekmesinden kendi `console.groq.com` API anahtarını girer. Anahtar yalnızca kullanıcının bilgisayarındaki yerel `backend/data/settings.json` dosyasında tutulur.

---

## Gereksinimler & Tek Tıkla Kurulum

- **Python 3.11+** (PATH üzerinde `python`)
- **Node.js 18+** (`npm`)

### Çalıştırma (Windows)
1. Proje klasöründeki **`baslat.bat`** dosyasına çift tıklayın (veya PowerShell'de `.\start-dev.ps1` çalıştırın).
2. İlk açılışta Python sanal ortamı (`backend\.venv`) ve `node_modules` paketleri otomatik kurulur.
3. Tarayıcı otomatik olarak `http://localhost:1420` adresini açar.
4. Uygulama içinde:
   - **Arşiv** sekmesinden **Son 7G / 14G Çek** ile geçmiş veri havuzunu doldurun.
   - **Ayarlar** sekmesinden kendi **Groq API anahtarınızı** girip **Bağlantıyı Test Et** butonuna basın.

---

## Tauri Masaüstü Uygulaması (`.exe` / `.msi`) Olarak Derleme

Bilgisayarınızda **Rust (`rustup`)** ve **Visual Studio C++ Build Tools** kuruluysa native Windows masaüstü uygulaması olarak çalıştırıp paketleyebilirsiniz:

```powershell
npm run tauri dev
npm run tauri build
```

---

## Lisans & Sorumluluk Reddi
Bu proje yalnızca **kişisel kullanım ve eğitim amaçlı** istatistiksel analiz için paylaşılmıştır (`18+`). Veriler yalnızca kullanıcının kendi bilgisayarında yerel olarak işlenir; ticari amaçla veya merkezi bir serviste yeniden yayınlanmamalıdır. Harici veri kaynaklarının kullanım koşullarına uymak kullanıcının sorumluluğundadır. Kaynak yapı değişikliklerine karşı adaptörler `backend/app/adapters/` altında modüler olarak ayrılmıştır.
