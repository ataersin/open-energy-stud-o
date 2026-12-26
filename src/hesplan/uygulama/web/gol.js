// Haritadaki barajın gölü: nasıl bulunduğu, ara seviyeler, dolma süresi ve buharlaşma. Kurallar: docs/kararlar/0043-gol.md
import { h, sayi, egri, RENK, aylar } from "./grafik.js";
import { birimli } from "./olcu.js";

const AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const YIL = [["kurak", "Kurak yıllar (%30 az su)", RENK.turuncu], ["olagan", "Olağan yıllar", RENK.mavi], ["sulu", "Sulu yıllar (%30 çok su)", RENK.koyu]];
const not = (m) => h("p", { class: "not" }, m);
const hacimYaz = (v) => `${birimli(v, "hm³", v < 1 ? 2 : v < 100 ? 1 : 0)}`, alanYaz = (a) => `${sayi(a, a < 10 ? 2 : 1)} km²`;
const sureYaz = (ay) => ay == null ? "10 yılda dolmuyor" : ay < 1 ? `${sayi(Math.max(1, ay * 30))} gün` : ay < 24 ? `${sayi(ay, ay < 10 ? 1 : 0)} ay` : `${sayi(ay / 12, 1)} yıl`;

// Dolma ve buharlaşma hesabının girdisi; akış veya yağış yoksa null
export function dolumGirdisi(d, b) {
  if (!d.akis || !d.iklim || !b.akis || !(b.hacim > 0)) return null;
  return { egri: d.egri, en_az_hm3: b.enAzHacim, akis_m3s: b.akis, yerel_akis_m3s: d.akis.debi_m3s, alan_km2: d.alan_km2, yagis_mm: d.iklim.yagis_mm, sicaklik: d.iklim.sicaklik, olcum_kotu_m: d.iklim.kot_m, gol_kotu_m: b.maks, enlem: d.enlem, can_suyu_orani: 0.1, bas_ay: d.dolum_ayi ?? 9, dusu_m: Math.max(0, b.dusu) };
}
const son = { anahtar: "", r: null };
async function dolumAl(u, g) {
  const k = JSON.stringify(g);
  if (son.anahtar !== k) { const r = await u.istek("gol_dolum", g); son.anahtar = k; son.r = r; }
  return son.r;
}
function dolumSonucu(r, d) {
  const ilk = d.dolum_ayi ?? 9, y = r.yillar, kayip = r.net_kayip_yil_hm3;
  return [
    h("table", { id: "gol-dolum" }, h("thead", {}, h("tr", {}, ["Yağış durumu", "Üretim başlayabilir", "Göl dolar"].map((x) => h("th", {}, x)))),
      h("tbody", {}, YIL.map(([k, ad]) => h("tr", {}, h("td", { style: "white-space:normal" }, ad), h("td", {}, sureYaz(y[k].en_az_ay)), h("td", {}, sureYaz(y[k].dolu_ay)))))),
    egri({ baslik: "Göl dolarken", birim: "hm³", xBirim: "ay", xBasamak: 0, basamak: 1, boy: 190, seriler: YIL.map(([k, ad, renk]) => ({ ad: ad.split(" (")[0], renk, noktalar: y[k].hacim_hm3.map((v, i) => [i, v]) })), yatay: [["en az işletme", d.enAz]] }),
    not(`Kapaklar ${AYLAR[ilk].toLocaleLowerCase("tr")} başında kapanır, türbin çalışmaz, dereye can suyu bırakılır. Çizgi her ay sonundaki suyu gösterir.`),
    h("p", { id: "gol-buhar" }, h("b", {}, "Buharlaşma: "), `göl yüzeyinden yılda yaklaşık ${sayi(r.buharlasma_yil_mm)} mm su uçar. ${kayip > 0 ? `Göle yağan yağmur ve eskiden o topraktan zaten akan su çıkınca net kayıp yılda ${hacimYaz(kayip)}; gelen suyun %${sayi(100 * r.net_kayip_orani, r.net_kayip_orani < 0.1 ? 1 : 0)} kadarı, yaklaşık ${sayi(r.kayip_mwh)} MWh elektrik.` : "Burada göle yağan yağış bunu karşılıyor, net kayıp yok."} Modele aktarırken gelen sudan düşülür.`),
  ];
}
// ciz(seviye | null): haritadaki gölü o su kotunda gösterir; null dolu göl
export function golKarti(u, d, b, { kapali, ciz, araDeger, yaz, yenile }) {
  const metin = h("b", { id: "gol-seviye" }), oku = (kot) => { metin.textContent = `${sayi(kot - d.dere_kotu_m, 1)} m su: ${hacimYaz(araDeger(d.egri, 0, kot, 1))}, ${alanYaz(araDeger(d.egri, 0, kot, 2))}`; };
  let sayac;
  const surgu = h("input", { type: "range", min: 5, max: 100, step: 5, value: 100, disabled: kapali, "aria-label": "Göldeki su seviyesi", oninput: () => {
    const kot = d.dere_kotu_m + d.yukseklik_m * surgu.value / 100; oku(kot); clearTimeout(sayac);
    sayac = setTimeout(() => ciz(+surgu.value === 100 ? null : kot).catch((e) => u.bildir(e.message, true)), 120);
  } });
  oku(b.maks);
  const g = dolumGirdisi(d, b), kutu = h("div", {}, not(g ? "Hesaplanıyor…" : "Dolma süresi için önce yağıştan akışı tahmin edin."));
  if (g) dolumAl(u, g).then((r) => kutu.replaceChildren(...dolumSonucu(r, { ...d, enAz: b.enAzHacim })), (e) => kutu.replaceChildren(h("p", { class: "bilgi" }, e.message)));
  const ay = h("select", { id: "gol-ay", onchange: () => { yaz(() => { d.dolum_ayi = +ay.value; }); yenile(); } }, AYLAR.map((x, i) => h("option", { value: i, selected: i === (d.dolum_ayi ?? 9) }, x)));
  const adim = (x, m) => h("li", {}, h("b", {}, x + " "), m), ucMetre = b.hacim > 0 ? 100 * 3 * d.egri.at(-1)[2] / b.hacim : null;
  return h("section", { class: "kart", id: "gol-karti" }, h("h2", {}, "Göl nasıl oluşuyor?"),
    h("div", { class: "ust" }, h("span", {}, "Suyu alçaltıp yükseltin"), h("span", { class: "sag" }, metin)), surgu,
    h("div", { class: "alan genis" }, h("label", { for: "gol-ay" }, "Su tutmaya başlanan ay"), ay), kutu,
    h("details", {}, h("summary", {}, "Göl nasıl hesaplanıyor, ne kadar güvenilir?"), h("ol", {},
      adim("Araziyi okur.", `Uydu yükseklik verisinden barajın çevresi küçük karelere bölünür. Bu gölde kare kenarı yaklaşık ${sayi(d.gol_hucre_m ?? 14)} m.`),
      adim("Barajı koyar.", `Dere yatağından ${sayi(d.yukseklik_m)} m yukarıda, vadinin iki yamacını en kısa yoldan birleştiren çizgi baraj olur.`),
      adim("Suyu yükseltir.", "Barajın arkasında bu kottan alçak ve birbirine bağlı bütün kareler su altında kalır. Göl bu yüzden vadinin şeklini alır."),
      adim("Hacmi toplar.", "Her karede su derinliği x karenin alanı toplanır. Aynı hesap 20 ayrı seviyede yapılır; santral modeli bu eğriyi kullanır.")),
      not(`Kayıtlarda baraj yüksekliği temelden ölçülür, buradaki yükseklik dere yatağından suyun yüzeyine kadardır; bu yüzden daha küçüktür.${ucMetre != null ? ` Yükseklik verisi 3 m yanılırsa bu gölün hacmi yaklaşık %${sayi(ucMetre)} değişir.` : ""}`),
      not("Haritada zaten var olan göllerin tabanı görünmez, yalnız su yüzeyi bilinir. Eski bir barajın üstüne kurulan göl bu yüzden gerçeğinden küçük çıkar. Zeminden sızan su hesaba katılmaz.")));
}
