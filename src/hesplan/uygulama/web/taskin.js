// Taşkın denemesi ekranı, kurak yıl riski kartı ve gölün çamurla dolması. Kurallar: docs/kararlar/0011-piyasa-fikirleri.md
import { baslik, bilgi, debiYaz, golEgrisi, hesapGirdisi, kart, not, olcu, secim, tesis } from "./ekranlar.js";
import { cubuk, egri, h, RENK, sayi } from "./grafik.js";
import { birimIkili, birimi, basligi } from "./olcu.js";

const MN = 1e6, KIRMIZI = "#b3261e", ort = (d) => d.reduce((a, b) => a + b, 0) / d.length, r3 = (x) => +x.toPrecision(3);
const ORTU = [[60, "Orman"], [70, "Çayır ve mera"], [78, "Tarla"], [86, "Kayalık, az bitkili dağ"], [92, "Kasaba, geçirimsiz zemin"]];
const TEKERRUR = [[100, "100 yıllık"], [500, "500 yıllık"], [1000, "1.000 yıllık"], [10000, "10.000 yıllık"]];
let u, calisiyor = false;
export const bagla = (uygulama) => { u = uygulama; };
const santral = () => u.proje().santraller[u.secili()];
const haritaBaraji = () => u.proje().harita?.barajlar.find((x) => x.ad === santral().ad);
const konum = () => { const t = tesis(), d = haritaBaraji(); return t.konum ?? (d ? { enlem: d.enlem, boylam: d.boylam } : null); };
const alan = (o, k, ek) => u.sayiAlani({ ...ek, deger: o[k], yaz: (x) => { if (x === null) delete o[k]; else o[k] = x; setTimeout(u.ciz, 0); } });

export function yagisAlani() {
  const t = tesis(), d = haritaBaraji();
  // Harita yoksa yılda 300 mm akış kabulüyle kaba alan
  return (t.havza ??= { alan_km2: r3(d?.alan_km2 ?? Math.max(0.1, ort(t.akis_m3s) * 31.536 / 0.3)), varsayim: !d, sediment_t_km2_yil: 170 });
}
function ayar() {
  const t = tesis(), A = yagisAlani().alan_km2;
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

export function taskinGirdisi() {
  const t = tesis(), hv = yagisAlani();
  return { ...ayar(), alan_km2: hv.alan_km2, taban_m3s: Math.max(...t.akis_m3s), gol_egrisi: golEgrisi(), dolu_hm3: santral().rezervuar.maks_hm3, yillik_yagis_mm: t.gecmis?.en_yagisli_gun_mm ?? null };
}
export function taskinEkrani() {
  const t = tesis(), hv = yagisAlani(), a = ayar(), yer = h("div", {}), yillar = t.gecmis?.yillar;
  const girdi = taskinGirdisi();
  u.istek("taskin", girdi).then((r) => yer.replaceChildren(...sonuc(r, a)), (e) => yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message)));
  return [baslik("taskin", "Taşkın denemesi", h("button", { onclick: u.dene(async () => { await gecmisAl(); await u.ciz(); u.bildir("Geçmiş yağış alındı."); }) }, yillar ? "Yağışı yenile" : "Geçmiş yağışı getir")),
    h("p", {}, "Göl ağzına kadar doluyken çok büyük bir yağmur gelirse baraj dayanır mı? Türbinler durmuş sayılır, su yalnız savaktan çıkar."), yer,
    h("div", { class: "izgara" },
      kart("Yağmur", yillar ? not(`NASA POWER günlük kayıtları, ${yillar[0]}-${yillar.at(-1)}. En yağışlı gün ${sayi(Math.max(...t.gecmis.en_yagisli_gun_mm))} mm.`) : alan(a, "yagis_100_mm", { ad: "100 yıllık 24 saatlik yağış", birim: "mm", alt: 1, ust: 1000 }), !yillar && not("Başlangıç değeri varsayımdır. Yer seçiliyse yukarıdaki düğme gerçek kayıtları getirir."),
        yillar && alan(a, "yagis_carpani", { ad: "Yağış çarpanı", birim: "kat", alt: 0.5, ust: 5, ipucu: "NASA hücresi yaklaşık 50 km'dir ve şiddetli yağmuru olduğundan az gösterir. 1,5 varsayımdır; yağış istasyonu varsa ona göre değiştirin." }),
        secim("Hangi taşkın?", a.tekerrur, TEKERRUR, (v) => { a.tekerrur = v; })),
      kart("Yağış alanı", alan(hv, "alan_km2", { ad: "Yağış alanı", birim: "km²", alt: 0.01 }), hv.varsayim && not("Alan, akıştan kabaca bulundu. Haritadan yer seçilirse gerçek alan gelir."), alan(a, "boy_km", { ad: "En uzun dere boyu", birim: "km", alt: 0.05 }), alan(a, "egim", { ad: "Derenin ortalama eğimi", birim: "%", carpan: 0.01, alt: 0.01, ust: 100 }),
        secim("Arazi örtüsü", ORTU.some(([c]) => c === a.cn) ? a.cn : null, [...(ORTU.some(([c]) => c === a.cn) ? [] : [[null, "Elle yazıldı"]]), ...ORTU], (v) => { if (v) a.cn = v; }), alan(a, "cn", { ad: "Eğri numarası (CN)", birim: "", alt: 30, ust: 100, ipucu: "Yağmurun ne kadarının akışa geçtiğini belirler. 100: hiç emilmez." })),
      kart("Savak ve baraj tepesi", alan(a, "savak_genisligi_m", { ad: "Savak genişliği", birim: "m", alt: 0.5, ust: 2000 }), alan(a, "tepe_payi_m", { ad: "Dolu göl ile baraj tepesi arası", birim: "m", alt: 0.1, ust: 50 }), alan(a, "hava_payi_m", { ad: "En az hava payı", birim: "m", alt: 0, ust: 50 }), not("Kapaksız serbest savak kabul edilir. Dalga ve rüzgâr için hava payı bırakılır."))),
    dolmaKarti(),
    not("Bu bir ön hesaptır. Projede hangi taşkının esas alınacağını DSİ belirler; taşkın debisi istasyon kayıtlarıyla hesaplanır. Yağış alanı 1.000 km²'yi geçince yöntem taşkını olduğundan büyük gösterebilir.")];
}
function sonuc(r, a) {
  const s = r.secili, asti = s.kalan_m <= 0, az = !asti && s.kalan_m < a.hava_payi_m, d = asti ? "kotu" : az ? "orta" : "iyi", ad = `${sayi(s.tekerrur)} yıllık`;
  const noktalar = (dizi) => r.saat.map((x, i) => [x, dizi[i]]), gen = s.genislik_m;
  const yaz = gen !== null && gen > a.savak_genisligi_m && h("button", { class: "ana", onclick: () => { u.degistir(() => { a.savak_genisligi_m = Math.ceil(gen * 10) / 10; }); u.ciz(); } }, `Savağı ${sayi(Math.ceil(gen * 10) / 10, 1)} m yap`);
  return [kart(null, h("div", { class: "karar" }, h("div", { class: `damga ${d}`, "aria-hidden": "true" }, { iyi: "✓", orta: "!", kotu: "✕" }[d]), h("div", {}, h("h2", {}, asti ? "Su barajın üstünden aşar" : az ? "Dayanır, ama hava payı yetmez" : "Baraj bu taşkına dayanır"),
      h("p", { style: "margin:0" }, `${ad} taşkında göl ${sayi(s.yukselme_m, 1)} m yükselir. ` + (asti ? `Baraj tepesi ${sayi(-s.kalan_m, 1)} m su altında kalır.` : `Baraj tepesine ${sayi(s.kalan_m, 1)} m kalır.`) + (gen === null ? " Savağı genişletmek yetmiyor, baraj tepesini yükseltin." : ` Yeterli en dar savak ${sayi(gen, 1)} m.`)), yaz)),
    h("div", { class: "olculer" }, olcu("24 saatlik yağış", sayi(s.yagis_mm), "mm"), olcu("Göle gelen en çok", debiYaz(s.gelen_m3s), birimi("m³/s")), olcu("Savaktan çıkan en çok", debiYaz(s.cikan_m3s), birimi("m³/s")), olcu("Gölün azalttığı", "%" + sayi(100 * (1 - s.cikan_m3s / s.gelen_m3s))), olcu("Suyun toplanma süresi", sayi(r.gecis_saat, 1), "saat"))),
    h("div", { class: "ikili" }, kart(null, egri({ baslik: `${ad} taşkın: gelen ve çıkan su`, birim: "m³/s", xBirim: "saat", xBasamak: 0, basamak: 0, seriler: [{ ad: "Göle gelen", renk: RENK.mavi, alan: true, noktalar: noktalar(r.gelen_m3s) }, { ad: "Savaktan çıkan", renk: RENK.turuncu, noktalar: noktalar(r.cikan_m3s) }], not: "İki tepe arasındaki fark, gölün taşkını geciktirip küçültmesidir." })),
      kart(null, egri({ baslik: "Gölün dolu seviyeden yükselmesi", birim: "m", xBirim: "saat", xBasamak: 0, basamak: 2, seriler: [{ ad: "Yükselme", renk: RENK.mavi, noktalar: noktalar(r.yukselme_m) }], yatay: [["baraj tepesi", a.tepe_payi_m], ...(a.hava_payi_m > 0.12 * Math.max(a.tepe_payi_m, s.yukselme_m) ? [["izin verilen", a.tepe_payi_m - a.hava_payi_m]] : [])] }))),
    kart("Bütün taşkınlar", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Taşkın", "Yağış mm", "Gelen m³/s", "Çıkan m³/s", "Yükselme m", "Tepeye kalan m", "Gereken savak m"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, r.ozet.map((x) => h("tr", {}, [`${sayi(x.tekerrur)} yıllık`, sayi(x.yagis_mm), debiYaz(x.gelen_m3s), debiYaz(x.cikan_m3s), sayi(x.yukselme_m, 2), x.kalan_m <= 0 ? "aşar" : sayi(x.kalan_m, 2), x.genislik_m === null ? "yetmez" : sayi(x.genislik_m, 1)].map((y) => h("td", {}, y))))))))];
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
