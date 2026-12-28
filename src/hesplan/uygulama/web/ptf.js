// Fiyat tahmini ekranı: geçmiş, tahmin, neden, senaryo ve geçmişin çözümlemesi. Kurallar: docs/kararlar/0006
import { cubuk, h, isi, katkilar, paylar, RENK, sacilim, sayi, zamanGrafikleri } from "./grafik.js";
import { acilir, baslik, bilgi, kart, konular, not, olcu, secim } from "./ekranlar.js";
import { birimli, birimIkili } from "./olcu.js";
import { eskiFiyat } from "./piyasa.js";
import { haftaKaynagi, haftaTahmini, ornekHaftaKarti } from "./ptfhafta.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const UFUKLAR = [[1, "1 gün"], [3, "3 gün"], [7, "1 hafta"], [30, "1 ay"], [365, "1 yıl"]], GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"];
const YONTEMLER = [["", "Kendisi seçsin (geçmişte en az yanılan)"], ["kapsamli", "Kapsamlı: fiyat, tatil, mevsim, etkenler"], ["birlesim", "Birleşim: üç modelin ortalaması"], ["butun_saatler", "Bütün saatler: dünün 24 saati birlikte"], ["regresyon", "Regresyon"], ["benzer_gun", "Benzer gün"], ["haftalar", "Son dört hafta"], ["profil", "Mevsim ve gün tipi"]];
const ETKENLER = [["gaz", "Doğal gaz fiyatı"], ["talep", "Elektrik talebi"], ["su", "Barajlardaki su"], ["kur", "Dolar kuru"]];
let ufuk = 1, saklanan = {};

export const tarihYaz = (t) => `${t.slice(8, 10)}.${t.slice(5, 7)}.${t.slice(0, 4)}`;
export const gunEkle = (iso, g) => new Date(Date.parse(iso.slice(0, 10) + "T00:00Z") + g * 864e5).toISOString().slice(0, 10);
const yuzde = (x, b = 0) => `%${sayi(100 * x, b)}`;
const ort = (d) => d.reduce((a, b) => a + b, 0) / d.length;

async function ptfAl(v) {
  u.degistir((p) => { p.ptf = { ilk_gun: v.ilk_gun, fiyat_tl_mwh: v.fiyat_tl_mwh, ...(p.ptf?.ayar || !v.sentetik ? { ayar: p.ptf?.ayar ?? { tavan_tl_mwh: u.acilis().ptf_tavan } } : {}), ...(v.etken ? { etken: v.etken } : !v.sentetik && p.ptf?.etken && !p.ptf.sentetik ? { etken: p.ptf.etken } : {}), ...(v.sentetik ? { sentetik: true } : {}) }; });
  await u.ciz(); u.bildir([`${sayi(v.fiyat_tl_mwh.length / 24)} günlük fiyat alındı.`, ...v.notlar].join(" "));
}
const SAATLIK = [["yuk", "yük"], ["ruzgar", "rüzgâr"], ["gunes", "güneş"]];
const okuB64 = (f) => new Promise((tamam, olmadi) => { const r = new FileReader(); r.onload = () => tamam(r.result.slice(r.result.indexOf(",") + 1)); r.onerror = () => olmadi(new Error("Dosya okunamadı")); r.readAsDataURL(f); });
async function dosyaAl(liste) {
  if (!liste.length) return;
  const eski = u.proje().ptf, v = await u.istek("ptf_dosya", { ptf: eski ?? null, dosyalar: await Promise.all([...liste].map(async (f) => ({ ad: f.name, veri: await okuB64(f) }))) });
  u.degistir((p) => {
    const temel = p.ptf && !p.ptf.sentetik ? p.ptf : { ayar: { tavan_tl_mwh: u.acilis().ptf_tavan } }, { notlar, ...yeni } = v;
    p.ptf = { ...temel, ...yeni };
  });
  await u.ciz(); u.bildir([`${sayi(u.proje().ptf.fiyat_tl_mwh.length / 24)} günlük geçmiş hazır.`, ...v.notlar].join(" "));
}
export function dosyaDugmesi(ad, ana) {
  const dosya = h("input", { type: "file", multiple: true, accept: ".xlsx,.csv,.txt", hidden: true, onchange: u.dene(async () => { try { await dosyaAl(dosya.files); } finally { dosya.value = ""; } }) });
  return [h("button", { class: ana ? "ana" : null, onclick: () => dosya.click() }, ad), dosya];
}
function gecmisGirisi() {
  const metin = h("textarea", { id: "ptf-metin", rows: 6, spellcheck: "false", class: "genis-metin", placeholder: "01.12.2026  00:00  2.500,00" }), bas = h("input", { type: "date", id: "ptf-bas" });
  return h("div", {}, not("EPİAŞ Şeffaflık Platformu'ndan Piyasa Takas Fiyatı tablosunu Excel veya CSV olarak indirip buradan seçin. Birden çok dosya seçebilirsiniz; yeni günler eldeki geçmişe eklenir. En iyi tahmin için bir yıldan uzun geçmiş verin."), h("div", { class: "ust" }, dosyaDugmesi("EPİAŞ dosyası seç", true)), not("Dosya yoksa tarih, saat ve TL fiyat sütunlarını buraya yapıştırın. Yalnız fiyat yapıştırırsanız ilk günü de seçin."), metin,
    h("div", { class: "ust", style: "margin-top:8px" }, h("label", { for: "ptf-bas" }, "İlk gün (yalnız fiyat yapıştırıldıysa)"), bas,
      h("button", { onclick: u.dene(async () => ptfAl(await u.istek("ptf_oku", { metin: metin.value, baslangic: bas.value || null }))) }, "Yapıştırılanı al"),
      h("button", { class: "sade", onclick: u.dene(async () => ptfAl(await u.istek("ptf_ornek"))) }, "Denemek için uydurma geçmiş kullan")));
}
function etkenGirisi(p) {
  const metin = h("textarea", { id: "etken-metin", rows: 4, spellcheck: "false", class: "genis-metin", placeholder: "Tarih\tGaz\tTalep\tSu\tKur\n01.12.2026\t14.000\t950\t48\t51,2" }), var_ = p.etken ? Object.keys(p.etken.degerler) : [];
  return kart("Fiyatı etkileyen veriler", not("İsteğe bağlı. Doğal gaz fiyatı, elektrik talebi, baraj doluluğu ve dolar kurunu günlük olarak Excel'den yapıştırın; başlık satırı da olsun. Tahmin bunları kullanır ve fiyata etkilerini ölçer."), var_.length > 0 && h("p", {}, `Yüklü: ${ETKENLER.filter(([k]) => var_.includes(k)).map(([, a]) => a.toLocaleLowerCase("tr")).join(", ")}, ${sayi(Object.values(p.etken.degerler)[0].length)} gün.`), metin,
    h("div", { class: "ust", style: "margin-top:8px" }, h("button", { onclick: u.dene(async () => { const e = await u.istek("ptf_etken", { metin: metin.value }); u.degistir(() => { p.etken = e; }); await u.ciz(); u.bildir("Veriler alındı, tahmin yenilendi."); }) }, "Verileri al"), var_.length > 0 && h("button", { class: "sade", onclick: () => { u.degistir(() => { delete p.etken; }); u.ciz(); } }, "Verileri çıkar")));
}
function saatlikGirisi(p, son) {
  const var_ = SAATLIK.filter(([k]) => p.saatlik?.[k]), bitis = var_.map(([k]) => gunEkle(p.saatlik[k].ilk_gun, p.saatlik[k].degerler.length / 24)).sort()[0], hazir = bitis > son || var_.some(([k]) => p.saatlik[k].erken?.arsiv_gun >= 42);
  return kart("Yarının yük, rüzgâr ve güneş tahmini", not("Fiyatı en çok bunlar oynatır: rüzgâr ve güneş çoksa fiyat düşer. EPİAŞ hesabınız bağlıysa hepsi kendiliğinden gelir: yük ve rüzgâr tahmini EPİAŞ'tan, güneş Open-Meteo'nun Türkiye'deki altı güneş bölgesi için yaptığı ışınım tahmininden. Hava tahmini 7 gün ilerisi için de alınır; bir haftalık tahminde hatayı azaltıyorsa kullanılır. Dosyayla çalışıyorsanız saatlik tabloları geçmişiyle birlikte (en az 42 gün) seçin. Yarını da içermelidir; yarını olmayan veri kullanılmaz."),
    var_.length > 0 && h("p", { class: hazir ? "bilgi iyi" : "bilgi" }, `Yüklü: ${var_.map(([, a]) => a).join(", ")}, ${tarihYaz(gunEkle(bitis, -1))} gününe kadar. ` + (hazir ? "Tahminde kullanılıyor." : `Kullanılması için ${tarihYaz(son)} gününün verisi de gerekli.`)),
    h("div", { class: "ust", style: "margin-top:8px" }, dosyaDugmesi("Saatlik tahmin dosyası seç"), var_.length > 0 && h("button", { class: "sade", onclick: () => { u.degistir(() => { delete p.saatlik; }); u.ciz(); } }, "Verileri çıkar")));
}
const OLCULER = (o) => [["Ortalama hata (MAE)", `${birimli(o.mae, "TL/MWh")}`, "Her saatteki farkın ortalaması."], ["Yüzde hata (MAPE)", o.mape === null ? "yok" : yuzde(o.mape, 1), "Sıfıra yakın fiyatlı saatler sayılmaz."], ["Büyük hata ölçüsü (RMSE)", `${birimli(o.rmse, "TL/MWh")}`, "Ortalama hatadan çok büyükse ara sıra büyük yanılıyordur."],
  ["Kayma", `${o.sapma < 0 ? "-" : "+"}${birimli(Math.abs(o.sapma), "TL/MWh")}`, o.sapma > 0 ? "Tahmin genelde yüksek kalıyor." : "Tahmin genelde düşük kalıyor."], ["Kopyalamaya göre hata", o.goreli === null ? "yok" : yuzde(o.goreli), "%100'ün altı, benzer günü kopyalamaktan iyi demektir."], ["Pahalı saatleri bilme", yuzde(o.pahali_saat), "Günün en pahalı 8 saatinden kaçı doğru bulundu. Üretim planı için en önemlisi budur."]];
export function ptfAyarlari(p) {
  const a = (p.ayar ??= {}), sen = (a.senaryo ??= {}), ciz = () => setTimeout(u.ciz, 0), sifirsiz = Object.values(sen).some(Boolean);
  return [secim("Tahmin yöntemi", a.yontem ?? "", YONTEMLER, (v) => { if (v) a.yontem = v; else delete a.yontem; }),
    u.sayiAlani({ ad: "Tavan fiyat", birim: "TL/MWh", alt: 1, bos: true, deger: a.tavan_tl_mwh, ipucu: "EPDK'nın belirlediği azami fiyat. 4 Nisan 2026'dan beri 4.500 TL/MWh. Boş bırakılırsa geçmişteki en yüksek fiyat alınır.", yaz: (x) => { if (x === null) delete a.tavan_tl_mwh; else a.tavan_tl_mwh = x; ciz(); } }),
    h("h3", {}, "Ya şöyle olursa?"), ...ETKENLER.map(([k, ad]) => u.sayiAlani({ ad: `${ad} değişimi`, birim: "%", carpan: 0.01, alt: -90, ust: 500, deger: sen[k] ?? 0, yaz: (x) => { if (x) sen[k] = x; else delete sen[k]; ciz(); } })),
    sifirsiz && h("button", { class: "sade", onclick: () => { u.degistir(() => { a.senaryo = {}; }); u.ciz(); } }, "Değişimleri sıfırla")];
}
async function sor(ad, veri) {  // aynı girdiyle ikinci kez hesaplanmaz
  const anahtar = JSON.stringify(veri);
  if (saklanan[ad]?.anahtar !== anahtar) saklanan[ad] = { anahtar, sonuc: await u.istek(ad, veri) };
  return saklanan[ad].sonuc;
}
function tahminGrafigi(p, r, gun) {
  const once = Math.min(gun, ufuk <= 7 ? 7 : 28) * 24, gecmisF = p.fiyat_tl_mwh.slice(-once), n = r.tahmin.length, zaman = [];
  for (let i = 0; i < once + n; i++) { const g = gunEkle(p.ilk_gun, gun - once / 24 + Math.floor(i / 24)); zaman.push(`${g.slice(8)}.${g.slice(5, 7)} ${String(i % 24).padStart(2, "0")}:00`); }
  const gunluk = ufuk > 14, d24 = (d) => gunluk ? Array.from({ length: d.length / 24 }, (_, i) => ort(d.slice(24 * i, 24 * i + 24))) : d, o = gunluk ? once / 24 : once, bos = Array(o).fill(NaN);
  return zamanGrafikleri(gunluk ? zaman.filter((_, i) => i % 24 === 0).map((z) => z.slice(0, 5)) : zaman, [{ ad: gunluk ? "Günlük ortalama fiyat" : "Saatlik fiyat", birim: "TL/MWh", basamak: 0, boy: 260, bant: r.p10 && !gunluk ? { ad: "onda sekiz olasılık", alt: [...bos, ...r.p10], ust: [...bos, ...r.p90] } : null,
    seriler: [{ ad: "Geçmiş", renk: RENK.koyu, veri: d24(gecmisF) }, { ad: "Tahmin", renk: RENK.mavi, veri: [...bos, ...d24(r.tahmin)] }] }], { secili: o }).el;
}
const tablo = (basliklar, satirlar) => h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, basliklar.map((b) => h("th", {}, b)))), h("tbody", {}, satirlar.map((s) => h("tr", {}, s.map((x) => h("td", {}, x)))))));

const SAATLER = Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, "0")}-${String(i + 1).padStart(2, "0")}`), GUN_ADI = (t) => GUNLER[(new Date(t + "T00:00Z").getUTCDay() + 6) % 7];
// Ucuz saat mavi, pahalı saat turuncu; ortadaki fiyat renksizdir
function fiyatRengi(x, enAz, enCok) {
  const o = enCok > enAz ? 2 * (x - enAz) / (enCok - enAz) - 1 : 0;
  return `background:rgba(${o > 0 ? "194,81,12" : "26,120,160"},${(0.38 * Math.abs(o)).toFixed(2)})`;
}
// Aralık kesin sınır değildir; ne kadar tuttuğu yalnız ölçüldüyse yazılır
const aralikNotu = (r) => !r.p10 ? "Geçmiş, denemeye yetmeyecek kadar kısa; bu yüzden düşük ve yüksek tahmin verilemiyor." : `Düşük ve yüksek tahmin (P10, P90) geçmiş denemelerdeki yanılmalardan bulunur; fiyatın onda sekiz olasılıkla bu arada kalması beklenir, kesin sınır değildir. ${r.kapsama != null ? `${r.deneme_sayisi} denemede saatlerin ${yuzde(r.kapsama)} kadarı aralıkta kaldı.` : `Yalnız ${r.deneme_sayisi} deneme yapılabildi, aralığın ne kadar tuttuğu ölçülemedi.`}`;
// Tahminin tablosu: 1 günde her saatin aralığı, 3 ve 7 günde saat x gün, daha uzunda gün gün ortalama
function tahminTablosu(p, r, son) {
  const n = r.tahmin.length / 24, t = r.tahmin, enAz = t.reduce((x, y) => Math.min(x, y)), enCok = t.reduce((x, y) => Math.max(x, y)), gunler = Array.from({ length: n }, (_, i) => gunEkle(son, i)), gecmisi = (g) => p.fiyat_tl_mwh.at(-24 * g) === undefined ? null : p.fiyat_tl_mwh.slice(p.fiyat_tl_mwh.length - 24 * g).slice(0, 24);
  const hucre = (x) => h("td", { style: fiyatRengi(x, enAz, enCok) }, sayi(x)), bas = (l) => h("thead", {}, h("tr", {}, l.map((x) => h("th", {}, x))));
  let govde, baslikSatiri, csv, aciklama;
  if (n === 1) {
    const dun = gecmisi(1), hafta = gecmisi(7), pahali = new Set(t.map((x, i) => [x, i]).sort((a, b) => b[0] - a[0]).slice(0, 8).map((x) => x[1]));
    baslikSatiri = ["Saat", "Tahmin", ...(r.p10 ? ["Düşük tahmin (P10)", "Yüksek tahmin (P90)"] : []), "Son bilinen gün", "Geçen hafta aynı gün", "Pahalı 8 saat"];
    const satirlar = SAATLER.map((s, i) => [s, t[i], ...(r.p10 ? [r.p10[i], r.p90[i]] : []), dun[i], hafta[i], pahali.has(i) ? "●" : ""]);
    govde = satirlar.map((s) => h("tr", {}, s.map((x, k) => k === 1 ? hucre(x) : h("td", {}, typeof x === "number" ? sayi(x) : x))));
    csv = satirlar; aciklama = aralikNotu(r);
  } else if (n <= 7) {
    const dizi = (f) => gunler.map((_, g) => f(t.slice(24 * g, 24 * g + 24)));
    baslikSatiri = ["Saat", ...gunler.map((g) => `${GUN_ADI(g)} ${g.slice(8)}.${g.slice(5, 7)}`)];
    csv = [...SAATLER.map((s, i) => [s, ...gunler.map((_, g) => t[24 * g + i])]), ["Ortalama", ...dizi(ort)], ["En ucuz saat", ...dizi((d) => Math.min(...d))], ["En pahalı saat", ...dizi((d) => Math.max(...d))]];
    govde = csv.map((s, i) => h("tr", { class: i > 23 ? "secili" : null }, s.map((x, k) => k && i < 24 ? hucre(x) : h("td", {}, k ? sayi(x) : x)))); aciklama = "Mavi ucuz, turuncu pahalı saattir. Günler ilerledikçe tahmin zayıflar.";
  } else {
    baslikSatiri = ["Gün", "", "Ortalama", "En ucuz saat", "En pahalı saat"];
    csv = gunler.map((g, i) => { const d = t.slice(24 * i, 24 * i + 24); return [tarihYaz(g), r.gunler[i] === "Normal gün" ? GUN_ADI(g) : r.gunler[i], ort(d), Math.min(...d), Math.max(...d)]; });
    const [a, b] = [Math.min(...csv.map((s) => s[2])), Math.max(...csv.map((s) => s[2]))];
    govde = csv.map((s) => h("tr", {}, s.map((x, k) => k === 2 ? h("td", { style: fiyatRengi(x, a, b) }, sayi(x)) : h("td", {}, k > 2 ? sayi(x) : x)))); aciklama = "Uzun dönemde tek tek saatler bilinemez; tablo günlerin olağan fiyatını gösterir.";
  }
  const yaz = (x) => typeof x === "number" ? x.toFixed(2).replace(".", ",") : x === "●" ? "evet" : x;
  const indir = u.dene(async () => { const d = await u.istek("belge_yaz", { proje_adi: u.proje().ad, ad: `ptf-tahmini-${gunler[0]}-${n}-gun.csv`, metin: [[p.sentetik ? "Uydurma geçmişten PTF tahmini, TL/MWh" : "PTF tahmini, TL/MWh"], baslikSatiri, ...csv].map((s) => s.map(yaz).join(";")).join("\r\n") + "\r\n", goster: true }); u.bildir(`Tablo yazıldı: ${d.dosya}`); });
  return acilir("ptf-tablo-karti", `Tahmin tablosu: ${tarihYaz(gunler[0])}${n > 1 ? ` - ${tarihYaz(gunler.at(-1))}` : ` ${GUN_ADI(gunler[0])}`}, TL/MWh`, true, h("div", { class: `tablo${n > 7 ? " uzun" : ""}`, id: "ptf-tablo" }, h("table", {}, bas(baslikSatiri), h("tbody", {}, govde))), not(aciklama), h("button", { onclick: indir }, "Excel tablosu yaz"));
}
const YONTEM_ANLAMI = [["Kapsamlı", "Her saat için ayrı bir denklem kurar. Son günlerin fiyatına, hafta gününe, tatile, mevsime ve verdiyseniz gaz, talep, su, kur, yük, rüzgâr ve güneşe bakar."], ["Bütün saatler", "Bir saatin fiyatını, önceki günlerin 24 saatinin hepsinden öğrenir. Yarının yük, rüzgâr ve güneş tahminini bugünküyle ve geçen haftakiyle birlikte görür. Beş ayrı geçmiş uzunluğuyla öğrenip ortalamasını alır."], ["Birleşim", "Üç hesabın ağırlıklı ortalamasını alır; biri yanılınca öbürleri dengeler."], ["Regresyon", "Aynı saatin 1, 2, 3 ve 7 gün önceki fiyatından ve dünün özetinden denklem kurar."], ["Benzer gün", "Salı-cuma için dünü, öbür günler için geçen haftanın aynı gününü kopyalar."], ["Son dört hafta", "Son dört haftanın aynı gününün ortalamasını alır."], ["Mevsim", "Yılın aynı ayının hafta içi, cumartesi ve pazar ortalamasını, son sekiz haftanın fiyat düzeyine getirir."]];
function ekNotu(p, r, ek) {
  if (!ek.length) return "Yalnız fiyat geçmişi var. Aşağıdan yarının yük, rüzgâr ve güneş tahminini ekleyebilirsiniz; işe yarayıp yaramadığı sınav sonucunda görünür.";
  const adlar = (l) => l.map((x) => x[1]).join(", "), kullanilan = ek.filter(([k]) => r?.kullanilan_ek.includes(k)), esneklik = ek.filter((x) => !kullanilan.includes(x) && r?.senaryo.veriden.includes(x[0])), duran = ek.filter((x) => !kullanilan.includes(x) && !esneklik.includes(x));
  return `${p.sentetik ? "Uydurma ek" : "Ek"} veriler. ${kullanilan.length ? `Bu tahminde kullanılan: ${adlar(kullanilan)}. ` : ""}${esneklik.length ? `Yalnız "Ya şöyle olursa?" değişiminin etkisini ölçmekte kullanılan: ${adlar(esneklik)}. ` : ""}${duran.length ? `Yüklü ama bu tahminde kullanılmayan: ${adlar(duran)}.` : ""}`;
}
function nasil(p, r) {
  const adim = (b, m) => h("li", {}, h("b", {}, b + " "), m), basit = r?.yontemler.find(([ad]) => ad.startsWith("Benzer gün")), anlam = r && YONTEM_ANLAMI.find(([ad]) => r.yontem.startsWith(ad))?.[1];
  const ek = p && [...SAATLIK.filter(([k]) => p.saatlik?.[k]).map(([k, a]) => [k, `${a} tahmini`]), ...ETKENLER.filter(([k]) => p.etken?.degerler?.[k]).map(([k, a]) => [k, a.toLocaleLowerCase("tr")])];
  return acilir("ptf-nasil-karti", "Bu tahmin nasıl yapılıyor?", true, h("ol", { id: "ptf-nasil" },
    adim("Geçmişe bakar.", p ? `${p.sentetik ? "Uydurma" : p.kaynak === "epias" ? "EPİAŞ'tan alınan" : "Yüklediğiniz"} ${sayi(p.fiyat_tl_mwh.length / 24)} günün saatlik fiyatı okunur.` : "EPİAŞ'ın yayımladığı saatlik fiyat geçmişini siz yüklersiniz."),
    adim("Kendini sınar.", r?.deneme_sayisi ? `Geçmişten ${r.deneme_sayisi} gün seçer. O günü bilmiyormuş gibi, yalnız öncesine bakarak tahmin eder ve gerçek fiyatla karşılaştırır.` : r ? "Geçmiş kısa olduğu için deneme yapılamadı." : "Geçmişteki günleri, yalnız öncesine bakarak tahmin eder ve gerçek fiyatla karşılaştırır."),
    adim("Yöntemi seçer.", r ? `${r.uymayan_yontem ? `Seçtiğiniz yöntem (${r.uymayan_yontem.replace(/ \(.*/, "")}) bu geçmiş ve süreye uymuyor. ` : ""}${{ istenen: "Yöntemi siz seçtiniz", uzun_donem: "62 günden uzun tahminde mevsim ortalaması kullanılır", deneme: "En az yanılan yöntem kullanılır", kisa_gecmis: "Geçmiş yöntemleri denemeye yetmiyor, deneme yapılmadan basit yöntem kullanılır" }[r.secim]}: ${r.yontem.replace(/ \(.*/, "")}. ${anlam ?? ""}` : "Yedi yöntemden en az yanılanı kullanır."),
    adim("Hata payını yazar.", r?.mae != null ? `Denemelerde bir saatte ortalama ${birimli(r.mae, "TL/MWh")} yanıldı${basit && r.mae < basit[1] ? `; yalnız eski günü kopyalasaydı ${birimli(basit[1], "TL/MWh")} yanılacaktı` : ""}.` : r ? "Bu yöntem denenemediği için hata payı bilinmiyor." : "Denemelerdeki ortalama yanılmayı ve buradan bulunan düşük ve yüksek tahmini yazar."),
    adim("Sınırı uygular.", `Resmî tatiller ayrıca hesaba katılır. Fiyat ${p?.ayar?.tavan_tl_mwh ? `yazılı tavanı (${birimli(p.ayar.tavan_tl_mwh, "TL/MWh")})` : "tavanı"} geçemez.`)),
    p && not(ekNotu(p, r, ek)),
    r && r.yontemler.length > 1 && h("details", {}, h("summary", {}, "Yöntemlerin sınav sonucu"), tablo(["Yöntem", "Ortalama yanılma, TL/MWh"], r.yontemler.map(([ad, x]) => [ad.replace(/ \(.*/, ""), sayi(x)]))));
}

// tam: ayrıntı bitmeden ekran verilmez (rapor)
export async function ptfEkrani({ tam = false } = {}) {
  const p = u.proje().ptf;
  if (!p) return [baslik("ptf", "PTF tahmini"), ornekHaftaKarti(), h("p", {}, "Yarının, haftanın, ayın veya yılın fiyatını tahmin eder ve saat saat tablo olarak gösterir. Üretim planı bu fiyata göre yapılır."), bilgi("Tahmin için önce geçmiş fiyat gerekir: EPİAŞ dosyasını seçin ya da yalnız denemek için uydurma geçmiş kullanın."), kart("Geçmiş fiyatlar", gecmisGirisi()), nasil(null, null)];
  const gun = p.fiyat_tl_mwh.length / 24, son = gunEkle(p.ilk_gun, gun);
  // Üstteki tablo, Piyasa ekranındakiyle aynı hesaptan gelir
  const v = await u.istek("epias_goster", { gun: 7 }), hafta = await haftaTahmini(p, v.yarin.gun);
  const ust = baslik("ptf", "PTF tahmini", hafta.v && h("button", { class: "ana", id: "ptf-hafta-kullan", onclick: u.dene(() => u.fiyatiKullan(hafta.v.gunler[0].tarih, hafta.v.gunler.flatMap((g) => g.fiyat), "Haftanın fiyatı", haftaKaynagi(p, hafta.v))) }, "Bu haftayı modelde kullan"));
  // Ayrıntının denemeleri birkaç saniye sürer; tablo onu beklemez. Ayrıntı ekranda duruyorsa (süre veya ayar değişti) yenisi beklenir, sayfa zıplamaz
  const alt = h("div", { id: "ptf-ayrinti" }, h("p", { class: "bilgi", role: "status" }, "Ayrıntılar hesaplanıyor…")), dolu = ayrinti(p).then((l) => alt.replaceChildren(...l), (e) => alt.replaceChildren(h("p", { class: "bilgi hata" }, e.message)));
  if (tam || document.querySelector("#ptf-ayrinti .konular") || saklanan.ptf_tahmin?.anahtar === JSON.stringify(tahminGirdisi(p))) await dolu;
  return [ust, not(`Geçmiş: ${tarihYaz(p.ilk_gun)} - ${tarihYaz(gunEkle(son, -1))}, ${sayi(gun)} gün.` + (p.sentetik ? " Bu geçmiş uydurmadır." : "")),
    p.sentetik && bilgi("Aşağıdaki sayılar uydurma geçmişten gelir, gerçek PTF tahmini değildir. Gerçek tahmin için EPİAŞ dosyanızı yükleyin."),
    eskiFiyat(v, p), hafta.kart, alt];
}
const tahminGirdisi = (p) => ({ ptf: p, gun: ufuk });
// Tablonun altındaki konular: başka süreler, yöntemin sınavı, fiyatı oynatanlar, veri ve ayarlar
async function ayrinti(p) {
  const gun = p.fiyat_tl_mwh.length / 24, son = gunEkle(p.ilk_gun, gun), kopya = (g) => u.dene(() => u.fiyatiKullan(gunEkle(p.ilk_gun, gun - g), p.fiyat_tl_mwh.slice(-24 * g), g === 1 ? "Son günün fiyatı" : "Son haftanın fiyatı"));
  let r = null, a = null, hata = null;
  try { [r, a] = await Promise.all([sor("ptf_tahmin", tahminGirdisi(p)), sor("ptf_analiz", { ptf: { ...p, ayar: {} } })]); } catch (e) { hata = e.message; }
  const sec = h("select", { id: "ptf-ufuk", onchange: () => { ufuk = +sec.value; u.ciz(); } }, UFUKLAR.map(([v, ad]) => h("option", { value: v, selected: v === ufuk }, ad))), oran = h("div", {});
  const ozel = r ? r.gunler.map((t, i) => [t, i]).filter(([t]) => t !== "Normal gün").slice(0, 8) : [];
  const iyi = r?.basit_mae && r.mae < r.basit_mae ? 1 - r.mae / r.basit_mae : 0, d = r?.deneme, haftalik = a?.hafta_saat, tum = a && ort(haftalik.filter(Boolean).flat());
  const yontemler = r?.yontemler.length > 0 && paylar({ baslik: "Yöntemlerin denemedeki ortalama hatası", birim: "TL/MWh", satirlar: r.yontemler.map(([ad, x]) => [ad.replace(/ \(.*/, ""), x]), pay: false });
  const giris = [h("div", { class: "ikili" }, r && a ? kart("Tahmin ayarları ve senaryo", ...ptfAyarlari(p), not(`Etkiler, etken %10 artınca: ${ETKENLER.map(([k, ad]) => `${ad.toLocaleLowerCase("tr")} ${a.esneklik[k] < 0 ? "-" : "+"}${yuzde(Math.abs(1.1 ** a.esneklik[k] - 1), 1)}${a.olculen.includes(k) ? " (ölçüldü)" : " (varsayım)"}`).join(", ")}.`)) : kart("Tahmin ayarları", ...ptfAyarlari(p)),
    saatlikGirisi(p, son), etkenGirisi(p), kart("Tahmin yerine gerçekleşen fiyatı kullan", h("div", { class: "ust" }, h("button", { onclick: kopya(1) }, "Son günü kopyala"), gun >= 7 && h("button", { onclick: kopya(7) }, "Son haftayı kopyala")))),
    h("details", { class: "kart" }, h("summary", {}, "Geçmiş fiyatları değiştir"), gecmisGirisi())];
  return konular("ptf", !r ? [["Veri ve ayarlar", [h("p", { class: "bilgi hata" }, hata), ...giris]]] : [
      ["Başka süreler ve grafik", [h("div", { class: "ust", style: "margin-top:14px" }, h("label", { for: "ptf-ufuk" }, "Tahmin süresi"), sec, h("button", { onclick: u.dene(() => u.fiyatiKullan(r.baslangic, r.tahmin, "Tahmin")) }, "Tahmini modelde kullan")),
        not(`Bu bölüm elinizdeki son fiyattan sonraki günden, ${tarihYaz(son)} gününden başlar ve yöntemi seçtiğiniz süreye göre sınar. Bu yüzden üstteki 7 günlük tablodan biraz farklı sayı verebilir.`),
        acilir("ptf-tahmin", `Tahmin: ${UFUKLAR.find((x) => x[0] === ufuk)[1]}`, true, h("div", { class: "olculer", style: "margin-top:0" }, olcu("Ortalama tahmin", ...birimIkili(ort(r.tahmin), "TL/MWh")), r.mae !== null && olcu("Ortalama hata", sayi(r.mae), `TL/MWh${r.mae_orani !== null ? ` (${yuzde(r.mae_orani, 1)})` : ""}`), iyi > 0.005 && olcu("Dünü kopyalamaktan", yuzde(iyi), "daha isabetli"), r.kapsama !== null && olcu("Aralığın tuttuğu saatler", yuzde(r.kapsama))),
      tahminGrafigi(p, r, gun), not(`Yöntem: ${r.yontem}. ` + (r.deneme_sayisi ? `Hata, geçmişteki ${r.deneme_sayisi} günde yalnız o günden önceki veriyle yapılan denemelerden ölçüldü.` : "Geçmiş kısa olduğu için hata payı ölçülemedi.")),
      ozel.length > 0 && bilgi(`Bu dönemde: ${ozel.map(([t, i]) => `${tarihYaz(gunEkle(son, i)).slice(0, 5)} ${t.toLocaleLowerCase("tr")}`).join(", ")}. Tahmin bu günleri tatil gibi hesaplar.`),
      ufuk > 14 && bilgi(`Uzun dönem tahmini saatlik iniş çıkışı değil, ortalamayı verir.${gun < 365 ? " Geçmiş bir yıldan kısa olduğu için mevsim etkisi yok." : ""}`),
      r.senaryo.etkiler.length > 0 && bilgi(r.senaryo.etkiler.map(([ad, x, , e]) => `${ad} ${x > 0 ? "+" : "-"}${yuzde(Math.abs(x))}: fiyat ${e > 0 ? "+" : "-"}${yuzde(Math.abs(e), 1)}`).join(". ") + ".")),
        tahminTablosu(p, r, son), kart(r.ortalamalar.birim === "Ay" ? "Tahmin, aylara göre" : r.ortalamalar.birim === "Hafta" ? "Tahmin, haftalara göre" : "Tahmin, günlere göre", tablo([r.ortalamalar.birim, "Ortalama", "Ucuz saat", "Pahalı saat"], r.ortalamalar.satirlar.map(([x, ...y]) => [x, ...y.map((z) => sayi(z))])))]],
      ["Yöntem ve sınavı", [nasil(p, r), d && acilir("ptf-dogruluk", "Tahmin ne kadar doğru?", true, h("div", { class: "olcu-tablosu" }, tablo(["Ölçü", "Değer", "Anlamı"], OLCULER(d.olculer)))),
        h("div", { class: "ikili" }, d && yontemler && acilir("ptf-yontem", "Yöntemlerin karşılaştırması", true, yontemler), d && acilir("ptf-deneme", "Denemede tahmin ve gerçek", true, zamanGrafikleri(d.gunler, [{ ad: "Denemede tahmin ve gerçek", birim: "TL/MWh", basamak: 0, boy: 210, seriler: [{ ad: "Gerçek", renk: RENK.koyu, veri: d.gercek }, { ad: "Tahmin", renk: RENK.mavi, veri: d.tahmin }] }], { en: 480 }).el),
          d && acilir("ptf-saat-hata", "Hangi saatte ne kadar yanılıyor?", true, cubuk({ baslik: "Saate göre ortalama hata", birim: "TL/MWh", etiketler: Array.from({ length: 24 }, (_, i) => String(i)), seriler: [{ ad: "Ortalama hata", renk: RENK.turuncu, veri: d.saat_mae }] }))),
        d && h("div", { class: "ikili" },
      acilir("ptf-sacilim", "Gerçek fiyat ve tahmin", false, sacilim({ baslik: "Saat saat karşılaştırma", birim: "TL/MWh", xAd: "Gerçek", yAd: "Tahmin", noktalar: d.sacilim, not: "Her nokta bir saattir. Çizgiye yakın nokta doğru tahmindir." })),
      d.gun_mae.length > 1 && acilir("ptf-gun-hata", "Kaç gün sonrası ne kadar yanılıyor?", true, cubuk({ baslik: "Kaç gün sonrası ne kadar yanılıyor?", birim: "TL/MWh", etiketler: d.gun_mae.map((_, i) => `${i + 1}`), seriler: [{ ad: "Seçilen yöntem", renk: RENK.mavi, veri: d.gun_mae }, { ad: "Kopyalama", renk: RENK.turuncu, veri: d.gun_mae_basit }], not: "Alt eksen: tahminin kaçıncı günü." })))]],
      ["Fiyatı ne oynatıyor?", [r.neden && acilir("ptf-neden", "Yarının fiyatını ne oynatıyor?", true, katkilar({ baslik: "Yarının fiyatını ne oynatıyor?", birim: "TL/MWh, ortalama güne göre", satirlar: r.neden.slice(1) }), not(`Ortalama gün ${birimli(r.neden[0][1], "TL/MWh")}. Mavi yükseltir, turuncu düşürür.`)),
        acilir("ptf-hafta-saat", "Haftanın hangi saati pahalı?", true, isi({ baslik: "Hafta günü ve saat", birim: "TL/MWh", birimNotu: ", ortalamadan fark", etiket: "", satirlar: GUNLER, sutunlar: Array.from({ length: 24 }, (_, i) => i), hucreler: haftalik.map((s, k) => s ? s.map((x, i) => ({ deger: x - tum, metin: `${GUNLER[k]} ${i}:00, ${birimli(x, "TL/MWh")}` })) : Array(24).fill(null)) }),
      not(`Son yılda ortalama ${birimli(tum, "TL/MWh")}. Gün içinde en pahalı ve en ucuz saat arasında ortalama ${birimli(a.gun_ici_fark, "TL")} fark var.` + (a.dusuk_saat_orani > 0.001 ? ` Saatlerin ${yuzde(a.dusuk_saat_orani, 1)} kadarında fiyat sıfıra yakın.` : "") + (a.tavanda_saat_orani > 0.002 ? ` Saatlerin ${yuzde(a.tavanda_saat_orani, 1)} kadarında fiyat en yüksek değerdeydi.` : ""))),
        h("div", { class: "ikili" }, acilir("ptf-aylar", "Aylara göre ortalama fiyat", true, cubuk({ baslik: "Ay ortalaması", birim: "TL/MWh", etiketler: a.aylar.map((x) => x[0]), seriler: [{ ad: "Fiyat", renk: RENK.mavi, veri: a.aylar.map((x) => x[1]) }] })), a.tatiller.length > 0 && kart("Tatiller fiyatı nasıl değiştirdi?", tablo(["Gün", "Sayı", "Normal iş gününe göre"], a.tatiller.map(([ad, n, f]) => [ad, sayi(n), `${f < 0 ? "-" : "+"}${yuzde(Math.abs(f))}`]))))]],
      ["Tahminle çalışmak", [kart("Tahminle çalışmak ne kadar gelir kaybettirir?", not("Son 14 gün için bir gün önceki tahminle plan kurulur ve gerçek fiyatla satılır. Sonuç, fiyatı önceden bilen planla karşılaştırılır. Modelin ilk 24 saatindeki su kullanılır."),
        h("button", { onclick: u.dene(async () => {
          oran.replaceChildren(not("Hesaplanıyor"));
          try {
            const o = await u.istek("ptf_oran", { ptf: p, proje: u.modelVerisi() });
            oran.replaceChildren(h("p", {}, `Tahminle yapılan plan, fiyatı bilen planın gelirinin ${yuzde(o.oran, 1)} kadarını getirdi (${o.gun} gün). Benzer günü kopyalasaydınız bu oran ${yuzde(o.basit_tl / o.bilen_tl, 1)} olurdu.`), h("button", { onclick: () => { u.degistir((x) => { const v = Math.max(0.01, +o.oran.toFixed(3)); if (x.ekonomi) x.ekonomi.gelir_gerceklesme_orani = v; if (x.fizibilite) x.fizibilite.gerceklesme_orani = v; }); u.bildir("Gelir gerçekleşme oranı yatırım hesabına yazıldı."); } }, "Bu oranı yatırım hesabında kullan"));
          } catch (e) { oran.replaceChildren(h("p", { class: "bilgi hata" }, e.message)); }
        }) }, "Son 14 günde dene"), oran)]],
      ["Veri ve ayarlar", giris]]);
}
