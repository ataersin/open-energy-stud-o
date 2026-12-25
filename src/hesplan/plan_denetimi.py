"""Bitmiş planın denetimi: ekrandaki "Model denetimi" bölümü buradan gelir.

Planı değiştirmez; simülatörün bulduğu ihlalleri ve su dengesini okur. Denetim planın modele uyduğunu
gösterir, modelin gerçek santrale uyduğunu göstermez. Kurallar: docs/kararlar/0028-uc-panelli-arayuz.md
"""

from hesplan.kaskat import Kaskat, KaskatSonucu
from hesplan.simulator import DEBI_TOLERANSI_M3S, HACIM_TOLERANSI_HM3
from hesplan.uniteler import DUSU_TOLERANSI_M

GECTI, KALDI, BELIRSIZ, BILGI = "gecti", "kaldi", "belirsiz", "bilgi"
SU_DENGESI_TOLERANSI_M3 = 1.0
HM3_M3 = 1e6

# Denetim adı: (simülatördeki ihlal türleri, tolerans, birim, birim çarpanı)
SINIRLAR = {
    "Göl sınırları": (
        ("en az hacmin altında", "en çok hacmin üstünde"),
        HACIM_TOLERANSI_HM3 * HM3_M3,
        "m³",
        HM3_M3,
    ),
    "Dönem sonu gölü": (("son hacim eksik",), HACIM_TOLERANSI_HM3 * HM3_M3, "m³", HM3_M3),
    "Türbin debisi": (
        (
            "türbin kapasitesi aşıldı",
            "ünite kapasitesi aşıldı",
            "ünite en az debinin altında",
            "ünite yasak bölgede",
            "ünite debilerinin toplamı türbin debisini tutmuyor",
            "çalışamayacak ünite çalışıyor",
        ),
        DEBI_TOLERANSI_M3S,
        "m³/s",
        1.0,
    ),
    "Debi değişim hızı": (
        ("debi izin verilenden hızlı değişti",),
        DEBI_TOLERANSI_M3S,
        "m³/s",
        1.0,
    ),
    "Savak kapasitesi": (("savak kapasitesi aşıldı",), DEBI_TOLERANSI_M3S, "m³/s", 1.0),
    "Can suyu": (("can suyu eksik",), DEBI_TOLERANSI_M3S, "m³/s", 1.0),
    "Ünite düşü sınırları": (
        (
            "ünite en az düşünün altında",
            "ünite en çok düşünün üstünde",
            "düşü performans tablosunun dışında",
        ),
        DUSU_TOLERANSI_M,
        "m",
        1.0,
    ),
    "Ünite süreleri": (("ünite erken durdu", "ünite erken açıldı"), 0.0, "saat", 1.0),
}


def denetle(kaskat: Kaskat, plan: KaskatSonucu) -> dict:
    """{"yontem", "maddeler"}; her maddede ad, durum, deger, tolerans, birim ve aciklama bulunur."""
    fark = abs(plan.hacim_artigi_m3)
    maddeler = [
        _madde(
            "Su dengesi",
            GECTI if fark <= SU_DENGESI_TOLERANSI_M3 else KALDI,
            "Giren su ile çıkan su ve göldeki değişim arasındaki fark",
            fark,
            SU_DENGESI_TOLERANSI_M3,
            "m³",
        )
    ]
    santraller = [s.santral for s in kaskat.santraller]
    for ad, (turler, tolerans, birim, carpan) in SINIRLAR.items():
        if ad == "Ünite süreleri" and all(s.makine is None for s in santraller):
            continue
        if ad == "Debi değişim hızı" and not any(
            s.makine and s.makine.rampa_m3s_saat is not None for s in santraller
        ):
            continue
        if ad == "Ünite düşü sınırları" and not any(
            s.makine and s.makine.uniteler for s in santraller
        ):
            continue
        madde = _sinir(kaskat, plan, ad, turler, tolerans, birim, carpan)
        yazilmayan = [s.ad for s in kaskat.santraller if s.santral.savak_maks_m3s is None]
        if ad == "Savak kapasitesi" and madde["durum"] == GECTI and yazilmayan:
            madde = _madde(ad, BELIRSIZ, f"Kapasitesi yazılmadı: {', '.join(yazilmayan)}")
        maddeler.append(madde)
    yontem, cozum = _cozum(kaskat, plan)
    return {"yontem": yontem, "maddeler": [*maddeler, cozum]}


def _madde(ad, durum, aciklama, deger=None, tolerans=None, birim=""):
    return {
        "ad": ad,
        "durum": durum,
        "deger": deger,
        "tolerans": tolerans,
        "birim": birim,
        "aciklama": aciklama,
    }


def _sinir(kaskat, plan, ad, turler, tolerans, birim, carpan):
    ihlaller = [
        (i.miktar * carpan, i, s)
        for s, r in zip(kaskat.santraller, plan.santraller, strict=True)
        for i in r.ihlaller
        if i.tur.split(" (")[0] in turler  # farklı ünitelerde sonunda ünitenin kimliği var
    ]
    if not ihlaller:
        return _madde(ad, GECTI, "Bütün adımlarda sınırların içinde", 0.0, tolerans, birim)
    miktar, ihlal, senaryo = max(ihlaller, key=lambda x: x[0])
    zaman = senaryo.zamanlar[ihlal.adim].strftime("%d.%m %H:%M")
    return _madde(ad, KALDI, f"{senaryo.ad}, {zaman}: {ihlal.tur}", miktar, tolerans, birim)


def _cozum(kaskat, plan) -> tuple[str, dict]:
    ad = "En iyiye uzaklık"
    if any(s.rezervuar.dusu_egrisi for s in kaskat.santraller):
        return "Yinelemeli yaklaşık çözüm (değişken düşü)", _madde(
            ad, BELIRSIZ, "Düşü göl seviyesiyle değiştiği için daha iyi bir plan olabilir"
        )
    santraller = [s.santral for s in kaskat.santraller]
    if any(s.makine for s in santraller):
        yontem = "Karışık tamsayılı program (HiGHS)"
        if plan.ust_sinir_tl is None or kaskat.santraller[0].adim_sayisi > 240:
            return yontem, _madde(ad, BELIRSIZ, "Uzun dönemde üst sınır yeterince sıkı değil")
        if any(s.makine and len(s.makine.uniteler or ()) > 2 for s in santraller):
            return yontem, _madde(
                ad, BELIRSIZ, "Üç ve daha çok farklı ünitede suyun paylaşımı kanıtlı en iyi değil"
            )
        uzaklik = 100 * (plan.ust_sinir_tl - plan.gelir_tl) / max(1.0, abs(plan.ust_sinir_tl))
        aciklama = "Gelir, aşılamayacak üst sınırın en çok bu kadar altında"
        return yontem, _madde(ad, BILGI, aciklama, uzaklik, None, "%")
    yontem = "Doğrusal program (HiGHS)"
    if not plan.en_iyi:
        return yontem, _madde(ad, BELIRSIZ, "Planın en iyi olduğu kanıtlanmadı")
    return yontem, _madde(ad, BILGI, "Çözücüye göre bu model ve fiyatla en yüksek gelirli plan")
