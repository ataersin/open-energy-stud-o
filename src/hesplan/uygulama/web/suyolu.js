// Su yolu ekranı: borudaki akış, kayıplar ve su darbesi. Kurallar: docs/kararlar/0012-su-yolu.md
import { egri, h, paylar, RENK, sayi } from "./grafik.js";
import { baslik, bilgi, boruOner, boruSecenekleri, boruYaz, guc, hesapGirdisi, kart, kesitVerisi, not, olcu, ortaSeviye, secim, sinirNotu, tesis } from "./ekranlar.js";
import { kesit } from "./kesit.js";
import { yolKesiti } from "./teknikcizim.js";
import { dalgaCizimi } from "./denge.js";
import { basligi, birimli, olcuDeger } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const santral = () => u.proje().santraller[u.secili()];
const boruBilgisi = () => (tesis().boru ??= {});
const AGIZ = { keskin: "Keskin köşeli", yuvarlak: "Yuvarlatılmış" };

function yerelYaz() {  // ağız, dirsek ve vana seçiminden toplam K
  const y = u.acilis().yerel_kayip, b = boruBilgisi();
  santral().santral.makine.yerel_kayip_k = +(y.giris[1][b.agiz ?? "keskin"] + (b.dirsek ?? 2) * y.dirsek[1] + (b.vana ?? 1) * y.vana[1]).toPrecision(6);
}
function boruKarti() {
  const t = santral().santral, m = t.makine, captan = m.boru_capi_m != null, b = boruBilgisi(), ciz = () => setTimeout(u.ciz, 0);
  const alan = (o, k, ek, sonra) => u.sayiAlani({ alt: 0, ...ek, deger: o[k] ?? ek.varsayilan, yaz: (x) => { if (x === null) delete o[k]; else o[k] = x; sonra?.(); ciz(); } });
  const yol = secim("Boru kaybı", captan ? "cap" : "elle", [["elle", "Kaybı kendim yazarım"], ["cap", "Çap ve boydan hesapla"]], (v) => {
    if (v === "cap") { delete m.boru_kaybi_m; Object.assign(m, { boru_capi_m: +Math.sqrt(t.turbin_maks_m3s / Math.PI).toFixed(1) || 0.5, boru_boyu_m: 200 }); yerelYaz(); } else for (const k of ["boru_capi_m", "boru_boyu_m", "boru_puruzlulugu_mm", "yerel_kayip_k", "su_sicakligi_c"]) delete m[k];
  });
  if (!captan) return kart("Cebri boru", yol, alan(m, "boru_kaybi_m", { ad: "Tam debide kayıp", birim: "m", bos: true }), not("Kayıp debinin karesiyle azalır. Türbülans ve su darbesi hesabı için çap ve boydan hesaplamayı seçin."));
  const malzeme = u.acilis().boru_malzemeleri, puruz = m.boru_puruzlulugu_mm ?? 0.1;
  return kart("Cebri boru", yol, alan(m, "boru_adedi", { ad: "Yan yana boru", birim: "adet", alt: 1, ust: 12, tam: true, varsayilan: 1 }), alan(m, "boru_capi_m", { ad: "Boru çapı", birim: "m", alt: 0.1, ust: 20 }), alan(m, "boru_boyu_m", { ad: "Boru boyu", birim: "m", alt: 1 }),
    secim("Borunun önündeki tünel", m.isale_boyu_m ? "var" : "yok", [["yok", "Yok, bütün yol çelik boru"], ["var", "Var"]], (v) => {
      if (v === "yok") { m.boru_boyu_m += m.isale_boyu_m; delete m.isale_boyu_m; delete m.isale_capi_m; } else { const boru = Math.max(1, Math.round(Math.min(m.boru_boyu_m / 2, 2.5 * t.net_dusu_m))); m.isale_boyu_m = m.boru_boyu_m - boru; m.isale_capi_m = +Math.max(2.2, Math.sqrt(4 * t.turbin_maks_m3s / Math.PI / 2.5)).toFixed(1); m.boru_boyu_m = boru; }
    }), m.isale_boyu_m && [alan(m, "isale_boyu_m", { ad: "Tünel boyu", birim: "m", alt: 1 }), alan(m, "isale_capi_m", { ad: "Tünel iç çapı", birim: "m", alt: 1, ust: 20 }), not("Beton kaplı basınçlı tünel. Dik boruya geçtiği yere denge bacası gerekebilir; Denge bacası ekranında bakın.")],
    secim("Boru malzemesi", puruz, [...malzeme.map(([ad, mm]) => [mm, ad]), ...(malzeme.some(([, mm]) => mm === puruz) ? [] : [[puruz, "Kendi değerim"]])], (v) => { m.boru_puruzlulugu_mm = v; }),
    alan(m, "boru_puruzlulugu_mm", { ad: "Pürüzlülük", birim: "mm", alt: 0.001, ust: 50, varsayilan: 0.1 }),
    secim("Boru ağzı", b.agiz ?? "keskin", Object.entries(AGIZ), (v) => { b.agiz = v; yerelYaz(); }),
    alan(b, "dirsek", { ad: "Dirsek", birim: "adet", ust: 50, tam: true, varsayilan: 2 }, yerelYaz), alan(b, "vana", { ad: "Vana", birim: "adet", ust: 10, tam: true, varsayilan: 1 }, yerelYaz),
    alan(m, "yerel_kayip_k", { ad: "Toplam yerel kayıp katsayısı K", birim: "", ust: 100, varsayilan: 0 }), alan(m, "su_sicakligi_c", { ad: "Su sıcaklığı", birim: "°C", ust: 40, varsayilan: 15 }),
    m.yerel_kayip_k == null && bilgi("Bu modelde ağız, dirsek ve vana kaybı henüz sayılmıyor. Birini seçin veya K değerini yazın."));
}
// Ekonomik çap seçenekleri: boru sayısı ve tünel. Kurallar: docs/kararlar/0061-proje-kurma-ve-boru.md
const oneriler = new Map(), SINIR = { hiz: "Çapı hız sınırı (7 m/s) belirledi.", kayip: "Çapı kayıp sınırı (düşünün %10'u) belirledi; en ucuz çap bundan dardır." };
let ariyor = false;
function oneriKarti() {
  const i = u.secili(), g = JSON.stringify([u.projeNo(), hesapGirdisi(i)]), r = oneriler.get(g), m = santral().santral.makine;
  const ara = u.dene(async () => { if (ariyor) return; ariyor = true; try { const x = await boruSecenekleri(i); if (oneriler.size > 20) oneriler.clear(); oneriler.set(g, x); } finally { ariyor = false; } u.ciz(); });
  const ust = "Boruya ve tünele yılda düşen gider ile yılda kaybolan elektriğin değeri toplanır; toplamı en küçük yapan çap aranır.";
  if (!r) return kart("Ekonomik boru", h("p", {}, ust), h("button", { class: "ana", id: "boru-ara", onclick: ara }, "Boru seçeneklerini hesapla"));
  const yaz = (x) => { u.degistir(() => boruYaz(i, x, r)); u.ciz(); }, simdi = (x) => m && m.boru_capi_m === x.cap_m && (m.boru_adedi ?? 1) === x.boru_adedi && (m.isale_boyu_m ?? null) === x.tunel_boyu_m, e = r.secilen;
  return kart("Ekonomik boru", h("p", { id: "boru-oneri" }, h("b", {}, `Öneri: ${e.boru_adedi > 1 ? `${e.boru_adedi} boru, her biri ` : ""}${sayi(e.cap_m, 2)} m çap${e.tunel_boyu_m ? `, önünde ${sayi(e.tunel_boyu_m)} m tünel` : ""}. `), `Çelik fiyatı ve elektrik fiyatı değişirse uygun çap ${sayi(e.aralik_m[0], 2)} ile ${sayi(e.aralik_m[1], 2)} m arasında oynar. ${SINIR[e.sinir] ?? ""}`),
    h("div", { class: "tablo" }, h("table", { id: "boru-secenek" }, h("thead", {}, h("tr", {}, ["Boru", "Çap m", "Aralık m", "Tünel m", "Hız m/s", "Kayıp %", "Yatırım mn TL", "Yıllık gider mn TL", ""].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, r.secenekler.map((x) => h("tr", { class: x.boru_adedi === e.boru_adedi && x.tunel_boyu_m === e.tunel_boyu_m ? "secili" : null }, [sayi(x.boru_adedi), sayi(x.cap_m, 2), `${sayi(x.aralik_m[0], 2)} - ${sayi(x.aralik_m[1], 2)}`, x.tunel_boyu_m ? `${sayi(x.tunel_boyu_m)}, çap ${sayi(x.tunel_capi_m, 1)}` : "yok", sayi(x.hiz_m_s, 1), sayi(100 * x.kayip_orani, 1), olcuDeger(x.yatirim_tl / 1e6, "mn TL"), olcuDeger(x.yillik_tl / 1e6, "mn TL", 1), simdi(x) ? "kullanılıyor" : h("button", { onclick: () => yaz(x) }, "Kullan")].map((y) => h("td", {}, y))))))),
    not(`${ust} Ortalama fiyat ${birimli(r.ortalama_fiyat_tl_mwh, "TL/MWh")} (${r.fiyat_kaynagi}); gerçekleşme payı, vergi ve küçülen türbinin maliyeti hesaba katılır. Yıllık planda santral ${sayi(r.calisma_saati)} saat, ortalama ${birimli(r.ortalama_debi_m3s, "m³/s", 1)} ile çalışır; çelik ${sayi(r.celik_usd_kg, 1)} USD/kg, tünel ${sayi(r.tunel_usd_m3)} USD/m³ alındı. Karşılaştırma: kaybı düşünün %4'ünde tutan ESHA kuralı, tek boruda ${sayi(r.esha_cap_m, 2)} m verir. Çapı 5 m'yi geçen boru sahada zor yapıldığı için varsa daha dar seçenek öne alınır.`),
    !m?.boru_boyu_m && bilgi(`Boru boyu yazılmadığı için baraj yüksekliği ve düşüden ${sayi(e.boru_boyu_m + (e.tunel_boyu_m ?? 0))} m kabul edildi. Gerçek boyu yazıp yeniden hesaplayın.`),
    sinirNotu("Bu bir ön taramadır. Taşıma, dış basınç, ankraj ve tünel zemini ayrıca incelenir."));
}
const bin = (x) => x >= 1e6 ? `${sayi(x / 1e6, 1)} milyon` : sayi(x);
const ACIKLAMA = { türbülanslı: "Su girdaplarla karışarak akar. Kaybı hem hız hem boru yüzeyinin pürüzü belirler.", geçiş: "Akış düzenli ile girdaplı arasındadır; kayıp hesabı burada belirsizdir.", laminer: "Su katman katman düzgün akar. HES borusunda beklenmez; debi ve çapı kontrol edin." };

function akisKartlari(r, m, t) {
  const q = t.turbin_maks_m3s / (m.boru_adedi ?? 1), e = r.kayip_egrisi;
  return [
    kart(null, egri({ baslik: m.boru_adedi > 1 ? "Bir borunun debisine göre düşü kaybı" : "Debiye göre düşü kaybı", birim: "m", xBirim: "m³/s", basamak: 2, seriler: [{ ad: "Toplam", renk: RENK.turuncu, alan: true, noktalar: e.map(([x, a, b]) => [x, a + b]) }, { ad: "Yalnız sürtünme", renk: RENK.mavi, noktalar: e.map(([x, a]) => [x, a]) }], dikey: [[m.boru_adedi > 1 ? "tam debi" : "türbin debisi", q]], not: `Kayıp yaklaşık debinin karesiyle artar: yarım debide ${sayi(ara(e, q / 2), 2)} m, tam debide ${sayi(r.kayip_m, 2)} m.` })),
    kart(null, egri({ baslik: "Sürtünme katsayısı (Moody eğrisi)", birim: "f", xBirim: "Reynolds sayısı", basamak: 4, xBasamak: 0, logX: true, seriler: [{ ad: "Bu boru", renk: RENK.mavi, noktalar: r.moody.map((n) => [n[0], n[1]]) }, { ad: "Pürüzsüz boru", renk: RENK.soluk, noktalar: r.moody.map((n) => [n[0], n[2]]) }], isaret: [["tam debi", r.reynolds, r.f, RENK.turuncu]], not: "Sağda eğri düzleşir: pürüz baskındır. 2.300 altı düzenli, 4.000 üstü türbülanslı akıştır." })),
  ];
}
const ara = (e, x) => { const i = e.findIndex((n) => n[0] >= x), [a, b] = [e[i - 1] ?? e[i], e[i]], k = b[0] > a[0] ? (x - a[0]) / (b[0] - a[0]) : 0, t = (n) => n[1] + n[2]; return t(a) + k * (t(b) - t(a)); };

function darbeKarti(r, brut) {
  const b = boruBilgisi(), d = r.darbe, oran = d.yukselme_orani, kapanma = b.kapanma_s ?? 6, enAz = r.en_az_kapanma_s, x = d.konum_m;
  const alan = (k, ek) => u.sayiAlani({ alt: 0, ...ek, deger: b[k] ?? ek.varsayilan, yaz: (v) => { if (v === null) delete b[k]; else b[k] = v; setTimeout(u.ciz, 0); } });
  const kopma = d.en_dusuk_basinc_m < -7, iyi = oran <= 0.3 && !kopma, basinc = (dizi) => dizi.map((v) => Math.max(-10, v));
  return [h("section", { class: "kart" }, h("h2", {}, "Türbin aniden kapanırsa: su darbesi"), dalgaCizimi(d, brut, kapanma),
    h("p", { class: iyi ? "bilgi iyi" : "bilgi" }, iyi ? `Vana ${sayi(kapanma, 1)} saniyede kapanınca basınç %${sayi(100 * oran)} yükselir. Boru hesabındaki %30 payın içinde.`
      : (oran > 0.3 ? `Vana ${sayi(kapanma, 1)} saniyede kapanınca basınç %${sayi(100 * oran)} yükselir; boru %30 için hesaplandı. ` : "") + (kopma ? "Boruda vakum oluşur, su kolonu kopup boruyu ezebilir. " : "") + (enAz === null ? "Kapanmayı uzatmak yetmiyor: denge bacası gerekir." : oran > 0.3 ? `En az ${sayi(enAz, 1)} saniyede kapatın, boruyu kalınlaştırın veya denge bacası ekleyin.` : "")),
    h("div", { class: "izgara", style: "margin-top:4px" }, h("div", {}, alan("kapanma_s", { ad: "Vananın kapanma süresi", birim: "s", ust: 600, varsayilan: 6 }), alan("kalinlik_mm", { ad: "Boru et kalınlığı", birim: "mm", alt: 1, ust: 500, bos: true, varsayilan: +r.kalinlik_mm.toPrecision(3), ipucu: "Boş bırakılırsa basınca göre hesaplanır." }), alan("agiz_derinligi_m", { ad: "Boru ağzının su altındaki derinliği", birim: "m", ust: 300, varsayilan: 5 })),
      h("div", { class: "olculer", style: "margin-top:0" }, olcu("Basınç dalgası", sayi(r.dalga_hizi_m_s), "m/s"), olcu("Dalganın gidip gelmesi", sayi(r.gidis_donus_s, 2), "s"), olcu("Ani kapanmada artış", sayi(r.joukowsky_m), "m su"), olcu("Suyun hızlanma süresi", sayi(r.hizlanma_s, 1), "s"))),
    r.hizlanma_s > 3 && bilgi(`Borudaki suyu hızlandırmak ${sayi(r.hizlanma_s, 1)} saniye sürüyor. 3 saniyenin üstünde güç ayarı zorlaşır; genellikle denge bacası düşünülür.`), h("button", { onclick: () => u.git("denge") }, "Denge bacasını dene")),
    h("div", { class: "ikili" },
      kart(null, egri({ baslik: "Vananın önündeki basınç", birim: "m su", xBirim: "s", basamak: 0, xBasamak: 1, sifirdan: false, seriler: [{ ad: "Basınç", renk: RENK.turuncu, noktalar: d.saat_s.map((s, i) => [s, d.vana_m[i]]) }], yatay: [["durgun su", brut]], dikey: [["vana kapandı", kapanma]] })),
      kart(null, egri({ baslik: "Boru boyunca en yüksek ve en düşük basınç", birim: "m su", xBirim: "m, borunun ağzından", basamak: 0, xBasamak: 0, seriler: [{ ad: "En yüksek", renk: RENK.turuncu, noktalar: x.map((v, i) => [v, d.en_cok_m[i] - d.boru_kotu_m[i]]) }, { ad: "En düşük", renk: RENK.mavi, noktalar: basinc(x.map((_, i) => d.en_az_m[i] - d.boru_kotu_m[i])).map((v, i) => [x[i], v]) }], yatay: [["hava basıncı", 0]], not: "Borunun içindeki basınç, kotundan ölçülür. Sıfırın altı vakumdur; -10 m'de su buharlaşır, çizgi orada kesilir." })))];
}
// Göl orta seviyedeyken, tam debide. Düşü modelde bu seviyeden ölçülür
function boyKesiti(r, m) {
  const t = tesis(), i = u.secili();
  return yolKesiti({ ...kesitVerisi(), seviye_m: ortaSeviye(i), tepe_payi_m: t.taskin?.tepe_payi_m, dere_kotu_m: t.baraj.dere_kotu_m, surtunme_m: r.surtunme_m, yerel_m: r.yerel_m, hiz_m_s: r.hiz_m_s, tunel_boyu_m: m.isale_boyu_m, tunel_capi_m: m.isale_capi_m, tunel_kaybi_m: r.tunel_kaybi_m, tunel_hiz_m_s: m.isale_capi_m ? santral().santral.turbin_maks_m3s / (Math.PI * m.isale_capi_m ** 2 / 4) : null, adet: m.boru_adedi ?? 1 });
}
export function suyoluEkrani() {
  const s = santral(), t = s.santral, m = t.makine, yer = h("div", {}), ozet = h("div", {}), resim = h("div", {}, kesit(kesitVerisi()).el), hazir = m?.boru_capi_m && m.boru_boyu_m;
  if (hazir) (async () => {
    const g = hesapGirdisi(), b = boruBilgisi(), adet = m.boru_adedi ?? 1;
    try {
      const [r, e, b2] = await Promise.all([u.istek("su_yolu", { ...g, darbe: { kapanma_s: b.kapanma_s, kalinlik_mm: b.kalinlik_mm, agiz_derinligi_m: b.agiz_derinligi_m } }), u.istek("boru_egrisi", g), u.istek("makine", { santral: t })]);
      const brutGuc = 9.81 * t.turbin_maks_m3s * t.net_dusu_m / 1000, oran = (r.kayip_m + r.tunel_kaybi_m) / t.net_dusu_m, iletim = t.iletim_kaybi_orani ?? 0, boruSonrasi = brutGuc * (1 - oran), makine = boruSonrasi - b2.guc_mw / (1 - iletim);
      resim.replaceChildren(boyKesiti(r, m), not(`Boyutlar ölçülüdür; santral binası simgedir. Göl orta seviyede, türbin tam debide.${tesis().baraj.dere_kotu_m == null ? " Kotlar dere yatağından ölçülür." : ""}${tesis().baraj.tip === "beton" ? "" : " Dolgu barajda boru gövdenin yanından geçer; burada aynı düzleme çizildi."}`));
      ozet.replaceChildren(h("div", { class: "olculer" }, adet > 1 && olcu("Boru", sayi(adet), "adet"), olcu("Su hızı", sayi(r.hiz_m_s, 1), "m/s"), olcu("Akış", r.rejim), olcu("Reynolds sayısı", bin(r.reynolds)), olcu("Sürtünme kaybı", sayi(r.surtunme_m, 2), "m"), olcu("Yerel kayıp", sayi(r.yerel_m, 2), "m"), r.tunel_kaybi_m > 0 && olcu("Tünel kaybı", sayi(r.tunel_kaybi_m, 2), "m"), olcu("Düşünün kaybı", "%" + sayi(100 * oran, 1))),
        ...[(r.rejim === "türbülanslı" ? not : bilgi)(ACIKLAMA[r.rejim]), r.hiz_m_s > 7 && bilgi("Hız 7 m/s üstünde: aşınma ve su darbesi artar, çapı büyütün.")].filter(Boolean));
      yer.replaceChildren(h("div", { class: "ikili" }, ...akisKartlari(r, m, t),
          kart(null, paylar({ baslik: "Suyun gücü nereye gidiyor?", birim: "MW", birimNotu: ", tam debide", basamak: brutGuc < 20 ? 2 : 1, satirlar: [["Şebekeye verilen", (boruSonrasi - makine) * (1 - iletim)], ["Türbin ve jeneratör kaybı", makine], ["Boru sürtünmesi", brutGuc * r.surtunme_m / t.net_dusu_m], ["Ağız, dirsek, vana", brutGuc * r.yerel_m / t.net_dusu_m], ...(r.tunel_kaybi_m > 0 ? [["Tünel sürtünmesi", brutGuc * r.tunel_kaybi_m / t.net_dusu_m]] : []), ["İletim kaybı", (boruSonrasi - makine) * iletim]] })),
          kart(null, egri({ baslik: "Boru çapına göre kayıp", birim: "m", xBirim: "m", xBasamak: 2, basamak: 2, seriler: [{ ad: "Kayıp", renk: RENK.turuncu, noktalar: e.map((x) => [x.cap_m, x.kayip_m]) }], dikey: [["şimdiki çap", m.boru_capi_m]], not: `Büyük çap az kaybettirir ama ağırdır: şimdiki boru yaklaşık ${sayi(e.reduce((a, c) => Math.abs(c.cap_m - m.boru_capi_m) < Math.abs(a.cap_m - m.boru_capi_m) ? c : a).agirlik_t)} ton çelik.` }))),
        ...darbeKarti(r, t.net_dusu_m));
    } catch (x) { yer.replaceChildren(h("p", { class: "bilgi hata" }, x.message)); }
  })();
  return [baslik("suyolu", "Su yolu ve boru", h("button", { onclick: () => u.git("tasarim") }, "Debiyle birlikte tara")), kart(hazir ? "Ölçülü boy kesiti" : null, resim), m && oneriKarti(), h("div", { class: "sol-form" },
    m ? boruKarti() : kart("Cebri boru", bilgi("Boru ve türbin henüz seçilmedi."), h("div", { class: "ust" }, h("button", { class: "ana", onclick: () => boruOner() }, "Uygun boru ve türbini öner"), h("button", { onclick: () => u.git("turbin") }, "Kendim seçeceğim"))),
    h("div", {}, kart(null, not(`Hesaplanan en büyük güç ${birimli(guc(s), "MW", 1)}, düşü ${sayi(t.net_dusu_m, 1)} m, türbin debisi ${birimli(t.turbin_maks_m3s, "m³/s", 1)}.`), ozet))), yer];
}
