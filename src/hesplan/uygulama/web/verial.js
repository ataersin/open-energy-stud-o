// Excel veya CSV'den veri alma: dosya okunur, sütunlar kullanıcıyla eşlenir, denetlenir ve modele yazılır.
import { akisiYaz, boyutla, tesis, yazildi } from "./ekranlar.js";
import { aylar, h, sayi } from "./grafik.js";
import { excele } from "./grafikarac.js";
import { sayiOku } from "./sayioku.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const EN_COK_ADIM = 40000;
const sayiMi = (x) => typeof x === "number" ? x : x === null || x === "" ? NaN : sayiOku(String(x));
const gecerli = (y, a, g, s, d) => { const t = new Date(Date.UTC(y, a - 1, g, s, d)); return t.getUTCMonth() === a - 1 && t.getUTCDate() === g && s < 24 && d < 60 ? t : null; };  // 30 Şubat gibi günler okunmaz
const tarihMi = (x) => { const m = String(x ?? "").trim(); let k = /^(\d{4})-(\d\d)-(\d\d)(?:[T ](\d\d):(\d\d))?/.exec(m); if (k) return gecerli(+k[1], +k[2], +k[3], +(k[4] ?? 0), +(k[5] ?? 0)); k = /^(\d{1,2})[./](\d{1,2})[./](\d{4})(?:\s+(\d{1,2}):(\d\d))?/.exec(m); return k ? gecerli(+k[3], +k[2], +k[1], +(k[4] ?? 0), +(k[5] ?? 0)) : null; };
const artan = (l, ad) => l.forEach((x, i) => { if (i && !(x > l[i - 1])) throw new Error(`${ad} her satırda artmalı; ${i + 1}. satırda artmıyor.`); });
const gunTr = (g) => g.split("-").reverse().join(".");
const eksiYok = (l, ad) => l.forEach((x, i) => { if (x < 0) throw new Error(`${ad} negatif olamaz; ${i + 1}. satır ${sayi(x, 2)}.`); });

// Sütun: anahtar, ad, birim seçenekleri [ad, çarpan], başlıkta aranan kelimeler, tur
const DEBI = [["m³/s", 1], ["L/s", 0.001]];
const HEDEFLER = {
  aylik: { ad: "Aylık ortalama gelen su", aciklama: "Ocaktan aralığa 12 satır.", sutunlar: [["akis", "Akış", DEBI, /ak[ıi][şsm]|debi|m3|m³/i]], ornek: [["Ay", "Akış (m³/s)"], ...aylar.map((a, i) => [a, [12, 14, 21, 30, 28, 15, 7, 5, 4, 5, 8, 11][i]])],
    al: ({ akis }) => { if (akis.length !== 12) throw new Error(`12 ay bekleniyor, dosyada ${akis.length} sayı var.`); eksiYok(akis, "Akış"); return () => aylikYaz(akis); } },
  gunluk: { ad: "Günlük gelen su ölçümü", aciklama: "En az bir yıllık tarih ve debi. Aylık ortalamalar ve debi süreklilik eğrisi buradan hesaplanır.", sutunlar: [["tarih", "Tarih", null, /tarih|g[üu]n|date/i, "tarih"], ["akis", "Debi", DEBI, /ak[ıi][şsm]|debi|m3|m³/i]], ornek: [["Tarih", "Debi (m³/s)"], ["2020-01-01", 12.5], ["2020-01-02", 13.1]],
    al: ({ tarih, akis }) => {
      eksiYok(akis, "Debi");
      const gunler = new Map(), t = Array(12).fill(0), n = Array(12).fill(0);
      akis.forEach((q, i) => { const g = tarih[i].toISOString().slice(0, 10), a = tarih[i].getUTCMonth(); if (gunler.has(g)) throw new Error(`${gunTr(g)} günü iki kez yazılmış: ${gunler.get(g)}. ve ${i + 1}. veri satırı. Her gün için tek değer olmalı.`); gunler.set(g, i + 1); t[a] += q; n[a]++; });
      const azay = n.findIndex((x) => x < 20);
      if (azay >= 0 || akis.length < 365) throw new Error(`Her aydan en az 20 farklı gün ve toplam en az 365 gün gerekir; dosyada ${sayi(akis.length)} gün var${azay >= 0 ? `, ${aylar[azay]} ayında ${n[azay]} gün` : ""}.`);
      const sirali = [...gunler.keys()].sort(), eksik = (Date.parse(sirali.at(-1)) - Date.parse(sirali[0])) / 864e5 + 1 - akis.length, sira = akis.toSorted((a, b) => b - a);
      const enBuyuk = new Map(); akis.forEach((q, i) => { const y = tarih[i].getUTCFullYear(), x = enBuyuk.get(y) ?? [0, 0]; enBuyuk.set(y, [Math.max(x[0], q), x[1] + 1]); });
      const tamYil = [...enBuyuk].filter(([, [q, k]]) => k >= 330 && q > 0).sort(([a], [b]) => a - b);
      const yaz = () => { if (tamYil.length >= 10) taskinYaz(tamYil.map(([y]) => y), tamYil.map(([, [q]]) => q), "gunluk"); return aylikDebiYaz(); };
      const aylikDebiYaz = () => aylikYaz(t.map((x, k) => +(x / n[k]).toPrecision(5)), Array.from({ length: 101 }, (_, k) => sira[Math.round(k / 100 * (sira.length - 1))]));
      return Object.assign(yaz, { not: ` ${gunTr(sirali[0])} ile ${gunTr(sirali.at(-1))} arası ${sayi(akis.length)} gün${eksik ? `, arada ${sayi(eksik)} gün eksik; ortalamalar eldeki günlerden alındı` : ", eksik gün yok"}.` });
    } },
  taskin: { ad: "Yıllık en büyük debiler (taşkın)", aciklama: "Her yılın en büyük debisi, en az 10 yıl. Q100 ve Q1000 buradan hesaplanır.", sutunlar: [["yil", "Yıl", [["", 1]], /y[ıi]l|year/i, "bos"], ["debi", "En büyük debi", DEBI, /debi|ak[ıi][şsm]|pik|m3|m³/i]], ornek: [["Yıl", "En büyük debi (m³/s)"], ...[84, 132, 61, 210, 95, 120, 73, 158, 102, 88, 176, 140].map((q, i) => [2010 + i, q])],
    al: ({ yil, debi }) => {
      if (debi.length < 10) throw new Error(`En az 10 yıl gerekir, dosyada ${debi.length} yıl var.`);
      debi.forEach((q, i) => { if (!(q > 0)) throw new Error(`Debi pozitif olmalı; ${i + 1}. satır ${sayi(q, 2)}.`); });
      if (yil) { const ayni = yil.findIndex((y, i) => yil.indexOf(y) !== i); if (ayni >= 0) throw new Error(`${yil[ayni]} yılı iki kez yazılmış. Her yıl için tek değer olmalı.`); }
      return () => taskinYaz(yil, debi, "dosyadan");
    } },
  gol: { ad: "Göl kot, hacim ve alan eğrisi", aciklama: "İlk satır boş gölün kotu ve 0 hm³ olmalı. Kot ve hacim her satırda artar.", sutunlar: [["kot", "Kot", [["m", 1]], /kot|seviye|elev/i], ["hacim", "Hacim", [["hm³", 1], ["m³", 1e-6]], /hac[iı]m|vol/i], ["alan", "Göl alanı", [["km²", 1], ["ha", 0.01], ["m²", 1e-6]], /alan|area/i, "bos"]], ornek: [["Kot (m)", "Hacim (hm³)", "Alan (km²)"], [500, 0, 0], [520, 4, 0.5], [540, 22, 1.4], [560, 62, 2.7]],
    al: ({ kot, hacim, alan }) => {
      artan(kot, "Kot"); artan(hacim, "Hacim"); if (kot.length < 3) throw new Error("Eğri için en az 3 satır gerekir."); if (hacim[0] !== 0) throw new Error("İlk satırda hacim 0 olmalı: boş gölün (dere yatağının) kotu.");
      if (alan) eksiYok(alan, "Göl alanı");
      const alanlar = alan ?? kot.map((_, i) => { const a = Math.max(0, i - 1), b = Math.min(kot.length - 1, i + 1); return (hacim[b] - hacim[a]) / (kot[b] - kot[a]); });  // hm³ / m = km²
      return () => { const i = u.secili(), b = tesis(i).baraj; b.egri = kot.slice(1).map((z, k) => [z, hacim[k + 1], +alanlar[k + 1].toPrecision(6)]); b.dere_kotu_m = kot[0]; b.egri_kaynagi = "dosya"; yazildi(i, "hacim_hm3"); boyutla(i, { yukseklik: Math.min(b.yukseklik_m, kot.at(-1) - kot[0]) }); };
    } },
  verim: { ad: "Türbin verim eğrisi", aciklama: "Yük ve verim yüzdesi. Türbin tipi özel verim eğrisine çevrilir.", sutunlar: [["yuk", "Yük", [["%", 0.01], ["oran", 1]], /y[üu]k|debi|load/i], ["verim", "Verim", [["%", 0.01], ["oran", 1]], /ver[iı]m|eff/i]], ornek: [["Yük %", "Verim %"], [40, 75], [60, 86], [80, 91], [100, 89]],
    al: ({ yuk, verim }) => { artan(yuk, "Yük"); if (yuk.length < 2) throw new Error("Eğri için en az 2 satır gerekir."); if (yuk[0] < 0 || yuk.at(-1) > 1) throw new Error("Yük 0 ile %100 arasında olmalı. Birimi denetleyin."); if (verim.some((x) => x <= 0 || x > 1)) throw new Error("Verim 0 ile %100 arasında olmalı. Birimi denetleyin."); return () => { const s = u.proje().santraller[u.secili()].santral, { jet_sayisi, en_az_debi_orani, ...m } = s.makine ?? { unite_sayisi: 1, en_az_calisma_saat: 3, en_az_durus_saat: 1, start_gideri_tl: 0 }; s.makine = { ...m, turbin_tipi: "ozel", verim_egrisi: yuk.map((x, k) => [+x.toPrecision(6), +verim[k].toPrecision(6)]) }; }; } },
  saatlik: { ad: "Saatlik fiyat ve su serisi", aciklama: "Saatlik modelin sütunları. İstediğiniz sütunları seçin. Dosyanın dönemi modelden farklıysa öbür seriler ancak onayınızla değişir.", sutunlar: [["tarih", "Zaman", null, /zaman|tarih|saat|date/i, "tarih bos"], ["fiyat", "Fiyat", [["TL/MWh", 1]], /f[iı]yat|ptf|price/i, "bos eksi"], ["giris", "Gelen su", DEBI, /gelen|g[iı]r[iı][şs]|ak[ıi][şs]/i, "bos"], ["can", "Can suyu", DEBI, /can/i, "bos"]], ornek: [["Zaman", "Fiyat (TL/MWh)", "Gelen su (m³/s)", "Can suyu (m³/s)"], ["2026-01-01 00:00", 2100, 14, 1.4], ["2026-01-01 01:00", 1950, 14, 1.4]],
    al: ({ tarih, fiyat, giris, can }) => {
      const n = (fiyat ?? giris ?? can)?.length; if (!n) throw new Error("Fiyat, gelen su veya can suyundan en az birini seçin."); if (n > EN_COK_ADIM) throw new Error(`En çok ${sayi(EN_COK_ADIM)} adım alınır.`);
      eksiYok(giris ?? [], "Gelen su"); eksiYok(can ?? [], "Can suyu");
      let adim = null; if (tarih && n > 1) { adim = (tarih[1] - tarih[0]) / 36e5; const k = tarih.findIndex((t, i) => i && Math.abs((t - tarih[i - 1]) / 36e5 - adim) > 1e-6); if (!(adim > 0) || k > 0) throw new Error(`Zaman eşit adımlarla artmalı${k > 0 ? `; ${k + 1}. satırda bozuluyor` : ""}.`); }
      const s = u.proje().santraller[u.secili()];
      return Object.assign(() => u.seriYaz({ fiyat, giris, can, adim, baslangic: tarih?.[0].toISOString().slice(0, 16) }), { onay: () => u.donemOnayi({ n, adim, baslangic: adim && `${tarih[0].toISOString().slice(0, 16)}+03:00` }, [fiyat && u.proje().fiyat_tl_mwh, giris && s.giris_m3s, can && s.can_suyu_m3s]), not: tarih && !adim ? " Tek satırdan adım süresi bilinemez; modelin başlangıcı ve adımı değişmedi." : "" });
    } },
};
function taskinYaz(yillar, yillik_m3s, kaynak) { const t = tesis(u.secili()); t.taskin_kaydi = { yillar: yillar ?? null, yillik_m3s, kaynak, kullan: true, ...(t.taskin_kaydi?.dagilim ? { dagilim: t.taskin_kaydi.dagilim } : {}) }; }
function aylikYaz(akis, sureklilik) { const i = u.secili(), t = tesis(i); t.akis_m3s = akis; delete t.rejim; delete t.gunluk_degisim; delete t.glofas_hucresi; delete t.sureklilik_m3s; delete t.sureklilik_olcumu; if (sureklilik) { t.sureklilik_m3s = sureklilik; t.sureklilik_olcumu = [...akis]; } yazildi(i, "akis_m3s"); akisiYaz(i); }

const b64 = async (f) => { const b = new Uint8Array(await f.arrayBuffer()); let t = ""; for (let i = 0; i < b.length; i += 32768) t += String.fromCharCode(...b.subarray(i, i + 32768)); return btoa(t); };
export async function ac(ilkHedef = "aylik") {
  const hedef = h("select", { id: "v-hedef" }, Object.entries(HEDEFLER).map(([k, x]) => h("option", { value: k, selected: k === ilkHedef }, x.ad))), aciklama = h("p", { class: "not" }), dosya = h("input", { type: "file", id: "v-dosya", accept: ".xlsx,.csv,.txt" }), esleme = h("div", {}), hata = h("p", { class: "bilgi hata", role: "alert", hidden: true });
  let kitap = null, sayfaNo = 0, basSatir = 0, secimler = [];
  const H = () => HEDEFLER[hedef.value], hataYaz = (m) => { hata.hidden = !m; hata.textContent = m ?? ""; };
  // Başlık satırı: aranan sayısal sütunlarda ilk sayı görülen satırın bir üstü
  const basBul = (r) => { const i = r.findIndex((x) => x.filter((c) => !Number.isNaN(sayiMi(c))).length >= Math.min(H().sutunlar.length, 1 + (hedef.value === "gol"))); return Math.max(0, i); };
  function eslemeCiz() {
    hataYaz(null); aciklama.textContent = H().aciklama;
    if (!kitap) return esleme.replaceChildren();
    const r = kitap[sayfaNo].satirlar; basSatir = basBul(r);
    const bas = basSatir ? r[basSatir - 1] : [], en = Math.max(0, ...r.slice(0, 50).map((x) => x.length)), ad = (k) => `${String.fromCharCode(65 + k % 26)}${bas[k] ? `: ${String(bas[k]).slice(0, 28)}` : ""}`, kullanilan = new Set();
    secimler = H().sutunlar.map(([anahtar, isim, birimler, desen, tur = ""]) => {
      const sayisal = (k) => { const x = r[basSatir]?.[k]; return tur.includes("tarih") ? !!tarihMi(x) : !Number.isNaN(sayiMi(x)) && !tarihMi(x); };
      let k = bas.findIndex((x, j) => !kullanilan.has(j) && desen.test(String(x ?? "")) && sayisal(j)); if (k < 0 && !tur.includes("bos")) k = Array.from({ length: en }, (_, j) => j).findIndex((j) => !kullanilan.has(j) && sayisal(j)); if (k >= 0) kullanilan.add(k);
      const sutun = h("select", { id: `v-${anahtar}` }, h("option", { value: -1 }, tur.includes("bos") ? "Alınmasın" : "Seçin"), Array.from({ length: en }, (_, j) => h("option", { value: j, selected: j === k }, ad(j)))), birim = birimler?.length > 1 && h("select", { "aria-label": `${isim} birimi` }, birimler.map(([b], j) => h("option", { value: j, selected: j === Math.max(0, birimler.findIndex(([x]) => k >= 0 && new RegExp(`(^|[\\s(])${x.replace("³", "[³3]").replace("²", "[²2]")}([\\s)]|$)`, "i").test(String(bas[k] ?? "")))) }, b)));
      return { anahtar, isim, tur, sutun, carpan: () => birimler ? birimler[birim ? +birim.value : 0][1] : 1, el: h("div", { class: "alan genis" }, h("label", { for: `v-${anahtar}` }, isim), h("div", { class: "ust" }, sutun, birim || (birimler && h("span", { class: "birim" }, birimler[0][0])))) };
    });
    esleme.replaceChildren(...(kitap.length > 1 ? [h("div", { class: "alan genis" }, h("label", { for: "v-sayfa" }, "Sayfa"), (() => { const s = h("select", { id: "v-sayfa", onchange: () => { sayfaNo = +s.value; eslemeCiz(); } }, kitap.map((x, i) => h("option", { value: i, selected: i === sayfaNo }, x.ad))); return s; })())] : []), ...secimler.map((x) => x.el),
      h("div", { class: "tablo onizleme" }, h("table", {}, h("tbody", {}, r.slice(0, 8).map((x, i) => h("tr", { class: i < basSatir ? "soluk" : null }, h("td", {}, i + 1), Array.from({ length: Math.min(en, 8) }, (_, k) => h("td", {}, x[k] == null ? "" : typeof x[k] === "number" ? String(+x[k].toPrecision(8)).replace(".", ",") : String(x[k])))))))), h("p", { class: "not" }, `${sayi(r.length)} satır; veri ${basSatir + 1}. satırdan başlıyor.`));
  }
  function oku() {
    if (!kitap) throw new Error("Önce dosyayı seçin.");
    const r = kitap[sayfaNo].satirlar.slice(basSatir), veri = {};
    const secili = secimler.filter((x) => +x.sutun.value >= 0); for (const x of secimler) if (!secili.includes(x) && !x.tur.includes("bos")) throw new Error(`${x.isim} sütununu seçin.`);
    const dolu = r.filter((x) => secili.some((y) => x[+y.sutun.value] != null && x[+y.sutun.value] !== ""));
    for (const x of secili) veri[x.anahtar] = dolu.map((s, i) => { const ham = s[+x.sutun.value], y = x.tur.includes("tarih") ? tarihMi(ham) : sayiMi(ham) * x.carpan(); if (y === null || Number.isNaN(y)) throw new Error(`${basSatir + i + 1}. satır, ${x.isim}: "${ham ?? "boş"}" okunamadı.`); return y; });
    return H().al(veri);
  }
  hedef.addEventListener("change", eslemeCiz);
  dosya.addEventListener("change", async () => { hataYaz(null); kitap = null; try { if (dosya.files[0]) kitap = (await u.istek("tablo_oku", { ad: dosya.files[0].name, veri: await b64(dosya.files[0]) })).sayfalar; sayfaNo = 0; } catch (e) { hataYaz(e.message); } eslemeCiz(); });
  eslemeCiz();
  const sonuc = await u.soru("Excel veya CSV'den veri al", [h("div", { class: "alan genis" }, h("label", { for: "v-hedef" }, "Ne alınacak?"), hedef), aciklama, h("div", { class: "alan genis" }, h("label", { for: "v-dosya" }, "Dosya (.xlsx, .csv)"), dosya), esleme, hata,
    (kapat) => h("div", { class: "alt" }, h("button", { onclick: () => kapat("sablon") }, "Boş şablon yaz"), h("button", { onclick: () => kapat(null) }, "Vazgeç"), h("button", { class: "ana", onclick: () => { try { kapat(oku()); } catch (e) { hataYaz(e.message); } } }, "Al"))], []);
  if (sonuc === "sablon") { const [bas, ...satirlar] = H().ornek; return excele(`${H().ad} şablonu`, [{ tur: "tablo", baslik: bas, satirlar }]); }
  if (!sonuc || (sonuc.onay && !await sonuc.onay())) return;
  u.degistir(sonuc); await u.ciz(); u.bildir(`${H().ad} dosyadan alındı: ${dosya.files[0].name}.${sonuc.not ?? ""}`);
}
