"""Tarihli piyasa kuralları ve bir santralin bir gününün yaklaşık uzlaştırması.

Resmî uzlaştırma değildir: dengeden sorumlu grubun öbür santralleri, işlem ücretleri ve teminat yoktur.
Kurallar ve kaynaklar: docs/kararlar/0034-piyasa-kurallari.md
"""

from dataclasses import asdict, dataclass
from datetime import date

import numpy as np

from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fiyat import AZAMI_FIYAT_TL_MWH

SAAT = 24
CEYREK = 4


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
_DUY = "https://www.mevzuat.gov.tr/MevzuatMetin/yonetmelik/7.5.12985.pdf"
_KUPST = {
    "tolerans": 0.05,
    "katsayi": 0.05,
    "arizali_katsayi": 0.08,
    "ariza_esigi": 30,
    "taban": 750.0,
}
_KUPST_METNI = (
    "Talimatla düzeltilmiş planın %5'ini aşan sapma; PTF, SMF ve 750 TL/MWh'nin en büyüğünün %5'i, "
    "ayda 30 veya daha çok arıza bildirilmişse %8'i"
)
_KUPST_NOTU = (
    "Yenilenebilir santral içindir. Yenilenebilir sayılmayan santralde arıza eşiği 25'tir; depolamalı "
    "ve lisanssız santrallerin katsayıları farklıdır, hesapta yoktur."
)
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
        "EPDK 24.09.2026 tarihli 14911 sayılı karar, RG 19.10.2026 / 33405",
        _GUNLUGU + "epdkdan-dengesizlik-hesabina-100-tlmwh-duzenlemesi-70251h.htm",
    ),
    Kural(
        "b",
        "Çok ucuz saatte fazla üretimin birim bedeli (B)",
        "2026-01-01",
        None,
        "2026-12-31",
        {"tl_mwh": 100.0},
        "PTF ile SMF'nin küçüğü V'nin altındaysa fazla üretim için MWh başına 100 TL x (1 + l) ödenir",
        "DUY madde 110",
        _DUY,
        "Bu değerin hangi gün başladığı doğrulanamadı.",
    ),
    Kural(
        "azami",
        "Azami fiyat",
        "2025-04-05",
        "2026-04-03",
        "2026-04-03",
        {"tl_mwh": 3400.0, "ek": 0.05},
        "3.400 TL/MWh; fiyat bu sınırdayken eksik üretim ayrıca %5 pahalıdır",
        "EPDK 13423 sayılı karar, RG 05.04.2025; %5 ek DUY madde 110",
        "https://www.resmigazete.gov.tr/eskiler/2025/04/20250405-2.pdf",
    ),
    Kural(
        "azami",
        "Azami fiyat",
        "2026-04-04",
        None,
        "2026-12-31",
        {"tl_mwh": float(AZAMI_FIYAT_TL_MWH), "ek": 0.05},
        "4.500 TL/MWh; fiyat bu sınırdayken eksik üretim ayrıca %5 pahalıdır",
        "EPDK 14459 sayılı karar, RG 03.04.2026; %5 ek DUY madde 110",
        "https://www.resmigazete.gov.tr/eskiler/2026/04/20260403.pdf#page=110",
    ),
    Kural(
        "kupst",
        "Üretim planından sapma bedeli (KÜPST)",
        "2025-01-01",
        "2025-12-31",
        "2025-12-31",
        {
            "tolerans": 0.05,
            "katsayi": 0.03,
            "arizali_katsayi": 0.05,
            "ariza_esigi": 40,
            "taban": 750.0,
        },
        "Talimatla düzeltilmiş planın %5'ini aşan sapma; PTF, SMF ve 750 TL/MWh'nin en büyüğünün %3'ü, "
        "ayda 40 veya daha çok arıza bildirilmişse %5'i",
        "EPDK 21.11.2024 tarihli 13025 sayılı karar",
        "https://www.lexpera.com.tr/resmi-gazete/metin/enerji-piyasasi-duzenleme-kurulunun-21-11-2024-tarihli-ve-13025-sayili-karari-32755",
        "750 TL/MWh tabanının 2025'te de geçerli olduğu ayrıca denetlenmedi.",
    ),
    Kural(
        "kupst",
        "Üretim planından sapma bedeli (KÜPST)",
        "2026-01-01",
        "2026-10-31",
        "2026-10-31",
        _KUPST,
        _KUPST_METNI,
        "EPDK 11.12.2025 tarihli 14029 sayılı karar, RG 29.12.2025 / 33122; taban fiyat DUY madde 110",
        "https://www.resmigazete.gov.tr/eskiler/2025/12/20251229.pdf#page=65",
        _KUPST_NOTU,
    ),
    Kural(
        "kupst",
        "Üretim planından sapma bedeli (KÜPST)",
        "2026-11-01",
        None,
        "2026-12-31",
        _KUPST,
        _KUPST_METNI,
        "EPDK 24.09.2026 tarihli 14907 sayılı karar, RG 19.10.2026 / 33405; taban fiyat DUY madde 110",
        "https://www.resmigazete.gov.tr/eskiler/2026/10/20261019-9.pdf",
        _KUPST_NOTU,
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


def _smf(g: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, bool]:
    """Saatlik ortalama, saatin en yüksek ve en düşük çeyreği (TL/MWh) ve çeyreklerin bilinip bilinmediği."""
    x = g["smf"]
    if not isinstance(x, (list, tuple)) or len(x) != SAAT * CEYREK:
        y = _saatlik("SMF", x, eksi=True)
        return y, y, y, False
    for v in x:
        _sayi("SMF", v)
    y = np.array(x, float).reshape(SAAT, CEYREK)
    return y.mean(axis=1), y.max(axis=1), y.min(axis=1), True


def _yon(g: dict, ptf: np.ndarray, smf: np.ndarray, tavan: float) -> np.ndarray:
    """Sistemin yönü: -1 açık, 0 denge, 1 fazla. Yazılmadıysa fiyattan tahmin edilir."""
    if g.get("yon"):
        yon = _saatlik("Sistem yönü", g["yon"], eksi=True)
        if not np.isin(yon, (-1, 0, 1)).all():
            raise SenaryoHatasi("Sistem yönü -1 (açık), 0 (denge) veya 1 (fazla) olmalı")
        return yon
    # Fiyatlar eşitse yön yalnız fiyat sınırlarında anlaşılır
    return np.where(
        ptf == smf, np.where(ptf >= tavan, -1, np.where(ptf <= 0, 1, 0)), np.sign(ptf - smf)
    )


def uzlastir(g: dict) -> dict:
    """Saatlik kalemler. Saatlik güç (MW) o saatin enerjisine (MWh) eşittir.

    gercek_mw, gop_mwh, ptf zorunlu. İsteğe bağlı: smf (24 saat veya 96 çeyrek), smf_saatlik (yalnız KÜPST), yon (-1 açık,
    0 denge, 1 fazla), azami_fiyat, ariza_sayisi (ay içinde bildirilen); gip_mwh ve gip_fiyat, ikili_mwh ve ikili_fiyat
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
    smf, smf_n, smf_p, ceyrek = _smf(g) if smf_var else (ptf, ptf, ptf, False)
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
    kat, v, b, azami = al("katsayi"), al("v")["tl_mwh"], al("b")["tl_mwh"], al("azami")
    tavan = azami["tl_mwh"]
    if g.get("azami_fiyat") is not None:
        tavan = g["azami_fiyat"]
        _sayi("Azami fiyat", tavan)
        if tavan <= 0:
            raise SenaryoHatasi("Azami fiyat sıfırdan büyük olmalı")
    if (asan := int(((ptf > tavan) | (smf_n > tavan)).sum())) > 0:
        uyarilar.append(
            f"{asan} saatte fiyat, kayıtlı azami fiyatı ({tavan:.0f} TL/MWh) aşıyor. Birimi ve kaynağı "
            "denetleyin; bu saatlerin sonucu güvenilir değildir."
        )
    yon = _yon(g, ptf, smf, tavan)
    if smf_var and fark.any():
        eksik = [
            ad
            for ad, var in (
                ("SMF'nin çeyrek saatlik değerleri", ceyrek),
                ("sistemin yönü", g.get("yon")),
            )
            if not var
        ]
        if eksik:
            uyarilar.append(
                f"Dengesizlik fiyatı yaklaşıktır: {' ve '.join(eksik)} yazılmadı. Kural, saatin en yüksek ve "
                "en düşük çeyreğine ve sistemin gerçek yönüne bakar."
            )
    durum = {-1: "acik", 0: "denge", 1: "fazla"}
    ek, kesinti = (np.array([kat[durum[int(y)]][i] for y in yon]) for i in (1, 0))
    yuksek, dusuk = np.maximum(ptf, smf_n), np.minimum(ptf, smf_p)
    alis = np.maximum(yuksek, v) * (1 + ek) * np.where(yuksek == tavan, 1 + azami["ek"], 1)
    satis = np.where(dusuk < v, -b * (1 + kesinti), dusuk * (1 - kesinti))
    df = np.where(fark < 0, alis, satis)

    kupst = asim = np.zeros(SAAT)
    if g.get("kgup_mwh"):
        kgup, k = _saatlik("KGÜP", g["kgup_mwh"]), al("kupst")
        budup = np.maximum(0, kgup + yal - yat)  # talimatlarla düzeltilmiş plan
        ariza = g.get("ariza_sayisi")
        if ariza is None:
            uyarilar.append(
                f"Arıza sayısı yazılmadı; plandan sapma bedelinde ayda {k['ariza_esigi']} arızadan az sayıldı."
            )
        else:
            _sayi("Arıza sayısı", ariza)
            if ariza < 0 or ariza != int(ariza):
                raise SenaryoHatasi("Arıza sayısı sıfır veya pozitif tam sayı olmalı")
        n = k["arizali_katsayi" if (ariza or 0) >= k["ariza_esigi"] else "katsayi"]
        asim = np.maximum(0, np.abs(gercek - budup) - k["tolerans"] * budup)
        smf_k = smf
        if g.get("smf_saatlik"):
            smf_k = _saatlik("Saatlik SMF", g["smf_saatlik"], eksi=True)
        elif ceyrek and asim.any():
            uyarilar.append(
                "Plandan sapma bedelinde saatlik SMF yerine dört çeyreğin ortalaması kullanıldı; yaklaşıktır."
            )
        kupst = asim * np.maximum(np.maximum(ptf, smf_k), k["taban"]) * n
    else:
        uyarilar.append(
            "KGÜP yazılmadığı için plandan sapma bedeli hesaplanmadı; toplam bu kalemi içermiyor."
        )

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
