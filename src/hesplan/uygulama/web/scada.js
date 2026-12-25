// SCADA'dan ölçüm okuma ekranı. Yalnız okur; cihaza komut göndermez. Kurallar: docs/kararlar/0026-scada.md
import { h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { baslik, bilgi, golEgrisi, guc, kart, not, olcu, secim, tesis } from "./ekranlar.js";
import { olcumAni, olcumSorunu, saatYaz, zamanNotu } from "./olcumkural.js";
import { sayiUyarisi } from "./sayioku.js";
import { birimIkili } from "./olcu.js";

const SINYAL = { kot: ["Göl kotu", "m", RENK.mavi], akis: ["Gelen akış", "m³/s", RENK.mavi], guc: ["Santral gücü", "MW", RENK.turuncu], unite: ["Çalışan ünite", "adet", RENK.koyu] };
const BICIM = [["float32", "Ondalıklı, 32 bit"], ["int16", "Tam, 16 bit"], ["uint16", "Tam, 16 bit, eksisiz"], ["int32", "Tam, 32 bit"], ["uint32", "Tam, 32 bit, eksisiz"]];
let u, son = null, kayitlar = [], canli = null, hataYazi = null, okunan = null, kimlik = null, istekNo = 0;
export const bagla = (uygulama) => { u = uygulama; };
const santral = () => u.proje().santraller[u.secili()];
const ayar = () => (tesis().scada ??= { kaynak: "deneme", port: 502, birim: 1, saniye: 10, sinyaller: {} });
export const varsayilan = ayar;
const dere = () => { const t = tesis(); return t.baraj.dere_kotu_m ?? t.kural?.dere_kotu_m ?? 0; };
const ara = (x, xs, ys) => { let i = 1; while (i < xs.length - 1 && xs[i] < x) i++; return ys[i - 1] + Math.min(1, Math.max(0, (x - xs[i - 1]) / (xs[i] - xs[i - 1] || 1))) * (ys[i] - ys[i - 1]); };
const hacim = (kot) => { const e = golEgrisi(); return ara(kot - dere(), e.map((n) => n[1]), e.map((n) => n[0])); };
const kotUygun = (kot) => kot - dere() >= 0 && kot - dere() <= golEgrisi().at(-1)[1] + 5;  // taşkında dolu seviye biraz aşılabilir

function deneme() {  // bağlantı olmadan ekranı görmek için uydurma ölçüm
  const s = santral(), e = golEgrisi(), t = Date.now() / 1000, q = tesis().akis_m3s[new Date().getMonth()], n = s.santral.makine?.unite_sayisi ?? 1, tam = guc(s);
  return { deger: { kot: dere() + e[14][1] + 0.05 * Math.sin(t / 60), akis: q * (1 + 0.08 * Math.sin(t / 37)), guc: 0.8 * tam * (1 + 0.02 * Math.sin(t / 11)), unite: n }, hata: {}, zaman: t };
}
function istekGirdisi() {
  const a = ayar(), dosya = a.kaynak === "dosya";
  const sinyaller = Object.fromEntries(Object.entries(a.sinyaller).filter(([, k]) => dosya ? k.sutun : Number.isInteger(k.no)).map(([ad, k]) => [ad, dosya ? { sutun: k.sutun, carpan: k.carpan ?? 1, ekle: k.ekle ?? 0 } : { carpan: 1, ekle: 0, bicim: "float32", ...k, ters: !!k.ters }]));
  return { kaynak: a.kaynak, adres: a.adres ?? "", port: a.port, birim: a.birim, dosya: a.dosya ?? "", ondalik: a.ondalik ?? "oto", ...(dosya ? { zaman_sutunu: a.zaman_sutunu ?? "", saat_dilimi: a.saat_dilimi ?? "tr", kalite_sutunu: a.kalite_sutunu ?? "", kalite_iyi: a.kalite_iyi ?? "" } : {}), sinyaller };
}
// Ölçüm yalnız okunduğu proje, santral ve bağlantı ayarı için geçerlidir
const olcumKimligi = () => JSON.stringify([u.projeNo(), u.secili(), u.proje().santraller.map((s) => s.ad), istekGirdisi()]);
function kimligiDenetle() {
  const yeni = olcumKimligi();
  if (yeni === kimlik) return false;
  durdur(); istekNo++; okunan = null; kimlik = yeni; son = null; kayitlar = []; hataYazi = null;
  return true;
}
async function oku() {
  kimligiDenetle();
  const benim = kimlik, g = istekGirdisi();
  if (okunan === benim) return;
  okunan = benim;
  const no = ++istekNo;  // santral değişip geri dönülse bile eski isteğin yanıtı sayılmaz
  let sonuc = null, hata = null;
  try { sonuc = g.kaynak === "deneme" ? deneme() : await u.istek("olcum", g); } catch (e) { hata = e.message; }
  if (no !== istekNo) return;
  okunan = null;
  if (benim !== olcumKimligi()) return;  // okuma sürerken proje, santral veya bağlantı değişti
  if (hata !== null) { hataYazi = hata; return; }
  son = sonuc; hataYazi = null; kayitlar.push([Date.now() / 1000, son.deger]); kayitlar = kayitlar.slice(-360);
}
const durdur = () => { clearInterval(canli); canli = null; };
// Son okuma başarısızsa önceki ölçüm ekranda kalır ama yazılamaz
const aktarimSorunu = (olcum) => !olcum ? "Önce ölçümü okuyun." : hataYazi || olcum !== son ? "Son okuma başarısız. Gösterilen ölçüm son bilinen değerdir, plana yazılmaz." : olcumSorunu(olcum.zaman, Date.now() / 1000);
async function aktar() {
  if (kimligiDenetle()) { await u.ciz(); throw new Error("Ölçüm bu santrale veya bu bağlantıya ait değil. Yeniden okuyun."); }
  const olcum = son, sorun = () => aktarimSorunu(olcum);
  if (sorun()) throw new Error(sorun());
  if (ayar().kaynak === "deneme" && !await u.soru("Uydurma ölçüm plana yazılsın mı?", "Bu ölçüm santralden gelmiyor, ekranı denemek için üretildi. Yazılırsa gün içi plandaki durumunuzun yerine geçer.", [["Vazgeç", false], ["Uydurma değeri yaz", true]])) return;
  if (ayar().kaynak !== "deneme" && olcum.zaman_kaynagi !== "sutun" && !await u.soru("Zamanı doğrulanmamış ölçüm yazılsın mı?", `${zamanNotu(olcum)} Ölçümün güncel olduğundan emin değilseniz vazgeçin.`, [["Vazgeç", false], ["Doğrulanmadan yaz", true]])) return;
  if (sorun()) throw new Error(sorun());
  const t = tesis(), s = santral(), a = (t.gunici ??= {}), d = olcum.deger, yazilan = [], alanlar = ["gun", "saat"];
  u.degistir(() => {
    Object.assign(a, olcumAni(olcum.zaman));
    if (d.kot !== undefined && kotUygun(d.kot)) { a.hacim_hm3 = +Math.min(s.rezervuar.maks_hm3, Math.max(s.rezervuar.min_hm3, hacim(d.kot))).toPrecision(6); yazilan.push("göl"); alanlar.push("hacim_hm3"); }
    if (d.akis !== undefined) { a.akis_simdi_m3s = +Math.max(0, d.akis).toPrecision(5); yazilan.push("akış"); alanlar.push("akis_simdi_m3s"); }
    if (d.unite !== undefined && !s.santral.makine?.uniteler) { const n = Math.min(s.santral.makine?.unite_sayisi ?? 1, Math.max(0, Math.round(d.unite))); if (n !== a.unite) a.sure_saat = 0; a.unite = n; yazilan.push("ünite"); alanlar.push("unite"); }
    t.olcum_kaydi = { kaynak: ayar().kaynak, zaman: olcum.zaman, zaman_kaynagi: olcum.zaman_kaynagi ?? null, kalite: olcum.kalite ?? null, yazilan, deger: Object.fromEntries(alanlar.map((k) => [k, a[k]])) };
  });
  u.bildir(`Saat ${saatYaz(olcum.zaman)} ölçümü gün içi plana yazıldı: ${yazilan.join(", ")}.`); u.git("gunici");
}

export function scadaEkrani() {
  kimligiDenetle();
  const a = ayar(), mod = a.kaynak === "modbus", dosya = a.kaynak === "dosya", ciz = () => setTimeout(u.ciz, 0), yer = h("div", {});
  const metin = (k, ad, ornek, genis) => { const e = h("input", { id: "sc-" + k, type: "text", value: a[k] ?? "", placeholder: ornek, spellcheck: "false", style: genis ? "width:100%" : null, onchange: () => { u.degistir(() => { a[k] = e.value.trim(); }); if (k === "kalite_sutunu") ciz(); } }); return h("div", { class: "alan genis" }, h("label", { for: e.id }, ad), e); };
  const sayisal = (o, k, ek) => u.sayiAlani({ ...ek, deger: o[k] ?? ek.varsayilan ?? null, yaz: (x) => { if (x === null) delete o[k]; else o[k] = x; ciz(); } });
  const goster = () => {
    kimligiDenetle();
    const d = son?.deger ?? {}, sorun = son && aktarimSorunu(son);
    yer.replaceChildren(...[hataYazi && h("p", { class: "bilgi hata" }, hataYazi),
      son && h("div", { class: "olculer" }, Object.entries(SINYAL).filter(([k]) => d[k] !== undefined).map(([k, [ad, birim]]) => olcu(ad, sayi(d[k], k === "unite" ? 0 : k === "kot" ? 2 : 1), birim)), d.kot !== undefined && kotUygun(d.kot) && olcu("Göl hacmi", ...birimIkili(hacim(d.kot), "hm³", 2))),
      son && not(`Ölçüm zamanı ${saatYaz(son.zaman)} (Türkiye saati). ${zamanNotu(son)}${Object.entries(son.hata).map(([k, e]) => ` ${SINYAL[k][0]} okunamadı: ${e}.`).join("")}`),
      d.kot !== undefined && !kotUygun(d.kot) && h("p", { class: "bilgi hata" }, `Göl kotu ${sayi(d.kot, 2)} m bu projenin gölüne uymuyor: ${sayi(dere(), 1)} ile ${sayi(dere() + golEgrisi().at(-1)[1], 1)} m arasında olmalı. Dere kotunu Göl kotları ekranında, çarpanı yukarıda denetleyin. Plana yazılmaz.`),
      !son && !hataYazi && not("Henüz okunmadı. Şimdi oku düğmesine basın."),
      sorun && h("p", { class: "bilgi hata" }, sorun),
      kayitlar.length > 1 && zamanGrafikleri(kayitlar.map(([z]) => saatYaz(z)), Object.entries(SINYAL).filter(([k]) => kayitlar.some(([, x]) => x[k] !== undefined)).map(([k, [ad, birim, renk]]) => ({ ad, birim, boy: 110, basamak: k === "kot" ? 2 : 1, seriler: [{ ad, renk, veri: kayitlar.map(([, x]) => x[k] ?? NaN) }] })), { secili: kayitlar.length - 1 }).el].filter(Boolean));
    plana.disabled = !son || !!sorun || !((d.kot !== undefined && kotUygun(d.kot)) || d.akis !== undefined || (d.unite !== undefined && !santral().santral.makine?.uniteler));
  };
  const plana = h("button", { disabled: true, onclick: u.dene(aktar) }, "Gün içi plana yaz");
  const surekli = h("button", { onclick: () => { if (canli) { durdur(); u.ciz(); return; } canli = setInterval(async () => { if (u.gorunum() !== "scada") return durdur(); if (kimligiDenetle()) return u.ciz(); await oku(); if (yer.isConnected) goster(); else if (u.gorunum() === "scada") u.ciz(); }, 1000 * Math.max(2, a.saniye)); u.ciz(); } }, canli ? "Sürekli okumayı durdur" : `${sayi(a.saniye)} saniyede bir oku`);
  goster();
  const sinyal = ([k, [ad, birim]]) => { const o = (a.sinyaller[k] ??= {}), cep = (e) => h("td", {}, e), giris = (alan, tam, vars) => { const e = h("input", { type: "text", style: "width:90px", "aria-label": `${ad} ${alan}`, value: o[alan] === undefined ? vars : String(o[alan]).replace(".", ","), onchange: () => { const x = e.value.trim() === "" ? null : u.sayiOku(e.value); if (x !== null && (Number.isNaN(x) || (tam && !Number.isInteger(x)))) return u.bildir("Değer alınmadı. " + sayiUyarisi(e.value, tam ? "Tam sayı yazın." : "Sayı yazın."), true); u.degistir(() => { if (x === null) delete o[alan]; else o[alan] = x; }); } }); return e; };
    const sec = (alan, liste, vars) => { const e = h("select", { "aria-label": `${ad} ${alan}`, onchange: () => u.degistir(() => { o[alan] = liste[e.selectedIndex][0]; }) }, liste.map(([v, y]) => h("option", { selected: v === (o[alan] ?? vars) }, y))); return e; };
    const sutun = h("input", { type: "text", "aria-label": `${ad} sütunu`, value: o.sutun ?? "", placeholder: "sütun başlığı", onchange: () => u.degistir(() => { o.sutun = sutun.value.trim(); }) });
    return h("tr", {}, h("td", {}, `${ad}, ${birim}`), ...(mod ? [cep(giris("no", true, "")), cep(sec("tur", [["holding", "Holding (03)"], ["input", "Input (04)"]], "holding")), cep(sec("bicim", BICIM, "float32")), cep(sec("ters", [[false, "Yüksek önce"], [true, "Düşük önce"]], false))] : [cep(sutun)]), cep(giris("carpan", false, "1")), cep(giris("ekle", false, "0"))); };
  return [baslik("sebeke", "SCADA bağlantısı", h("button", { class: "ana", onclick: u.dene(async () => { await oku(); if (yer.isConnected) goster(); else u.ciz(); }) }, "Şimdi oku")),
    h("p", {}, "Santraldeki ölçümleri okur ve gün içi plana başlangıç durumu olarak yazar. Yalnız okur: üniteye, kapağa veya cihaza komut göndermez."),
    h("div", { class: "izgara" }, kart("Ölçüm nereden gelsin?", secim("Kaynak", a.kaynak, [["deneme", "Deneme (uydurma ölçüm)"], ["dosya", "SCADA'nın yazdığı CSV dosyası"], ["modbus", "Modbus TCP cihazı"]], (v) => { a.kaynak = v; durdur(); son = null; kayitlar = []; hataYazi = null; }),
        mod && metin("adres", "Cihazın ağ adresi", "192.168.1.10"), mod && sayisal(a, "port", { ad: "Port", birim: "", alt: 1, ust: 65535, tam: true, varsayilan: 502 }), mod && sayisal(a, "birim", { ad: "Cihaz numarası", birim: "", alt: 0, ust: 255, tam: true, varsayilan: 1 }), dosya && metin("dosya", "Dosyanın yolu", "C:\\SCADA\\olcum.csv", true), sayisal(a, "saniye", { ad: "Okuma aralığı", birim: "s", alt: 2, ust: 3600, tam: true, varsayilan: 10 }),
        a.kaynak === "deneme" && bilgi("Şu an gösterilen ölçümler uydurmadır; ekranı denemek içindir."), dosya && secim("Dosyada ondalık ayırıcı", a.ondalik ?? "oto", [["oto", "Kendiliğinden bul"], ["nokta", "Nokta: 12.345"], ["virgul", "Virgül: 12,345"]], (v) => { a.ondalik = v; }),
        dosya && metin("zaman_sutunu", "Zaman sütunu", "Zaman"), dosya && secim("Zaman sütununun saat dilimi", a.saat_dilimi ?? "tr", [["tr", "Türkiye saati"], ["utc", "UTC"]], (v) => { a.saat_dilimi = v; }), dosya && metin("kalite_sutunu", "Kalite sütunu", "boş bırakılabilir"), dosya && a.kalite_sutunu && metin("kalite_iyi", "İyi sayılan kalite", "GOOD, OK, İYİ, 192"), dosya && not("İlk satır sütun başlıkları olmalı. Son tamamlanmış satır okunur. Zaman tarih ve saat içermelidir, gün önce gelir: 31.03.2026 23:58. Tarih ve saat ayrı sütunlardaysa Tarih + Saat yazın."), mod && not("Bilgisayar santral ağına erişebilmelidir. Güvenlik için salt okuma izni olan bir adres kullanın; izin için otomasyon sorumlunuza danışın."))),
    a.kaynak !== "deneme" && kart("Hangi ölçüm nerede?", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Ölçüm", ...(mod ? ["Kayıt no", "Tür", "Sayı biçimi", "Kelime sırası"] : ["Sütun"]), "Çarpan", "Eklenen"].map((x) => h("th", {}, x)))), h("tbody", {}, Object.entries(SINYAL).map(sinyal)))), not("Okumak istemediğiniz ölçümü boş bırakın. Sonuç = okunan değer x çarpan + eklenen." + (mod ? " Kayıt no sıfırdan başlar: 40001 adresi için 0 yazın." : ""))),
    kart(null, h("div", { class: "ust" }, h("h2", {}, "Ölçümler"), surekli, plana), yer)].filter(Boolean);
}
