// Bir SCADA ölçümünün plana yazılıp yazılamayacağı. Kural: docs/kararlar/0027-guven-duzeltmeleri.md
export const EN_ESKI_S = 900, EN_ILERI_S = 300;

// Zamanlar saniye. Ölçüm kullanılamıyorsa nedeni, kullanılabiliyorsa null
export function olcumSorunu(olcumZamani, simdi) {
  if (!Number.isFinite(olcumZamani)) return "Ölçümün zamanı bilinmiyor.";
  const yas = simdi - olcumZamani;
  if (yas > EN_ESKI_S) return `Bu ölçüm ${Math.floor(yas / 60)} dakika eski. SCADA dosyayı yazmayı durdurmuş olabilir. ${EN_ESKI_S / 60} dakikadan eski ölçüm plana yazılmaz.`;
  if (yas < -EN_ILERI_S) return `Ölçümün zamanı bilgisayarın saatinden ${Math.floor(-yas / 60)} dakika ileride. İki saati denetleyin; ölçüm plana yazılmaz.`;
  return null;
}

// Plan Türkiye saatiyledir (UTC+3, yaz saati yok); bilgisayarın saat dilimi sonucu değiştirmez
const trSaati = (zaman) => new Date(1000 * (zaman + 3 * 3600)).toISOString();
export const saatYaz = (zaman) => trSaati(zaman).slice(11, 19);

// Ölçümün alındığı gün ve saat: gece yarısını geçince plan yanlış güne yazılmasın
export function olcumAni(olcumZamani) {
  const t = trSaati(olcumZamani);
  return { gun: t.slice(0, 10), saat: +t.slice(11, 13) };
}

const ZAMAN_NOTU = {
  sutun: "Ölçüm zamanı dosyadaki sütundan okundu.",
  dosya: "Ölçüm zamanı bilinmiyor; dosyanın yazıldığı an kullanılıyor. SCADA eski değeri yeniden yazarsa fark edilmez. Zaman sütununu yazın.",
  okuma: "Cihazın okunduğu an kullanılıyor; cihazdaki değerin ne zaman ölçüldüğü bilinmez.",
};
export const zamanNotu = (o) => [ZAMAN_NOTU[o.zaman_kaynagi], o.zaman_kaynagi && (o.kalite ? `Kalite: ${o.kalite}.` : "Kalite bilgisi yok.")].filter(Boolean).join(" ");

// Plana yazılan ölçümün kaydı: hangi alanlar, nereden, ne zaman. `simdi`: planın şu anki değerleri
export const KAYIT = ["gun", "saat", "hacim_hm3", "akis_simdi_m3s", "unite"];
const KAYNAK = { deneme: "uydurma deneme ölçümü", dosya: "SCADA dosyası", modbus: "Modbus cihazı" };
export function kayitNotu(o, simdi) {
  if (!o) return null;
  const { gun } = olcumAni(o.zaman), degisti = KAYIT.some((k) => (simdi[k] ?? null) !== o.deger[k]);
  const guven = o.kaynak === "deneme" ? "Gerçek ölçüm değildir." : `${o.zaman_kaynagi === "sutun" ? "Ölçüm zamanı doğrulandı." : "Ölçüm zamanı doğrulanmadı."} ${o.kalite ? `Kalite: ${o.kalite}.` : "Kalite bilinmiyor."}`;
  return `Son aktarım: ${KAYNAK[o.kaynak]}, ${gun.split("-").reverse().join(".")} ${saatYaz(o.zaman)}, ${o.yazilan.join(", ")}. ${guven}${degisti ? " Aşağıdaki değerler sonra elle değiştirildi." : ""}`;
}
