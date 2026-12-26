// Fiyat tahmini tutmazsa planın geliri ve saatlerin sağlamlığı. Kurallar: docs/kararlar/0054-fiyat-riski.md
import { baslik, bilgi, kart, not, olcu, tesis } from "./ekranlar.js";
import { aylar, cubuk, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { basligi, birimIkili, birimli, olcuDeger } from "./olcu.js";
import { girdi } from "./takvim.js";

let u, suruyor = false;
const sonuclar = new Map();
export const bagla = (uygulama) => { u = uygulama; };
const DURUM = { saglam: ["Sağlam", "tamam"], bagli: ["Fiyata bağlı", "bilgi"], zayif: ["Zayıf", "eksik"], yedek: ["Yedek saat", "bilgi"] };
const iki = (x) => String(x).padStart(2, "0"), gunAdi = (ilk, t) => { const d = new Date(ilk + "T00:00Z"); d.setUTCDate(d.getUTCDate() + Math.floor(t / 24)); return `${d.getUTCDate()} ${aylar[d.getUTCMonth()]}`; };

export async function ekran() {
  const p = u.proje().ptf, gun = Math.min(7, tesis().isletme?.gun ?? 1), g = { ...girdi(), gun }, k = `${u.projeNo()}|${JSON.stringify(g)}`, r = sonuclar.get(k);
  const hesapla = u.dene(async () => {
    if (suruyor) return;
    suruyor = true; u.ciz();
    try { sonuclar.set(k, await u.istek("fiyat_riski", g)); u.bildir("Fiyat riski hazır."); } finally { suruyor = false; if (u.gorunum() === "fiyatriski") u.ciz(); }
  });
  const ust = baslik("fiyatriski", "Fiyat riski", p && h("button", { class: "ana", disabled: suruyor, onclick: hesapla }, suruyor ? "Hesaplanıyor…" : r ? "Yeniden hesapla" : "Hesapla"));
  const giris = h("p", {}, "Plan, fiyat tahminine göre yapılır. Bu ekran, tahmin geçmişteki kadar yanılırsa gelirin ne olacağını ve hangi saatlerde satışın sağlam olduğunu gösterir.");
  if (!p) return [ust, giris, bilgi("Önce fiyat geçmişi gerekir: tahminin ne kadar yanıldığı oradan ölçülür."), h("div", { class: "ust" }, h("button", { class: "ana", onclick: () => u.git("piyasa") }, "Piyasa fiyatlarını aç"))];
  if (!r) return [ust, giris, not(`${gun === 1 ? "24 saatlik" : `${gun} günlük`} plan için hesaplanır; süreyi Üretim planı ekranından değiştirin. Bir dakikaya kadar sürebilir.`)];
  const S = r.saatler, etiket = S.map((_, t) => `${gun > 1 ? gunAdi(r.ilk, t) + " " : ""}${iki(t % 24)}:00`), say = (d) => S.filter((x) => x.durum === d).length;
  const satir = S.map((x, t) => ({ ...x, t })).filter((x) => x.durum !== "bos"), fark = r.bilen_tl > 0 ? r.kayip_tl / r.bilen_tl : 0;
  const N = 12, enAz = r.gelirler_tl[0], enCok = r.gelirler_tl.at(-1), adim = Math.max((enCok - enAz) / N, 1e-9), kutu = Array(N).fill(0);
  for (const x of r.gelirler_tl) kutu[Math.min(N - 1, Math.floor((x - enAz) / adim))]++;
  return [ust, r.sentetik ? bilgi("Fiyat geçmişi uydurma. Sonucun anlamlı olması için gerçek PTF geçmişi yükleyin.") : null, giris,
    h("div", { class: "olculer" }, olcu("Tahmin tutarsa gelir", ...birimIkili(r.tahminle_tl, "TL")), olcu("Onda sekiz olasılık", `${olcuDeger(r.p10_tl, "TL")} - ${olcuDeger(r.p90_tl, "TL")}`, birimIkili(1, "TL")[1]), olcu("En kötü onda bir, ortalama", ...birimIkili(r.en_kotu_tl, "TL")), olcu("Fiyatı bilmemenin bedeli", ...birimIkili(r.kayip_tl, "TL"))),
    h("p", { class: `bilgi ${fark < 0.05 ? "iyi" : ""}` }, `Fiyatı baştan bilen bir plan ortalama ${birimli(r.bilen_tl, "TL")} kazanırdı; bu plan onun %${sayi(100 * (1 - fark), 1)} kadarını kazanıyor. `, fark < 0.05 ? "Saat seçimi fiyat hatasına dayanıklı; asıl risk fiyatın genel düzeyidir." : "Saat seçimi fiyat hatasından etkileniyor. Fiyata bağlı saatleri en düşük fiyat yazarak teklif edin."),
    kart(null, zamanGrafikleri(etiket, [
      { ad: "Fiyat", birim: "TL/MWh", basamak: 0, boy: 190, bant: { ad: "onda sekiz olasılık", alt: S.map((x) => x.p10), ust: S.map((x) => x.p90) }, seriler: [{ ad: "Tahmin", renk: RENK.koyu, veri: S.map((x) => x.fiyat) }] },
      { ad: "Plandaki üretim", birim: "MW", basamak: 1, boy: 110, seriler: [{ ad: "Üretim", renk: RENK.mavi, veri: S.map((x) => x.guc_mw) }] },
      { ad: "Saatin en iyi planlarda çalışma payı", birim: "%", basamak: 0, boy: 110, seriler: [{ ad: "Pay", renk: RENK.turuncu, veri: S.map((x) => 100 * x.pay) }] }]).el),
    h("div", { class: "ikili" }, kart(null, cubuk({ baslik: "Gelirin dağılımı", birim: "olası fiyat yolu", etiketler: kutu.map((_, i) => sayi((enAz + (i + 0.5) * adim) / 1000)), seriler: [{ ad: "Yol sayısı", renk: RENK.mavi, veri: kutu }], not: `Alt eksen: ${gun === 1 ? "günlük" : `${gun} günlük`} gelir, bin TL. ${r.yol} fiyat yolu.` })),
      kart("Saatlerin sağlamlığı", h("ul", {}, h("li", {}, h("b", {}, `Sağlam, ${say("saglam")} saat. `), "Fiyat değişse de en iyi planların en az %80'inde çalışılır. Düşük fiyatla da satılabilir."), h("li", {}, h("b", {}, `Fiyata bağlı, ${say("bagli")} saat. `), "Planların %40-80'inde çalışılır. Satış teklifi ekranındaki en düşük fiyatla teklif edin."), h("li", {}, h("b", {}, `Zayıf, ${say("zayif")} saat. `), "Planda var, ama çoğu yolda daha iyi saat çıkıyor."), h("li", {}, h("b", {}, `Yedek, ${say("yedek")} saat. `), "Planda yok, ama yolların en az %40'ında çalışmak daha iyi. Yüksek fiyatla ek teklif verilebilir; ikisi birden kabul edilirse göldeki suyun yettiğini denetleyin.")))),
    kart("Saat saat", h("div", { class: "tablo uzun" }, h("table", { id: "fiyat-riski" }, h("thead", {}, h("tr", {}, ["Saat", "Plan MW", "Tahmin TL/MWh", "Az TL/MWh", "Çok TL/MWh", "Çalışma payı", "Durum"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, satir.map((x) => h("tr", {}, [etiket[x.t], x.guc_mw > 1e-6 ? olcuDeger(x.guc_mw, "MW", 1) : "–", olcuDeger(x.fiyat, "TL/MWh"), olcuDeger(x.p10, "TL/MWh"), olcuDeger(x.p90, "TL/MWh"), `%${sayi(100 * x.pay)}`].map((y) => h("td", {}, y)), h("td", {}, h("span", { class: `durum-im ${DURUM[x.durum][1]}` }, DURUM[x.durum][0]))))))),
      not(`Fiyat yolları, tahmin yönteminin geçmişteki ${r.yol} denemede yaptığı saatlik hatalardır. Çalışma payı bunların ${r.bilen_yol} tanesinde plan yeniden çözülerek bulundu; pay bu yüzden yaklaşık %${sayi(100 / r.bilen_yol)} adımlarla değişir. Su, bu hesapta beklenen değerde tutulur.`))].filter(Boolean);
}
