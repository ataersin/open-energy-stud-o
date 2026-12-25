// Ölçüme göre ayarlanan yağış-akış modeli: dosya, ayar ve ayrılmış dönemde sınama. Kurallar: docs/kararlar/0035-yagis-akis-modeli.md
import { aylar, cubuk, egri, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { akisiYaz, baslik, bilgi, kart, not, olcu, tesis } from "./ekranlar.js";
import { yagisAlani } from "./taskin.js";
import { birimIkili, basligi, olcuDeger } from "./olcu.js";

let u, calisan = false;
const veriler = new Map(), sonuclar = new Map();  // yalnız bellekte; ölçümler proje dosyasına yazılmaz
export const bagla = (uygulama) => { u = uygulama; };
const yer = (i = u.secili()) => `${u.projeNo()}|${i}`;
const tarih = (x) => x.split("-").toReversed().join("."), yuzde = (x) => x === null ? "-" : `${x > 0 ? "+" : x < 0 ? "−" : ""}%${sayi(Math.abs(100 * x))}`;
const KARAR = { iyi: ["iyi", "Bu havzada kullanılabilir"], zayif: ["orta", "Yalnız ön fikir verir"], kullanma: ["kotu", "Kullanmayın: basit yöntem daha iyi"] };
const YONTEM = { model: "Ayarlanmış model", mevcut: "Uygulamanın ayarsız tahmini", normal: "Mevsim normali" };
const DONEM = { ayar: "Ayar", dogrulama: "Model seçimi", sinama: "Sınama" };
const okuB64 = async (f) => { const b = new Uint8Array(await f.arrayBuffer()); let s = ""; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768)); return btoa(s); };
const tablo = (bas, satirlar, id) => h("div", { class: "tablo" }, h("table", { id }, h("thead", {}, h("tr", {}, bas.map((x) => h("th", {}, basligi(x))))), h("tbody", {}, satirlar.map((r) => h("tr", {}, r.map((x) => h("td", {}, x)))))));
const kosul = () => { const t = tesis(); return { alan_km2: yagisAlani().alan_km2, enlem: t.konum?.enlem ?? 39, tohum: 1 }; };
const anahtar = () => { const v = veriler.get(yer()); return v && JSON.stringify([yer(), v.no, kosul()]); };
let sayac = 0;

async function dosyaAl(f) {
  const k = yer(), v = await u.istek("akis_dosya", { ad: f.name, veri: await okuB64(f) });
  veriler.set(k, { ad: f.name, no: ++sayac, v });
  await u.ciz(); u.bildir(`${f.name}: ${sayi(v.yagis_mm.length)} gün okundu.`);
}
async function ayarla() {
  if (calisan) return;
  const k = anahtar(), v = veriler.get(yer()), g = { ...v.v, ...kosul() }, t = tesis();
  calisan = true; u.bildir("Model ölçümlere ayarlanıyor; on yıllık veride yaklaşık yarım dakika sürer"); u.ciz();
  try {
    const r = await u.istek("akis_ayarla", g);
    // Günlük tahmin uydu ve model havasıyla yürür; istasyona uydurulması için aylık oran burada bulunur
    let duzeltme = null, duzeltmeNotu = t.konum?.boylam ? "" : " Santralin yeri yazılmadığı için hava düzeltmesi yapılmadı.";
    if (t.konum?.boylam && r.karar !== "kullanma") try { duzeltme = await u.istek("akis_duzeltme", { ...t.konum, veri: v.v }); } catch (e) { duzeltmeNotu = ` Hava düzeltmesi yapılamadı: ${e.message}`; }
    sonuclar.set(k, r);
    u.degistir(() => { t.akis_modeli = { dosya: v.ad, kaynak: v.kaynak ?? "", alan_km2: g.alan_km2, enlem: g.enlem, ...(t.konum?.boylam ? { konum: { ...t.konum } } : {}), tohum: g.tohum, donemler: r.donemler, parametreler: r.parametreler.map((x) => x.deger), karar: r.karar, sinama: r.olculer.model.sinama, hata: r.hata, duzeltme }; delete t.isletme?.model; });
    u.bildir(`Akış modeli ayarlandı.${r.karar === "kullanma" ? "" : " Üretim planında Tahmini al düğmesi artık bu modeli kullanır."}${duzeltmeNotu}`);
  } finally { calisan = false; if (u.gorunum() === "yagisakis") u.ciz(); }
}
function veriOzeti(d) {
  const { v, ad } = d, n = v.yagis_mm.length, bos = (k) => v[k].filter((x) => x === null).length, ort = (k) => { const x = v[k].filter((y) => y !== null); return x.reduce((a, b) => a + b, 0) / x.length; }, son = new Date(Date.parse(v.ilk_gun) + (n - 1) * 864e5).toISOString().slice(0, 10);
  return kart("Okunan veri", h("p", {}, `${ad}: ${tarih(v.ilk_gun)} - ${tarih(son)}, ${sayi(n)} gün.`), tablo(["Sütun", "Birim", "Ortalama", "Boş gün"], [["Yağış", "mm/gün", sayi(ort("yagis_mm"), 2), sayi(bos("yagis_mm"))], ["Sıcaklık", "°C", sayi(ort("sicaklik"), 1), sayi(bos("sicaklik"))], ["Debi", "m³/s", sayi(ort("debi_m3s"), 2), sayi(bos("debi_m3s"))]]), v.birimsiz?.length > 0 && bilgi(`Birimi yazılmamış sütun: ${v.birimsiz.join(", ")}. Yukarıdaki birimler varsayıldı; yanlışsa başlığa birimi yazın.`));
}
function sonuc(r) {
  const s = r.olculer.model.sinama, [renk, soz] = KARAR[r.karar], sirali = (d) => d.toSorted((a, b) => b - a), sure = (d) => { const x = sirali(d); return Array.from({ length: 100 }, (_, i) => [i + 0.5, x[Math.min(x.length - 1, Math.floor((i + 0.5) / 100 * x.length))]]); };
  const cift = r.gozlem.map((o, i) => [o, r.tahmin[i]]).filter(([o]) => o !== null);
  return [kart(null, h("div", { class: "ust" }, h("h2", {}, "Ayrılmış dönemde sınama"), h("span", { class: `rozet ${renk}`, id: "ya-karar" }, soz)),
      h("div", { class: "olculer" }, olcu("KGE", sayi(s.kge, 2)), olcu("NSE", sayi(s.nse, 2)), olcu("Ortalama hata (RMSE)", ...birimIkili(s.rmse_m3s, "m³/s", 2)), olcu("Toplam su", yuzde(s.sapma)), olcu("En bol %10", yuzde(s.sapma_yuksek)), olcu("En kurak %30", yuzde(s.sapma_dusuk))),
      not("KGE ve NSE'de 1 kusursuzdur. Yüzdeler modelin ölçümden farkıdır; artı, model fazla su veriyor demektir. Bu dönem ne ayarda ne model seçiminde kullanıldı.")),
    r.uyarilar.map((x) => bilgi(x)),
    kart(null, zamanGrafikleri(r.gunler.map(tarih), [{ ad: "Debi", birim: "m³/s", basamak: 1, boy: 240, bant: { ad: "ölçümün onda sekiz olasılıkla kaldığı aralık", alt: r.az, ust: r.cok }, seriler: [{ ad: "Ölçüm", renk: RENK.koyu, veri: r.gozlem.map((x) => x ?? NaN) }, { ad: "Model", renk: RENK.mavi, veri: r.tahmin }] }]).el,
      not(`Aralık, model seçimi dönemindeki hatalardan çıkarıldı; hedef %80. Sınama döneminde ölçümlerin %${sayi(100 * r.bant_kapsama)}'i aralıkta kaldı. Hava tahmininin belirsizliği bu aralıkta yoktur, çünkü yağış ölçümden alındı.`)),
    h("div", { class: "ikili" }, kart(null, egri({ baslik: "Debi süreklilik eğrisi", birim: "m³/s", xBirim: "% zaman, bu debi aşılır", xBasamak: 0, basamak: 1, seriler: [{ ad: "Ölçüm", renk: RENK.koyu, noktalar: sure(cift.map((x) => x[0])) }, { ad: "Model", renk: RENK.mavi, noktalar: sure(cift.map((x) => x[1])) }] })),
      kart(null, cubuk({ baslik: "Aylık ortalama akış", birim: "m³/s", basamak: 1, etiketler: aylar, seriler: [{ ad: "Akış", renk: RENK.mavi, veri: r.aylik_m3s.map((x) => x ?? 0) }], not: r.karar === "kullanma" ? "Yalnız ölçüm olan günler; model bu havzada kullanılmamalı." : r.aylik_model_gunu ? `Ölçüm olan günde ölçüm; ölçümü olmayan ${sayi(r.aylik_model_gunu)} günde model.` : "Hepsi ölçüm." }), r.aylik_m3s.includes(null) ? bilgi("Bazı ayların hiç ölçümü yok ve model güvenilir değil; aylık akış santrale yazılamaz.") : h("button", { class: "ana", onclick: () => { const t = tesis(), i = u.secili(); u.degistir(() => { t.akis_m3s = r.aylik_m3s.map((x) => +x.toPrecision(4)); delete t.sureklilik_m3s; akisiYaz(i); }); u.bildir("Aylık akış santrale yazıldı."); u.ciz(); } }, "Bu aylık akışı santralde kullan"))),
    kart("Daha basit yöntemlerle kıyas", tablo(["Yöntem", ...Object.values(DONEM).map((x) => `KGE, ${x.toLocaleLowerCase("tr")}`), "NSE, sınama", "RMSE, sınama m³/s"], Object.entries(r.olculer).map(([k, x]) => [YONTEM[k], ...Object.keys(DONEM).map((d) => sayi(x[d].kge, 2)), sayi(x.sinama.nse, 2), olcuDeger(x.sinama.rmse_m3s, "m³/s", 2)]), "ya-kiyas"),
      not("Hepsi yalnız ayar dönemindeki ölçümlerden beslenir. Model, sınama döneminde bunlardan iyi değilse kullanılmamalıdır.")),
    kart("Kurak ve sıcak hava denemesi", tablo(["Durum", "Ortalama akış m³/s", "Zamanın %95'inde aşılan m³/s", "Ortalamadaki değişim"], r.senaryolar.map((x) => [x.ad, olcuDeger(x.ortalama_m3s, "m³/s", 2), olcuDeger(x.q95_m3s, "m³/s", 2), yuzde(x.ortalama_m3s / r.senaryolar[0].ortalama_m3s - 1)]), "ya-kurak"), not("Aynı yağış günleri azaltılmış yağışla yeniden hesaplanır. İklim tahmini değildir; bitki örtüsü ve toprak aynı kalır sayılır.")),
    h("details", { class: "kart", id: "ya-ayrinti" }, h("summary", {}, "Model, parametreler ve dönemler"), h("p", {}, `GR4J${r.kar ? " ve derece-gün kar deposu" : ", kar deposu olmadan"}. Su dengesi: yılda ${sayi(r.yillik.yagis_mm)} mm yağış, ${sayi(r.yillik.buharlasma_mm)} mm buharlaşma, ${sayi(r.yillik.alisveris_mm)} mm yeraltı alışverişi, ${sayi(r.yillik.akis_mm)} mm akış; kalan fark depolardadır.`),
      tablo(["Parametre", "Birim", "Değer", "Aranan aralık"], r.parametreler.map((x) => [x.ad, x.birim, x.deger === null ? "yok" : sayi(x.deger, 2), `${sayi(x.alt, 1)} - ${sayi(x.ust, 1)}`])),
      tablo(["Dönem", "Başı", "Sonu", "Ölçülen gün"], Object.entries(DONEM).map(([k, ad]) => [ad, ...r.donemler[k].map(tarih), sayi(r.olculer.model[k].gun)])), not("İlk yıl depoların dolması için ayrılır, hiçbir ölçüye girmez."))];
}
export function yagisAkisEkrani() {
  const t = tesis(), d = veriler.get(yer()), r = d && sonuclar.get(anahtar()), eski = t.akis_modeli, alan = yagisAlani();
  const dosya = h("input", { type: "file", accept: ".xlsx,.csv,.txt", hidden: true, onchange: u.dene(async () => { try { if (dosya.files[0]) await dosyaAl(dosya.files[0]); } finally { dosya.value = ""; } }) });
  return [baslik("hidroloji", "Yağıştan akış modeli", h("button", { onclick: () => dosya.click() }, d ? "Başka dosya seç" : "Ölçüm dosyası seç"), d && h("button", { class: "ana", disabled: calisan, onclick: u.dene(ayarla) }, calisan ? "Ayarlanıyor…" : "Modeli ayarla")), dosya,
    not("Havzanızın günlük yağış, sıcaklık ve debi ölçümleriyle bir akış modeli ayarlanır ve modelin görmediği son yıllarda sınanır."),
    !d && kart("Dosyada ne olmalı?", h("p", {}, "En az 4 yıllık günlük tablo. İlk satır başlık olmalı: Tarih; Yağış mm; Sıcaklık °C; Debi m³/s. Excel veya CSV olabilir. Debisi ölçülmemiş günü boş bırakın."), not("Ölçüm bu bilgisayarda kalır ve proje dosyasına yazılmaz. Yayımlanmış veri kullanıyorsanız lisansını denetleyin.")),
    !d && eski && kart("Son ayar", h("p", {}, `${eski.dosya}${eski.kaynak ? ` (${eski.kaynak})` : ""}: sınama dönemi ${eski.donemler.sinama.map(tarih).join(" - ")}, KGE ${sayi(eski.sinama.kge, 2)}. ${KARAR[eski.karar][1]}. Grafikler için dosyayı yeniden seçin.`)),
    d && h("div", { class: "ikili" }, veriOzeti(d), kart("Havza", u.sayiAlani({ ad: "Yağış alanı", birim: "km²", alt: 0.01, deger: alan.alan_km2, yaz: (x) => { alan.alan_km2 = x; delete alan.varsayim; setTimeout(u.ciz, 0); } }), u.sayiAlani({ ad: "Enlem", birim: "°", alt: -66, ust: 66, deger: kosul().enlem, yaz: (x) => { t.konum = { boylam: 35, ...t.konum, enlem: x }; setTimeout(u.ciz, 0); } }),
      alan.varsayim && bilgi("Yağış alanı ortalama akıştan tahmin edildi. Ölçümün yapıldığı istasyonun alanını yazın."), not("Alan, debiyi ölçen istasyonun üstündeki havzadır."), h("div", { class: "alan dik" }, h("label", { for: "ya-kaynak" }, "Verinin kaynağı, istasyonu ve lisansı"), h("input", { id: "ya-kaynak", type: "text", value: d.kaynak ?? "", placeholder: "Sonuçla birlikte projeye yazılır", onchange: (e) => { d.kaynak = e.target.value.trim(); if (r) u.degistir(() => { t.akis_modeli.kaynak = d.kaynak; }); } })))),
    ...(r ? sonuc(r).flat() : [])];
}
