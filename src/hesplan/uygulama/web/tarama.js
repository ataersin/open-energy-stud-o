// Parametre taraması, hassasiyet ve belirsizlik. Her deneme planı yeniden çözer. Kurallar: docs/kararlar/0031-tarama.md
import { baslik, bilgi, kart, not } from "./ekranlar.js";
import { cubuk, egri, h, katkilar, RENK, sayi } from "./grafik.js";
import { birimi, basligi, olcuDeger } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const TURLER = [["tarama", "Tarama"], ["hassasiyet", "Hassasiyet"], ["belirsizlik", "Belirsizlik"]];
const ayar = { tur: "tarama", parametre: "akis", alt: 70, ust: 130, adim: 7, pay: 10, adet: 100, tohum: 1, akis: 25, fiyat: 15, korelasyon: 0 };
const sonuclar = new Map();
const parametreler = () => { const m = u.proje().santraller[u.secili()].santral.makine; return Object.entries(u.acilis().tarama).filter(([k]) => ["akis", "fiyat", "oynaklik"].includes(k) || !m?.uniteler && (k !== "start_gideri_tl" || m?.start_gideri_tl > 0)); };
const anahtar = () => { const { tur, parametre, alt, ust, adim, pay, adet, tohum, akis, fiyat, korelasyon } = ayar; return JSON.stringify([u.projeNo(), u.modelMetni(), u.secili(), tur, ...(tur === "tarama" ? [parametre, alt, ust, adim] : tur === "hassasiyet" ? [pay] : [adet, tohum, akis, fiyat, korelasyon])]); };
const yuzde = (kat) => `%${sayi(100 * kat, 1).replace(/,0$/, "")}`;

async function hesapla() {
  const k = anahtar(), a = { ...ayar }, model = u.model(), santral = u.secili(), senaryo = u.senaryoAdi(), motor = u.acilis().motor, proje = u.proje().ad;
  let katlar;
  if (a.tur === "tarama") katlar = Array.from({ length: a.adim }, (_, i) => ({ [a.parametre]: (a.alt + (a.ust - a.alt) * i / (a.adim - 1)) / 100 }));
  else if (a.tur === "hassasiyet") katlar = [{}, ...parametreler().flatMap(([ad]) => [-1, 1].map((y) => ({ [ad]: 1 + y * a.pay / 100 })))];
  else katlar = await u.istek("tarama_ornekle", { adet: a.adet, tohum: a.tohum, sapma: { akis: a.akis / 100, fiyat: a.fiyat / 100 }, korelasyon: a.korelasyon });
  if (a.tur === "tarama" && !(a.ust > a.alt)) throw new Error("Taramanın sonu başından büyük olmalı.");
  // Santral adı, temel model ve künye başta alınır; hesap sürerken başka senaryo açılabilir
  const kunye = await u.istek("tarama_kunyesi", { model }), santralAdi = model.santraller[santral].ad;
  const satirlar = [], durdu = await u.denemeler(katlar.map((x) => ({ model, katlar: x, santral })), (i, deger, hata) => satirlar.push({ katlar: katlar[i], deger, hata }));
  const r = { a, satirlar, durdu, istenen: katlar.length, senaryo, santral: santralAdi, sira: santral + 1, motor, model, kunye, proje };
  const iyi = satirlar.filter((s) => s.deger);
  if (a.tur === "belirsizlik" && iyi.length > 1) { r.gelir = await u.istek("tarama_dagilim", { degerler: iyi.map((s) => s.deger.gelir_tl) }); r.enerji = await u.istek("tarama_dagilim", { degerler: iyi.map((s) => s.deger.enerji_mwh) }); }
  if (satirlar.length) { if (sonuclar.size > 20) sonuclar.clear(); sonuclar.set(k, r); }
  if (u.gorunum() === "tarama") u.ciz();
}

export function taramaEkrani() {
  const p = parametreler(), is = u.ilerleme(), r = sonuclar.get(anahtar()), degis = (o) => { Object.assign(ayar, o); u.ciz(); };
  if (!p.some(([k]) => k === ayar.parametre)) ayar.parametre = "akis";
  const alan = (k, ek) => u.sayiAlani({ ...ek, deger: ayar[k], kaydetme: true, yaz: (x) => { ayar[k] = x; setTimeout(u.ciz, 0); } });
  const sec = h("select", { id: "tr-parametre", onchange: () => degis({ parametre: sec.value }) }, p.map(([k, [ad]]) => h("option", { value: k, selected: k === ayar.parametre }, ad)));
  const girdiler = { tarama: () => [h("div", { class: "alan genis" }, h("label", { for: "tr-parametre" }, "Değişen girdi"), sec), alan("alt", { ad: "Taramanın başı", birim: "%, bugünkü değerin", alt: 0, ust: 1000 }), alan("ust", { ad: "Taramanın sonu", birim: "%, bugünkü değerin", alt: 0, ust: 1000 }), alan("adim", { ad: "Nokta sayısı", birim: "", alt: 2, ust: 50, tam: true })],
    hassasiyet: () => [alan("pay", { ad: "Her girdiyi değiştir", birim: "%", alt: 0.1, ust: 90 })],
    belirsizlik: () => [alan("adet", { ad: "Deneme sayısı", birim: "", alt: 10, ust: 2000, tam: true }), alan("akis", { ad: "Gelen suyun belirsizliği", birim: "%", alt: 0, ust: 200, ipucu: "Standart sapma / ortalama" }), alan("fiyat", { ad: "Fiyatın belirsizliği", birim: "%", alt: 0, ust: 200, ipucu: "Standart sapma / ortalama" }),
      alan("korelasyon", { ad: "Log korelasyon", birim: "-1 ile 1", alt: -1, ust: 1, ipucu: "Su ve fiyat katsayılarının logaritmaları arasındaki korelasyon. Bol suda fiyat düşüyorsa eksi yazın. Belirsizliklerden biri sıfırsa etkisi yoktur." }), alan("tohum", { ad: "Tohum", birim: "", alt: 0, ust: 1e9, tam: true, ipucu: "Aynı tohum aynı denemeleri verir" })] }[ayar.tur]();
  const aciklama = { tarama: "Seçilen girdi adım adım değişir, öbürleri aynı kalır. Her noktada plan yeniden çözülür.", hassasiyet: "Her girdi tek başına azaltılıp artırılır. Girdilerin birlikte değişmesinin etkisi bunların toplamı değildir.",
    belirsizlik: "Dönemin bütün suyu ve bütün fiyatı birer katsayıyla çarpılır. Katsayılar ortalaması 1 olan lognormal dağılımdan, yazdığınız tohumla çekilir. Belirsizlik ve korelasyon varsayımdır, sizin verinize göre değiştirin." }[ayar.tur];
  return [baslik("kiyas", "Tarama ve belirsizlik", h("div", { role: "group", "aria-label": "Hesap türü", class: "secmeli" }, TURLER.map(([k, ad]) => h("button", { "aria-pressed": String(ayar.tur === k), onclick: () => degis({ tur: k }) }, ad)))),
    not(aciklama), kart(null, h("div", { class: "izgara" }, h("div", {}, girdiler)), h("div", { class: "ust", style: "margin-top:12px" }, h("button", { class: "ana", disabled: !!is, onclick: u.dene(hesapla) }, "Denemeleri çöz"),
      is && h("progress", { id: "tr-ilerleme", max: is.toplam, value: is.biten, "aria-label": "Biten deneme" }), is && h("span", {}, `${is.biten} / ${is.toplam} bitti`))),
    ...(r ? sonuc(r) : [])];
}

const PARAMETRE = (k) => u.acilis().tarama[k];
const HATA = { cozumsuz: "sınırlara uyan plan yok", girdi: "geçersiz girdi", teknik: "teknik hata" };
function sonuc(r) {
  const iyi = r.satirlar.filter((s) => s.deger), hatali = r.satirlar.length - iyi.length, n = r.satirlar.length;
  const ust = [n < r.istenen && bilgi(`Hesap durduruldu: ${r.istenen} denemeden ${n} tanesi bitti. Aşağıdaki sonuç yalnız bunlar içindir.`),
    hatali > 0 && bilgi(`${n} denemenin ${hatali} tanesi sonuç vermedi: ${Object.entries(HATA).map(([k, ad]) => [r.satirlar.filter((s) => s.hata?.tur === k), ad]).filter(([l]) => l.length).map(([l, ad]) => `${l.length} ${ad} (ilk neden: ${l[0].hata.metin})`).join("; ")}. ${r.a.tur === "belirsizlik" ? "Ortalama ve yüzdelikler yalnız çözülen denemelerdendir, bu yüzden iyimser olabilir." : ""}`)];
  const indir = h("button", { onclick: u.dene(() => csv(r)) }, "Excel dosyası (CSV)");
  if (!iyi.length) return [...ust, h("div", { class: "ust" }, indir)];
  const govde = { tarama: taramaSonucu, hassasiyet: hassasiyetSonucu, belirsizlik: belirsizlikSonucu }[r.a.tur](r, iyi);
  return [...ust, ...govde, h("div", { class: "ust" }, indir), not("Her denemede plan o denemenin suyunu ve fiyatını önceden bilir. Gerçek işletmede geleceği bilmeden karar verildiği için gelir bundan azdır.")];
}
const tablo = (basliklar, satirlar) => h("div", { class: "tablo uzun" }, h("table", { id: "tr-tablo" }, h("thead", {}, h("tr", {}, basliklar.map((x) => h("th", {}, basligi(x))))), h("tbody", {}, satirlar.map((s) => h("tr", {}, s.map((x) => h("td", {}, x)))))));
function taramaSonucu(r, iyi) {
  const [ad, birim] = PARAMETRE(r.a.parametre), b = birim === "TL" ? 0 : 2, ciz = (baslik2, birim2, f, basamak, renk) => kart(null, egri({ baslik: baslik2, birim: birim2, xBirim: birim, basamak, xBasamak: b, sifirdan: false, seriler: [{ ad: baslik2, renk, noktalar: iyi.map((s) => [s.deger.deger, f(s.deger)]) }] }));
  return [h("div", { class: "ikili" }, ciz("Gelir", "bin TL", (d) => d.gelir_tl / 1e3, 1, RENK.mavi), ciz("Enerji", "MWh", (d) => d.enerji_mwh, 1, RENK.turuncu)),
    kart(null, tablo([`${ad} (${birim})`, "Bugünküne göre", "Gelir TL", "Enerji MWh", "Savak hm³", "Bir önceki noktaya göre gelir TL"], r.satirlar.map((s, i) => { const o = r.satirlar[i - 1]?.deger, kat = yuzde(s.katlar[r.a.parametre]); return s.deger ? [sayi(s.deger.deger, b), kat, olcuDeger(s.deger.gelir_tl, "TL"), sayi(s.deger.enerji_mwh, 1), olcuDeger(s.deger.savak_hm3, "hm³", 3), o ? olcuDeger(s.deger.gelir_tl - o.gelir_tl, "TL") : "-"] : ["-", kat, HATA[s.hata.tur], "-", "-", "-"]; })))];
}
function hassasiyetSonucu(r) {
  const temel = r.satirlar[0].deger;
  if (!temel) return [];
  const ad = (s) => { const [[k, kat]] = Object.entries(s.katlar); return `${PARAMETRE(k)[0]} ${kat > 1 ? "+" : "−"}%${sayi(100 * Math.abs(kat - 1), 1).replace(/,0$/, "")}`; }, satirlar = r.satirlar.slice(1);
  return [kart(null, katkilar({ baslik: "Gelirdeki değişim", birim: "bin TL", basamak: 1, satirlar: satirlar.filter((s) => s.deger).map((s) => [ad(s), (s.deger.gelir_tl - temel.gelir_tl) / 1e3]) })),
    kart(null, tablo(["Değişiklik", "Gelir TL", "Gelir farkı TL", "Gelir farkı %", "Enerji farkı MWh"], [["Bugünkü değerler", olcuDeger(temel.gelir_tl, "TL"), "-", "-", "-"], ...satirlar.map((s) => s.deger ? [ad(s), olcuDeger(s.deger.gelir_tl, "TL"), olcuDeger(s.deger.gelir_tl - temel.gelir_tl, "TL"), Math.abs(temel.gelir_tl) > 1 ? sayi(100 * (s.deger.gelir_tl / temel.gelir_tl - 1), 2) : "-", sayi(s.deger.enerji_mwh - temel.enerji_mwh, 1)] : [ad(s), HATA[s.hata.tur], "-", "-", "-"])]))];
}
function belirsizlikSonucu(r) {
  if (!r.gelir) return [bilgi("Dağılım için en az iki denemenin çözülmesi gerekir.")];
  const satir = (ad, d, b, birim) => [`${ad} (${birim})`, sayi(d.ortalama, b), `± ${sayi(1.96 * d.ortalama_hatasi, b)}`, sayi(d.p90, b), sayi(d.p50, b), sayi(d.p10, b)];
  const g = r.gelir;
  return [kart(null, tablo(["", "Ortalama", "Ortalamanın örnekleme hatası (%95)", "P90", "P50", "P10"], [satir("Gelir", g, 0, "TL"), satir("Enerji", r.enerji, 1, "MWh")]), not(`P90, denemelerin %90'ında aşılan değerdir. ${g.adet} deneme, tohum ${r.a.tohum}, su belirsizliği %${sayi(r.a.akis)}, fiyat belirsizliği %${sayi(r.a.fiyat)}, log korelasyon ${sayi(r.a.korelasyon, 2)}.${g.adet < 100 ? " 100 denemeden azında P90 ve P10 kaba kalır." : ""}`)),
    kart(null, cubuk({ baslik: "Gelirin dağılımı", birim: "deneme", etiketler: g.sayi.map((_, i) => olcuDeger((g.sinir[i] + g.sinir[i + 1]) / 2e3, "bin TL")), seriler: [{ ad: "Deneme", renk: RENK.mavi, veri: g.sayi }], not: `Yatay eksen gelirdir, ${birimi("bin TL")}.` }))];
}
async function csv(r) {
  const s = (x) => typeof x === "number" ? String(+x.toPrecision(12)).replace(".", ",") : `"${String(x ?? "").replaceAll('"', '""')}"`, adlar = [...new Set(r.satirlar.flatMap((x) => Object.keys(x.katlar)))], kok = `${r.a.tur}-${r.sira}-${r.kunye.model.slice(0, 8)}`, modelDosyasi = `${kok}-model.json`;
  const kosul = { tarama: [["Değişen girdi", PARAMETRE(r.a.parametre)[0]]], hassasiyet: [["Değişim %", r.a.pay]], belirsizlik: [["Tohum", r.a.tohum], ["Su belirsizliği %", r.a.akis], ["Fiyat belirsizliği %", r.a.fiyat], ["Katsayı logaritmalarının korelasyonu", r.a.korelasyon], ["Dağılım", "ortalaması 1 olan lognormal"], ["Sayı üreteci", r.kunye.uretec]] }[r.a.tur];
  const satirlar = [["Senaryo", r.senaryo], ["Santral", r.santral], ["Santralin temel modeldeki sırası", r.sira], ...kosul, ["Hesap motoru", `${r.motor.surum} (${r.motor.parmak_izi}), ${r.motor.cozucu}`], ["Çözücü ayarları", Object.entries(r.kunye.ayarlar).map((x) => x.join(" = ")).join(", ")], ["Temel modelin parmak izi", r.kunye.model], ["Temel model dosyası", modelDosyasi], ["İstenen deneme", r.istenen], [], ["Deneme", ...adlar.map((k) => `${PARAMETRE(k)[0]}, kat`), "Gelir TL", "Enerji MWh", "Savak hm³", "Durum", "Neden"],
    ...r.satirlar.map((x, i) => [i + 1, ...adlar.map((k) => x.katlar[k] ?? 1), ...(x.deger ? [x.deger.gelir_tl, x.deger.enerji_mwh, x.deger.savak_hm3, "çözüldü", ""] : ["", "", "", HATA[x.hata.tur], x.hata.metin])])];
  await u.istek("belge_yaz", { proje_adi: r.proje, ad: modelDosyasi, metin: JSON.stringify(r.model) });
  const dosya = await u.istek("belge_yaz", { proje_adi: r.proje, ad: `${kok}.csv`, metin: satirlar.map((x) => x.map(s).join(";")).join("\r\n") + "\r\n", goster: true });
  u.bildir(`Tablo yazıldı: ${dosya.dosya}`);
}
