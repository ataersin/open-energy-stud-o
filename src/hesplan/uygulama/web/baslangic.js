// Açılış ekranı, iki yolun adımları ve mevcut santralden işletme modeli kurma.
import { h, s, sayi } from "./grafik.js";
import { ikon } from "./ikon.js";
import { aylikSeri } from "./harita.js";
import { debiYaz, guc, ort, sonFizibilite, tesis } from "./ekranlar.js";
import { sayiUyarisi } from "./sayioku.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
// Her yol birkaç adımdır; bir adımın ekranları üstte sekme olur. ozet: menüde adın altında duran değer.
const para = (x) => Math.abs(x) >= 1e6 ? `${sayi(x / 1e6, 1)} mn TL` : `${sayi(x / 1e3)} bin TL`;
const SU = { id: "su", ad: "Gelen su", ekranlar: ["hidroloji", "suozellik"], ozet: () => { const t = tesis(); return [`Ortalama ${debiYaz(ort(t.akis_m3s))} m³/s`, !t.varsayim]; } };
const FIYAT = { id: "fiyat", ad: "Piyasa fiyatı", ekranlar: ["piyasa", "ptf", "karne"], ozet: () => { const p = u.proje().ptf; if (!p || p.sentetik) return ["Örnek fiyat", false]; const son = new Date(Date.parse(p.ilk_gun.slice(0, 10)) + (p.fiyat_tl_mwh.length / 24 - 1) * 864e5).toISOString(); return [`${p.kaynak === "epias" ? "EPİAŞ" : "PTF"}, ${son.slice(8, 10)}.${son.slice(5, 7)} gününe kadar`, true]; } };
const SANTRAL = { id: "santral", ad: "Santral", ekranlar: ["genel", "baraj", "govde", "kotlar", "taskin", "suyolu", "denge", "turbin", "turbinici", "dinamik", "sebeke"], ozet: () => { const s = u.proje().santraller[u.secili()]; return [`${sayi(guc(s), guc(s) < 10 ? 1 : 0)} MW, ${sayi(s.santral.net_dusu_m)} m düşü`, !!s.santral.makine]; } };
const PLAN = { id: "plan", ad: "Simülasyon", ekranlar: ["takvim", "gunici", "sudegeri", "teklif", "gip", "takip", "bakim", "scada"], ozet: () => { const v = u.sonPlan(); return v ? [`${v.gunler.length} gün: ${para(v.sonuc.ozet.gelir_tl)}`, true] : ["Günlük, haftalık, aylık", null]; } };
export const YOLLAR = {
  islet: { ad: "Santralimi işlet", adimlar: [SANTRAL, SU, FIYAT, PLAN] },
  kur: { ad: "Yeni santral", adimlar: [
    { id: "yer", ad: "Yer", ekranlar: ["harita"], ozet: () => { const k = tesis().konum; return k ? [`${sayi(k.enlem, 2)}° K, ${sayi(k.boylam, 2)}° D`, true] : ["Haritadan seçin", false]; } }, SU,
    { ...SANTRAL, ad: "Santral tasarımı" }, FIYAT,
    { id: "karar", ad: "Mantıklı mı?", ekranlar: ["fizibilite", "tasarim", "finans", "izin"], ozet: () => { const f = sonFizibilite(u.secili()); return f ? [`NPV ${sayi(f.ekonomi.npv_tl / 1e6)} mn TL`, true] : ["Para kazandırır mı?", null]; } },
    { ...PLAN, ad: "İşletmeyi dene", ekranlar: ["takvim", "gunici", "sudegeri"] }] },
};
export const UZMAN = ["ayarlar", "veri", "ekonomi"];
export const EKRANLAR = { genel: "Özet", harita: "Harita", hidroloji: "Akış", suozellik: "Suyun özellikleri", baraj: "Gövde ve göl", suyolu: "Boru", turbin: "Türbin ve jeneratör", turbinici: "Türbinin içi", dinamik: "Santral dinamiği", sebeke: "Şebeke", taskin: "Taşkın", piyasa: "Piyasa fiyatları", ptf: "Tahmin ayrıntısı", takvim: "Günlük, haftalık, aylık", gunici: "Şu andan sonrası", teklif: "Satış teklifi", kotlar: "Göl kotları", scada: "SCADA", govde: "Gövde hesabı", karne: "Tahmin karnesi", denge: "Denge bacası", sudegeri: "Bugün mü, sonra mı?", gip: "Gün içi piyasası", takip: "Plan ve gerçek", bakim: "Bakım zamanı", fizibilite: "Karar", tasarim: "En kârlı boyut", finans: "Kredi ve YEKDEM", izin: "İzinler", ayarlar: "Hesap ayarları", veri: "Saatlik model", ekonomi: "Ayrıntılı ekonomi" };
const GRUP = { baraj: "Baraj ve göl", kotlar: "Baraj ve göl", govde: "Baraj ve göl", taskin: "Baraj ve göl", suyolu: "Su yolu", denge: "Su yolu", turbin: "Türbin", turbinici: "Türbin", dinamik: "Türbin", takvim: "Plan", gunici: "Plan", sudegeri: "Plan", teklif: "Satış", gip: "Satış", takip: "Takip ve bakım", bakim: "Takip ve bakım", scada: "Takip ve bakım" };
export const yol = () => YOLLAR[u.proje().yol] ? u.proje().yol : u.proje().harita ? "kur" : "islet";

function resim(tur) {
  const dag = "M0 120L60 58 104 92 160 34 226 96 270 66 320 104V150H0Z";
  return s("svg", { viewBox: "0 0 320 150", preserveAspectRatio: "xMidYMax slice", class: "yol-resim", "aria-hidden": "true" },
    s("rect", { width: 320, height: 150, fill: "#dcebf0" }), s("path", { d: dag, fill: "#a9c0b4" }), s("path", { d: "M0 132L80 98 150 124 230 100 320 128V150H0Z", fill: "#7f9f8d" }),
    ...(tur === "kur" ? [s("path", { d: "M160 38C150 70 196 84 172 110 160 124 176 138 190 150", fill: "none", stroke: "#1a78a0", "stroke-width": 7, "stroke-linecap": "round" }), s("path", { d: "M176 100c-15-20-22-29-22-41a22 22 0 0144 0c0 12-7 21-22 41z", fill: "#c2510c", stroke: "#fff", "stroke-width": 2 }), s("circle", { cx: 176, cy: 59, r: 8, fill: "#fff" })]
      : [s("path", { d: "M0 88H150V150H0Z", fill: "#1a78a0" }), s("path", { d: "M150 78h14l34 72h-48z", fill: "#e6e3da", stroke: "#8a8577" }), s("path", { d: "M198 142h122v8H190z", fill: "#1a78a0" }), s("path", { d: "M212 118h42v24h-42z", fill: "#c2510c" }), ...[14, 26, 20, 38, 30, 44].map((b, i) => s("rect", { x: 214 + i * 16, y: 74 - b, width: 11, height: b, rx: 2, fill: i === 5 ? "#c2510c" : "#0b4a5e" }))]));
}
export function baslangicEkrani() {
  const son = u.sonProje(), kart = (tur, baslik, metin, ...dugmeler) => h("section", { class: "kart yol" }, resim(tur), h("div", { class: "yol-ic" }, h("h2", {}, baslik), h("p", {}, metin), h("div", { class: "yol-dugmeler" }, ...dugmeler)));
  const isle = (is) => u.dene(is);
  return [h("div", { class: "baslangic" }, h("h1", {}, "Ne yapmak istiyorsunuz?"),
    son && h("button", { class: "devam", onclick: isle(() => u.devam()) }, ikon("sonuc"), h("span", {}, h("b", {}, `Kaldığım yerden devam et: ${son.ad}`), h("small", {}, `${YOLLAR[son.yol]?.ad ?? "Proje"}, ${son.santraller.map((x) => x.ad).join(", ")}`))),
    h("div", { class: "yollar" },
      kart("islet", "Hazır santralimi simüle et", "Santral çalışıyor. Bugünkü su ve PTF ile hangi saatte ne kadar üretmeli, günde veya haftada ne kazanır?",
        h("button", { class: "ana", onclick: isle(async () => { if (await u.yeniYol("islet", "genel")) await isletmeyeAl(null, null); }) }, "Santral bilgilerimi gir"), h("button", { onclick: isle(() => u.yeniYol("islet", "harita")) }, "Santralimi haritada bul")),
      kart("kur", "Yeni santral mantıklı mı?", "Henüz santral yok. Yer seçin; ne kadar su gelir, kaça mal olur, para kazandırır mı görün.",
        h("button", { class: "ana", onclick: isle(() => u.yeniYol("kur", "harita")) }, "Haritadan yer seç"), h("button", { onclick: isle(() => u.yeniYol("kur", "sihirbaz")) }, "Değerleri kendim gireceğim"))),
    u.epiasKarti(),
    h("div", { class: "ust alt-secenek" }, h("button", { class: "sade", onclick: isle(() => u.projeSec(false)) }, "Kayıtlı proje aç"), h("button", { class: "sade", onclick: isle(() => u.projeSec(true)) }, "Örnek projeyle dene")))];
}

export const adimBul = (gorunum) => YOLLAR[yol()].adimlar.findIndex((a) => a.ekranlar.includes(gorunum === "sihirbaz" ? "genel" : gorunum));
// Adımın ekranları, sayfanın üstünde
export function sekmeler(gorunum) {
  const a = YOLLAR[yol()].adimlar[adimBul(gorunum)], liste = a?.ekranlar ?? (UZMAN.includes(gorunum) ? UZMAN : []);
  if (liste.length < 2) return false;
  // Çok ekranlı adımda ilgili ekranlar tek başlık altında toplanır
  const gruplar = [];
  for (const g of liste) { const ad = GRUP[g]; if (ad && gruplar.at(-1)?.ad === ad) gruplar.at(-1).ekranlar.push(g); else gruplar.push({ ad: ad ?? EKRANLAR[g], ekranlar: [g] }); }
  const acik = gruplar.find((g) => g.ekranlar.includes(gorunum)), dugme = (ad, secili, hedef) => h("button", { role: "tab", "aria-selected": String(secili), onclick: () => u.git(hedef) }, ad);
  return h("div", { class: "sekmeler" }, h("div", { role: "tablist" }, gruplar.map((g) => dugme(g.ekranlar.length > 1 ? g.ad : EKRANLAR[g.ekranlar[0]], g === acik, g.ekranlar[0]))),
    acik?.ekranlar.length > 1 && h("div", { role: "tablist", class: "alt-sekme" }, acik.ekranlar.map((g) => dugme(EKRANLAR[g], g === gorunum, g))));
}
// Sayfanın altında önceki ve sonraki adım
export function adimCubugu(gorunum) {
  const a = YOLLAR[yol()].adimlar, i = adimBul(gorunum);
  if (i < 0) return null;
  const on = a[i - 1], ard = a[i + 1];
  return h("nav", { class: "adim-cubugu", "aria-label": "Adımlar" }, on ? h("button", { onclick: () => u.git(on.ekranlar[0]) }, `Geri: ${on.ad}`) : h("span", {}), ard && h("button", { class: "ana", onclick: () => u.git(ard.ekranlar[0]) }, `Sonraki: ${ard.ad}`));
}

// ---- Mevcut santral ----
const r4 = (x) => +x.toPrecision(4), DEPO_USSU = 2.5;  // V vadi kabulü, ekranlar.js ile aynı
const BICIM = [0.9, 1, 1.4, 1.9, 1.6, 1, 0.6, 0.45, 0.45, 0.6, 0.9, 1.2];  // yağış alınamazsa uydurma ama tipik yıl
export function santralKur({ ad, mw, dusu, hacim, akis, bicim = BICIM, yukseklik, konum, yagis }, p) {
  const q = r4(mw * 1000 / (9.81 * dusu * 0.9)), o = bicim.reduce((a, b) => a + b, 0) / 12, aylik = bicim.map((x) => r4(x / o * akis)), H = yukseklik ?? Math.max(3, Math.min(150, Math.round(dusu / 0.8)));
  const oran = 0.6, min = r4(hacim * oran ** DEPO_USSU), bas = r4((min + hacim) / 2), can = 0.1;
  const orta = H * (bas / hacim) ** (1 / DEPO_USSU);
  return {
    santral: { ad, santral: { net_dusu_m: dusu, verim: 0.9, turbin_maks_m3s: q, makine: { turbin_tipi: dusu > 300 ? "pelton" : dusu > 35 ? "francis" : "kaplan", unite_sayisi: mw > 200 ? 4 : 2, en_az_calisma_saat: 3, en_az_durus_saat: 1 } },
      rezervuar: { min_hm3: min, maks_hm3: hacim, baslangic_hm3: bas }, giris_m3s: aylikSeri(p, aylik), can_suyu_m3s: aylikSeri(p, aylik.map((x) => Math.min(can * akis, 0.9 * x))) },
    tesis: { akis_m3s: aylik, can_orani: can, yagis_mm: yagis ?? null, ...(konum ? { konum } : {}), izin: {}, baraj: { tip: H > 60 ? "dolgu" : "beton", yukseklik_m: H, tepe_boyu_m: 4 * H, en_az_oran: oran, ek_dusu_m: r4(dusu - orta) }, hat: { kv: mw > 40 ? 154 : 34.5, km: 10 } },
  };
}
// b: tıklanan kayıt, es: yanındaki baraj veya santral kaydı; [ad, enlem, boylam, tür, MW, yükseklik]
export async function isletmeyeAl(b, es) {
  const mw0 = b?.[4] ?? es?.[4] ?? null, H = b?.[5] ?? es?.[5] ?? null, yazi = (x) => x == null ? "" : String(r4(x)).replace(".", ",");
  const kutu = (id, ad, birim, deger, not) => { const e = h("input", { id, inputmode: "decimal", value: yazi(deger) }); return { e, el: h("div", { class: "alan" }, h("label", { for: id }, ad, not && h("small", { class: "not", style: "display:block" }, not)), e, h("span", { class: "birim" }, birim)) }; };
  const ad = h("input", { id: "i-ad", value: b?.[0] ?? "Santralim", maxlength: 60 });
  const k = { mw: kutu("i-mw", "Kurulu güç", "MW", mw0), dusu: kutu("i-dusu", "Net düşü", "m", H && 0.8 * H, H ? `Baraj yüksekliği ${sayi(H)} m, bunun %80'i önerildi` : null), hacim: kutu("i-hacim", "Göl hacmi (dolu)", "hm³", null, "Boşsa 10 günlük su kabul edilir"), akis: kutu("i-akis", "Yıllık ortalama akış", "m³/s", null, "Boşsa santral yılın %40'ında tam güç çalışır sayılır") };
  const uyari = h("p", { class: "uyari-metin", role: "alert" });
  let v = null;
  while (!v) {
    const c = await u.soru(b ? "Santralin bilgilerini tamamlayın" : "Santralin temel bilgileri", [h("div", { class: "alan genis" }, h("label", { for: "i-ad" }, "Ad"), ad), ...Object.values(k).map((x) => x.el), uyari, h("p", { class: "not" }, b ? "Açık haritada hacim ve akış yazmaz. Bildiğiniz değerleri yazın, sonra her ekrandan değiştirebilirsiniz." : "Sonra her ekrandan değiştirebilirsiniz.")],
      [["Vazgeç", null], ["Modeli kur", () => Object.fromEntries(Object.entries(k).map(([a, x]) => [a, x.e.value.trim() ? u.sayiOku(x.e.value) : null])), true]]);
    if (!c) return false;
    const eksik = Object.entries(c).find(([a, x]) => x === null ? a === "mw" || a === "dusu" : !(x > 0));
    if (eksik) uyari.textContent = sayiUyarisi(k[eksik[0]].e.value) ?? `${{ mw: "Kurulu güç", dusu: "Net düşü", hacim: "Göl hacmi", akis: "Ortalama akış" }[eksik[0]]} için sıfırdan büyük bir sayı yazın.`; else v = c;
  }
  const akis = v.akis ?? r4(0.4 * v.mw * 1000 / (9.81 * v.dusu * 0.9)), g = { ...v, ad: ad.value.trim() || "Santralim", akis, hacim: v.hacim ?? r4(akis * 0.864), yukseklik: H ?? undefined };
  let not = "";
  if (b) {
    g.konum = { enlem: b[1], boylam: b[2] }; u.bildir("Yerin yağış ve sıcaklık ortalaması alınıyor");
    try {  // yağış, akışın mevsimlere dağılımını verir; büyüklük kullanıcının ortalamasına uydurulur
      const i = await u.istek("iklim", g.konum), a = await u.istek("akis", { yagis_mm: i.yagis_mm, sicaklik: i.sicaklik, olcum_kotu: i.kot_m, hedef_kot: i.kot_m, enlem: b[1], alan_km2: 1000 });
      g.yagis = i.yagis_mm; g.bicim = a.debi_m3s;
    } catch { not = " Yağış verisi alınamadı, akışın aylara dağılımı örnek biçimdir."; }
  }
  u.degistir((p) => { const x = santralKur(g, p); p.santraller = [x.santral]; p.tesisler = [x.tesis]; p.yol = "islet"; if (p.ad === "Yeni proje") p.ad = g.ad; });
  u.sifirla(); u.git("genel"); await u.ciz();
  u.bildir(`${g.ad} modele alındı.${v.hacim === null || v.akis === null ? " Boş bıraktığınız değerler varsayımdır, bildikçe düzeltin." : ""}${not}`);
  return true;
}
