"""Ölçümü olmayan havzada yağmur, kar ve akış tahmini: kar deposu ve GR4J, hazır parametrelerle.

Model son yılların havasıyla bugüne getirilir; toprakta ve karda ne kadar su olduğu böylece bilinir.
Sonuç debi değil, aynı modelin mevsim normaline orandır. Kurallar: docs/kararlar/0041-yagmur-ve-kar.md
"""

import math
from datetime import date, timedelta

import numpy as np

from hesplan.denetim import SenaryoHatasi
from hesplan.fizibilite import ay_serisi
from hesplan.yagis_akis import EN_COK_BOSLUK, KAR_SINIRI, calistir, olasi_buharlasma_mm

GECMIS_YIL = 12  # istenen hava kaydı, tam yıl
ISINMA_YIL = 2  # depoların başlangıç değeri unutulsun diye normale girmez
UYELER = 10  # tahminin bittiği günlerin havası için kullanılan geçmiş yıl sayısı
SON_ISINMA = 3 * 365  # gün; bugünün depoları bu kadar geçmişten bulunur
BANTLAR = (-4.5, -1.5, 1.5, 4.5)  # °C; havzanın dört yükseklik kuşağının ortalamadan farkı
DERECE_KM = 6.5  # sıcaklığın yükseklikle azalması, °C/km
AGIRLIK = 0.5  # oranın normalden sapmasının tahmine giren payı
EN_COK_KAT = 10.0
MODEL_HATASI = (0.38, 1.55)  # hava kusursuz bilinse de akışın tahmine oranının %10 ve %90'ı
# Kar erimesi (mm/°C/gün), x1 (mm), x2 (mm/gün), x3 (mm), x4 (gün)
TAKIMLAR = (
    (1.5, 275.0, 0.32, 48.0, 2.4),
    (1.5, 347.0, -0.37, 48.0, 2.15),
    (1.5, 273.0, -0.23, 113.0, 2.55),
    (1.5, 495.0, 0.06, 25.0, 2.25),
    (2.5, 482.0, 0.34, 75.0, 2.1),
)


def kar_deposu(yagis: np.ndarray, sicaklik: np.ndarray, erime_katsayisi: np.ndarray) -> dict:
    """Dört yükseklik kuşağının ortalaması: yağmur, kar, erime ve depodaki kar, mm su.

    Diziler (gün, sütun). Kuşak −1 °C'nin altındaysa yağış kar, 3 °C'nin üstündeyse yağmurdur, arası
    doğrusaldır. Erime = katsayı × sıfırın üstündeki derece, depodakinden çok olamaz."""
    n, m = yagis.shape
    t = sicaklik[:, None, :] + np.array(BANTLAR)[None, :, None]
    pay = np.clip((KAR_SINIRI[1] - t) / (KAR_SINIRI[1] - KAR_SINIRI[0]), 0, 1)
    kar = yagis[:, None, :] * pay
    olasi = erime_katsayisi * np.maximum(0.0, t)
    erime, depo, s = np.empty_like(kar), np.empty_like(kar), np.zeros((len(BANTLAR), m))
    for i in range(n):
        s = s + kar[i]
        erime[i] = np.minimum(s, olasi[i])
        s = depo[i] = s - erime[i]
    sonuc = {"kar": kar, "erime": erime, "depo": depo}
    return {k: v.mean(axis=1) for k, v in sonuc.items()} | {"yagmur": yagis - kar.mean(axis=1)}


def _calis(yagis, sicaklik, ilk: date, enlem: float) -> dict:
    """Her hava sütunu bütün parametre takımlarıyla: akış ve kar (gün, hava, takım)."""
    n, m, k = *yagis.shape, len(TAKIMLAR)
    y, t = np.repeat(yagis, k, axis=1), np.repeat(sicaklik, k, axis=1)
    p = np.tile(np.array(TAKIMLAR).T, m)
    kar = kar_deposu(y, t, p[0])
    parametre = np.vstack([p[1:], np.full(m * k, math.nan)])  # kar burada hesaplandı
    pe = olasi_buharlasma_mm(t, ilk, enlem)
    akis = calistir(parametre, kar["yagmur"] + kar["erime"], pe, t)["akis_mm"]
    return {ad: v.reshape(n, m, k) for ad, v in (kar | {"akis": akis}).items()}


def _yil_gunu(d: date) -> int:
    return min(364, d.timetuple().tm_yday - 1)


def _doldur(x: np.ndarray) -> None:
    bos = np.isnan(x)
    x[bos] = np.interp(np.flatnonzero(bos), np.flatnonzero(~bos), x[~bos])


def _normal(deger: np.ndarray, gunler: list[date]) -> np.ndarray:
    """Aylık ortalamalardan yılın her gününün normali: (365, takım)."""
    ay = np.array([d.month for d in gunler])
    aylik = np.array([deger[ay == a].mean(axis=0) for a in range(1, 13)])
    return np.array([ay_serisi(x.tolist()) for x in aylik.T]).T


def tahmin(g: dict) -> dict:
    """Gün gün yağmur, kar, erime, kar deposu (mm) ve akışın mevsim normaline oranı.

    Girdi: `gecmis` (ilk_gun, yagis_mm, sicaklik, kot_m), isteğe bağlı `hava` (tarih, yagis_mm, az, çok,
    sicaklik, kot_m), `enlem`, `havza_kot_m`, `baslangic` ve `gun`. Geçmiş kaydın bittiği günden sonra hava
    tahmini, o da bitince geçmiş yılların aynı günleri kullanılır. `kaynak` her günün havasının nereden
    geldiğidir: kayit, doldurulan (kayıttaki boşluk, komşu günlerden), tahmin, elle,
    sicaklik_gecmisten (yağış tahmin, sıcaklık geçmiş yıllardan) ve gecmis_yillar."""
    h, hava, enlem = g["gecmis"], g.get("hava"), g["enlem"]
    ilk, bas = date.fromisoformat(h["ilk_gun"]), date.fromisoformat(g["baslangic"])
    son = bas + timedelta(days=g["gun"] - 1)
    gunler = [ilk + timedelta(days=i) for i in range((son - ilk).days + 1)]
    kayitli = [
        i for i, y in enumerate(h["yagis_mm"][: len(gunler)]) if y is not None
    ]  # NASA birkaç gün geriden gelir
    if not kayitli or (bas - ilk).days < (ISINMA_YIL + 5) * 365:
        raise SenaryoHatasi("Yağmur ve kar tahmini için en az yedi yıllık hava kaydı gerekli")
    n = kayitli[-1] + 1
    yagis, sicaklik = (
        np.array([math.nan if v is None else v for v in h[k][:n]], float)
        for k in ("yagis_mm", "sicaklik")
    )
    if max(np.isnan(yagis).mean(), np.isnan(sicaklik).mean()) > EN_COK_BOSLUK:
        raise SenaryoHatasi("Geçmiş hava kaydının çoğu boş")
    eksik = np.isnan(yagis) | np.isnan(sicaklik)
    _doldur(yagis)
    _doldur(sicaklik)
    havza_kot = g.get("havza_kot_m")
    if havza_kot is None:
        havza_kot = h["kot_m"]
    sicaklik -= DERECE_KM * (havza_kot - h["kot_m"]) / 1000

    # Aynı modelin mevsim normali, tam yıllardan
    ilk_yil = ilk.year + (ilk > date(ilk.year, 1, 1)) + ISINMA_YIL
    bas_i = (date(ilk_yil, 1, 1) - ilk).days
    bit_i = (date(gunler[n - 1].year, 1, 1) - ilk).days
    tum = _calis(yagis[:, None], sicaklik[:, None], ilk, enlem)
    dilim, tam = slice(bas_i, bit_i), gunler[bas_i:bit_i]
    normal_akis = _normal(tum["akis"][dilim, 0], tam)
    normal_kar = _normal(tum["depo"][dilim, 0], tam).mean(axis=1)

    # Bugünden sonrası: üyeler = geçmiş yılların havası x (beklenen, az, çok yağış)
    isit = max(0, n - SON_ISINMA)
    kayit = {t: i for i, t in enumerate(hava["tarih"])} if hava else {}
    turler = ("yagis_mm", "yagis_az_mm", "yagis_cok_mm") if hava else ("yagis_mm",)

    def ayni_gun(d: date, geri: int) -> int:
        gun = 28 if (d.month, d.day) == (2, 29) else d.day
        return (date(d.year - geri, d.month, gun) - ilk).days

    yillar = [k for k in range(1, UYELER + 2) if n >= len(gunler) or ayni_gun(gunler[n], k) >= 0]
    yillar = [k for k in yillar if ayni_gun(gunler[-1], k) < n][:UYELER]
    uye = len(yillar) * len(turler)
    y, t = (
        np.vstack([np.repeat(x[isit:, None], uye, axis=1), np.empty((len(gunler) - n, uye))])
        for x in (yagis, sicaklik)
    )
    kaynak = ["doldurulan" if x else "kayit" for x in eksik]
    elle = (hava or {}).get("elle") or []
    kot_farki = DERECE_KM * (havza_kot - (hava or {}).get("kot_m", havza_kot)) / 1000
    for i in range(n, len(gunler)):
        j = kayit.get(gunler[i].isoformat())
        var = j is not None and hava["yagis_mm"][j] is not None
        if not var:
            kaynak.append("gecmis_yillar")
        elif hava["sicaklik"][j] is None:
            kaynak.append("sicaklik_gecmisten")
        else:
            kaynak.append("elle" if j < len(elle) and elle[j] else "tahmin")
        for c in range(uye):
            yer = ayni_gun(gunler[i], yillar[c % len(yillar)])
            y[i - isit, c], t[i - isit, c] = yagis[yer], sicaklik[yer]
            if var:
                x = (hava.get(turler[c // len(yillar)]) or hava["yagis_mm"])[j]
                y[i - isit, c] = hava["yagis_mm"][j] if x is None else x
                if hava["sicaklik"][j] is not None:
                    t[i - isit, c] = hava["sicaklik"][j] - kot_farki
    r = _calis(y, t, gunler[isit], enlem)
    bak = slice((bas - gunler[isit]).days, None)
    istenen = gunler[(bas - ilk).days :]
    sira = [_yil_gunu(d) for d in istenen]
    taban = 0.03 * normal_akis.mean(axis=0)  # kuruyan akarsuda oran uçmasın
    oran = r["akis"][bak] / np.maximum(normal_akis[sira], taban)[:, None, :]
    oran = 1 + AGIRLIK * (np.clip(oran, 0, EN_COK_KAT) - 1)
    beklenen = slice(0, len(yillar))
    orta = oran[:, beklenen].mean(axis=(1, 2))
    tumu = oran.reshape(len(istenen), -1)
    az = np.quantile(tumu, 0.1, axis=1) * MODEL_HATASI[0]
    cok = np.quantile(tumu, 0.9, axis=1) * MODEL_HATASI[1]

    def yuvarla(x):
        return [round(float(v), 3) for v in x]

    def ortala(ad):
        return yuvarla(r[ad][bak][:, beklenen].mean(axis=(1, 2)))

    return {
        "tarih": [d.isoformat() for d in istenen],
        "kaynak": kaynak[(bas - ilk).days :],
        "yagmur_mm": ortala("yagmur"),
        "kar_mm": ortala("kar"),
        "erime_mm": ortala("erime"),
        "kar_deposu_mm": ortala("depo"),
        "kar_normali_mm": yuvarla(normal_kar[sira]),
        "sicaklik": yuvarla(t[bak][:, beklenen].mean(axis=1)),
        "oran": yuvarla(orta),
        "oran_az": yuvarla(np.minimum(az, orta)),
        "oran_cok": yuvarla(np.maximum(cok, orta)),
        # Yılın en az karlı gününde bile kalan kar: büyükse kar yıldan yıla birikiyor demektir
        "yaz_kari_mm": round(float(normal_kar.min()), 1),
        "kayit_sonu": gunler[n - 1].isoformat(),
        "yil": len(yillar),
        "havza_kot_m": round(float(havza_kot)),
    }
