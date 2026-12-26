// Sürüm notları ve uygulama içi güncelleme. Kurallar: docs/kararlar/0047-calisma-alani-ve-guncelleme.md
import { h, sayi } from "./grafik.js";

let u, bilgi = null;
export const bagla = (uygulama) => { u = uygulama; };
const tarih = (z) => new Date(z).toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric" });

// Açılışta sessizce bakar; internet yoksa hiçbir şey göstermez
export async function sessizBak() {
  if (!u.acilis().yapi || !u.tercih("guncelleme")) return;
  try { bilgi = await u.istek("guncelleme_bak"); } catch { return; }
  if (bilgi.yeni) { u.bildir(`Yeni sürüm var (${tarih(bilgi.zaman)}). Yardım menüsünden güncelleyebilirsiniz.`); if (u.gorunum() === "baslangic") u.ciz(); }
}
export const serit = () => bilgi?.yeni && h("div", { class: "bilgi ust", id: "yeni-surum" }, h("span", {}, `Yeni sürüm var: ${tarih(bilgi.zaman)}`), h("button", { onclick: u.dene(guncelle) }, "Güncelle"));

export async function notlar() {
  const l = await (await fetch("yenilikler.json")).json();
  return u.soru("Sürüm notları", h("div", { class: "surum-notlari" }, l.map((s) => [h("h3", {}, s.baslik), h("ul", {}, s.maddeler.map((x) => h("li", {}, x)))]).flat()), [["Tamam", null, true]]);
}
export async function guncelle() {
  const y = u.acilis().yapi, acik = h("input", { type: "checkbox", checked: u.tercih("guncelleme"), onchange: () => u.tercihYaz("guncelleme", acik.checked) }), secim = h("label", { class: "kutu" }, acik, h("span", {}, "Açılışta yeni sürüme bak (GitHub'a bağlanır, projeniz gönderilmez)"));
  if (!y) return u.soru("Güncelleme", ["Bu kopya kurulum dosyasından kurulmamış, kendini güncelleyemez."], [["Tamam", null, true]]);
  u.bildir("Yeni sürüme bakılıyor"); bilgi = await u.istek("guncelleme_bak");
  if (!bilgi.yeni) { u.bildir("Son sürümü kullanıyorsunuz."); return u.soru("Güncelleme", [`Son sürümü kullanıyorsunuz (${tarih(y.tarih)}).`, secim], [["Tamam", null, true]]); }
  const metin = bilgi.notlar.split("\n").filter((x) => x.startsWith("- ")).map((x) => h("li", {}, x.slice(2)));
  if (!await u.soru("Yeni sürüm var", [`${tarih(bilgi.zaman)}, ${sayi(bilgi.bayt / 1e6)} MB. Sizdeki: ${tarih(y.tarih)}.`, h("ul", {}, metin), h("p", { class: "not" }, "Dosyanın bozulmadan indiği denetlenir. Kurulum başlayınca uygulama kapanır, bitince yeniden açılır. Açık çalışma kendiliğinden saklanır. Kurulum dosyası imzasız olduğu için Windows uyarı gösterebilir."), secim], [["Şimdi değil", false], bilgi.kurulabilir ? ["İndir ve kur", true, true] : ["Tamam", false, true]])) return;
  await u.istek("guncelleme_indir");
  for (;;) {
    const d = await u.istek("guncelleme_durum");
    if (d.asama === "hata") throw new Error(d.hata);
    if (d.asama === "hazir") break;
    u.durumYaz(`Güncelleme iniyor: ${sayi(d.inen / 1e6)} / ${sayi(d.toplam / 1e6)} MB`);
    await new Promise((t) => setTimeout(t, 500));
  }
  if (!await u.soru("Güncelleme hazır", "Dosya indi ve denetlendi. Şimdi kurulsun mu? Uygulama kapanıp yeni sürümüyle açılır.", [["Sonra", false], ["Şimdi kur", true, true]])) return;
  await u.otomatikKaydet(); await u.istek("guncelleme_kur");
}
