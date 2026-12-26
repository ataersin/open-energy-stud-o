// Geçmiş ve yedek: kaydedilen projenin eski hâlleri, farkları ve bütün projelerin tek dosyalık yedeği.
// Kurallar: docs/kararlar/0044-gecmis-ve-yedek.md
import { baslik, kart, not } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";
import { farkMetni } from "./senaryo.js";
import { birimli } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const zamanYaz = (no) => `${no.slice(8, 10)}.${no.slice(5, 7)}.${no.slice(0, 4)} ${no.slice(11, 13)}:${no.slice(14, 16)}`;
const ozetYaz = (o) => o ? `${o.santral} santral, göl ${birimli(o.hacim_hm3, "hm³", 1)}, türbin ${birimli(o.turbin_m3s, "m³/s", 1)}, ${o.senaryo} senaryo, ${o.simulasyon} simülasyon` : "okunamıyor";
const boyutYaz = (b) => b < 1e6 ? `${sayi(Math.max(1, b / 1000), 0)} KB` : `${sayi(b / 1e6, 1)} MB`;
const DURUM = { geldi: "geri geldi", ayni: "zaten aynısı var, dokunulmadı", okunamadi: "yedekte okunamadı, atlandı" };

export async function ekran() {
  const ad = u.kayitliAd(), v = await u.istek("proje_gecmisi", { ad: ad ?? u.proje().ad });
  return [baslik("genel", "Geçmiş ve yedek"), ad ? gecmisKarti(ad, v) : kart("Eski hâller", h("p", { id: "gecmis-bos" }, "Bu proje henüz bir ada kaydedilmedi. Kaydet'e bastıktan sonra her kayıtta bir önceki hâl burada kalır."), h("button", { class: "ana", onclick: u.dene(u.kaydet) }, "Şimdi kaydet")), yedekKarti(v.yedekler)];
}

function gecmisKarti(ad, v) {
  const fark = h("div", { id: "gecmis-fark" });
  const satir = (x) => {
    const zaman = zamanYaz(x.no), yaz = h("input", { value: x.isaret, maxlength: 80, placeholder: "Not yazın", "aria-label": `${zaman} notu`, onchange: u.dene(async () => { await u.istek("gecmis_isaretle", { ad, no: x.no, metin: yaz.value }); u.bildir(yaz.value.trim() ? `${zaman} hâli işaretlendi, kendiliğinden silinmez.` : `${zaman} hâlinin işareti kaldırıldı.`); }) });
    return h("tr", {}, h("td", {}, zaman), h("td", { class: "yazi" }, ozetYaz(x.ozet)), h("td", { class: "yazi" }, yaz),
      h("td", {}, x.ozet && h("button", { onclick: u.dene(() => farkGoster(ad, x.no, fark)) }, "Farkı gör"), " ", x.ozet && h("button", { onclick: u.dene(() => u.eskiHaliAc(x.no, zaman)) }, "Bu hâli aç")));
  };
  return kart(`${ad}: eski hâller`,
    not("Kaydet'e her basışta bir önceki kayıt burada kalır. Son 30 hâlin hepsi, daha eskilerden 90 günün son hâli tutulur. Not yazdığınız hâl hiç silinmez."),
    h("p", { id: "gecmis-simdi" }, h("b", {}, "Şimdiki kayıt: "), v.simdi ? `${zamanYaz(v.simdi.no)}, ${ozetYaz(v.simdi.ozet)}` : "dosya bulunamadı, Kaydet'e basınca yeniden yazılır"),
    v.haller.length ? h("div", { class: "tablo" }, h("table", { id: "gecmis" }, h("thead", {}, h("tr", {}, ["Kaydedildiği an", "İçinde ne var", "Not", ""].map((x) => h("th", { class: "yazi" }, x)))), h("tbody", {}, v.haller.map(satir)))) : h("p", { id: "gecmis-bos" }, "Henüz eski hâl yok. Projeyi değiştirip kaydedince ilk hâli burada görünür."),
    fark);
}
async function farkGoster(ad, no, yer) {
  const liste = await u.istek("gecmis_fark", { ad, no, proje: u.proje() }), zaman = zamanYaz(no);
  yer.replaceChildren(h("h3", {}, `${zaman} hâlinden bu yana değişenler`), liste.length
    ? h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Yer", "Girdi", zaman, "Ekrandaki", "Birim"].map((x, i) => h("th", { class: i < 2 ? "yazi" : null }, x)))), h("tbody", {}, liste.map((f) => h("tr", {}, h("td", {}, f.yer), h("td", { class: "yazi" }, f.ad), farkMetni(f).map((x) => h("td", {}, x)), h("td", {}, f.birim))))))
    : not("Açık senaryonun girdileri aynı."));
  yer.scrollIntoView({ block: "nearest" });
}

function yedekKarti(liste) {
  const sonuc = h("ul", { id: "yedek-sonuc" }), dosya = h("input", { type: "file", accept: ".zip,application/zip", hidden: true });
  const geriAl = async (girdi) => {
    const l = await u.istek("yedek_geri_al", girdi);
    sonuc.replaceChildren(...l.map((x) => h("li", {}, h("b", {}, x.ad), `: ${x.durum === "ayri" ? `bilgisayardaki farklı, yedekteki "${x.yeni_ad}" adıyla ayrı kaydedildi` : DURUM[x.durum]}`)));
    u.bildir("Yedek okundu. Projeleri üstteki Aç düğmesinden açabilirsiniz.");
  };
  dosya.onchange = u.dene(async () => {
    const veri = await new Promise((tamam, olmadi) => { const o = new FileReader(); o.onload = () => tamam(o.result.split(",")[1] ?? ""); o.onerror = () => olmadi(new Error("Yedek dosyası okunamadı.")); o.readAsDataURL(dosya.files[0]); });
    dosya.value = ""; await geriAl({ veri_b64: veri });
  });
  return kart("Bütün projelerin yedeği", not("Kayıtlı bütün projeler ve eski hâlleri tek bir zip dosyasına yazılır. Bilgisayar bozulursa kaybolmasın diye bu dosyayı USB belleğe veya başka bir yere kopyalayın. EPİAŞ şifresi ve indirilen haritalar yedeğe girmez. Dosya şifreli değildir."),
    h("div", { class: "dugmeler" }, h("button", { class: "ana", onclick: u.dene(async () => { const r = await u.istek("yedekle", { goster: true }); await u.ciz(); u.bildir(`${r.proje} proje yedeklendi ve dosya denetlendi: ${r.yol}`); }) }, "Hepsini yedekle"), " ", h("button", { onclick: () => dosya.click() }, "Yedek dosyasından geri al"), dosya),
    liste.length > 0 && h("div", { class: "tablo" }, h("table", { id: "yedekler" }, h("tbody", {}, liste.slice(0, 5).map((y) => h("tr", {}, h("td", {}, y.ad), h("td", {}, boyutYaz(y.bayt)), h("td", {}, h("button", { "aria-label": `${y.ad} yedeğinden geri al`, onclick: u.dene(() => geriAl({ dosya_adi: y.ad })) }, "Geri al"))))))),
    not("Geri alma hiçbir kayıtlı projenin üzerine yazmaz. Aynı adda farklı bir proje varsa yedekteki ayrı bir adla gelir."), sonuc);
}
