// Gelecek altı ayın su tahmini, 30 günlük dönemlerle. Kurallar: docs/kararlar/0053-mevsim-tahmini.md
import { baslik, bilgi, debiYaz, glofasHucresi, hesapGirdisi, kart, not, ort, tesis } from "./ekranlar.js";
import { aylar, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { ikon } from "./ikon.js";
import { basligi, birimi, birimli } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const gun = (g) => `${+g.slice(8)} ${aylar[+g.slice(5, 7) - 1]}`;
const yer = (t) => t.konum ? glofasHucresi(t) ?? { enlem: t.konum.enlem, boylam: t.konum.boylam } : null;

async function al() {
  const t = tesis(), y = yer(t);
  if (!y) throw new Error("Önce santralin yeri gerekli. Haritadan seçin.");
  u.bildir("Akarsuyun günlük geçmişi alınıyor");
  // Seçilmiş hücre varsa aynen kullanılır; yoksa çevredeki hücrelerden debisi en yakın olan aranır
  const r = await u.beklerken(u.istek("mevsim_tahmini", { ...y, beklenen_m3s: glofasHucresi(t) ? null : ort(t.akis_m3s) }));
  u.degistir(() => { t.mevsim = { ...r, konum: { ...t.konum } }; });
  await u.ciz(); u.bildir("Altı aylık su tahmini hazır.");
}
// Dönemin projedeki mevsim normali: aylık akışın o günlere düşen ortalaması
function normali(ilk, akis) {
  let top = 0;
  for (let k = 0, d = new Date(ilk + "T00:00Z"); k < 30; k++, d.setUTCDate(d.getUTCDate() + 1)) top += akis[d.getUTCMonth()];
  return top / 30;
}
// GloFAS'ta kuru, projede akışlı dönemde oran tanımsızdır: tahmin yazılmaz (NaN, ekranda "–")
export function satirlar(m, akis) {
  return m.aylar.map((a) => { const n = normali(a.ilk, akis), k = a.normal_m3s > 0 ? n / a.normal_m3s : n > 0 ? NaN : 0; return { ...a, normal: n, az: a.p10_m3s * k, orta: a.p50_m3s * k, cok: a.p90_m3s * k }; });
}
const yuzde = (x) => Number.isFinite(x) ? `%${sayi(100 * x)}` : "–";
const guven = (b) => b >= 0.4 ? ["İyi", "tamam"] : b >= 0.15 ? ["Orta", "bilgi"] : b >= 0.01 ? ["Zayıf", "eksik"] : ["Yok, normal kullanıldı", ""];

function nasil() {
  const adim = (b, m) => h("li", {}, h("b", {}, b + " "), m);
  return kart("Nasıl tahmin ediliyor?", h("ol", {},
    adim("Akarsuyun geçmişine bakar.", "GloFAS modelinin bu akarsu için yaklaşık 29 yıllık günlük debisi alınır. Ölçüm değildir; bu yüzden debinin kendisi değil, normale oranı kullanılır ve sizin aylık akışınızla çarpılır."),
    adim("Bugünü geçmişle karşılaştırır.", "Son 7, 30 ve 90 günün debisi, her yılın aynı günleriyle karşılaştırılır. Yeraltı suyu ve dağdaki kar yavaş boşaldığı için sulu dönem birkaç hafta sulu, kurak dönem kurak gitme eğilimindedir."),
    adim("Kendini sınar.", "Her yıl, yalnız ondan önceki yıllardan öğrenilerek tahmin edilir. Beceri, hata karesinin mevsim normaline göre yüzde kaç azaldığıdır. Azalmıyorsa o dönemde normal kullanılır.")),
    not("Türkiye'nin 46 akarsu noktasında denendi. Ortadaki noktada ilk 30 günün hata karesi %50, ikincinin %25, üçüncünün %11 azaldı; dördüncüden sonra mevsim normalinden iyi değil. Gerçek değer, dönemlerin yaklaşık %80'inde aralığın içinde kaldı. Gelecek aylarda yağacak yağmur bilinmez, aralık bu yüzden geniştir."));
}
export async function ekran() {
  const t = tesis(), m = t.mevsim, ust = baslik("mevsim", "Mevsim su tahmini", h("button", { class: "ana", onclick: u.dene(al) }, m ? "Tahmini yenile" : "Tahmini al"));
  if (!m) return [ust, h("p", {}, "Önümüzdeki altı ayda ne kadar su geleceğini 30 günlük dönemlerle, belirsizliğiyle gösterir. Gölü doldurma, bakım ve uzun dönem satış kararları içindir."), bilgi(t.konum ? "Tahmin henüz alınmadı. İnternet gerekir." : "Önce santralin yeri gerekli. Haritadan seçin."), nasil()];
  const akis = hesapGirdisi().akis_m3s, l = satirlar(m, akis), top = (k) => l.reduce((a, x) => a + x[k] * 30 * 0.0864, 0), kuru = l.some((a) => Number.isNaN(a.orta)), oran = m.son_30_gun_orani, eski = (new Date(u.acilis().bugun) - new Date(m.bugun)) / 864e5;
  const kpi = (simge, ad, deger, birim, alt) => h("div", {}, ikon(simge), h("span", {}, ad), h("b", {}, deger, " ", h("small", {}, birim)), h("em", {}, alt));
  return [ust, m.konum.enlem !== t.konum?.enlem || m.konum.boylam !== t.konum?.boylam ? bilgi("Bu tahmin santralin eski yeri içindir, yenileyin.") : eski > 10 && bilgi(`Bu tahmin ${sayi(eski)} gün önceki akışa göre yapıldı, yenileyin.`), kuru && bilgi("GloFAS bazı dönemlerde akarsuyu kuru gösteriyor, projedeki aylık akış ise sıfır değil. O dönemlerin tahmini hesaplanamadı. Aylık akışı veya santralin yerini denetleyin."),
    h("div", { class: "kpi" }, kpi("hidroloji", "Son 30 günün akışı", oran === null ? "–" : yuzde(oran), "", oran === null ? "Hesaplanamadı: bu mevsimde akarsu kuru" : "Mevsim normaline göre"), kpi("damla", "Gelecek 30 gün", debiYaz(l[0].orta), birimi("m³/s"), `${debiYaz(l[0].az)} ile ${debiYaz(l[0].cok)} arası, normal ${debiYaz(l[0].normal)}`), kpi("gol", "Gelecek 6 ay toplamı", sayi(top("orta"), 1), "hm³", `Normali ${sayi(top("normal"), 1)} hm³`)),
    kart(null, zamanGrafikleri(l.map((a) => gun(a.ilk)), [{ ad: "Gelen su, 30 günlük ortalama", birim: "m³/s", basamak: 1, boy: 230, bant: { ad: "onda sekiz olasılık", alt: l.map((a) => a.az), ust: l.map((a) => a.cok) }, seriler: [{ ad: "Beklenen", renk: RENK.mavi, veri: l.map((a) => a.orta) }, { ad: "Mevsim normali", renk: "#9aa9b5", veri: l.map((a) => a.normal) }] }]).el),
    kart("Dönem dönem", h("div", { class: "tablo" }, h("table", { id: "mevsim-tablo" }, h("thead", {}, h("tr", {}, ["Dönem", "Normal m³/s", "Az m³/s", "Beklenen m³/s", "Çok m³/s", "Normale göre", "Beklenen hm³", "Beceri", "Güven"].map((x) => h("th", {}, basligi(x))))),
      h("tbody", {}, l.map((a) => { const [ad, sinif] = guven(a.beceri); return h("tr", {}, [`${gun(a.ilk)} - ${gun(a.son)}`, debiYaz(a.normal), debiYaz(a.az), debiYaz(a.orta), debiYaz(a.cok), yuzde(a.orta / a.normal), sayi(a.orta * 30 * 0.0864, 1), `%${sayi(100 * a.beceri)}`].map((x) => h("td", {}, x)), h("td", {}, h("span", { class: `durum-im ${sinif}` }, ad))); })))),
      not(`Beklenen, ortadaki değerdir: gerçek su yarı olasılıkla bunun altında, yarı olasılıkla üstünde kalır. Taşkınlı yıllar ortalamayı yükselttiği için becerisi olmayan dönemde de normalin biraz altında görünebilir. Kayıt ${m.kayit_ilk.slice(0, 4)} yılından başlıyor, ortalaması ${birimli(m.ortalama_m3s, "m³/s", 1)}.`)),
    nasil()];
}
