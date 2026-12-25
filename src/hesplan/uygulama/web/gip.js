// Gün içi piyasası: satılan üretimin üstüne hangi saatte alım, hangi saatte satım kârlı. Kurallar: docs/kararlar/0020-gip-ve-ortak-teklif.md
import { h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { baslik, bilgi, kart, not, olcu, tesis } from "./ekranlar.js";
import { calisanlar, durumAyari, durumGirdisi, seriKutusu } from "./gunici.js";
import { sayiUyarisi } from "./sayioku.js";
import { birimli, birimIkili } from "./olcu.js";

let u, calisan = false;
const sonuclar = new Map(), KAPANIS = 2;
export const bagla = (uygulama) => { u = uygulama; };
const ss = (k) => `${k < 24 ? "" : "yarın "}${String(k % 24).padStart(2, "0")}:00`;

export function gipEkrani() {
  const a = durumAyari(), gun = a.gun ?? u.acilis().bugun, onayli = (tesis().isletme?.gunluk ?? []).find((g) => g.tarih === gun && g.plan_mw), ciz = () => setTimeout(u.ciz, 0);
  const satilan = a.satilan_mw ?? onayli?.plan_mw ?? null, son = Math.max(24, satilan?.length ?? 24), fiyat = (a.gip_fiyat ??= {});  // anahtar: gün başından saat
  const g = { ...durumGirdisi(), satilan_mw: satilan, gip_fiyat: Array.from({ length: son }, (_, k) => fiyat[`${gun} ${k}`] ?? null), makas_orani: a.makas_orani ?? 0.01 }, anahtar = JSON.stringify(g), r = sonuclar.get(anahtar);
  const hesapla = u.dene(async () => { if (calisan) return; calisan = true; u.bildir("Alım satım planı hesaplanıyor"); u.ciz(); try { sonuclar.set(anahtar, await u.istek("gip", g)); u.bildir("Hesap hazır."); } finally { calisan = false; if (u.gorunum() === "gip") u.ciz(); } });
  const hucre = (k) => { const e = h("input", { id: `gip-${k}`, inputmode: "decimal", "aria-label": `${ss(k)} GİP fiyatı`, value: fiyat[`${gun} ${k}`] == null ? "" : String(fiyat[`${gun} ${k}`]).replace(".", ","), onchange: () => { const x = e.value.trim() ? u.sayiOku(e.value) : null; if (Number.isNaN(x)) return u.bildir("Fiyat alınmadı. " + sayiUyarisi(e.value, "Geçerli bir sayı yazın."), true); u.degistir(() => { if (x === null) delete fiyat[`${gun} ${k}`]; else fiyat[`${gun} ${k}`] = x; }); ciz(); } }); return e; };
  const acik = Array.from({ length: son - a.saat }, (_, i) => a.saat + i), tarih = h("input", { type: "date", id: "gip-gun", value: gun, onchange: () => { if (tarih.value) { u.degistir(() => { a.gun = tarih.value; }); u.ciz(); } } });
  const saat = h("select", { id: "gip-saat", onchange: () => { u.degistir(() => { a.saat = +saat.value; }); u.ciz(); } }, Array.from({ length: 24 }, (_, k) => h("option", { value: k, selected: k === a.saat }, ss(k)))), s = u.proje().santraller[u.secili()];
  return [baslik("gip", "Gün içi piyasası (GİP)", h("button", { class: "ana", disabled: calisan || !satilan, onclick: hesapla }, calisan ? "Hesaplanıyor…" : "Alım satımı hesapla")),
    not("Dün sattığınız üretimi değiştirmek ister misiniz? Bir saatte GİP fiyatı yüksekse fazladan satıp suyu orada kullanır, düşükse satın alıp suyu saklarsınız."),
    !satilan && bilgi("Önce bu gün için sattığınız saatlik üretimi yazın. Simülasyonda günü onayladıysanız kendiliğinden gelir."),
    ...(r ? sonucGoster(r) : []),
    h("div", { class: "sol-form" }, kart("Şu anki durum", h("div", { class: "alan genis" }, h("label", { for: "gip-gun" }, "Gün"), tarih), h("div", { class: "alan genis" }, h("label", { for: "gip-saat" }, "Şu anki saat"), saat),
      ...[["hacim_hm3", { ad: "Göl hacmi", birim: "hm³", alt: s.rezervuar.min_hm3, ust: s.rezervuar.maks_hm3 }], ...(s.santral.makine?.uniteler ? [] : [["unite", { ad: "Çalışan ünite", birim: "adet", alt: 0, ust: s.santral.makine?.unite_sayisi ?? 1, tam: true }]]), ["akis_simdi_m3s", { ad: "Ölçülen akış", birim: "m³/s", alt: 0, bos: true }], ["makas_orani", { ad: "Alış satış makası ve ücret", birim: "%", alt: 0, ust: 50, carpan: 0.01, varsayilan: 0.01 }]].map(([k, ek]) => u.sayiAlani({ ...ek, deger: a[k] ?? ek.varsayilan ?? null, yaz: (x) => { if (x === null) delete a[k]; else a[k] = x; ciz(); } })),
      s.santral.makine?.uniteler && calisanlar(s.santral.makine, a),
      seriKutusu("satilan_mw", "Satılan üretim", onayli && !a.satilan_mw ? "Onayladığınız günün planı kullanılıyor. Farklıysa saat 00:00'dan başlayarak MW yazın." : "Saat 00:00'dan başlayarak, MW.")),
    kart("GİP fiyatları, TL/MWh", not("Ekranda gördüğünüz fiyatları yazın. Boş saatte işlem yapılmaz. Teslimata 60 dakikadan az kalan saatler kapalıdır."), h("div", { class: "saat-fiyat" }, acik.map((k) => h("label", {}, h("span", {}, ss(k)), k < a.saat + KAPANIS ? h("em", {}, "kapalı") : hucre(k))))))];
}
function sonucGoster(r) {
  const n = r.sonra.length, zaman = r.sonra.map((_, i) => ss(r.saat + i)), al = r.islemler.filter((x) => x.yon === "al"), sat = r.islemler.filter((x) => x.yon === "sat"), top = (l) => l.reduce((t, x) => t + x.mwh, 0), nan = (d) => d.map((x) => x ?? NaN);
  return [h("p", { class: r.islemler.length ? "bilgi iyi" : "bilgi" }, r.islemler.length ? `${sat.length ? `${sayi(top(sat), 1)} MWh sat` : ""}${sat.length && al.length ? ", " : ""}${al.length ? `${sayi(top(al), 1)} MWh al` : ""}. Planı değiştirmemeye göre kazanç ${birimli(r.kazanc_tl, "TL")}.` : "Bu fiyatlarla işlem yapmaya değmez. Sattığınız üretimi teslim edin."),
    r.islemler.length > 0 && kart("Yapılacak işlemler", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Teslimat saati", "İşlem", "Miktar MWh", "Lot", "Fiyat TL/MWh", "Kasaya giren TL"].map((x) => h("th", {}, x)))), h("tbody", {}, r.islemler.map((x) => h("tr", {}, [ss(x.saat), x.yon === "sat" ? "Sat" : "Al", sayi(x.mwh, 1), sayi(10 * x.mwh), sayi(x.fiyat), sayi(x.tl)].map((y) => h("td", {}, y))))))), h("div", { class: "olculer" }, olcu("Bu işlemlerin nakdi", ...birimIkili(r.nakit_tl, "TL")), olcu("Toplam kazanç", ...birimIkili(r.kazanc_tl, "TL"))), not("Kazanç, saklanan veya fazladan kullanılan suyun değerini de içerir; nakitten farklı olabilir.")),
    kart(null, zamanGrafikleri(zaman, [{ ad: "Fiyat", birim: "TL/MWh", basamak: 0, boy: 150, seriler: [{ ad: "PTF", renk: RENK.koyu, veri: r.fiyat }, { ad: "GİP", renk: RENK.turuncu, veri: nan(r.gip) }] }, { ad: "Üretim", birim: "MW", boy: 160, seriler: [{ ad: "Satılan", renk: RENK.koyu, veri: Array.from({ length: n }, (_, i) => r.satilan[i] ?? NaN) }, { ad: "Yeni plan", renk: RENK.mavi, veri: r.sonra }] }, { ad: "Göl hacmi", birim: "hm³", basamak: 2, boy: 120, sinirlar: [], seriler: [{ ad: "Planı koru", renk: RENK.koyu, veri: r.hacim_once }, { ad: "Yeni plan", renk: RENK.mavi, veri: r.hacim_sonra }] }]).el)];
}
