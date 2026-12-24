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

// Ölçümün alındığı gün ve saat: gece yarısını geçince plan yanlış güne yazılmasın
export function olcumAni(olcumZamani) {
  const t = new Date(1000 * olcumZamani), iki = (x) => String(x).padStart(2, "0");
  return { gun: `${t.getFullYear()}-${iki(t.getMonth() + 1)}-${iki(t.getDate())}`, saat: t.getHours() };
}
