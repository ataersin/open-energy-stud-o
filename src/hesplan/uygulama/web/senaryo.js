// Senaryolar: liste, kopyalama, farklar, toplu çözüm ve karşılaştırma ekranı.
// Etkin senaryonun girdisi projenin üst düzeyindedir. Kurallar: docs/kararlar/0030-senaryolar.md
import { baslik, bilgi, kart, not } from "./ekranlar.js";
import { ciftEksen, RENKLER } from "./cizelge.js";
import { cubuk, h, sayi } from "./grafik.js";
import { planKiyasi } from "./kosular.js";
import { bag, kollu } from "./topoloji.js";
import { birimi, basligi, seriCevir, olcuDeger } from "./olcu.js";

let u;
const MN = 1e6;
export const bagla = (uygulama) => { u = uygulama; };
const ORTAK = ["surum", "ad", "yol", "calismalar", "senaryolar", "senaryo", "kosular", "haftalar"];  // etkin senaryonun girdisi olmayan alanlar
const kopya = (x) => JSON.parse(JSON.stringify(x));
export const etkin = () => u.proje().senaryolar.find((s) => s.id === u.proje().senaryo);
export const bul = (id) => u.proje().senaryolar.find((s) => s.id === id);
export const ustGirdi = (p) => Object.fromEntries(Object.entries(p).filter(([k]) => !ORTAK.includes(k)));
const girdisi = (s) => s.girdi ?? ustGirdi(u.proje());
export const sonuclari = (id = u.proje().senaryo) => u.proje().calismalar.filter((c) => c.senaryo === id);

// Varsayılan gösterilen sonuç: güncel olanların sonuncusu, yoksa en son kayıt
export const gosterilen = (id) => { const l = sonuclari(id); return l.findLast((c) => !u.eskilik(c) && !u.planDisiFark(c).length) ?? l.findLast((c) => !u.eskilik(c)) ?? l.at(-1); };

// Üst düzeydeki girdiyi eski senaryoya yazar, yeni senaryonunkini açar
export function yerDegistir(id) {
  const p = u.proje(), yeni = bul(id);
  etkin().girdi = ustGirdi(p);
  for (const k of Object.keys(ustGirdi(p))) delete p[k];
  Object.assign(p, yeni.girdi, { senaryo: id });
  delete yeni.girdi;
}
// Kayıtlı girdiyi ve sonucu sonradan değiştirmek hata verir
export function dondur(x) {
  if (x && typeof x === "object" && !Object.isFrozen(x)) { Object.freeze(x); Object.values(x).forEach(dondur); }
  return x;
}

// ---- Durum ----
const NEDEN = { model: "girdiler değişti", motor: "hesap motoru değişti", kunyesiz: "eski sürümle çözülmüş, künyesi yok", degismis: "kayıt dosyada değiştirilmiş" };
export const eskiNedeni = (c) => NEDEN[u.eskilik(c)] ?? "";
function durumu(s) {
  const c = gosterilen(s.id), hata = u.cozumHatasi(s);
  if (u.ilerleme()?.simdi === s.id) return ["Hesaplanıyor", "mavi", c];
  if (hata) return [`Çözülemedi: ${hata}`, "kotu", c];
  if (!c) return ["Hesaplanmadı", "", c];
  return u.eskilik(c) ? [`Eski sonuç: ${eskiNedeni(c)}`, "", c] : u.planDisiFark(c).length ? [`Plan güncel, değişen: ${u.planDisiFark(c).join(", ")}`, "", c] : ["Güncel", "iyi", c];
}

// ---- Senaryo işlemleri ----
async function sor(basligi, ad, aciklama, dugme) {
  const a = h("input", { id: "sn-ad", value: ad, maxlength: 60 }), b = h("input", { id: "sn-aciklama", value: aciklama, maxlength: 200 });
  const satir = (yazi, el) => h("div", { class: "alan genis" }, h("label", { for: el.id }, yazi), el);
  const c = await u.soru(basligi, [satir("Ad", a), satir("Açıklama", b)], [["Vazgeç", null], [dugme, () => ({ ad: a.value.trim(), aciklama: b.value.trim() }), true]]);
  if (c && !c.ad) throw new Error("Senaryoya bir ad verin.");
  return c;
}
const adVar = (ad, haric) => u.proje().senaryolar.some((s) => s !== haric && s.ad.toLocaleLowerCase("tr") === ad.toLocaleLowerCase("tr"));
function bosAd(ad) { let k = 1, yeni = `${ad} kopyası`; while (adVar(yeni)) yeni = `${ad} kopyası ${++k}`; return yeni; }
async function kopyala(s) {
  const c = await sor("Senaryoyu kopyala", bosAd(s.ad), "", "Kopyala ve aç");
  if (!c) return;
  if (adVar(c.ad)) throw new Error(`${c.ad} adında bir senaryo var. Başka bir ad verin.`);
  const yeni = { id: crypto.randomUUID(), ...c, ust: s.id, zaman: new Date().toISOString(), girdi: kopya(girdisi(s)) };
  u.proje().senaryolar.push(yeni);
  u.senaryoyaGec(yeni.id);
  u.bildir(`${c.ad} açıldı. Bundan sonraki değişiklikler yalnız bu senaryoyu etkiler.`);
}
async function duzenle(s) {
  const c = await sor("Senaryoyu düzenle", s.ad, s.aciklama, "Kaydet");
  if (!c) return;
  if (adVar(c.ad, s)) throw new Error(`${c.ad} adında bir senaryo var. Başka bir ad verin.`);
  Object.assign(s, c); u.degisti(); u.ciz();
}
async function sil(s) {
  const n = sonuclari(s.id).length;
  if (!await u.soru("Senaryo silinsin mi?", `${s.ad} girdileri${n ? ` ve ${n} simülasyon sonucu` : ""} projeden çıkar. Bu işlem geri alınamaz.`, [["Vazgeç", false], ["Senaryoyu sil", true, true]])) return;
  const p = u.proje();
  if (p.senaryo === s.id) u.senaryoyaGec(s.ust);
  p.senaryolar.filter((x) => x.ust === s.id).forEach((x) => { x.ust = s.ust; });  // alttakiler bir üste bağlanır
  p.senaryolar = p.senaryolar.filter((x) => x !== s);
  p.calismalar = p.calismalar.filter((c) => c.senaryo !== s.id);
  if (p.haftalar) p.haftalar = p.haftalar.filter((x) => x.senaryo !== s.id);
  u.degisti(); u.ciz();
}

// ---- Senaryolar ekranı ----
let secilen = null, farkUstu = null;  // {proje, kimlikler}
function secimAl() {
  const p = u.proje(), var_ = new Set(p.senaryolar.map((s) => s.id));
  if (secilen?.proje !== p) secilen = { proje: p, kimlikler: new Set(var_), bilinen: new Set(var_) };
  for (const id of var_) if (!secilen.bilinen.has(id)) { secilen.bilinen.add(id); secilen.kimlikler.add(id); }
  for (const id of secilen.kimlikler) if (!var_.has(id)) secilen.kimlikler.delete(id);
  return secilen.kimlikler;
}
function sirala() {  // üst senaryonun altında kopyaları
  const cikti = [], gez = (ust, derinlik) => u.proje().senaryolar.filter((s) => s.ust === ust).forEach((s) => { cikti.push([s, derinlik]); gez(s.id, derinlik + 1); });
  gez(null, 0);
  return cikti;
}
const zaman = (x) => x ? new Date(x).toLocaleString("tr-TR", { timeZone: "Europe/Istanbul", dateStyle: "short", timeStyle: "short" }) : "bilinmiyor";
export function senaryolarEkrani() {
  const p = u.proje(), sec = secimAl(), is = u.ilerleme(), a = etkin();
  const coz = h("button", { class: "ana", disabled: !!is || !sec.size, onclick: u.dene(() => u.topluCoz(sirala().map(([s]) => s).filter((s) => sec.has(s.id)))) }, "Seçilenleri çöz");
  const satirlar = sirala().map(([s, derinlik]) => {
    const [durum, sinif, c] = durumu(s), kutu = h("input", { type: "checkbox", checked: sec.has(s.id), "aria-label": `${s.ad} seç`, onchange: () => { if (kutu.checked) sec.add(s.id); else sec.delete(s.id); coz.disabled = !!is || !sec.size; } });
    return h("tr", { "data-senaryo": s.ad, class: s === a ? "secili" : null }, h("td", {}, kutu),
      h("td", { style: `padding-left:${10 + 18 * derinlik}px` }, h("b", {}, s.ad), s === a && h("span", { class: "rozet mavi" }, "Açık"), s.aciklama && h("small", {}, s.aciklama), h("small", {}, `${s.ust ? `Üst senaryo: ${bul(s.ust).ad}. ` : ""}Oluşturma: ${zaman(s.zaman)}`)),
      h("td", {}, h("span", { class: `rozet ${sinif}` }, durum)),
      h("td", {}, c ? sayi(c.sonuc.ozet.gelir_tl) : "-"),
      h("td", { class: "islemler" }, s !== a && h("button", { onclick: u.dene(() => u.senaryoyaGec(s.id)) }, "Aç"), h("button", { class: "sade", onclick: u.dene(() => kopyala(s)) }, "Kopyala"), h("button", { class: "sade", onclick: u.dene(() => duzenle(s)) }, "Düzenle"), s.ust && h("button", { class: "sade", disabled: !!is, onclick: u.dene(() => sil(s)) }, "Sil")));
  });
  return [baslik("kiyas", "Senaryolar", h("button", { onclick: u.dene(() => kopyala(a)) }, "Açık senaryoyu kopyala")),
    not("Her senaryonun girdileri ayrıdır. Bir kopyada yaptığınız değişiklik öbür senaryoları etkilemez. Bütün ekranlar açık senaryoyu gösterir."),
    kart(null, h("div", { class: "tablo" }, h("table", { class: "senaryolar" }, h("thead", {}, h("tr", {}, ["Çöz", "Senaryo", "Saatlik model sonucu", "Gelir TL", ""].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, satirlar))),
      h("div", { class: "ust", style: "margin-top:12px" }, coz, h("button", { disabled: p.calismalar.length < 2, onclick: () => u.git("kiyas") }, "Karşılaştır"),
        is && h("progress", { max: is.toplam, value: is.biten, "aria-label": "Çözülen senaryo" }), is && h("span", {}, `${is.biten} / ${is.toplam} bitti`))),
    p.senaryolar.length > 1 && planKiyasi(p.senaryolar.map((s) => s.ad)), p.senaryolar.length > 1 && farkKarti(a)];
}
const deger = (x) => x === null || x === undefined ? "yok" : typeof x === "number" ? sayi(x, Math.abs(x) >= 1000 || Number.isInteger(x) ? 0 : 3) : typeof x === "boolean" ? (x ? "evet" : "hayır") : String(x);
export const farkMetni = (f) => f.once === null && f.sonra === null ? ["", "farklı"] : [deger(f.once), deger(f.sonra)];
function farkKarti(a) {
  const digerleri = u.proje().senaryolar.filter((s) => s !== a), ust = digerleri.find((s) => s.id === farkUstu) ?? bul(a.ust) ?? digerleri[0], yer = h("div", {}, not("Farklar bulunuyor"));
  const sec = h("select", { "aria-label": "Farkın alınacağı senaryo", onchange: () => { farkUstu = sec.value; u.ciz(); } }, digerleri.map((s) => h("option", { value: s.id, selected: s === ust }, s.ad)));
  u.istek("senaryo_farki", { once: u.tamGirdi(ust), sonra: u.tamGirdi(a) }).then((liste) => yer.replaceChildren(liste.length
    ? h("div", { class: "tablo" }, h("table", { id: "farklar" }, h("thead", {}, h("tr", {}, ["Yer", "Girdi", ust.ad, a.ad, "Birim"].map((x) => h("th", {}, x)))), h("tbody", {}, liste.map((f) => h("tr", {}, h("td", {}, f.yer), h("td", {}, f.ad), farkMetni(f).map((x) => h("td", {}, x)), h("td", {}, f.birim))))))
    : not(u.senaryoMetni(ust) === u.senaryoMetni(a) ? "Girdiler aynı." : "Hesap modelleri farklı, ama fark bu tabloda gösterilemiyor.")), (e) => yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message)));
  return kart(null, h("div", { class: "ust" }, h("h2", {}, "Girdi farkları, şuna göre:"), sec), yer);
}

// ---- Karşılaştırma ekranı ----
let kiyasSecimi = null;  // {proje, kimlikler}; boşsa her senaryonun son sonucu
export const sonucAdi = (c) => u.proje().senaryolar.length > 1 ? `${bul(c.senaryo).ad}, ${c.ad}` : c.ad;
function kiyasListesi() {
  const p = u.proje();
  if (kiyasSecimi?.proje === p) { const l = p.calismalar.filter((c) => kiyasSecimi.kimlikler.has(c.id)); if (l.length) return l; }
  const son = p.senaryolar.map((s) => gosterilen(s.id)).filter(Boolean);
  return son.length > 1 ? son : p.calismalar;
}
// Sonuçlar aynı koşulda değilse nedenleri
export function uyarilar(liste) {
  const [ilk, ...kalan] = liste, l = [], farkli = (f) => kalan.some((c) => JSON.stringify(f(c)) !== JSON.stringify(f(ilk)));
  const donem = (c) => [Date.parse(c.model.baslangic), c.model.adim_saat, c.model.fiyat_tl_mwh.length], son = (c) => c.sonuc.santraller.map((s) => s.ozet.son_hacim_hm3);
  if (farkli(donem)) l.push("Dönem aynı değil (başlangıç, adım süresi veya adım sayısı). Toplam gelir ve enerji doğrudan karşılaştırılamaz; ortalama güç ve ortalama satış fiyatına bakın.");
  else if (farkli((c) => c.model.fiyat_tl_mwh)) l.push("Fiyat serileri farklı. Gelir farkının bir bölümü fiyattan gelir.");
  if (farkli((c) => c.sonuc.santraller.length)) l.push("Santral sayısı farklı.");
  else if (kalan.some((c) => son(c).some((x, i) => Math.abs(x - son(ilk)[i]) > 0.001 * Math.max(0.001, ilk.sonuc.santraller[i].maks_hacim)))) l.push("Dönem sonunda gölde kalan su farklı. Daha az su bırakan sonuç, sonraki günlerin suyunu harcamış olabilir.");
  if (farkli((c) => c.sonuc.kunye?.motor ?? null)) l.push("Sonuçlar farklı hesap motoru sürümleriyle bulundu. Karşılaştırmadan önce yeniden çözün.");
  const eski = liste.filter((c) => u.eskilik(c));
  if (eski.length) l.push(`Güncel olmayan sonuç: ${eski.map((c) => `${sonucAdi(c)} (${eskiNedeni(c)})`).join("; ")}.`);
  for (const neyi of ["ekonomi girdileri", "veri kaynağı"]) {
    const degisen = liste.filter((c) => !u.eskilik(c) && u.planDisiFark(c).includes(neyi));
    if (degisen.length) l.push(`Çözümden sonra değişti, ${neyi}: ${degisen.map(sonucAdi).join("; ")}. Tabloda çözüm anındaki kayıt var; yenisi için senaryoyu yeniden çözün.`);
  }
  return l;
}
// Satır: [ad, birim, değerler, basamak, fark yazılsın mı]
function gostergeler(liste) {
  const o = (f) => liste.map((c) => f(c.sonuc) ?? null), satirlar = [
    ["Gelir", "TL", o((r) => r.ozet.gelir_tl), 0, true], ["Enerji", "MWh", o((r) => r.ozet.enerji_mwh), 1, true],
    ["Ortalama güç", "MW", o((r) => r.ozet.ortalama_guc_mw), 2, true], ["En büyük güç", "MW", o((r) => r.ozet.en_buyuk_guc_mw), 2, true],
    ["Ortalama satış fiyatı", "TL/MWh", o((r) => r.ozet.enerji_mwh > 0 ? r.ozet.gelir_tl / r.ozet.enerji_mwh : null), 0, true],
    ["Savaklanan su", "hm³", o((r) => r.ozet.savak_hm3), 3], ["Ünite açma", "kez", o((r) => r.ozet.start_sayisi), 0],
    ["Düz işletmeye göre kazanç", "TL", o((r) => r.duz.ihlal ? "sınırlara uymuyor" : r.ozet.gelir_tl - r.duz.gelir_tl), 0],
    ["Sınır ihlali", "", o((r) => r.ozet.ihlaller && (r.ozet.ihlaller.join(", ") || "yok")), 0]];
  const n = Math.max(...liste.map((c) => c.sonuc.santraller.length));
  for (let i = 0; i < n; i++) {
    const on = n > 1 ? `${i + 1}. santral: ` : "", s = (f) => o((r) => r.santraller[i] && f(r.santraller[i])), ucu = (d) => d && `${sayi(Math.min(...d), 1)} / ${sayi(Math.max(...d), 1)}`;
    satirlar.push([on + "göl hacmi, en az / en çok", "hm³", s((x) => `${sayi(Math.min(...x.hacim), 3)} / ${sayi(Math.max(...x.hacim), 3)}`), 0], [on + "göl hacmi, dönem sonu", "hm³", s((x) => x.ozet.son_hacim_hm3), 3], [on + "düşü, en az / en çok", "m", s((x) => ucu(x.dusu)), 0],
      [on + "istenen can suyu", "hm³", s((x) => x.ozet.can_suyu_hm3), 3], [on + "türbinden geçen su", "hm³", s((x) => x.ozet.turbin_hm3), 3], [on + "suyun ortalama geliri", "TL/bin m³", s((x) => x.ozet.su_geliri_tl_bin_m3), 0]);
  }
  return satirlar.filter(([, , d]) => d.some((x) => x !== null));
}
const MNTL = "milyon TL";
function yatirimSatirlari(liste) {  // çözüm anında kaydedilen değerler; sonradan yeniden hesaplanmaz
  if (!liste.some((c) => c.sonuc.ekonomi)) return [];
  const al = (f) => liste.map((c) => { const e = c.sonuc.ekonomi; return !e ? "kayıtta yok" : e.hata ? "hesaplanamadı" : f(e); });
  return [["Yatırım toplamı", MNTL, al((e) => e.girdi.yatirim_tl.reduce((a, x) => a + x, 0) / MN), 1], ["NPV", MNTL, al((e) => e.npv_tl / MN), 1], ["IRR", "%", al((e) => e.irr === null ? "yok" : 100 * e.irr), 1], ["LCOE", "TL/MWh", al((e) => e.lcoe_tl_mwh ?? "yok"), 0], ["Geri ödeme", "yıl", al((e) => e.geri_odeme_yil ?? "ödemiyor"), 1]];
}
// Seriler üst üste, göstergeler yan yana çubukla. Sonucu değiştirmez, kayıttaki serileri çizer.
const SERI = { guc: ["Güç", "MW", (s) => s.guc], hacim: ["Göl hacmi", "hm³", (s) => s.hacim], turbin: ["Türbinden geçen su", "m³/s", (s) => s.turbin], savak: ["Savaktan geçen su", "m³/s", (s) => s.savak], birikim: ["Birikimli gelir", "milyon TL", (s) => { let t = 0; return s.gelir.map((x) => (t += x) / MN); }] };
const cizim = { seri: "guc", santral: 0, fark: false, gosterge: 0, aralik: null };
function kiyasGrafikleri(liste, satirlar) {
  const n = Math.min(...liste.map((c) => c.sonuc.santraller.length)), ayni = liste.every((c) => c.sonuc.adim_saat === liste[0].sonuc.adim_saat && JSON.stringify(c.sonuc.zaman) === JSON.stringify(liste[0].sonuc.zaman)), yer = h("div", {}), cubukYeri = h("div", {});
  cizim.santral = Math.min(cizim.santral, n - 1);
  const sayisal = satirlar.filter(([, , d]) => d.every((x) => typeof x === "number")); cizim.gosterge = Math.min(cizim.gosterge, sayisal.length - 1);
  const sec = (ad, degerler, secili, is) => { const el = h("select", { "aria-label": ad, onchange: () => { is(el.value); ciz(); } }, degerler.map(([k, x]) => h("option", { value: k, selected: String(k) === String(secili) }, x))); return el; };
  function ciz() {
    const [ad, birim, al] = SERI[cizim.seri], ham = liste.map((c) => al(c.sonuc.santraller[cizim.santral])), zaman = liste[0].sonuc.zaman;
    if (cizim.aralik?.[1] > zaman.length) cizim.aralik = null;
    const seriler = (cizim.fark ? ham.slice(1).map((v) => v.map((x, i) => x - ham[0][i])) : ham).map((veri, k) => ({ ad: `${sonucAdi(liste[k + (cizim.fark ? 1 : 0)])}${cizim.fark ? " farkı" : ""}`, birim, veri, eksen: "sol", renk: RENKLER[(k + (cizim.fark ? 1 : 0)) % RENKLER.length] }));
    yer.replaceChildren(...(ayni ? [ciftEksen({ ad: cizim.fark ? `${ad}, ${sonucAdi(liste[0])} sonucundan farkı` : ad, zaman, liste: seriler.map(seriCevir), aralik: cizim.aralik, araligiSec: (x) => { cizim.aralik = x; ciz(); } }), not("Yakınlaşmak için sürükleyin, dönmek için çift tıklayın.")] : [not("Zamanları aynı olmayan sonuçlar üst üste çizilmez.")]));
    const g = sayisal[cizim.gosterge];
    cubukYeri.replaceChildren(...(g ? [cubuk({ baslik: g[0], birim: g[1], basamak: g[3], etiketler: liste.map((c, i) => `${i + 1}`), seriler: [{ ad: g[0], renk: RENKLER[0], veri: g[2] }] }), h("ol", { class: "not" }, liste.map((c) => h("li", {}, sonucAdi(c))))] : []));
  }
  const kutu = h("input", { type: "checkbox", checked: cizim.fark, onchange: () => { cizim.fark = kutu.checked; ciz(); } });
  ciz();
  return h("div", { id: "kiyas-grafik" }, kart(null, h("div", { class: "ust" }, h("h2", {}, "Üst üste"), sec("Çizilen seri", Object.entries(SERI).map(([k, [ad, birim]]) => [k, `${ad} (${birimi(birim)})`]), cizim.seri, (x) => { cizim.seri = x; }), n > 1 && sec("Çizilen santral", liste[0].sonuc.santraller.slice(0, n).map((s, i) => [i, s.ad ?? `${i + 1}. santral`]), cizim.santral, (x) => { cizim.santral = +x; }), h("label", { class: "kutu" }, kutu, h("span", {}, "Yalnız farkı çiz"))), yer),
    sayisal.length > 0 && kart(null, h("div", { class: "ust" }, h("h2", {}, "Gösterge"), sec("Çubukla çizilen gösterge", sayisal.map(([ad, birim], i) => [i, `${ad}${birim ? ` (${birimi(birim)})` : ""}`]), cizim.gosterge, (x) => { cizim.gosterge = +x; })), cubukYeri));
}
const hucre = (x, basamak, birim) => x === null || x === undefined ? "yeniden çözün" : typeof x === "number" ? olcuDeger(x, birim, basamak) : x;
const oran = (x, ilk) => typeof x === "number" && typeof ilk === "number" && Math.abs(ilk) > 1e-9 && x !== ilk ? 100 * (x - ilk) / Math.abs(ilk) : null;
export function kiyasEkrani() {
  const p = u.proje(), liste = kiyasListesi(), satirlar = gostergeler(liste), uyari = uyarilar(liste);
  const satir = ([ad, birim, d, basamak, fark]) => h("tr", {}, h("td", {}, ad + (birim ? ` (${d.some((x) => /\d \/ /.test(x)) ? birim : birimi(birim)})` : "")), d.map((x, i) => { const f = fark && i ? oran(x, d[0]) : null; return h("td", {}, hucre(x, basamak, birim), f !== null && h("small", {}, ` ${f > 0 ? "+" : "−"}%${sayi(Math.abs(f), 1)}`)); }));
  const yatirim = yatirimSatirlari(liste);
  const farkli = girdiTablosu(liste), basliklar = (ilk) => h("thead", {}, h("tr", {}, h("th", {}, ilk), liste.map((c) => h("th", {}, sonucAdi(c)))));
  const secim = h("details", { class: "kart" }, h("summary", {}, `Karşılaştırılan sonuçlar: ${liste.length} / ${p.calismalar.length}`), p.calismalar.map((c) => {
    const kutu = h("input", { type: "checkbox", checked: liste.includes(c), onchange: () => { const k = new Set(liste.map((x) => x.id)); if (kutu.checked) k.add(c.id); else k.delete(c.id); if (!k.size) { kutu.checked = true; return; } kiyasSecimi = { proje: p, kimlikler: k }; u.ciz(); } });
    return h("label", { class: "kutu" }, kutu, h("span", {}, `${sonucAdi(c)}, ${zaman(c.zaman)}${u.eskilik(c) ? ` (${eskiNedeni(c)})` : ""}`));
  }));
  const indir = u.dene(async () => {
    const s = (x) => typeof x === "number" ? String(+x.toPrecision(12)).replace(".", ",") : `"${String(x ?? "yeniden çözün").replaceAll('"', '""')}"`;
    const tablo = [["Gösterge", "Birim", ...liste.map(sonucAdi)], ...[...satirlar, ...yatirim].map(([ad, birim, d]) => [ad, birim, ...d]), [], ["Girdi", "", ...liste.map(sonucAdi)], ...farkli.map(([ad, d]) => [ad, "", ...d]), [],
      ["Çözüm zamanı", "", ...liste.map((c) => zaman(c.zaman))], ["Hesap motoru", "", ...liste.map((c) => { const m = c.sonuc.kunye?.motor; return m ? `${m.surum} (${m.parmak_izi}), ${m.cozucu}` : "eski sürüm"; })], ["Girdi ve sonuç özeti", "", ...liste.map((c) => c.sonuc.kunye?.ozet ?? "yok")], ["Veri kaynağı", "", ...liste.map((c) => (c.sonuc.kunye?.kaynaklar ?? []).map(([, ad, metin]) => `${ad}: ${metin}`).join("; ") || "bilinmiyor")], ...uyari.map((x) => ["Uyarı", "", x])];
    const r = await u.istek("belge_yaz", { proje_adi: p.ad, ad: "senaryo-karsilastirma.csv", metin: tablo.map((r2) => r2.map(s).join(";")).join("\r\n") + "\r\n", goster: true });
    u.bildir(`Karşılaştırma yazıldı: ${r.dosya}`);
  });
  return [h("div", { class: "ust" }, h("h1", {}, "Karşılaştırma"), h("div", { class: "sag ust" }, h("button", { onclick: indir }, "Excel dosyası (CSV)"))),
    ...uyari.map(bilgi), secim,
    h("div", { class: "kart tablo" }, h("table", { id: "kiyas-tablosu" }, basliklar("Sonuç"), h("tbody", {}, [...satirlar, ...yatirim].map(satir))), not("Yüzdeler ilk sütuna göredir.")),
    liste.length > 1 && kiyasGrafikleri(liste, [...satirlar, ...yatirim]),
    h("div", { class: "kart tablo" }, h("h2", {}, "Farklı girdiler"), farkli.length ? h("table", {}, basliklar("Girdi"), h("tbody", {}, farkli.map(([ad, d]) => h("tr", {}, h("td", {}, ad), d.map((x) => h("td", {}, x)))))) : h("p", {}, "Tablodaki özet girdiler aynı. Fark, saatlik verinin dağılımında veya santral adlarında olabilir.")),
    yatirim.length > 0 && not("Yatırım göstergeleri, senaryo çözüldüğü andaki Ayrıntılı ekonomi girdileriyle hesaplanıp kaydedilmiştir. Yatırım tutarı kendiliğinden değişmez: daha büyük türbin veya boru denediğiniz senaryoda tutarı da değiştirin.")];
}
function girdiTablosu(liste) {
  const yaz = (x) => x == null ? "" : String(+x.toPrecision(12)).replace(".", ","), girdi = (ad, al) => [ad, liste.map((c) => al(c.model))], ortalama = (d, b) => sayi(d.reduce((a, x) => a + x, 0) / d.length, b);
  const enCok = Math.max(...liste.map((c) => c.model.santraller.length)), girdiler = [girdi("Başlangıç", (m) => m.baslangic.slice(0, 16).replace("T", " ")), girdi("Adım sayısı", (m) => sayi(m.fiyat_tl_mwh.length)), girdi("Adım süresi (saat)", (m) => yaz(m.adim_saat)), girdi("Ortalama fiyat (TL/MWh)", (m) => ortalama(m.fiyat_tl_mwh, 1))];
  for (let i = 0; i < enCok; i++) {
    const on = enCok > 1 ? `${i + 1}. santral: ` : "", ekle = (ad, f) => girdiler.push(girdi(on + ad, (m) => { const s = m.santraller[i]; return s ? f(s) : "yok"; }));
    ekle("net düşü (m)", (s) => yaz(s.santral.net_dusu_m)); ekle("verim (%)", (s) => yaz(s.santral.verim * 100)); ekle("iletim kaybı (%)", (s) => yaz(100 * (s.santral.iletim_kaybi_orani ?? 0))); ekle("türbin debisi (m³/s)", (s) => yaz(s.santral.turbin_maks_m3s)); ekle("türbin tipi", (s) => u.turbinAdi(s.santral));
    for (const [k, a] of [["unite_sayisi", "ünite sayısı"], ["en_az_calisma_saat", "en az çalışma (saat)"], ["en_az_durus_saat", "en az duruş (saat)"], ["start_gideri_tl", "start gideri (TL)"], ["en_az_debi_orani", "en az yük"], ["boru_kaybi_m", "boru kaybı (m)"], ["boru_capi_m", "boru çapı (m)"], ["boru_boyu_m", "boru boyu (m)"]]) ekle(a, (s) => yaz(s.santral.makine?.[k]) || "-");
    ekle("savak kapasitesi (m³/s)", (s) => s.santral.savak_maks_m3s == null ? "sınırsız" : yaz(s.santral.savak_maks_m3s)); ekle("can suyu yolu", (s) => s.santral.can_suyu_yolu === "turbin" ? "türbin" : "baypas");
    ekle("hacim, en az / en çok (hm³)", (s) => `${yaz(s.rezervuar.min_hm3)} / ${yaz(s.rezervuar.maks_hm3)}`); ekle("hacim, başta / sonda en az (hm³)", (s) => `${yaz(s.rezervuar.baslangic_hm3)} / ${yaz(s.rezervuar.son_min_hm3 ?? s.rezervuar.baslangic_hm3)}`);
    ekle("ortalama gelen su (m³/s)", (s) => ortalama(s.giris_m3s, 2)); ekle("ortalama can suyu (m³/s)", (s) => ortalama(s.can_suyu_m3s, 2)); if (i || liste.some((c) => kollu(c.model))) girdiler.push(girdi(on + "suyunu bıraktığı santral ve ulaşım süresi (saat)", (m) => { const b = m.santraller[i] && bag(m, i); return b ? `${m.santraller[b.alt].ad}, ${yaz(b.ulasim_saat)}` : "-"; }));
  }
  return girdiler.filter(([, d]) => new Set(d).size > 1);
}
