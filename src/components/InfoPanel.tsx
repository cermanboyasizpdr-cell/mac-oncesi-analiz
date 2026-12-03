import { AlertTriangle, BookOpen, Cpu, Database, KeyRound, Radio, Scale } from "lucide-react";

export function InfoPanel() {
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {/* Header */}
      <div className="border-b border-[#232936] pb-4">
        <h1 className="text-lg font-bold text-[#edf1f7]">
          Sistem Nasıl Çalışır? — Metodoloji & Sorumluluk Uyarıları
        </h1>
        <p className="mt-0.5 text-xs text-[#8b95a7]">
          Maç Öncesi Analiz Masası&apos;nın veri kaynakları, pattern matematiği, ters sonuç
          denklemi, günlük öğrenme döngüsü ve kullanım sınırları
        </p>
      </div>

      {/* Critical Warning Banner */}
      <div className="rounded-md border border-[#f59e0b]/50 bg-[#f59e0b]/10 p-5">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[#f59e0b]" />
          <div className="space-y-2 text-xs leading-relaxed text-[#edf1f7]">
            <div className="text-sm font-bold text-[#f59e0b]">
              Önemli Sorumluluk ve Risk Uyarısı
            </div>
            <p>
              Bu uygulama <strong>yalnızca istatistiksel veri toplama, pattern tarama ve karar destek</strong>{" "}
              amacıyla geliştirilmiştir. Hiçbir tahmin kesin sonuç veya kazanç garantisi vermez;
              finansal tavsiye ya da bahis yönlendirmesi niteliği taşımaz.
            </p>
            <ul className="list-disc space-y-1 pl-4 text-[#edf1f7]/90">
              <li>
                <strong>Kasa Marjı (Vig) Gerçeği:</strong> Yerel bülten oranlarında yaklaşık{" "}
                <span className="font-mono">%15–20</span> oranında kasa marjı bulunur. Uzun
                vadede yalnızca yüksek isabet yetmez; değer farkı negatif olan ve{" "}
                <span className="font-mono">@1.05–1.35</span> bandındaki aşırı düşük oranlı
                favoriler tek sürprizde tüm kârı silebilir.
              </li>
              <li>
                <strong>Örneklem & Kupa Riski:</strong> Benzer geçmiş maç sayısı azsa (
                <span className="font-mono">n &lt; 5</span>), kupa/hazırlık maçıysa veya{" "}
                <strong>Sürpriz Riski %46+</strong> görünüyorsa modelin{" "}
                <em>&quot;Pas Geç&quot;</em> uyarısını dikkate alın.
              </li>
              <li>
                <strong>Sorumlu Kullanım (18+):</strong> Bütçenizi aşan, duygusal veya kayıp
                telafisi amaçlı işlemlerden kaçının.
              </li>
              <li>
                <strong>Veri Kaynakları &amp; Kullanım Koşulları:</strong> Veriler yalnızca
                kullanıcının kendi bilgisayarında kişisel/eğitim amaçlı analiz için yerel olarak
                işlenir. Merkezi sunucuda barındırılmamalı ve ticari amaçla yeniden
                dağıtılmamalıdır; hedef kaynakların kullanım koşullarına ve fikri mülkiyet
                haklarına uymak kullanıcının sorumluluğundadır.
              </li>
            </ul>
          </div>
        </div>
      </div>

      {/* Usage Purposes */}
      <div className="rounded-md border border-[#232936] bg-[#12161f] p-5">
        <div className="text-sm font-semibold text-[#edf1f7]">
          Hangi Amaçlarla Kullanılmalıdır?
        </div>
        <div className="mt-3 grid grid-cols-1 gap-3 text-xs md:grid-cols-2">
          <div className="rounded border border-[#232936] bg-[#0b0e13] p-3">
            <div className="font-semibold text-[#c8f542]">Maç Öncesi Karar Destek</div>
            <p className="mt-1 leading-relaxed text-[#8b95a7]">
              Maç başlamadan önce sakatlık, ceza, form, hava durumu, puan ihtiyacı ve oran
              değişimlerini tek ekranda toplayıp hızlı maç önü brifingi almak.
            </p>
          </div>
          <div className="rounded border border-[#232936] bg-[#0b0e13] p-3">
            <div className="font-semibold text-[#c8f542]">Tuzak & Sürpriz Maç Eleme</div>
            <p className="mt-1 leading-relaxed text-[#8b95a7]">
              Oranı düşük görünen ancak ters takım (H2H), milli ara dönüşü veya motivasyon
              asimetrisi nedeniyle risk taşıyan maçları &quot;Pas Geç&quot; diyerek elemek.
            </p>
          </div>
          <div className="rounded border border-[#232936] bg-[#0b0e13] p-3">
            <div className="font-semibold text-[#c8f542]">Pattern & İstatistik Araştırması</div>
            <p className="mt-1 leading-relaxed text-[#8b95a7]">
              Son 3 / 7 / 14 / 30 günlük arşivde benzer oran bandı ve takım profillerinin gerçek
              sonuç dağılımlarını (MS, 2.5 A/Ü, İY/MS, KG Var) incelemek.
            </p>
          </div>
          <div className="rounded border border-[#232936] bg-[#0b0e13] p-3">
            <div className="font-semibold text-[#c8f542]">AI Haber Özetleme & Canlı Takip</div>
            <p className="mt-1 leading-relaxed text-[#8b95a7]">
              Çoklu kaynaklardaki dağınık haber ve sakatlıkları kendi Groq anahtarınızla özetletip
              canlı skor/dakika ve kartları tek masadan izlemek.
            </p>
          </div>
        </div>
      </div>

      {/* Step-by-step Architecture */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-md border border-[#232936] bg-[#12161f] p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#edf1f7]">
            <Radio className="h-4 w-4 text-[#c8f542]" />
            1. Çoklu Kaynak Veri & Canlı Akış
          </div>
          <ul className="mt-3 space-y-2 text-xs leading-relaxed text-[#8b95a7]">
            <li>
              <strong className="text-[#edf1f7]">Mackolik:</strong> Futbol ve basketbol günlük/geçmiş
              bültenleri, İY/MS skorları, kırmızı kartlar, <span className="font-mono">1X2 / ML / 2.5 Alt-Üst</span>{" "}
              oranları ve canlı dakika/periyot akışı (<span className="font-mono">20sn</span> oto-yenileme).
            </li>
            <li>
              <strong className="text-[#edf1f7]">ESPN:</strong> Avrupa ligleri ve NBA için maç
              istatistikleri (şut, isabetli şut, korner, topla oynama, periyot skorları), puan
              durumu ve resmi NBA sakatlık listesi.
            </li>
            <li>
              <strong className="text-[#edf1f7]">Haber & Sakatlık:</strong> Google News TR (son 14
              gün filtreli), Transfermarkt kulüp doğrulamalı sakat/cezalı kayıtları ve özel RSS
              akışları.
            </li>
            <li>
              <strong className="text-[#edf1f7]">Open-Meteo Hava Durumu:</strong> API anahtarsız
              maç saati sıcaklık, yağış (mm) ve rüzgar (km/s) tahmini.
            </li>
          </ul>
        </div>

        <div className="rounded-md border border-[#232936] bg-[#12161f] p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#edf1f7]">
            <Database className="h-4 w-4 text-[#60a5fa]" />
            2. Geriye Dönük Pattern Motoru
          </div>
          <ul className="mt-3 space-y-2 text-xs leading-relaxed text-[#8b95a7]">
            <li>
              Seçili zaman penceresinde (<span className="font-mono">Son 3G / 7G / 30G / Tümü</span>)
              yerel SQLite veritabanındaki bitmiş maçlar taranır.
            </li>
            <li>
              Oran profili (favori gücü), Alt/Üst beklentisi, takımların son 5 maç puan farkı ve
              lig uyumu üzerinden <span className="font-mono">%64+</span> benzerliğe sahip geçmiş
              maçlar eşleştirilir.
            </li>
            <li>
              Küçük örneklemlerde tek-iki maçlık sapmaları önlemek için{" "}
              <strong className="text-[#edf1f7]">Bayesian yumuşatma</strong> (
              <span className="font-mono">n / (n + 8)</span>) ve form güvenilirliği ölçeklemesi
              uygulanır.
            </li>
            <li>
              Çıktı olarak yalnızca bu veriye dayanan deneysel gerçekleşme yüzdeleri ve örneklem
              güvenilirliği gösterilir.
            </li>
          </ul>
        </div>

        <div className="rounded-md border border-[#232936] bg-[#12161f] p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#edf1f7]">
            <Scale className="h-4 w-4 text-[#f59e0b]" />
            3. Ters Sonuç Denklemi (5 Faktör)
          </div>
          <p className="mt-2 text-xs text-[#8b95a7]">
            Saf istatistik modelleri favoriyi abartır. Bunu dengelemek için 5 sürpriz parametresi
            denkleme girer:
          </p>
          <ul className="mt-2.5 space-y-1.5 text-xs text-[#8b95a7]">
            <li>
              <strong className="text-[#edf1f7]">Ters Takım / H2H (%28):</strong> Kasımpaşa–Beşiktaş
              gibi tarihsel ters eşleşmeler ve arşiv H2H dengesi.
            </li>
            <li>
              <strong className="text-[#edf1f7]">Milli Maç Dönüşü & Oyuncu Sayısı (%22):</strong>{" "}
              Milli ara dönüşlerinde kadro yorgunluğu ve milli oyuncu farkı.
            </li>
            <li>
              <strong className="text-[#edf1f7]">Puana İhtiyaç (%20):</strong> Puan tablosundan
              şampiyonluk, Avrupa veya küme düşme baskısı.
            </li>
            <li>
              <strong className="text-[#edf1f7]">Hava Koşulları (%16):</strong> Yağmur, şiddetli
              rüzgar ve donun teknik favoriye eksi etkisi.
            </li>
            <li>
              <strong className="text-[#edf1f7]">Sakatlık Asimetrisi (%14):</strong> Önemli eksik
              oyuncu farkı.
            </li>
          </ul>
        </div>

        <div className="rounded-md border border-[#232936] bg-[#12161f] p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#edf1f7]">
            <Cpu className="h-4 w-4 text-[#4ade80]" />
            4. Kalite Kapısı & Günlük Öğrenme
          </div>
          <ul className="mt-3 space-y-2 text-xs leading-relaxed text-[#8b95a7]">
            <li>
              <strong className="text-[#edf1f7]">Seçici Tahmin Filtresi:</strong>{" "}
              <em>Tahminler & Tutanlar</em> sayfası her maça zorla tahmin vermez; yalnızca{" "}
              <span className="font-mono">@1.50–2.50</span> oran bandında,{" "}
              <span className="font-mono">MS1/2</span> için <span className="font-mono">+%3.0</span>{" "}
              değer farkı (<span className="font-mono">olasılık ≥ %52</span>, sürpriz riski{" "}
              <span className="font-mono">&lt; 46</span>), <span className="font-mono">2.5 A/Ü</span>{" "}
              için <span className="font-mono">+%3.5</span> değer farkı (
              <span className="font-mono">olasılık ≥ %54</span>) şartını geçen maçları kaydeder.
            </li>
            <li>
              <strong className="text-[#edf1f7]">Otomatik Puanlama & Kalibrasyon:</strong> Her yeni
              gün dünkü maçlar kapatılır, kayıtlı tahminler <span className="font-mono">TUTTU / YATTI</span>{" "}
              olarak puanlanır ve 7 farklı ağırlık profili <strong>Brier Skoru</strong> ile test
              edilip en tutarlısına geçilir.
            </li>
          </ul>
        </div>
      </div>

      {/* Groq BYOK & Navigation Guide */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-md border border-[#232936] bg-[#12161f] p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#edf1f7]">
            <KeyRound className="h-4 w-4 text-[#c8f542]" />
            Groq.com API Bağlantısı (Kendi Anahtarınız)
          </div>
          <ol className="mt-3 list-decimal space-y-1.5 pl-4 text-xs leading-relaxed text-[#8b95a7]">
            <li>
              <span className="font-mono text-[#edf1f7]">console.groq.com</span> üzerinden kendi
              ücretsiz veya ücretli API anahtarınızı (<span className="font-mono">gsk_...</span>)
              oluşturun.
            </li>
            <li>
              Sol menüdeki <strong>Ayarlar</strong> sekmesine yapıştırıp{" "}
              <strong>Bağlantıyı Test Et</strong> butonuna basın; hesabınızdaki aktif modeller
              otomatik listelenir.
            </li>
            <li>
              Anahtarınız yalnızca bu bilgisayardaki yerel{" "}
              <span className="font-mono">settings.json</span> dosyasında saklanır; dış sunuculara
              gönderilmez.
            </li>
            <li>
              Yapay zeka raporu iki aşamada çalışır: önce haber ve sakatlıklar özetlenir, ardından
              yalnızca doğrulanmış sayısal verilere dayanarak Türkçe Baş Analist raporu üretilir.
            </li>
          </ol>
        </div>

        <div className="rounded-md border border-[#232936] bg-[#12161f] p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#edf1f7]">
            <BookOpen className="h-4 w-4 text-[#60a5fa]" />
            Ekranlar Ne İşe Yarar?
          </div>
          <div className="mt-3 divide-y divide-[#232936] text-xs">
            <div className="py-2">
              <span className="font-semibold text-[#edf1f7]">1. Maç Analiz Masası:</span>{" "}
              <span className="text-[#8b95a7]">
                Günlük/canlı bülten, Tahmin Skalası, Ters Sonuç parametre düzenleme, İstatistik
                Şöleni ve Groq AI raporu.
              </span>
            </div>
            <div className="py-2">
              <span className="font-semibold text-[#edf1f7]">2. Tahminler & Tutanlar:</span>{" "}
              <span className="text-[#8b95a7]">
                Seçili güne ait nitelikli tahminler, oranları, tutan/yatan sonuçlar ve 1 birim ROI
                karnesi.
              </span>
            </div>
            <div className="py-2">
              <span className="font-semibold text-[#edf1f7]">3. Arşiv & Kalibrasyon:</span>{" "}
              <span className="text-[#8b95a7]">
                3/7/14/30 gün veri çekme, oran bandı & İY/MS pattern matrisi, günlük öğrenme
                günlüğü ve ters takım kuralları.
              </span>
            </div>
            <div className="py-2">
              <span className="font-semibold text-[#edf1f7]">4. Ayarlar:</span>{" "}
              <span className="text-[#8b95a7]">
                Groq API anahtarı, model seçimi, veri adaptörleri ve özel RSS kaynakları.
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
