"""Tarihli piyasa kuralları ve bir santralin bir gününün yaklaşık uzlaştırması.

Resmî uzlaştırma değildir: dengeden sorumlu grubun öbür santralleri, işlem ücretleri ve teminat yoktur.
Kurallar ve kaynaklar: docs/kararlar/0034-piyasa-kurallari.md
"""

from dataclasses import asdict, dataclass
from datetime import date

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi

SAAT = 24


@dataclass(frozen=True)
class Kural:
    konu: str
    ad: str
    baslangic: str  # ilk geçerli gün
    bitis: str | None  # son geçerli gün; None: yenisi bulunana kadar bilinmiyor
    denetlendi: str  # bitişi bilinmeyen kuralın geçerli olduğu görülen son gün
    deger: dict
    aciklama: str
    dayanak: str
    baglanti: str
    not_: str = ""


_GUNLUGU = "https://www.enerjigunlugu.net/"
_SOZLUK = "https://frekansenerji.com/sozluk/"
KURALLAR = (
    Kural(
        "katsayi",
        "Dengesizlik katsayıları",
        "2026-01-01",
        None,
        "2026-12-31",
        # sistemin yönü -> (l: fazla üretimde kesinti, k: eksik üretimde ek)
        {"acik": (0.03, 0.06), "fazla": (0.06, 0.03), "denge": (0.03, 0.03)},
        "Sistem açıkken k %6, l %3; fazlayken k %3, l %6; dengedeyken ikisi de %3",
        "EPDK 11.12.2025 tarihli 14030 sayılı karar, RG 29.12.2025 / 33122",
        "https://www.lexpera.com.tr/resmi-gazete/metin/enerji-piyasasi-duzenleme-kurulunun-11-12-2025-tarihli-ve-14030-sayili-karari-33122",
        "2027 için yeni bir karar bulunamadı.",
    ),
    Kural(
        "v",
        "Eksik üretimin en düşük birim fiyatı (V)",
        "2026-01-01",
        "2026-10-31",
        "2026-10-31",
        {"tl_mwh": 150.0},
        "150 TL/MWh",
        "Ekim 2026'dan önceki değer; ikincil kaynak",
        _SOZLUK,
        "Bu değerin hangi gün başladığı doğrulanamadı.",
    ),
    Kural(
        "v",
        "Eksik üretimin en düşük birim fiyatı (V)",
        "2026-11-01",
        None,
        "2026-12-31",
        {"tl_mwh": 100.0},
        "100 TL/MWh",
        "EPDK 24.09.2026 tarihli 14911 sayılı karar, RG 19.10.2026 / 33405; ikincil kaynak",
        _GUNLUGU + "epdkdan-dengesizlik-hesabina-100-tlmwh-duzenlemesi-70251h.htm",
    ),
    Kural(
        "kupst",
        "Üretim planından sapma bedeli (KÜPST)",
        "2025-01-01",
        "2026-10-31",
        "2025-12-31",
        {"tolerans": 0.05, "katsayi": 0.03},
        "Planın %5'ini aşan sapma, PTF ve SMF'nin büyüğünün %3'ü",
        "EPDK 21.11.2024 tarihli 13025 sayılı karar",
        "https://www.lexpera.com.tr/resmi-gazete/metin/enerji-piyasasi-duzenleme-kurulunun-21-11-2024-tarihli-ve-13025-sayili-karari-32755",
        "Yenilenebilir santralde fatura döneminde 40 veya daha çok arıza bildirilirse katsayı %5 olur; "
        "2026'nın ilk on ayındaki değerler ayrıca denetlenmedi.",
    ),
    Kural(
        "kupst",
        "Üretim planından sapma bedeli (KÜPST)",
        "2026-11-01",
        None,
        "2026-12-31",
        {"tolerans": 0.05, "katsayi": 0.03},
        "Planın %5'ini aşan sapma, PTF ve SMF'nin büyüğünün %3'ü",
        "EPDK 24.09.2026 tarihli 14907 sayılı karar, RG 19.10.2026 / 33405; ikincil kaynak",
        _GUNLUGU + "epdk-uretim-sapmalarinda-yeni-hesaplama-belirledi-70247h.htm",
        "%5 tolerans bu karardandır. %3 katsayı önceki karardan alındı; yeni kararda katsayının "
        "bildirilen arıza sayısına göre değiştiği yazıyor, sayısı doğrulanamadı.",
    ),
    Kural(
        "miktar",
        "Dengesizlik miktarının hesabı",
        "2026-12-05",
        None,
        "2026-12-31",
        {},
        "Üretim eksi bütün satışlar (GÖP, GİP, ikili anlaşma, vadeli piyasa) ve yerine getirilen talimatlar",
        "DUY madde 111 değişikliği, RG 05.12.2026 / 33451",
        "https://www.resmigazete.gov.tr/eskiler/2026/12/20261205-10.htm",
        "Resmî formül görsel olduğu için okunamadı; işaretler enerji dengesinden çıkarıldı. Önceki "
        "günlerde de aynı denge kullanılır.",
    ),
    Kural(
        "yekdem",
        "YEKDEM alım fiyatı ve süresi",
        "2026-12-01",
        None,
        "2026-12-31",
        {},
        "Rezervuarlı 4.035,8, nehir tipi 3.783,5 TL/MWh, 10 yıl; yerli aksam 807,2 TL/MWh, 5 yıl. "
        "1 Temmuz 2021 ile 31 Aralık 2030 arasında işletmeye giren santraller",
        "7189 sayılı Cumhurbaşkanı Kararı; dönem fiyatı ikincil kaynaktan",
        "",
        "Fiyat her dönem güncellenir. Sonraki yıllar kur ve enflasyon varsayımından hesaplanır.",
    ),
    Kural(
        "bedel",
        "İletim, sistem işletim ve DSİ havza bedelleri",
        "2026-01-01",
        None,
        "2026-12-31",
        {},
        "109,68 + 60,71 TL/MWh iletim ve işletim, bölgeye göre 123.430 - 273.224 TL/MW-yıl; DSİ 19,44 TL/MWh",
        "EPDK 14204 sayılı karar ve DSİ duyurusu; ikincil kaynak",
        "",
        "Sonraki yıllar enflasyonla artırılır; gerçek tarife farklı olabilir.",
    ),
)


def _gun(tarih) -> str:
    try:
        return date.fromisoformat(tarih).isoformat()
    except (TypeError, ValueError):
        raise SenaryoHatasi(f"Tarih yıl-ay-gün olmalı: {tarih!r}") from None


def kural(konu: str, tarih: str) -> tuple[Kural, str | None]:
    """O gün geçerli kural. Bilinmiyorsa en yakın dönemin kuralı ve bunu söyleyen uyarı."""
    gun, liste = (
        _gun(tarih),
        sorted((k for k in KURALLAR if k.konu == konu), key=lambda k: k.baslangic),
    )
    if not liste:
        raise SenaryoHatasi(f"Bilinmeyen kural: {konu}")
    onceki = [k for k in liste if k.baslangic <= gun]
    if not onceki:
        k = liste[0]
        return (
            k,
            f"{k.ad}: {gun} için kural kayıtlı değil, {k.baslangic} tarihinde başlayan kural kullanıldı.",
        )
    k = onceki[-1]
    if gun > min(k.bitis or k.denetlendi, k.denetlendi):
        return (
            k,
            f"{k.ad}: {gun} için kural doğrulanmadı, {k.baslangic} tarihinde başlayan kural kullanıldı.",
        )
    return k, None


def kural_listesi() -> list[dict]:
    return [asdict(k) for k in KURALLAR]


def _saatlik(ad: str, x, eksi: bool = False) -> np.ndarray:
    if not isinstance(x, (list, tuple)) or len(x) != SAAT:
        raise SenaryoHatasi(f"{ad} {SAAT} saatlik değer olmalı")
    for v in x:
        _sayi(ad, v)
    y = np.array(x, float)
    if not eksi and (y < 0).any():
        raise SenaryoHatasi(f"{ad} eksi olamaz")
    return y


def uzlastir(g: dict) -> dict:
    """Saatlik kalemler. Saatlik güç (MW) o saatin enerjisine (MWh) eşittir.

    gercek_mw, gop_mwh, ptf zorunlu. İsteğe bağlı: smf; gip_mwh ve gip_fiyat, ikili_mwh ve ikili_fiyat
    (artı satış, eksi alış); yal_mwh, yat_mwh (yerine getirilen talimat) ve fiyatları; kgup_mwh."""
    tarih = _gun(g.get("tarih"))
    uyarilar, kullanilan = [], []

    def al(konu):
        k, uyari = kural(konu, tarih)
        kullanilan.append(k)
        if uyari:
            uyarilar.append(uyari)
        return k.deger

    gercek = _saatlik("Gerçekleşen üretim", g["gercek_mw"])
    gop = _saatlik("Gün öncesinde satılan miktar", g["gop_mwh"], eksi=True)
    ptf = _saatlik("PTF", g["ptf"], eksi=True)
    smf_var = bool(g.get("smf"))
    smf = _saatlik("SMF", g["smf"], eksi=True) if smf_var else ptf
    if not smf_var:
        uyarilar.append(
            "SMF yazılmadı, PTF'ye eşit sayıldı. Gerçek dengesizlik bedeli bundan yüksek olabilir."
        )

    def islem(ad, miktar, fiyat, eksi=True, yoksa=None):
        q = _saatlik(ad, g[miktar], eksi) if g.get(miktar) else np.zeros(SAAT)
        if not q.any():
            return q, np.zeros(SAAT)
        if g.get(fiyat):
            return q, _saatlik(f"{ad} fiyatı", g[fiyat], eksi=True)
        if yoksa is None:
            raise SenaryoHatasi(f"{ad} yazıldı ama fiyatı yazılmadı")
        return q, yoksa

    gip, gip_f = islem("Gün içi piyasası işlemi", "gip_mwh", "gip_fiyat")
    ikili, ikili_f = islem("İkili anlaşma", "ikili_mwh", "ikili_fiyat")
    if not smf_var and any(
        g.get(m) and any(g[m]) and not g.get(f)
        for m, f in (("yal_mwh", "yal_fiyat"), ("yat_mwh", "yat_fiyat"))
    ):
        raise SenaryoHatasi("Yük alma veya atma yazıldı; SMF'yi ya da talimatın fiyatını da yazın")
    yal, yal_f = islem("Yük alma", "yal_mwh", "yal_fiyat", False, smf)
    yat, yat_f = islem("Yük atma", "yat_mwh", "yat_fiyat", False, smf)

    al("miktar")
    fark = gercek - (gop + gip + ikili + yal - yat)
    fark[np.abs(fark) < 1e-9] = 0.0  # toplama hatası dengesizlik sayılmasın
    kat, v = al("katsayi"), al("v")["tl_mwh"]
    yon = np.where(smf > ptf, "acik", np.where(smf < ptf, "fazla", "denge"))
    ek, kesinti = (np.array([kat[y][i] for y in yon]) for i in (1, 0))
    alis = np.maximum(np.maximum(ptf, smf), v) * (1 + ek)
    satis = np.minimum(ptf, smf) * (1 - kesinti)
    df = np.where(fark < 0, alis, satis)

    kupst = asim = np.zeros(SAAT)
    if g.get("kgup_mwh"):
        kgup, k = _saatlik("KGÜP", g["kgup_mwh"]), al("kupst")
        asim = np.maximum(0, np.abs(gercek - (kgup + yal - yat)) - k["tolerans"] * kgup)
        kupst = asim * np.maximum(np.maximum(ptf, smf), 0) * k["katsayi"]
    elif yal.any() or yat.any():
        uyarilar.append("KGÜP yazılmadığı için plandan sapma bedeli hesaplanmadı.")

    kalemler = [
        ("gop", "Gün öncesi piyasası satışı", gop, gop * ptf),
        ("gip", "Gün içi piyasası, net", gip, gip * gip_f),
        ("ikili", "İkili anlaşma, net", ikili, ikili * ikili_f),
        ("yal", "Yük alma talimatı", yal, yal * yal_f),
        ("yat", "Yük atma talimatı", -yat, -yat * yat_f),
        ("dengesizlik", "Enerji dengesizliği", fark, fark * df),
    ]
    islem_etkisi = sum(tl - q * ptf for k, _, q, tl in kalemler[1:5])
    tl = sum(x[3] for x in kalemler) - kupst
    return {
        "tarih": tarih,
        "kalemler": [
            {"kod": k, "ad": ad, "mwh": float(q.sum()), "tl": float(t.sum())}
            for k, ad, q, t in kalemler
        ]
        + [
            {
                "kod": "kupst",
                "ad": "Plandan sapma bedeli (KÜPST)",
                "mwh": float(asim.sum()),
                "tl": -float(kupst.sum()),
            }
        ],
        "fark_mwh": fark.tolist(),
        "saatlik_tl": tl.tolist(),
        "toplam_tl": float(tl.sum()),
        "islem_etkisi_tl": float(np.sum(islem_etkisi)),
        "dengesizlik_bedeli_tl": float((fark * (ptf - df)).sum()),
        "kupst_tl": float(kupst.sum()),
        "smf_var": smf_var,
        "kurallar": [asdict(k) for k in kullanilan],
        "uyarilar": uyarilar,
    }
