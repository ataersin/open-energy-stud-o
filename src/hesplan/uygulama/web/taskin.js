// Taşkın denemesi ekranı, kurak yıl riski kartı ve gölün çamurla dolması. Kurallar: docs/kararlar/0011-piyasa-fikirleri.md, 0052-taskin-gecisi.md
import { acilir, baslik, bilgi, debiYaz, golEgrisi, hesapGirdisi, kart, not, olcu, secim, tesis } from "./ekranlar.js";
import { cubuk, egri, h, RENK, sayi } from "./grafik.js";
import { birimIkili, birimi, birimli, basligi } from "./olcu.js";

const MN = 1e6, KIRMIZI = "#b3261e", ort = (d) => d.reduce((a, b) => a + b, 0) / d.length, r3 = (x) => +x.toPrecision(3);
const ORTU = [[60, "Orman"], [70, "Çayır ve mera"], [78, "Tarla"], [86, "Kayalık, az bitkili dağ"], [92, "Kasaba, geçirimsiz zemin"]];
const TEKERRUR = [[100, "100 yıllık"], [500, "500 yıllık"], [1000, "1.000 yıllık"], [10000, "10.000 yıllık"]];
let u, calisiyor = false;
export const bagla = (uygulama) => { u = uygulama; };
const santral = (i = u.secili()) => u.proje().santraller[i];
const haritaBaraji = (i = u.secili()) => u.proje().harita?.barajlar.find((x) => x.ad === santral(i).ad);
const konum = () => { const t = tesis(), d = haritaBaraji(); return t.konum ?? (d ? { enlem: d.enlem, boylam: d.boylam } : null); };
const alan = (o, k, ek) => u.sayiAlani({ yaz: (x) => { if (x === null) delete o[k]; else o[k] = x; setTimeout(u.ciz, 0); }, ...ek, deger: o[k] });

export function yagisAlani(i) {
  const t = tesis(i), d = haritaBaraji(i);
  // Harita yoksa yılda 300 mm akış kabulüyle kaba alan
  return (t.havza ??= { alan_km2: r3(d?.alan_km2 ?? Math.max(0.1, ort(t.akis_m3s) * 31.536 / 0.3)), varsayim: !d, sediment_t_km2_yil: 170 });
}
function ayar(i = u.secili()) {
  const t = tesis(i), A = yagisAlani(i).alan_km2;
  return (t.taskin ??= { cn: 78, boy_km: r3(1.27 * A ** 0.6), egim: 0.02, savak_genisligi_m: 20, tepe_payi_m: 4, hava_payi_m: 1, tekerrur: 1000, yagis_100_mm: 100, yagis_carpani: 1.5 });
}
export const varsayilan = ayar;
async function gecmisAl() {
  const yer = konum(), t = tesis();
  if (!yer) throw new Error("Geçmiş yağış için yer gerekli. Haritadan bir yer seçin veya Üretim planı ekranında enlem ve boylamı yazın.");
  u.bildir("1991'den bugüne günlük yağış alınıyor");
  const g = await u.istek("gecmis", yer);
  u.degistir(() => { t.gecmis = g; });
}

// Günlük ortalamadan anlık tepeye: Fuller (1914), alan km²
const fuller = (alan) => +(1 + 2.66 * alan ** -0.3).toFixed(2);
const DAGILIM = { gumbel: "Gumbel", lognormal: "Log-normal", lp3: "Log-Pearson III", gev: "GEV" };
const KAYNAK = { glofas: "GloFAS akarsu modelinin her yıldaki en büyük günlük debisi. Ölçüm değildir; taşkının tepesini olduğundan küçük gösterebilir.", gunluk: "Yüklediğiniz günlük ölçümlerin yıllık en büyükleri.", dosyadan: "Dosyadan alınan yıllık en büyük debiler." };
function kayitGirdisi(t, i) {
  const k = t.taskin_kaydi;
  return k ? { yillik_m3s: k.yillik_m3s, dagilim: k.dagilim ?? null, anlik_carpani: k.anlik_carpani ?? (k.kaynak === "dosyadan" ? 1 : fuller(yagisAlani(i).alan_km2)), kullan: k.kullan !== false } : null;
}
export function taskinGirdisi(i = u.secili()) {
  const t = tesis(i), hv = yagisAlani(i);
  return { ...ayar(i), alan_km2: hv.alan_km2, taban_m3s: Math.max(...t.akis_m3s), gol_egrisi: golEgrisi(i), dolu_hm3: santral(i).rezervuar.maks_hm3, yillik_yagis_mm: t.gecmis?.en_yagisli_gun_mm ?? null, debi_kaydi: kayitGirdisi(t, i) };
}
const kayitAl = async () => {
  const yer = konum(), t = tesis();
  if (!yer) throw new Error("GloFAS için yer gerekli. Haritadan bir yer seçin.");
  u.bildir("1984'ten bugüne günlük debiler alınıyor");
  const g = await u.istek("yillik_taskinlar", { ...yer, beklenen_m3s: ort(t.akis_m3s) });
  u.degistir(() => { t.taskin_kaydi = { yillar: g.yillar, yillik_m3s: g.yillik_m3s, kaynak: "glofas", kullan: false }; });
  await u.ciz(); u.bildir(`${g.yillar.length} yılın en büyük debisi alındı. Model verisi olduğu için hesaba kendiliğinden girmez.`);
};
function kayitKarti(t) {
  const k = t.taskin_kaydi, g = kayitGirdisi(t), al = h("button", { onclick: u.dene(() => u.veriAl("taskin")) }, "Excel'den al"), glo = h("button", { onclick: u.dene(kayitAl) }, "GloFAS'tan getir");
  if (!k) return kart("Ölçülmüş taşkınlar", h("p", {}, "Her yılın en büyük debisi biliniyorsa Q100 ve Q1000 yağış yerine bu kayıttan bulunur. DSİ akım istasyonunun yıllık en büyük debileri en iyi kaynaktır."), h("div", { class: "ust" }, al, glo), not("On yıldan uzun günlük debi yüklerseniz yıllık en büyükler kendiliğinden çıkarılır."));
  const ilk = k.yillar?.[0], son = k.yillar?.at(-1);
  return kart("Ölçülmüş taşkınlar", not(`${KAYNAK[k.kaynak]} ${sayi(k.yillik_m3s.length)} yıl${ilk ? `, ${ilk}-${son}` : ""}. En büyüğü ${birimli(Math.max(...k.yillik_m3s), "m³/s", 1)}.`),
    secim("Hesapta kullanılan taşkın", k.kullan !== false, [[true, "Bu kayıttan"], [false, "Yağıştan"]], (v) => { k.kullan = v; }),
    secim("Dağılım", k.dagilim ?? null, [[null, "Kayda en yakın olan"], ...Object.entries(DAGILIM)], (v) => { if (v) k.dagilim = v; else delete k.dagilim; }),
    alan({ anlik_carpani: g.anlik_carpani }, "anlik_carpani", { ad: "Anlık tepe / günlük ortalama", birim: "kat", alt: 1, ust: 5, yaz: (x) => { if (x === null) delete k.anlik_carpani; else k.anlik_carpani = x; setTimeout(u.ciz, 0); }, ipucu: "Kayıt günlük ortalamaysa taşkının anlık tepesi daha büyüktür. Başlangıç değeri Fuller bağıntısı 1 + 2,66 A^-0,3 ile bulunur; kayıt anlık tepeyse 1 yazın." }),
    h("div", { class: "ust" }, al, glo, h("button", { class: "sade", onclick: () => { u.degistir(() => { delete t.taskin_kaydi; }); u.ciz(); } }, "Kaydı kaldır")));
}
function frekansKarti(r) {
  const f = r.frekans;
  if (!f) return null;
  const T = f.tekerrur, c = f.debi_m3s[f.secilen], cizgi = (d) => T.map((x, i) => [x, d[i]]), renk = [RENK.mavi, RENK.turuncu, "#2f8f5b", "#7a5195"], adlar = Object.keys(f.debi_m3s);
  return kart("Taşkın sıklığı", h("div", { class: "ikili dar" },
    egri({ baslik: "Tekerrür süresi ve debi", birim: "m³/s", xBirim: "yıl", xBasamak: 0, basamak: 0, logX: true, boy: 280, seriler: [{ ad: DAGILIM[f.secilen], renk: RENK.mavi, noktalar: cizgi(c) }, { ad: "%90 aralık, alt", renk: RENK.soluk, ince: true, noktalar: cizgi(f.alt_m3s) }, { ad: "üst", renk: RENK.soluk, ince: true, noktalar: cizgi(f.ust_m3s) }, { ad: "Kayıt", renk: RENK.turuncu, benek: true, noktalar: f.gozlem.toReversed() }], not: `Aralık yalnız kaydın ${f.yil} yıl olmasından gelen belirsizliktir; ölçüm ve model hatası buna eklenir.` }),
    h("div", {}, h("div", { class: "tablo" }, h("table", { id: "taskin-dagilimlari" }, h("thead", {}, h("tr", {}, ["Dağılım", "Kayda uzaklık", "Q100 m³/s", "Q1000 m³/s"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, adlar.map((ad) => h("tr", { class: ad === f.secilen ? "secili" : null }, h("td", { class: "yazi" }, DAGILIM[ad], ad === f.secilen && h("span", { class: "durum-im tamam" }, "Kullanılan")), h("td", {}, sayi(f.uzaklik[ad], 3)), ...[100, 1000].map((x) => h("td", {}, debiYaz(f.debi_m3s[ad][T.indexOf(x)])))))))),
      not(`Uzaklık (Kolmogorov-Smirnov) ne kadar küçükse dağılım kayda o kadar yakındır; ${sayi(f.sinir, 3)} üstü uygun sayılmaz. Dağılımların Q1000 değerleri arasındaki fark, ${f.yil} yıldan 1.000 yıla uzatmanın belirsizliğini gösterir.`),
      f.yil < 30 && bilgi(`Kayıt ${f.yil} yıl. Q100 için en az 30 yıl istenir; sonucu yağış yöntemiyle de karşılaştırın.`)))) ;
}
export function taskinEkrani() {
  const t = tesis(), hv = yagisAlani(), a = ayar(), yer = h("div", {}), yillar = t.gecmis?.yillar, kapakli = (a.kapak_m ?? 0) > 0, girdi = taskinGirdisi();
  u.istek("taskin", girdi).then((r) => yer.replaceChildren(...sonuc(r, a).filter(Boolean)), (e) => yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message)));
  return [baslik("taskin", "Taşkın ve savak", h("button", { onclick: u.dene(async () => { await gecmisAl(); await u.ciz(); u.bildir("Geçmiş yağış alındı."); }) }, yillar ? "Yağışı yenile" : "Geçmiş yağışı getir")),
    h("p", {}, "Çok büyük bir taşkında göl ne kadar yükselir, su barajın üstünden aşar mı? Türbinler durmuş sayılır; su yalnız savaktan ve varsa dipsavaktan çıkar."), yer, savakKarti(a),
    h("div", { class: "izgara" },
      kart("Tasarım taşkını", secim("Hangi taşkın?", a.tekerrur, TEKERRUR, (v) => { a.tekerrur = v; }), yillar ? not(`Yağış: NASA POWER günlük kayıtları, ${yillar[0]}-${yillar.at(-1)}. En yağışlı gün ${sayi(Math.max(...t.gecmis.en_yagisli_gun_mm))} mm.`) : alan(a, "yagis_100_mm", { ad: "100 yıllık 24 saatlik yağış", birim: "mm", alt: 1, ust: 1000 }), !yillar && not("Başlangıç değeri varsayımdır. Yer seçiliyse yukarıdaki düğme gerçek kayıtları getirir."),
        yillar && alan(a, "yagis_carpani", { ad: "Yağış çarpanı", birim: "kat", alt: 0.5, ust: 5, ipucu: "NASA hücresi yaklaşık 50 km'dir ve şiddetli yağmuru olduğundan az gösterir. 1,5 varsayımdır; yağış istasyonu varsa ona göre değiştirin." })),
      kayitKarti(t),
      kart("Savak", secim("Savak tipi", kapakli, [[false, "Kapaksız (serbest)"], [true, "Kapaklı"]], (v) => { if (v) Object.assign(a, { kapak_m: 6, kapak_sayisi: 3, kapali_kapak: 0 }); else for (const k of ["kapak_m", "kapak_sayisi", "kapali_kapak"]) delete a[k]; }),
        alan(a, "savak_genisligi_m", { ad: "Savak genişliği", birim: "m", alt: 0.5, ust: 2000, ipucu: kapakli ? "Bütün kapakların net genişliği toplamı, orta ayaklar hariç." : null }),
        kapakli && [alan(a, "kapak_m", { ad: "Kapak yüksekliği", birim: "m", alt: 0.5, ust: 25, ipucu: "Savak eşiği dolu göl seviyesinin bu kadar altındadır. Göl dolunca kapaklar, seviye yükselmesin diye gelen su kadar açılır." }), alan(a, "kapak_sayisi", { ad: "Kapak sayısı", birim: "", alt: 1, ust: 50, tam: true }), secim("Açılmayan kapak", a.kapali_kapak ?? 0, [[0, "Hepsi açılır"], [1, "Biri arızalı"], [2, "İkisi arızalı"]].slice(0, Math.max(1, Math.min(3, a.kapak_sayisi ?? 1))), (v) => { a.kapali_kapak = v; })],
        alan({ savak_katsayisi: a.savak_katsayisi ?? 2 }, "savak_katsayisi", { ad: "Savak katsayısı C", birim: "√m/s", alt: 1.4, ust: 2.4, yaz: (x) => { if (x === null) delete a.savak_katsayisi; else a.savak_katsayisi = x; setTimeout(u.ciz, 0); }, ipucu: "Q = C L h^1,5. Geniş başlıklı eşikte 1,7, iyi biçimli (Creager) eşikte tasarım yükünde 2,1-2,2." }),
        alan(a, "dipsavak_m3s", { ad: "Dipsavaktan geçen", birim: "m³/s", alt: 0, bos: true, ipucu: "Göl dolunca açılan dipsavağın debisi. Taşkında açılabileceğine güvenilmiyorsa boş bırakın." })),
      kart("Baraj tepesi", alan(a, "tepe_payi_m", { ad: "Dolu göl ile baraj tepesi arası", birim: "m", alt: 0.1, ust: 50 }), alan(a, "hava_payi_m", { ad: "En az hava payı", birim: "m", alt: 0, ust: 50 }), alan(a, "bos_pay_m", { ad: "Taşkın başında gölün eksik seviyesi", birim: "m", alt: 0, ust: 200, bos: true, ipucu: "Boşsa göl ağzına kadar dolu başlar; tasarım hesabı böyle yapılır. Taşkın mevsiminde boş hacim tutuluyorsa yazın." }), not("Dalga ve rüzgâr için hava payı bırakılır; değeri Gövde hesabı ekranında bulunur.")),
      kart("Yağış alanı", alan(hv, "alan_km2", { ad: "Yağış alanı", birim: "km²", alt: 0.01 }), hv.varsayim && not("Alan, akıştan kabaca bulundu. Haritadan yer seçilirse gerçek alan gelir."), alan(a, "boy_km", { ad: "En uzun dere boyu", birim: "km", alt: 0.05 }), alan(a, "egim", { ad: "Derenin ortalama eğimi", birim: "%", carpan: 0.01, alt: 0.01, ust: 100 }),
        secim("Arazi örtüsü", ORTU.some(([c]) => c === a.cn) ? a.cn : null, [...(ORTU.some(([c]) => c === a.cn) ? [] : [[null, "Elle yazıldı"]]), ...ORTU], (v) => { if (v) a.cn = v; }), alan(a, "cn", { ad: "Eğri numarası (CN)", birim: "", alt: 30, ust: 100, ipucu: "Yağmurun ne kadarının akışa geçtiğini belirler. 100: hiç emilmez." }))),
    dolmaKarti(),
    not("Bu bir ön hesaptır. Projede hangi taşkının esas alınacağını DSİ belirler; taşkın debisi istasyon kayıtlarıyla hesaplanır. Yağış alanı 1.000 km²'yi geçince yağış yöntemi taşkını olduğundan büyük gösterebilir.")];
}
// Seviye savak eşiğini geçince su akar; ne kadar geçtiği yüksekliğin 1,5 kuvvetiyle artar
export function savakDebisi(a, h) {
  const kapali = a.kapali_kapak ? a.kapali_kapak / a.kapak_sayisi : 0, derinlik = Math.max(0, h + (a.kapak_m ?? 0));
  return (a.savak_katsayisi ?? 2) * a.savak_genisligi_m * (1 - kapali) * derinlik ** 1.5 + (a.dipsavak_m3s ?? 0);
}
function savakKarti(a) {
  const izin = Math.max(0, a.tepe_payi_m - a.hava_payi_m), enCok = savakDebisi(a, izin), kapakli = (a.kapak_m ?? 0) > 0, st = santral().santral, seviye = [...new Set([0, 0.25, 0.5, 1, 1.5, 2, 3, 4, 6].filter((h) => h < izin).concat(izin).map((h) => +h.toFixed(2)))], turbin = st.turbin_maks_m3s;
  const nokta = Array.from({ length: 41 }, (_, i) => [a.tepe_payi_m * i / 40, savakDebisi(a, a.tepe_payi_m * i / 40)]);
  return acilir("savak-karti", "Savak ne zaman çalışır, neden m³/s?", true,
    h("p", {}, h("b", {}, "Evet, savağı çalıştıran su seviyesidir. "), kapakli ? "Göl dolunca kapaklar açılır; kapaklar tam açıkken seviye yükseldikçe daha çok su geçer." : "Göl, savak eşiğine kadar dolunca fazlası kendiliğinden akar; seviye eşiğin altındayken savaktan su geçmez.", " Yükseklik metreyle, geçen su ise her saniye kaç metreküp olduğuyla (m³/s) söylenir. Kapasite bu yüzden m³/s'dir: göl en yüksek izinli seviyedeyken bir saniyede atılabilen su."),
    h("div", { class: "olculer" }, olcu("Savak kapasitesi", debiYaz(enCok), birimi("m³/s")), olcu("Bu, göl dolu seviyenin", sayi(izin, 1), "m üstündeyken"), olcu("Türbinlerin en çok debisi", debiYaz(turbin), birimi("m³/s")), olcu("Bir saatte atılan su", ...birimIkili(enCok * 0.0036, "hm³", enCok < 300 ? 2 : 1))),
    h("div", { class: "ikili" }, egri({ baslik: "Su yükseldikçe savaktan geçen", birim: "m³/s", xBirim: "m, dolu seviyenin üstü", xBasamak: 1, basamak: 0, seriler: [{ ad: "Savaktan geçen", renk: RENK.mavi, alan: true, noktalar: nokta }], dikey: [["izin verilen", izin]] }),
      h("div", { class: "tablo", id: "savak-tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Dolu seviyenin üstü, m", "Savaktan geçen m³/s"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, seviye.map((x) => h("tr", {}, h("td", {}, sayi(x, 2)), h("td", {}, debiYaz(savakDebisi(a, x))))))))),
    not(`Hesap: Q = C x genişlik x yükseklik^1,5 = ${sayi(a.savak_katsayisi ?? 2, 1)} x ${sayi(a.savak_genisligi_m, 1)} x yükseklik^1,5${kapakli ? "; yükseklik kapağın altındaki eşikten ölçülür" : ""}${a.dipsavak_m3s ? `, artı dipsavaktan ${debiYaz(a.dipsavak_m3s)} m³/s` : ""}.`),
    h("p", {}, `Üretim planında kullanılan sınır: ${st.savak_maks_m3s == null ? "yazılmadı, sınırsız sayılıyor" : `${debiYaz(st.savak_maks_m3s)} ${birimi("m³/s")}`}. `, (st.savak_maks_m3s == null || Math.abs(st.savak_maks_m3s - enCok) > 0.01 * enCok) && h("button", { onclick: () => { u.degistir(() => { st.savak_maks_m3s = r3(enCok); }); u.ciz(); u.bildir("Savak kapasitesi üretim planına yazıldı."); } }, "Bu kapasiteyi planda kullan")));
}
function sonuc(r, a) {
  const s = r.secili, asti = s.kalan_m <= 0, az = !asti && s.kalan_m < a.hava_payi_m, d = asti ? "kotu" : az ? "orta" : "iyi", ad = `${sayi(s.tekerrur)} yıllık`, f = r.frekans, kayitla = f && tesis().taskin_kaydi?.kullan !== false;
  const noktalar = (dizi) => r.saat.map((x, i) => [x, dizi[i]]), gen = s.genislik_m, aralik = (x) => { const i = f.tekerrur.indexOf(x); return `${debiYaz(f.alt_m3s[i])}-${debiYaz(f.ust_m3s[i])}`; };
  const yaz = gen !== null && gen > a.savak_genisligi_m && h("button", { class: "ana", onclick: () => { u.degistir(() => { a.savak_genisligi_m = Math.ceil(gen * 10) / 10; }); u.ciz(); } }, `Savağı ${sayi(Math.ceil(gen * 10) / 10, 1)} m yap`);
  return [kart(null, h("div", { class: "karar" }, h("div", { class: `damga ${d}`, "aria-hidden": "true" }, { iyi: "✓", orta: "!", kotu: "✕" }[d]), h("div", {}, h("h2", {}, asti ? "Su barajın üstünden aşar" : az ? "Su tepenin altında kalır, ama hava payı yetmez" : "Su tepenin altında kalır, hava payı yeterli"),
      h("p", { style: "margin:0" }, `${ad} taşkında göl dolu seviyenin ${s.yukselme_m < 0.005 ? "üstüne çıkmaz." : `${sayi(s.yukselme_m, 1)} m üstüne çıkar.`} ` + (asti ? `Baraj tepesi ${sayi(-s.kalan_m, 1)} m su altında kalır.` : `Baraj tepesine ${sayi(s.kalan_m, 1)} m kalır.`) + (gen === null ? " Savağı genişletmek yetmiyor, baraj tepesini yükseltin." : ` Yeterli en dar savak ${sayi(gen, 1)} m.`)), not("Yalnız su seviyesi hesaplanır. Gövdenin ve savağın yapısal güvenliği bu sonuca girmez."), yaz)),
    h("div", { class: "olculer" }, !kayitla && olcu("24 saatlik yağış", sayi(s.yagis_mm), "mm"), olcu("Göle gelen en çok", debiYaz(s.gelen_m3s), birimi("m³/s")), olcu("Göle gelen toplam", ...birimIkili(r.gelen_hm3, "hm³", r.gelen_hm3 < 10 ? 2 : 1)), kayitla && olcu("Gelenin %90 aralığı", aralik(s.tekerrur), birimi("m³/s")), olcu("Savaktan çıkan en çok", debiYaz(s.cikan_m3s), birimi("m³/s")), olcu("Gölün azalttığı", "%" + sayi(100 * (1 - s.cikan_m3s / s.gelen_m3s))), olcu("Savak kapasitesi", debiYaz(r.savak_kapasitesi_m3s), birimi("m³/s")), olcu("Suyun toplanma süresi", sayi(r.gecis_saat, 1), "saat"))),
    h("div", { class: "ikili" }, kart(null, egri({ baslik: `${ad} taşkın: gelen ve çıkan su`, birim: "m³/s", xBirim: "saat", xBasamak: 0, basamak: 0, seriler: [{ ad: "Göle gelen", renk: RENK.mavi, alan: true, noktalar: noktalar(r.gelen_m3s) }, { ad: "Çıkan", renk: RENK.turuncu, noktalar: noktalar(r.cikan_m3s) }], not: "İki tepe arasındaki fark, gölün taşkını geciktirip küçültmesidir." })),
      kart(null, egri({ baslik: "Gölün dolu seviyeye göre yeri", birim: "m", xBirim: "saat", xBasamak: 0, basamak: 2, seriler: [{ ad: "Seviye", renk: RENK.mavi, noktalar: noktalar(r.yukselme_m) }], yatay: [["baraj tepesi", a.tepe_payi_m], ...(a.hava_payi_m > 0.12 * Math.max(a.tepe_payi_m, s.yukselme_m) ? [["izin verilen", a.tepe_payi_m - a.hava_payi_m]] : [])] }))),
    frekansKarti(r),
    kart("Bütün taşkınlar", h("div", { class: "tablo" }, h("table", { id: "taskinlar" }, h("thead", {}, h("tr", {}, ["Taşkın", "Yağış mm", "Yağıştan m³/s", ...(f ? ["Kayıttan m³/s", "%90 aralık m³/s"] : []), "Çıkan m³/s", "Yükselme m", "Tepeye kalan m", "Gereken savak m"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, r.ozet.map((x) => h("tr", { class: x.tekerrur === s.tekerrur ? "secili" : null }, [`${sayi(x.tekerrur)} yıllık`, sayi(x.yagis_mm), debiYaz(x.yagistan_m3s), ...(f ? [debiYaz(x.kayittan_m3s), aralik(x.tekerrur)] : []), debiYaz(x.cikan_m3s), sayi(x.yukselme_m, 2), x.kalan_m <= 0 ? "aşar" : sayi(x.kalan_m, 2), x.genislik_m === null ? "yetmez" : sayi(x.genislik_m, 1)].map((y) => h("td", {}, y))))))),
      f && not(`Çıkan su ve yükselme ${kayitla ? "kayıttan" : "yağıştan"} bulunan taşkınla hesaplandı. İki yöntem birbirinden çok ayrılıyorsa büyük olanı da deneyin.`))];
}

// ---- Gölün çamurla dolması ----
function dolmaKarti() {
  const hv = yagisAlani(), t = tesis(), s = santral(), metin = h("div", {}), grafik = h("div", {});
  const el = kart("Göl kaç yılda çamurla dolar?", h("div", { class: "ikili" }, h("div", {}, alan(hv, "sediment_t_km2_yil", { ad: "Derenin getirdiği çamur", birim: "t/km²/yıl", alt: 0, ust: 20000, ipucu: "Türkiye'de ölçülen havzalar 12 ile 609 arasındadır; 170 bunların kaba ortalamasıdır. Dağlık ve çıplak arazide daha çoktur." }), metin), grafik));
  u.istek("dolma", { maks_hm3: s.rezervuar.maks_hm3, ortalama_akis_m3s: ort(t.akis_m3s), sediment_t_km2_yil: hv.sediment_t_km2_yil, alan_km2: hv.alan_km2 }).then((r) => { metin.replaceChildren(
    h("p", {}, (r.yari_yil === null ? "Göl 200 yıl sonra bile hacminin yarısından fazlasını korur." : `Göl hacminin yarısını yaklaşık ${sayi(r.yari_yil)} yılda kaybeder.`) + ` Gelen çamurun %${sayi(100 * r.tutma)} kadarı gölde kalır; ilk yıl kaybı hacmin %${sayi(100 * r.yillik_kayip_orani, 2)} kadarıdır.`));
    grafik.replaceChildren(egri({ baslik: "Göl hacmi", birim: "hm³", xBirim: "yıl", xBasamak: 0, basamak: 2, seriler: [{ ad: "Hacim", renk: RENK.mavi, alan: true, noktalar: r.hacim_hm3.map((v, i) => [i, v]) }] })); }, (e) => metin.replaceChildren(bilgi(e.message)));
  return el;
}

// ---- Kurak yıl ve NPV riski (Fizibilite ekranında) ----
const riskler = new Map();
export function riskKarti() {
  const t = tesis(), sapma = { akis: t.olculmus ? 0.1 : 0.25, fiyat: 0.15, yatirim: 0.2 };
  const girdi = () => ({ ...hesapGirdisi(), yil_katlari: tesis().gecmis?.katlar ?? null, yillar: tesis().gecmis?.yillar ?? null, belirsizlik: sapma });
  const r = riskler.get(u.projeNo() + JSON.stringify(girdi()));
  const hesapla = u.dene(async () => {
    if (calisiyor) return;
    calisiyor = true; u.ciz();
    try {
      let neden = null;
      if (!t.gecmis && konum()) await gecmisAl().catch((e) => { neden = e.message; });
      u.bildir("5.000 olasılık deneniyor");
      const g = girdi();
      riskler.set(u.projeNo() + JSON.stringify(g), await u.istek("risk", g));
      u.bildir(neden ? `Geçmiş yağış alınamadı, varsayımla hesaplandı. ${neden}` : "Risk hesabı hazır.", !!neden);
    } finally { calisiyor = false; if (u.gorunum() === "fizibilite") u.ciz(); }
  });
  const dugme = h("button", { class: r ? null : "ana", disabled: calisiyor, onclick: hesapla }, calisiyor ? "Hesaplanıyor…" : r ? "Yeniden hesapla" : "Kurak yılları ve riski hesapla");
  if (!r) return kart("Şans kötü giderse ne olur?", h("p", {}, "Geçmiş yılların yağışıyla kurak ve sulu yıllar ayrı ayrı hesaplanır. Sonra akış, fiyat ve maliyet 5.000 kez rastgele değiştirilip zarar olasılığı bulunur."), dugme);
  const yillar = r.yillar ?? r.kat.map((_, i) => `${i + 1}.`), orta = r.npv_sinir_tl.slice(1).map((b, i) => (b + r.npv_sinir_tl[i]) / 2 / MN);
  return kart("Şans kötü giderse ne olur?", h("div", { class: "olculer" }, olcu("Zarar olasılığı", "%" + sayi(100 * r.zarar_olasiligi)), olcu("NPV, orta durum", ...birimIkili(r.npv_p50_tl / MN, "milyon TL")), olcu("NPV, kötü durum (P90)", ...birimIkili(r.npv_p90_tl / MN, "milyon TL")), olcu("Üretim, orta yıl (P50)", sayi(r.enerji_p50_mwh / 1000, 1), "GWh"), olcu("Üretim, kurak yıl (P90)", sayi(r.enerji_p90_mwh / 1000, 1), "GWh")),
    r.varsayim && bilgi("Geçmiş yağış yok. Yıldan yıla değişim %25 varsayıldı. Haritadan yer seçilirse NASA kayıtları kullanılır."),
    h("div", { class: "ikili" }, h("div", {}, cubuk({ baslik: r.yillar ? "Her yılın yağışıyla üretim" : "Kuraktan suluya örnek yıllar", birim: "GWh", basamak: 1, etiketler: yillar, seriler: [{ ad: "Üretim", renk: RENK.mavi, veri: r.enerji_mwh.map((x) => x / 1000) }], cizgi: ["P90", r.enerji_p90_mwh / 1000], not: "Yılların onda dokuzunda üretim P90 çizgisinin üstündedir." })),
      h("div", {}, cubuk({ baslik: "NPV olasılıkları", birim: "%", basamak: 1, etiketler: orta.map((x) => sayi(x)), seriler: [{ ad: "Olasılık", renk: RENK.mavi, renklerim: orta.map((x) => x < 0 ? KIRMIZI : RENK.mavi), veri: r.npv_pay.map((x) => 100 * x) }], not: "Alt eksen: NPV, milyon TL. Kırmızı zarar, mavi kâr." }))),
    not(`Kabuller: akış tahmini %${sayi(100 * r.belirsizlik.akis)}, fiyat %${sayi(100 * r.belirsizlik.fiyat)}, yatırım %${sayi(100 * r.belirsizlik.yatirim)} sapabilir. Her yıl kendi içinde planlanır; çok yıllık su biriktirme hesaba katılmaz.`), dugme);
}
