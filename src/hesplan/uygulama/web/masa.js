// İşletme masası: satış teklifi, plan ve gerçek, bakım zamanı; fizibilite raporu. Kurallar: docs/kararlar/0019-isletme-masasi.md
import { aylar, cubuk, egri, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { baslik, bilgi, guc, hesapGirdisi, kart, not, olcu, secim, tesis } from "./ekranlar.js";
import { sayiUyarisi } from "./sayioku.js";
import { birimli, birimIkili } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const SAATLER = Array.from({ length: 24 }, (_, k) => `${String(k).padStart(2, "0")}:00`), iki = (x) => String(x).padStart(2, "0");
const kisa = (iso) => `${+iso.slice(-2)} ${aylar[+iso.slice(-5, -3) - 1]}`, santral = () => u.proje().santraller[u.secili()];
const tablo = (bas, satirlar) => h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, bas.map((x) => h("th", {}, x)))), h("tbody", {}, satirlar.map((r) => h("tr", {}, r.map((x) => h("td", {}, x)))))));
const excel = (bas, satirlar) => [bas, ...satirlar].map((r) => r.map((x) => typeof x === "number" ? String(x).replace(".", ",") : `"${String(x).replaceAll('"', '""')}"`).join(";")).join("\r\n") + "\r\n";
const yaz = (ad, metin) => u.istek("belge_yaz", { proje_adi: u.proje().ad, ad, metin, goster: true }).then((r) => r.dosya);

// ---- Satış teklifi ----
let ortakAcik = false;
const ortaklar = new Map(), SANTRAL_RENK = [RENK.mavi, RENK.turuncu, RENK.koyu, RENK.soluk];
export async function teklifEkrani() {
  const cok = u.proje().santraller.length > 1;
  const sec = cok && h("div", { class: "ust" }, [[false, `Yalnız ${santral().ad}`], [true, "Bütün santraller birlikte"]].map(([k, ad]) => h("button", { class: k === ortakAcik ? "ana" : "", "aria-pressed": String(k === ortakAcik), onclick: () => { ortakAcik = k; u.ciz(); } }, ad)));
  const [ust, ...kalan] = cok && ortakAcik ? await ortakTeklif() : await tekTeklif();
  return [ust, ...(sec ? [sec] : []), ...kalan];
}
async function ortakTeklif() {
  const g = u.ortakGirdi(), k = JSON.stringify(g), ad = "Santrallerin ortak satış teklifi";
  if (!ortaklar.has(k)) {
    u.bildir("Bütün santraller birlikte planlanıyor");
    try { ortaklar.set(k, await u.istek("ortak_teklif", g)); u.bildir("Ortak teklif hazır."); } catch (e) { return [baslik("teklif", ad), h("p", { class: "bilgi hata" }, e.message)]; }
  }
  const r = ortaklar.get(k), S = r.santraller, top = r.saatler.reduce((a, x) => a + x.mwh, 0);
  if (!r.saatler.length) return [baslik("teklif", ad), bilgi(`${kisa(r.gun)} için hiçbir santralde üretim planlanmadı: su daha pahalı günlere saklanıyor.`)];
  const adim = (x) => x.basamak.map(([f, m]) => `${birimli(f, "TL", 1)}'den ${sayi(m, 1)} MWh`).join(", ");
  const indir = u.dene(async () => { u.bildir(`Teklif tablosu yazıldı: ${await yaz(`ortak-teklif-${r.gun}.csv`, excel(["Gün", "Saat", "En düşük fiyat TL/MWh", "Toplam miktar MWh", "Toplam lot", "Beklenen PTF TL/MWh"], r.saatler.flatMap((x) => x.basamak.map(([f, m]) => [r.gun, `${iki(x.saat)}-${iki(x.saat + 1)}`, f, m, Math.round(10 * m), +r.fiyat[x.saat].toFixed(2)]))))}`); });
  return [baslik("teklif", `${kisa(r.gun)} için ortak satış teklifi`, h("button", { class: "ana", onclick: indir }, "Excel tablosu yaz")),
    h("div", { class: "olculer" }, olcu("Satılacak enerji", sayi(top, 1), "MWh"), olcu("Beklenen gelir", ...birimIkili(r.saatler.reduce((a, x) => a + x.mwh * r.fiyat[x.saat], 0), "TL")), olcu(`${r.gun_sayisi} günlük plan geliri`, ...birimIkili(r.gelir_tl, "TL")), olcu("Santral", sayi(S.length))),
    kart(null, zamanGrafikleri(SAATLER, [{ ad: "Beklenen PTF", birim: "TL/MWh", basamak: 0, boy: 130, seriler: [{ ad: "PTF", renk: RENK.koyu, veri: r.fiyat.slice(0, 24) }] }, ...S.map((s, i) => ({ ad: s.ad, birim: "MW", boy: 110, seriler: [{ ad: "Üretim", renk: SANTRAL_RENK[i % 4], veri: s.guc.slice(0, 24) }] }))]).el),
    kart("Saatlik ortak teklif", tablo(["Saat", ...S.map((s) => `${s.ad} MWh`), "Toplam MWh", "Lot", "Hangi fiyattan ne kadar"], r.saatler.map((x) => [`${iki(x.saat)}-${iki(x.saat + 1)}`, ...S.map((_, i) => sayi(x.santral_mwh[i] ?? 0, 1)), sayi(x.mwh, 1), sayi(10 * x.mwh), adim(x)]))),
    not("Üstteki santralin bıraktığı su, yolculuk süresi sonunda alttakine ulaşır; plan bunu bilerek saatleri seçer. İlk saatlerde gelen su, üstteki santralin bugünkü akışı kadar sayılır; süre tam saate yuvarlanır. Fiyat basamağı yükseldikçe daha çok santral satışa girer. Uygulama teklifi EPİAŞ'a göndermez.")];
}
async function tekTeklif() {
  const v = u.sonPlan(), s = santral(), ust = baslik("teklif", "Yarının satış teklifi");
  if (!v) return [ust, kart(null, h("p", {}, "Teklif, simülasyon planının ilk gününden hazırlanır. Suyun başka günlerdeki değerini görebilmek için haftalık simülasyon önerilir."), h("button", { class: "ana", onclick: () => u.simuleEt(7) }, "Haftalık simüle et"))];
  const sn = v.sonuc.santraller[0], gun = v.gunler[0].tarih, t = s.santral;
  let r;
  try { r = await u.istek("teklif", { fiyat: v.sonuc.fiyat, guc: sn.guc, hacim: sn.hacim, maks_hm3: s.rezervuar.maks_hm3, guc_maks: Math.max(guc(s) * (1 - (t.iletim_kaybi_orani ?? 0)), ...sn.guc), mwh_hm3: 2.725 * t.net_dusu_m * t.verim, start_gideri_tl: t.makine?.start_gideri_tl ?? 0 }); }
  catch (e) { return [ust, h("p", { class: "bilgi hata" }, e.message)]; }
  if (!r.satirlar.length) return [ust, bilgi(`${kisa(gun)} için planda üretim yok: su daha pahalı günlere saklanıyor. Teklif verilmez.`)];
  const dizi = (k) => SAATLER.map((_, i) => r.satirlar.find((x) => x.saat === i)?.[k] ?? 0), toplam = r.satirlar.reduce((a, x) => a + x.mwh, 0);
  const indir = u.dene(async () => { u.bildir(`Teklif tablosu yazıldı: ${await yaz(`teklif-${gun}.csv`, excel(["Gün", "Saat", "Miktar MWh", "Lot", "En düşük fiyat TL/MWh", "Beklenen PTF TL/MWh", "Blok"], r.satirlar.map((x) => [gun, `${iki(x.saat)}-${iki(x.saat + 1)}`, x.mwh, Math.round(x.mwh * 10), x.taban_tl_mwh, +x.ptf.toFixed(2), x.blok ?? "saatlik"])))}`); });
  return [baslik("teklif", `${kisa(gun)} için satış teklifi`, h("button", { class: "ana", onclick: indir }, "Excel tablosu yaz")),
    v.gunler.length < 3 && bilgi("Plan kısa olduğu için suyun sonraki günlerdeki değeri görünmüyor. Haftalık simülasyonla en düşük fiyat daha doğru çıkar."),
    h("div", { class: "olculer" }, olcu("Satılacak enerji", sayi(toplam, 1), "MWh"), olcu("Lot", sayi(r.lot)), olcu("Beklenen gelir", ...birimIkili(r.satirlar.reduce((a, x) => a + x.mwh * x.ptf, 0), "TL")), olcu("Teklif sayısı", sayi(r.bloklar.length))),
    h("div", { class: "kutular" }, r.bloklar.map((b, i) => h("section", { class: "kart teklif" }, h("h2", {}, `${iki(b.bas)}:00 - ${iki(b.son)}:00`), h("p", {}, b.blok ? `Blok teklif ${i + 1}` : "Saatlik teklif"), h("p", {}, h("b", {}, `${sayi(b.mwh, 1)} MWh`), `, en düşük ${birimli(b.taban_tl_mwh, "TL/MWh")}`), not(b.beklenen_tl_mwh >= b.taban_tl_mwh ? `Beklenen ortalama ${birimli(b.beklenen_tl_mwh, "TL/MWh")}. Fiyat en düşüğün altına inerse satmayıp suyu saklamak daha kârlı.` : `Beklenen ortalama ${birimli(b.beklenen_tl_mwh, "TL/MWh")}, en düşük fiyatın altında. Plan bu saatleri ünite veya göl kuralı yüzünden seçti; kabul edilmesi şartsa en düşük fiyatı elle indirin.`), b.saklanan < 0.99 && not(`Satılmazsa bu suyun yalnız %${sayi(100 * b.saklanan)} kadarı başka saatte kullanılabilir, kalanı savaktan akar. En düşük fiyat bu yüzden düşük.`)))),
    kart(null, zamanGrafikleri(SAATLER, [{ ad: "Fiyat", birim: "TL/MWh", basamak: 0, boy: 170, seriler: [{ ad: "Beklenen PTF", renk: RENK.koyu, veri: v.sonuc.fiyat.slice(0, 24) }, { ad: "En düşük teklif fiyatı", renk: RENK.turuncu, veri: dizi("taban_tl_mwh") }] }, { ad: "Teklif miktarı", birim: "MWh", boy: 140, seriler: [{ ad: "Miktar", renk: RENK.mavi, veri: dizi("mwh") }] }]).el),
    kart("Saatlik tablo", tablo(["Saat", "Miktar MWh", "Lot", "En düşük fiyat TL/MWh", "Beklenen PTF TL/MWh", "Teklif"], r.satirlar.map((x) => [`${iki(x.saat)}-${iki(x.saat + 1)}`, sayi(x.mwh, 1), sayi(x.mwh * 10), sayi(x.taban_tl_mwh, 1), sayi(x.ptf), x.blok ? `Blok ${x.blok}` : "Saatlik"]))),
    not("1 lot 0,1 MWh'tir. Üç saatten kısa çalışmalar saatlik, uzunlar blok teklif olur; blok, ortalama fiyat en düşük fiyatı geçerse bütün olarak kabul edilir. Uygulama teklifi EPİAŞ'a göndermez, tabloyu siz girersiniz.")];
}

// ---- Plan ve gerçek ----
let takipGunu = null;
function saatlikOku(metin, ceyrekOlur) {
  const x = metin.trim().split(/[\s;]+/).filter(Boolean).map((v) => u.sayiOku(v));
  const belirsizi = metin.trim().split(/[\s;]+/).map((v) => sayiUyarisi(v)).find(Boolean);
  if (belirsizi) throw new Error(belirsizi);
  if ((x.length !== 24 && !(ceyrekOlur && x.length === 96)) || x.some(Number.isNaN)) throw new Error(`24 saatlik${ceyrekOlur ? " veya 96 çeyrek saatlik" : ""} değer gerekli, ${x.filter((v) => !Number.isNaN(v)).length} sayı bulundu. Excel'deki sütunu seçip yapıştırın.`);
  return x;
}
function gecmisPtf(tarih) {  // projedeki PTF geçmişinde o gün varsa
  const p = u.proje().ptf; if (!p || p.sentetik) return null;
  const i = Math.round((Date.parse(tarih) - Date.parse(p.ilk_gun.slice(0, 10))) / 864e5), d = i < 0 ? [] : p.fiyat_tl_mwh.slice(24 * i, 24 * i + 24);
  return d.length === 24 ? d : null;
}
// İsteğe bağlı piyasa işlemleri: alan adı -> etiket, ipucu
const ISLEM = [["gop_mwh", "Gün öncesinde satılan, MWh", "Boşsa planın tamamı satılmış sayılır"], ["gip_mwh", "Gün içi piyasası, MWh", "Artı satış, eksi alış"], ["gip_fiyat", "Gün içi işlem fiyatı, TL/MWh", "24 değer"], ["ikili_mwh", "İkili anlaşma, MWh", "Artı satış, eksi alış"], ["ikili_fiyat", "İkili anlaşma fiyatı, TL/MWh", "24 değer"],
  ["yal_mwh", "Yük alma talimatı, MWh", "Yerine getirilen miktar"], ["yal_fiyat", "Yük alma fiyatı, TL/MWh", "Boşsa SMF"], ["yat_mwh", "Yük atma talimatı, MWh", "Yerine getirilen miktar"], ["yat_fiyat", "Yük atma fiyatı, TL/MWh", "Boşsa SMF"], ["kgup_mwh", "Kesinleşmiş günlük üretim planı (KGÜP), MWh", "Plandan sapma bedeli için"], ["yon", "Sistemin yönü", "24 değer: açık -1, denge 0, fazla 1. Boşsa fiyatlardan tahmin edilir"], ["smf_saatlik", "Saatlik SMF, TL/MWh", "SMF çeyrek saatlik yazıldıysa: plandan sapma bedeli için 24 değer"]];
export function kuralTablosu(liste, id) {
  return h("details", { class: "kart", id }, h("summary", {}, "Kullanılan kurallar ve kaynakları"), h("div", { class: "tablo metin" }, h("table", {}, h("thead", {}, h("tr", {}, ["Kural", "Değer", "Geçerli olduğu dönem", "Kaynak"].map((x) => h("th", {}, x)))), h("tbody", {}, liste.map((k) => h("tr", {}, h("td", {}, k.ad), h("td", {}, k.aciklama, k.not_ && h("div", { class: "not" }, k.not_)),
    h("td", {}, `${tarihTr(k.baslangic)} - ${k.bitis ? tarihTr(k.bitis) : `yeni karara kadar; ${tarihTr(k.denetlendi)} sonrası denetlenmedi`}`), h("td", {}, k.baglanti ? h("a", { href: k.baglanti, target: "_blank", rel: "noreferrer" }, k.dayanak) : k.dayanak)))))));
}
const tarihTr = (x) => x.split("-").toReversed().join(".");
function uzlastirmaKarti(r) {
  return kart("Paranın kalemleri", h("div", { id: "uzlastirma" }, tablo(["Kalem", "MWh", "TL"], [...r.kalemler.filter((x) => x.mwh || x.tl || x.kod === "gop" || x.kod === "dengesizlik").map((x) => [x.ad, sayi(x.mwh, 1), sayi(x.tl)]), ["Toplam", "", sayi(r.toplam_tl)]])),
    not("Eksi tutar ödenen paradır. Bu, tek santral için yaklaşık hesaptır; EPİAŞ'ın kesin uzlaştırması değildir. Dengeleme grubundaki paylaşım, piyasa işlem ücretleri, vergi ve sonradan yapılan düzeltmeler yoktur."));
}
export async function takipEkrani() {
  const gunler = (tesis().isletme?.gunluk ?? []).filter((g) => g.plan_mw).toSorted((a, b) => a.tarih < b.tarih ? -1 : 1), ust = baslik("takip", "Plan ve gerçek");
  if (!gunler.length) return [ust, kart(null, h("p", {}, "Bir günü takip etmek için önce simülasyonda o günün planını onaylayın. Ertesi gün sayaç değerlerini buraya yapıştırıp planla farkını ve dengesizlik bedelini görürsünüz."), h("button", { class: "ana", onclick: () => u.git("takvim") }, "Simülasyona git"))];
  const g = gunler.find((x) => x.tarih === takipGunu) ?? gunler.find((x) => !x.gercek_mw) ?? gunler.at(-1); takipGunu = g.tarih;
  const hesap = await Promise.all(gunler.map((x) => { const ptf = x.ptf ?? gecmisPtf(x.tarih); return x.gercek_mw && ptf ? u.istek("gerceklesen", { plan_mw: x.plan_mw, plan_fiyat: x.plan_fiyat, gercek_mw: x.gercek_mw, ptf, smf: x.smf ?? null, tarih: x.tarih, ...x.islem }).catch((e) => ({ hata: e.message })) : null; }));
  const r = hesap[gunler.indexOf(g)], alan = (k, ad, ipucu, deger) => { const e = h("textarea", { id: `k-${k}`, rows: 3, placeholder: ipucu }); e.value = (deger ?? []).map((x) => String(x).replace(".", ",")).join(" "); return { e, el: h("div", { class: "alan dik" }, h("label", { for: `k-${k}` }, ad), e) }; };
  const gercek = alan("gercek", "Gerçekleşen üretim, MW", "Saat 00'dan başlayarak 24 değer", g.gercek_mw), ptf = alan("ptf", "Gerçekleşen PTF, TL/MWh", "24 değer", g.ptf ?? gecmisPtf(g.tarih)), smf = alan("smf", "SMF, TL/MWh (isteğe bağlı)", "24 saatlik veya 96 çeyrek saatlik değer", g.smf), ariza = h("input", { id: "k-ariza", type: "number", min: 0, step: 1, value: g.islem?.ariza_sayisi ?? "" });
  const islem = ISLEM.map(([k, ad, ipucu]) => [k, alan(k, ad, ipucu, g.islem?.[k])]);
  const kaydet = u.dene(() => { const ek = Object.fromEntries(islem.filter(([, a]) => a.e.value.trim()).map(([k, a]) => [k, saatlikOku(a.e.value)])), y = saatlikOku(gercek.e.value), f = saatlikOku(ptf.e.value), m = smf.e.value.trim() ? saatlikOku(smf.e.value, true) : null; if (ariza.value !== "") ek.ariza_sayisi = Number(ariza.value); u.degistir(() => { g.gercek_mw = y; g.ptf = f; if (m) g.smf = m; else delete g.smf; if (Object.keys(ek).length) g.islem = ek; else delete g.islem; }); u.ciz(); });
  const epias = u.dene(async () => { const v = await u.istek("epias_goster", { gun: 365 }), i = v.gunler.indexOf(g.tarih), al = (k) => i < 0 ? null : v.seriler[k].slice(24 * i, 24 * i + 24), [p, m] = [al("ptf"), al("smf")]; if (!p || p.some((x) => x == null)) throw new Error("Bu günün fiyatı bilgisayarda yok. Piyasa fiyatları ekranında EPİAŞ'tan alın."); ptf.e.value = p.join(" ").replaceAll(".", ","); if (m && !m.some((x) => x == null)) smf.e.value = m.join(" ").replaceAll(".", ","); u.bildir("Fiyatlar EPİAŞ verisinden yazıldı. Kaydetmek için Karşılaştır'a basın."); });
  const top = (k) => hesap.reduce((a, x) => a + (x && !x.hata ? x[k] : 0), 0), dolu = hesap.filter((x) => x && !x.hata), tl = (x) => `${x > 0 ? "+" : ""}${sayi(x)}`;
  return [ust, h("div", { class: "ust" }, h("label", { for: "k-gun" }, "Gün"), (() => { const e = h("select", { id: "k-gun", onchange: () => { takipGunu = e.value; u.ciz(); } }, gunler.map((x) => h("option", { value: x.tarih, selected: x === g }, `${kisa(x.tarih)}${x.gercek_mw ? " ✓" : ""}`))); return e; })()),
    h("div", { class: "sol-form" }, kart("Günün değerleri", gercek.el, ptf.el, smf.el, h("details", { id: "k-islemler", open: !!g.islem }, h("summary", {}, "Piyasa işlemleri (isteğe bağlı)"), islem.map(([, a]) => a.el), h("div", { class: "alan dik" }, h("label", { for: "k-ariza" }, "Bu ay bildirilen arıza sayısı"), ariza)), h("div", { class: "ust" }, h("button", { class: "ana", onclick: kaydet }, "Karşılaştır"), h("button", { onclick: epias }, "Fiyatı EPİAŞ verisinden al"))),
      h("div", {}, r?.hata ? h("p", { class: "bilgi hata" }, r.hata) : r ? h("div", { class: "olculer" }, olcu("Planlanan gelir", ...birimIkili(r.plan_tl, "TL")), olcu("Gerçekleşen gelir", ...birimIkili(r.gercek_tl, "TL")), olcu("Fiyat farkından", tl(r.fiyat_etkisi_tl), "TL"), olcu("Üretim farkından", tl(r.uretim_etkisi_tl), "TL"), r.islem_etkisi_tl !== 0 && olcu("Öbür işlemlerden", tl(r.islem_etkisi_tl), "TL"), olcu("Dengesizlik bedeli", ...birimIkili(r.dengesizlik_tl, "TL")), r.kupst_tl > 0 && olcu("Plandan sapma bedeli", ...birimIkili(r.kupst_tl, "TL"))) : bilgi("Sayaç değerlerini yapıştırıp Karşılaştır'a basın."),
        kart(null, zamanGrafikleri(SAATLER, [{ ad: "Üretim", birim: "MW", boy: 170, seriler: [{ ad: "Plan", renk: RENK.koyu, veri: g.plan_mw }, ...(g.gercek_mw ? [{ ad: "Gerçek", renk: RENK.turuncu, veri: g.gercek_mw }] : [])] }, { ad: "Fiyat", birim: "TL/MWh", basamak: 0, boy: 140, seriler: [{ ad: "Tahmin", renk: RENK.koyu, veri: g.plan_fiyat }, ...(g.ptf ? [{ ad: "Gerçek", renk: RENK.turuncu, veri: g.ptf }] : [])] }], { en: 560 }).el),
        r && !r.hata && uzlastirmaKarti(r), r && !r.hata && r.uyarilar.map((x) => bilgi(x)))),
    dolu.length > 0 && kart("Bütün günler", tablo(["Gün", "Plan MWh", "Gerçek MWh", "Plan TL", "Gerçek TL", "Dengesizlik TL"], [...gunler.flatMap((x, i) => hesap[i] && !hesap[i].hata ? [[kisa(x.tarih), sayi(hesap[i].plan_mwh, 1), sayi(hesap[i].gercek_mwh, 1), sayi(hesap[i].plan_tl), sayi(hesap[i].gercek_tl), sayi(hesap[i].dengesizlik_tl)]] : []), ["Toplam", sayi(top("plan_mwh"), 1), sayi(top("gercek_mwh"), 1), sayi(top("plan_tl")), sayi(top("gercek_tl")), sayi(top("dengesizlik_tl"))]]), not(`Gerçekleşen gelir, planın %${sayi(100 * top("gercek_tl") / (top("plan_tl") || 1))}'i. Bu oranı fizibilitede "Gelirin gerçekleşen payı" olarak kullanabilirsiniz.`)),
    kuralTablosu(r && !r.hata ? r.kurallar : u.acilis().kurallar.filter((k) => !["yekdem", "bedel"].includes(k.konu)), "piyasa-kurallari"),
    not("Eksik üretim V, PTF ve SMF'nin en büyüğünden alınır, fazla üretim PTF ve SMF'nin küçüğünden satılır, bu fiyat V'nin altındaysa santral para öder. Fiyat azami sınırdayken eksik üretim ayrıca %5 pahalıdır. Sistemin yönüne göre %3 veya %6 eksiğin fiyatına eklenir, fazlanın fiyatından kesilir. Sistemin yönü yazılmazsa SMF ile PTF'nin farkından tahmin edilir.")];
}

// ---- Bakım zamanı ----
const bakimlar = new Map(), bakimSuren = new Map();  // süren: ekran yeniden çizilince aynı hesap ikinci kez başlamaz
export const varsayilan = () => (tesis().bakim ??= { gun: 14 });
export function bakimEkrani() {
  const a = varsayilan(), l = santral().santral.makine?.uniteler;
  if (!l) delete a.unite; else if (!l.some((x) => x.kimlik === a.unite)) a.unite = l[0].kimlik;
  const g = { ...hesapGirdisi(), bakim_gun: a.gun, bakim_unitesi: a.unite ?? null }, k = JSON.stringify(g), yer = h("div", {}), r = bakimlar.get(k);
  const bas = (x) => yer.replaceChildren(h("p", { class: "bilgi iyi" }, `En ucuz dönem ${kisa(x.en_iyi.tarih)} başlangıçlı ${x.gun} gün: kayıp ${birimli(x.en_iyi.kayip_tl, "TL")}. En pahalı dönem ${kisa(x.en_kotu.tarih)}: ${birimli(x.en_kotu.kayip_tl, "TL")}.`),
    kart(null, egri({ baslik: `${x.gun} günlük bakımın kaybettirdiği gelir`, birim: "bin TL", xBirim: "yılın günü, bakımın başlangıcı", basamak: 0, xBasamak: 0, seriler: [{ ad: "Kayıp", renk: RENK.turuncu, alan: true, noktalar: x.satirlar.map((s, i) => [7 * i + 1, s.kayip_tl / 1e3]) }], dikey: [["en ucuz", 7 * x.satirlar.findIndex((s) => s.tarih === x.en_iyi.tarih) + 1]], not: x.unite > 1 ? `${a.unite ? `${a.unite} ünitesi` : `Santralin ${x.unite} ünitesinden biri`} durur, diğerleri çalışır.` : "Tek ünite olduğu için santral tamamen durur." })),
    kart(null, cubuk({ baslik: "Ay ay ortalama kayıp", birim: "bin TL", etiketler: aylar, seriler: [{ ad: "Kayıp", renk: RENK.mavi, veri: aylar.map((_, m) => { const l = x.satirlar.filter((s) => +s.tarih.slice(0, 2) === m + 1); return l.reduce((t, s) => t + s.kayip_tl, 0) / l.length / 1e3; }) }] })));
  if (r) bas(r); else { yer.append(kart(null, h("p", {}, "Yılın her haftası deneniyor…"))); if (!bakimSuren.has(k)) bakimSuren.set(k, u.istek("bakim", g).then((x) => { bakimlar.set(k, x); return x; }).finally(() => bakimSuren.delete(k))); bakimSuren.get(k).then(bas, (e) => yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message))); }
  return [baslik("bakim", "Bakım ne zaman yapılmalı?"), h("div", { class: "sol-form" }, kart("Bakım", l && secim("Bakıma girecek ünite", a.unite, l.map((x) => [x.kimlik, x.kimlik]), (x) => { a.unite = x; }), u.sayiAlani({ ad: "Bir ünite kaç gün duracak?", birim: "gün", alt: 1, ust: 120, tam: true, deger: a.gun, yaz: (x) => { a.gun = x; setTimeout(u.ciz, 0); } }), not("Ortalama yağışlı yıl ve ortalama fiyatlarla hesaplanır. Su göle sığıyorsa bakım neredeyse bedavadır; bahar taşkınında en pahalıdır.")), yer)];
}

// ---- Yazdırılabilir fizibilite raporu ----
export async function fizibiliteRaporu() {
  const s = santral(), t = tesis(), p = u.proje(), m = s.santral.makine, ana = document.querySelector("main").cloneNode(true);
  ana.querySelectorAll(".kart").forEach((e) => { if (e.querySelector("button") && !e.querySelector("svg,table")) e.remove(); });  // hesaplanmamış ek kartlar
  ana.querySelectorAll("details").forEach((e) => { e.open = true; });
  ana.querySelectorAll("[data-konu]").forEach((e) => { e.hidden = false; e.prepend(h("h2", {}, e.dataset.konu)); });
  ana.querySelectorAll(".adim-cubugu,.konular,.bolum,nav,button,h1").forEach((e) => e.remove());
  ana.querySelectorAll("input,select,textarea").forEach((e) => (e.closest(".kart") ?? e.closest("details") ?? e).remove());  // giriş kartları yerine aşağıdaki tablo
  const css = [...document.styleSheets].flatMap((x) => [...x.cssRules].map((k) => k.cssText)).join("\n"), ozet = [["Hesaplanan en büyük güç", `${birimli(guc(s), "MW", 1)}`], t.etiket_mw && ["Etiket gücü", `${birimli(t.etiket_mw, "MW", 1)}`], ["Düşü", `${sayi(s.santral.net_dusu_m, 1)} m`], ["Türbin debisi", `${birimli(s.santral.turbin_maks_m3s, "m³/s", 1)}`], ["Türbin", m ? `${m.unite_sayisi ?? 1} ünite, ${m.turbin_tipi ?? "francis"}` : "sabit verim"], ["Yıllık ortalama akış", `${birimli(t.akis_m3s.reduce((a, b) => a + b, 0) / 12, "m³/s", 1)}`], ["Göl hacmi", `${birimli(s.rezervuar.min_hm3, "hm³", 1)} - ${birimli(s.rezervuar.maks_hm3, "hm³", 1)}`], ["Gövde yüksekliği", `${sayi(t.baraj.yukseklik_m)} m`], m?.boru_capi_m && ["Cebri boru", `${sayi(m.boru_capi_m, 1)} m çap, ${sayi(m.boru_boyu_m)} m boy`], ["İletim hattı", `${sayi(t.hat.km, 1)} km, ${sayi(t.hat.kv, 1)} kV`], t.konum && ["Yer", `${sayi(t.konum.enlem, 4)}° K, ${sayi(t.konum.boylam, 4)}° D`]].filter(Boolean);
  const kok = h("div", { class: "rapor" }, h("h1", {}, `${p.ad}: fizibilite özeti`), h("p", { class: "not" }, `${new Date().toLocaleDateString("tr-TR")} tarihinde HES Planlayıcı ile hazırlandı. Ön değerlendirmedir; yatırım kararı için ölçülmüş akım, zemin etüdü ve teklifler gerekir.`), kart("Santral", tablo(["Özellik", "Değer"], ozet)), ...ana.childNodes);
  const baslikMetni = h("title", {}, `${p.ad} fizibilite`).outerHTML;
  return yaz("fizibilite.html", `<!doctype html><html lang="tr"><head><meta charset="utf-8">${baslikMetni}<style>${css}
html,body{display:block;height:auto;overflow:visible;background:#fff}.rapor{max-width:1000px;margin:24px auto;padding:0 20px}.kart{break-inside:avoid}@media print{.rapor{margin:0;max-width:none}}</style></head><body>${kok.outerHTML}</body></html>`);
}
