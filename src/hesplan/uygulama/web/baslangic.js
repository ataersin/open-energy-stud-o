// Açılış ekranı, ekran adları ve az sayıda değerden santral modeli kurma.
import { h, sayi } from "./grafik.js";
import { ikon } from "./ikon.js";
import { serit as yeniSurum } from "./yenilikler.js";
import { aylikSeri } from "./harita.js";
import { debiYaz, guc, ort, sonFizibilite, tesis } from "./ekranlar.js";
import { birimli, birimi } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
export const YOLLAR = { islet: { ad: "Santralimi işlet" }, kur: { ad: "Yeni santral" } };
// Menüde grubun altında duran değer: [metin, veri var mı]
const para = (x) => Math.abs(x) >= 1e6 ? `${birimli(x / 1e6, "mn TL", 1)}` : `${birimli(x / 1e3, "bin TL")}`;
export const OZETLER = {
  proje: () => { const k = tesis().konum; return k ? [`${sayi(k.enlem, 2)}° K, ${sayi(k.boylam, 2)}° D`, true] : ["Yer seçilmedi", null]; },
  su: () => { const t = tesis(); return [`Ortalama ${debiYaz(ort(t.akis_m3s))} ${birimi("m³/s")}`, !t.varsayim]; },
  model: () => { const x = u.proje().santraller[u.secili()]; return [`${birimli(guc(x), "MW", guc(x) < 10 ? 1 : 0)}, ${sayi(x.santral.net_dusu_m)} m düşü`, !!x.santral.makine]; },
  piyasa: () => { const p = u.proje().ptf; if (!p || p.sentetik) return ["Örnek fiyat", false]; const son = new Date(Date.parse(p.ilk_gun.slice(0, 10)) + (p.fiyat_tl_mwh.length / 24 - 1) * 864e5).toISOString(); return [`${p.kaynak === "epias" ? "EPİAŞ" : "PTF"}, ${son.slice(8, 10)}.${son.slice(5, 7)} gününe kadar`, true]; },
  ekonomi: () => { const f = sonFizibilite(u.secili()); return f ? [`NPV ${birimli(f.ekonomi.npv_tl / 1e6, "mn TL")}`, true] : ["Para kazandırır mı?", null]; },
  plan: () => { const v = u.sonPlan(); return v ? [`${v.gunler.length} gün: ${para(v.sonuc.ozet.gelir_tl)}`, true] : ["Günlük, haftalık, aylık", null]; },
};
export const EKRANLAR = { genel: "Özet", bugun: "Bugün", denetci: "Model denetimi", kilavuz: "Kılavuz", temel: "Temel bilgiler", harita: "Harita", ag: "Santral ağı", hidroloji: "Gelen su", yagmur: "Yağmur ve kar", mevsim: "Mevsim su tahmini", fiyatriski: "Fiyat riski", yagisakis: "Akış modeli", suozellik: "Suyun özellikleri", baraj: "Gövde ve göl", suyolu: "Boru", turbin: "Türbin ve jeneratör", turbinsecim: "Türbin seçimi", turbinici: "Türbinin içi", dinamik: "Santral dinamiği", sebeke: "Şebeke bağlantısı", taskin: "Taşkın", piyasa: "Piyasa fiyatları", ptf: "PTF tahmini", optimizasyon: "Ünite kurallı plan", takvim: "Plan ve optimizasyon", gunici: "Şu andan sonrası", teklif: "Satış teklifi", kotlar: "Göl kotları", scada: "SCADA", govde: "Gövde hesabı", karne: "Tahmin karnesi", denge: "Denge bacası", sudegeri: "Suyun değeri", gip: "Gün içi piyasası", takip: "Plan ve gerçek", bakim: "Bakım zamanı", fizibilite: "Kârlılık", tasarim: "En kârlı boyut", finans: "Kredi ve YEKDEM", izin: "İzinler", ayarlar: "Hesap ayarları", gecmis: "Geçmiş ve yedek", kosular: "Çalıştırma geçmişi", grafikler: "Sonuç grafikleri", sonuc: "Simülasyon sonucu", senaryolar: "Senaryo listesi", kiyas: "Karşılaştırma", tarama: "Tarama ve belirsizlik", veri: "Saatlik model", ekonomi: "Ayrıntılı ekonomi" };
// Üretim planı tek ekrandır: optimizasyon, aynı ekranın ünite kuralları açık hâlidir (docs/kararlar/0069)
export const AYNI_EKRAN = { optimizasyon: "takvim" };
// Adı değişen ekranlar eski adlarıyla da aranır
export const ESKI_ADLAR = { takvim: "Günlük, haftalık, aylık plan", optimizasyon: "Optimizasyon" };
export const yol = () => YOLLAR[u.proje().yol] ? u.proje().yol : u.proje().harita ? "kur" : "islet";

// Sık görülen santral türleri için sentetik başlangıç değerleri; kalanını Temel bilgiler ekranı hesaplar
const SABLONLAR = [
  ["Barajlı, orta düşü", "Francis, mevsimlik depolama", { mw: 60, dusu_m: 120, baraj_m: 90, hacim_hm3: 150, rejim: "toros" }],
  ["Nehir tipi, alçak düşü", "Kaplan, az depolama", { mw: 12, dusu_m: 14, baraj_m: 12, hacim_hm3: 2, rejim: "batikara" }],
  ["Yüksek düşü, uzun cebri boru", "Pelton, küçük tutma gölü", { mw: 25, dusu_m: 420, baraj_m: 15, hacim_hm3: 0.4, rejim: "dogukara" }],
  ["Küçük HES", "Günlük depolama", { mw: 3, dusu_m: 55, baraj_m: 10, hacim_hm3: 0.1, boru_boyu_m: 150, rejim: "marmara" }],
];
async function sablonAc([ad, , degerler]) {
  if (!await u.yeniYol("kur", "temel")) return;
  u.degistir(() => { tesis(0).temel = { ad, ...degerler }; });
  await u.ciz(); u.bildir(`${ad} şablonu açıldı. Değerleri değiştirip Modeli kur düğmesine basın.`);
}
export async function baslangicEkrani() {
  const son = u.sonProje(), isle = (is) => u.dene(is), kayitlar = await u.istek("projeler").catch(() => []);
  const tarih = (z) => new Date(z * 1000).toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
  const tur = (simge, ad, metin, ...dugmeler) => h("section", { class: "calisma-turu" }, ikon(simge), h("div", {}, h("h3", {}, ad), h("p", {}, metin), h("div", { class: "ust" }, ...dugmeler)));
  return [h("div", { class: "baslangic" }, h("h1", {}, "Hidroelektrik santral planlama ve yatırım analizi"),
    yeniSurum(),
    son && h("button", { class: "devam", onclick: isle(() => u.devam()) }, ikon("sonuc"), h("span", {}, h("b", {}, `Kaldığım yerden devam et: ${son.ad}`), h("small", {}, `${YOLLAR[son.yol]?.ad ?? "Proje"}, ${son.santraller.map((x) => x.ad).join(", ")}`))),
    h("div", { class: "baslangic-duzen" },
      h("div", { class: "kart" }, h("h2", {}, "Yeni çalışma"),
        tur("takvim", "Hazır santralimi simüle et", "Çalışan santralin günlük, haftalık ve aylık üretim planı. Su, göl ve PTF ile hangi saatte ne kadar üretileceğini bulur.",
          h("button", { class: "ana", onclick: isle(() => u.yeniYol("islet", "temel")) }, "Santral bilgilerimi gir"), h("button", { onclick: isle(() => u.yeniYol("islet", "harita")) }, "Santralimi haritada bul")),
        tur("tasarim", "Yeni santral mantıklı mı?", "Kurulacak santralin üretimi, maliyeti ve kârlılığı. Yer seçerek veya bilinen değerlerle başlanır.",
          h("button", { class: "ana", onclick: isle(() => u.yeniYol("kur", "temel")) }, "Konum olmadan, değerlerle başla"), h("button", { onclick: isle(() => u.yeniYol("kur", "harita")) }, "Haritadan yer seç")),
        h("section", { class: "calisma-turu" }, ikon("baraj"), h("div", {}, h("h3", {}, "Şablondan başla"), h("p", {}, "Değerler örnektir, gerçek bir santrali göstermez."), h("div", { class: "sablonlar" }, SABLONLAR.map((x) => h("button", { onclick: isle(() => sablonAc(x)) }, h("b", {}, x[0]), h("small", {}, `${birimli(x[2].mw, "MW")}, ${sayi(x[2].dusu_m)} m. ${x[1]}`))))))),
      h("div", { class: "kart" }, h("h2", {}, "Son projeler"),
        kayitlar.length ? h("table", { class: "son-projeler" }, h("tbody", {}, kayitlar.slice(0, 8).map((k) => h("tr", {}, h("td", {}, h("button", { class: "sade", "data-proje": k.ad, onclick: isle(() => u.projeAc(k.ad)) }, k.ad)), h("td", {}, tarih(k.zaman)))))) : h("p", { class: "not" }, "Henüz kayıtlı proje yok. Kaydettiğiniz projeler burada görünür."),
        h("div", { class: "ust alt-secenek" }, h("button", { onclick: isle(() => u.projeSec(false)) }, "Kayıtlı proje aç"), h("button", { onclick: isle(() => u.projeSec(true)) }, "Örnek projeyle dene")))),
    u.epiasKarti())];
}

// ---- Mevcut santral ----
const r4 = (x) => +x.toPrecision(4), DEPO_USSU = 2.5;  // V vadi kabulü, ekranlar.js ile aynı
export const BICIM = [0.9, 1, 1.4, 1.9, 1.6, 1, 0.6, 0.45, 0.45, 0.6, 0.9, 1.2];  // yağış alınamazsa uydurma ama tipik yıl
export function santralKur({ ad, mw, dusu, debi, hacim, akis, bicim = BICIM, yukseklik, konum, yagis, turbin, unite, gider, boruBoyu }, p) {
  const q = debi ?? r4(mw * 1000 / (9.81 * dusu * 0.9)), o = bicim.reduce((a, b) => a + b, 0) / 12, aylik = bicim.map((x) => r4(x / o * akis)), H = yukseklik;
  const oran = 0.6, min = r4(hacim * oran ** DEPO_USSU), bas = r4((min + hacim) / 2), can = 0.1;
  const hatKm = mw < 1 ? 2 : mw < 10 ? 5 : 10;  // küçük santral dağıtım hattına yakın bağlanır
  const orta = H * (bas / hacim) ** (1 / DEPO_USSU);
  return {
    santral: { ad, santral: { net_dusu_m: dusu, verim: 0.9, turbin_maks_m3s: q, makine: { turbin_tipi: turbin, unite_sayisi: unite, en_az_calisma_saat: 3, en_az_durus_saat: 1, start_gideri_tl: gider, ...(boruBoyu ? { boru_boyu_m: boruBoyu } : {}) } },
      rezervuar: { min_hm3: min, maks_hm3: hacim, baslangic_hm3: bas }, giris_m3s: aylikSeri(p, aylik), can_suyu_m3s: aylikSeri(p, aylik.map((x) => Math.min(can * akis, 0.9 * x))) },
    tesis: { akis_m3s: aylik, can_orani: can, yagis_mm: yagis ?? null, ...(konum ? { konum } : {}), izin: {}, baraj: { tip: H > 60 ? "dolgu" : "beton", yukseklik_m: H, tepe_boyu_m: 4 * H, en_az_oran: oran, ek_dusu_m: r4(dusu - orta) }, hat: { kv: mw > 40 ? 154 : 34.5, km: hatKm, km_tahmin: hatKm } },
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
