// Açılış ekranı, ekran adları ve az sayıda değerden santral modeli kurma.
import { h, s, sayi } from "./grafik.js";
import { ikon } from "./ikon.js";
import { aylikSeri } from "./harita.js";
import { debiYaz, guc, ort, sonFizibilite, tesis } from "./ekranlar.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
export const YOLLAR = { islet: { ad: "Santralimi işlet" }, kur: { ad: "Yeni santral" } };
// Menüde grubun altında duran değer: [metin, veri var mı]
const para = (x) => Math.abs(x) >= 1e6 ? `${sayi(x / 1e6, 1)} mn TL` : `${sayi(x / 1e3)} bin TL`;
export const OZETLER = {
  proje: () => { const k = tesis().konum; return k ? [`${sayi(k.enlem, 2)}° K, ${sayi(k.boylam, 2)}° D`, true] : ["Yer seçilmedi", null]; },
  su: () => { const t = tesis(); return [`Ortalama ${debiYaz(ort(t.akis_m3s))} m³/s`, !t.varsayim]; },
  model: () => { const x = u.proje().santraller[u.secili()]; return [`${sayi(guc(x), guc(x) < 10 ? 1 : 0)} MW, ${sayi(x.santral.net_dusu_m)} m düşü`, !!x.santral.makine]; },
  piyasa: () => { const p = u.proje().ptf; if (!p || p.sentetik) return ["Örnek fiyat", false]; const son = new Date(Date.parse(p.ilk_gun.slice(0, 10)) + (p.fiyat_tl_mwh.length / 24 - 1) * 864e5).toISOString(); return [`${p.kaynak === "epias" ? "EPİAŞ" : "PTF"}, ${son.slice(8, 10)}.${son.slice(5, 7)} gününe kadar`, true]; },
  ekonomi: () => { const f = sonFizibilite(u.secili()); return f ? [`NPV ${sayi(f.ekonomi.npv_tl / 1e6)} mn TL`, true] : ["Para kazandırır mı?", null]; },
  plan: () => { const v = u.sonPlan(); return v ? [`${v.gunler.length} gün: ${para(v.sonuc.ozet.gelir_tl)}`, true] : ["Günlük, haftalık, aylık", null]; },
};
export const EKRANLAR = { genel: "Özet", temel: "Temel bilgiler", harita: "Harita", ag: "Santral ağı", hidroloji: "Gelen su", yagmur: "Yağmur ve kar", yagisakis: "Akış modeli", suozellik: "Suyun özellikleri", baraj: "Gövde ve göl", suyolu: "Boru", turbin: "Türbin ve jeneratör", turbinici: "Türbinin içi", dinamik: "Santral dinamiği", sebeke: "Şebeke bağlantısı", taskin: "Taşkın", piyasa: "Piyasa fiyatları", ptf: "PTF tahmini", takvim: "Günlük, haftalık, aylık plan", gunici: "Şu andan sonrası", teklif: "Satış teklifi", kotlar: "Göl kotları", scada: "SCADA", govde: "Gövde hesabı", karne: "Tahmin karnesi", denge: "Denge bacası", sudegeri: "Suyun değeri", gip: "Gün içi piyasası", takip: "Plan ve gerçek", bakim: "Bakım zamanı", fizibilite: "Kârlılık", tasarim: "En kârlı boyut", finans: "Kredi ve YEKDEM", izin: "İzinler", ayarlar: "Hesap ayarları", gecmis: "Geçmiş ve yedek", sonuc: "Simülasyon sonucu", senaryolar: "Senaryo listesi", kiyas: "Karşılaştırma", tarama: "Tarama ve belirsizlik", veri: "Saatlik model", ekonomi: "Ayrıntılı ekonomi" };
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
        h("button", { class: "ana", onclick: isle(() => u.yeniYol("islet", "temel")) }, "Santral bilgilerimi gir"), h("button", { onclick: isle(() => u.yeniYol("islet", "harita")) }, "Santralimi haritada bul")),
      kart("kur", "Yeni santral mantıklı mı?", "Henüz santral yok. Yer seçerek veya yer seçmeden başlayın; ne kadar üretir, kaça mal olur, para kazandırır mı görün.",
        h("button", { class: "ana", onclick: isle(() => u.yeniYol("kur", "temel")) }, "Konum olmadan, değerlerle başla"), h("button", { class: "ana", onclick: isle(() => u.yeniYol("kur", "harita")) }, "Haritadan yer seç"))),
    u.epiasKarti(),
    h("div", { class: "ust alt-secenek" }, h("button", { class: "sade", onclick: isle(() => u.projeSec(false)) }, "Kayıtlı proje aç"), h("button", { class: "sade", onclick: isle(() => u.projeSec(true)) }, "Örnek projeyle dene")))];
}

// ---- Mevcut santral ----
const r4 = (x) => +x.toPrecision(4), DEPO_USSU = 2.5;  // V vadi kabulü, ekranlar.js ile aynı
export const BICIM = [0.9, 1, 1.4, 1.9, 1.6, 1, 0.6, 0.45, 0.45, 0.6, 0.9, 1.2];  // yağış alınamazsa uydurma ama tipik yıl
export function santralKur({ ad, mw, dusu, debi, hacim, akis, bicim = BICIM, yukseklik, konum, yagis, turbin, unite, gider }, p) {
  const q = debi ?? r4(mw * 1000 / (9.81 * dusu * 0.9)), o = bicim.reduce((a, b) => a + b, 0) / 12, aylik = bicim.map((x) => r4(x / o * akis)), H = yukseklik;
  const oran = 0.6, min = r4(hacim * oran ** DEPO_USSU), bas = r4((min + hacim) / 2), can = 0.1;
  const orta = H * (bas / hacim) ** (1 / DEPO_USSU);
  return {
    santral: { ad, santral: { net_dusu_m: dusu, verim: 0.9, turbin_maks_m3s: q, makine: { turbin_tipi: turbin, unite_sayisi: unite, en_az_calisma_saat: 3, en_az_durus_saat: 1, start_gideri_tl: gider } },
      rezervuar: { min_hm3: min, maks_hm3: hacim, baslangic_hm3: bas }, giris_m3s: aylikSeri(p, aylik), can_suyu_m3s: aylikSeri(p, aylik.map((x) => Math.min(can * akis, 0.9 * x))) },
    tesis: { akis_m3s: aylik, can_orani: can, yagis_mm: yagis ?? null, ...(konum ? { konum } : {}), izin: {}, baraj: { tip: H > 60 ? "dolgu" : "beton", yukseklik_m: H, tepe_boyu_m: 4 * H, en_az_oran: oran, ek_dusu_m: r4(dusu - orta) }, hat: { kv: mw > 40 ? 154 : 34.5, km: 10 } },
  };
}
// Haritadaki bir tesisi alır: bilinen değerler Temel bilgiler ekranına yazılır, kalanı orada tamamlanır.
// b: tıklanan kayıt, es: yanındaki baraj veya santral kaydı; [ad, enlem, boylam, tür, MW, yükseklik, göl alanı km²]
export async function isletmeyeAl(b, es) {
  if (!u.proje().taslak && !await u.soru("Bu tesis modele alınsın mı?", "Şimdiki santralin yerine yeni bir model kurulur. Geri al düğmesiyle dönebilirsiniz.", [["Vazgeç", false], ["Modele al", true, true]])) return;
  const bilinen = (k) => b[k] ?? es?.[k] ?? undefined;
  u.degistir((p) => {
    p.taslak = true; p.yol = "islet"; p.santraller = p.santraller.slice(0, 1); p.tesisler = [];
    tesis(0).temel = JSON.parse(JSON.stringify({ ad: b[0] ?? "Santralim", enlem: b[1], boylam: b[2], mw: bilinen(4), baraj_m: bilinen(5), alan_km2: bilinen(6), haritadan: ["mw", "baraj_m", "alan_km2"] }));
  });
  u.sifirla(); u.git("temel");
  u.bildir("Açık haritada bilinen değerler yazıldı. Bildiklerinizi ekleyip modeli kurun.");
}
