"""Harita için internetten açık veri alır. Uygulamanın öbür bölümleri internetsiz çalışır.

Kaynaklar ve koşulları: docs/kararlar/0007-harita.md. İsteklerde kullanıcıya veya projeye ait bilgi
gönderilmez; yalnız seçilen yerin koordinatı gider.
"""

import http.client
import json
import math
import queue
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, date, datetime
from functools import lru_cache
from importlib.resources import files
from itertools import pairwise
from statistics import pvariance

from hesplan.denetim import SenaryoHatasi
from hesplan.fizibilite import ay_serisi
from hesplan.gunluk_akis import EN_BUYUK_DEGISIM
from hesplan.havza import AY_GUN, hat_kaybi
from hesplan.risk import yil_katlari
from hesplan.uygulama import depo

KARO_SUNUCUSU = "s3.amazonaws.com"
KARO = "/elevation-tiles-prod/terrarium/{}/{}/{}.png"
IKLIM = "https://power.larc.nasa.gov/api/temporal/climatology/point"
GECMIS = "https://power.larc.nasa.gov/api/temporal/daily/point"
DEBI = "https://flood-api.open-meteo.com/v1/flood"
HAVA = "https://api.open-meteo.com/v1/forecast"
HAT = "https://overpass-api.de/api/interpreter"
AYLAR = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
YARICAP_KM = 6371.0
MODELLER = ("ecmwf_ifs025", "gfs_seamless", "icon_seamless")
HUCRE = 0.05  # GloFAS hücresinin kenarı, derece
HUCRE_YILI = 2019
# Ortadaki hücre ilk sırada
HUCRE_SIRASI = ((0, 0), (-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
EN_COK_ORAN = 8.0  # akarsu tahmininin normale oranında üst sınır


def _getir(adres: str, kaynak: str, veri: bytes | None = None, sure: float = 40) -> bytes:
    istek = urllib.request.Request(adres, veri, {"User-Agent": "HES-Planlayici/1.0"})
    try:
        with urllib.request.urlopen(istek, timeout=sure) as yanit:
            return yanit.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError) as hata:
        if getattr(hata, "code", None) in (429, 503, 504):
            raise SenaryoHatasi(
                f"{kaynak} sitesi şu an yoğun veya günlük kullanım sınırı doldu. İnternetinizde "
                f"sorun yok, daha sonra yeniden deneyin ({hata.code})"
            ) from None
        raise SenaryoHatasi(
            f"{kaynak} verisine ulaşılamadı. İnternet bağlantısını denetleyip yeniden deneyin "
            f"({getattr(hata, 'code', None) or getattr(hata, 'reason', hata)})"
        ) from None


_karo_baglantilari: queue.LifoQueue = queue.LifoQueue(maxsize=8)


def _karo_getir(yol: str) -> bytes:
    """Karoyu açık bağlantıdan indirir. Her karo için yeniden bağlanmak haritayı yavaşlatır.

    Bağlantı kopmuşsa bir kez yenisiyle denenir; o da olmazsa ortak yola (_getir) düşülür."""
    try:
        baglanti = _karo_baglantilari.get_nowait()
    except queue.Empty:
        baglanti = None
    for _ in range(2):
        try:
            if baglanti is None:
                baglanti = _karo_baglantisi()
            baglanti.request("GET", yol, headers={"User-Agent": "HES-Planlayici/1.0"})
            yanit = baglanti.getresponse()
            veri = yanit.read()
            if yanit.status != 200:
                break
            try:
                _karo_baglantilari.put_nowait(baglanti)
            except queue.Full:
                baglanti.close()
            return veri
        except (http.client.HTTPException, OSError):
            if baglanti is not None:
                baglanti.close()
            baglanti = None
    return _getir(f"https://{KARO_SUNUCUSU}{yol}", "Yükseklik")


def _karo_baglantisi() -> http.client.HTTPSConnection:
    vekil = urllib.request.getproxies().get("https")
    guven = ssl.create_default_context()
    if vekil and not urllib.request.proxy_bypass(KARO_SUNUCUSU):
        v = urllib.parse.urlparse(vekil if "//" in vekil else f"//{vekil}")
        baglanti = http.client.HTTPSConnection(v.hostname, v.port or 80, timeout=40, context=guven)
        baglanti.set_tunnel(KARO_SUNUCUSU)
        return baglanti
    return http.client.HTTPSConnection(KARO_SUNUCUSU, timeout=40, context=guven)


def karo(zoom: int, x: int, y: int) -> bytes:
    """Yükseklik karosu; bir kez indirilen karo bilgisayarda saklanır."""
    if not (0 <= zoom <= 15 and 0 <= x < 2**zoom and 0 <= y < 2**zoom):
        raise SenaryoHatasi("Harita sınırının dışı")
    dosya = depo.ana_klasor() / "harita-onbellek" / f"{zoom}-{x}-{y}.png"
    if dosya.exists():
        return dosya.read_bytes()
    veri = _karo_getir(KARO.format(zoom, x, y))
    dosya.parent.mkdir(parents=True, exist_ok=True)
    gecici = dosya.with_suffix(f".{id(veri)}.tmp")
    gecici.write_bytes(veri)
    gecici.replace(dosya)
    return veri


def iklim(enlem: float, boylam: float) -> dict:
    """Uzun yıllar aylık yağış (mm) ve sıcaklık (derece): NASA POWER, yaklaşık 50 km'lik hücre."""
    sorgu = urllib.parse.urlencode(
        {
            "parameters": "PRECTOTCORR,T2M",
            "community": "RE",
            "latitude": round(enlem, 3),
            "longitude": round(boylam, 3),
            "format": "JSON",
        }
    )
    return iklim_coz(json.loads(_getir(f"{IKLIM}?{sorgu}", "NASA POWER iklim")))


def iklim_coz(veri: dict) -> dict:
    try:
        seriler = veri["properties"]["parameter"]
        yagis = [float(seriler["PRECTOTCORR"][a]) * g for a, g in zip(AYLAR, AY_GUN, strict=True)]
        sicaklik = [float(seriler["T2M"][a]) for a in AYLAR]
        kot = float(veri["geometry"]["coordinates"][2])
    except (KeyError, IndexError, TypeError, ValueError):
        raise SenaryoHatasi("NASA POWER beklenen biçimde yanıt vermedi") from None
    if min(yagis) < 0 or min(sicaklik) < -100:  # -999: veri yok
        raise SenaryoHatasi("NASA POWER'da bu yer için veri yok")
    return {"yagis_mm": yagis, "sicaklik": sicaklik, "kot_m": kot}


def gecmis(enlem: float, boylam: float) -> dict:
    """1991'den bu yana her yılın akış katı ve en yağışlı günü: NASA POWER günlük verisinden."""
    sorgu = urllib.parse.urlencode(
        {
            "parameters": "PRECTOTCORR,T2M",
            "community": "RE",
            "latitude": round(enlem, 3),
            "longitude": round(boylam, 3),
            "start": "19910101",
            "end": f"{datetime.now(UTC).year - 1}1231",
            "format": "JSON",
        }
    )
    return gecmis_coz(json.loads(_getir(f"{GECMIS}?{sorgu}", "NASA POWER geçmiş")), enlem)


def gunluk_hava(enlem: float, boylam: float, ilk: str, son: str) -> dict:
    """NASA POWER günlük yağış ve sıcaklık; `kot_m` hücrenin yüksekliği, değeri olmayan gün None."""
    sorgu = urllib.parse.urlencode(
        {
            "parameters": "PRECTOTCORR,T2M",
            "community": "RE",
            "latitude": round(enlem, 3),
            "longitude": round(boylam, 3),
            "start": ilk.replace("-", ""),
            "end": son.replace("-", ""),
            "format": "JSON",
        }
    )
    return gunluk_coz(json.loads(_getir(f"{GECMIS}?{sorgu}", "NASA POWER günlük hava")))


def gunluk_coz(veri: dict) -> dict:
    try:
        seriler = veri["properties"]["parameter"]
        yagis, sicaklik = seriler["PRECTOTCORR"], seriler["T2M"]
        gunler = sorted(yagis)
        ilk, son = (datetime.strptime(gunler[k], "%Y%m%d").date() for k in (0, -1))
        if (son - ilk).days + 1 != len(gunler):
            raise ValueError
        # -999: veri yok; son birkaç gün genellikle böyledir
        return {
            "ilk_gun": ilk.isoformat(),
            "yagis_mm": [float(yagis[g]) if yagis[g] >= 0 else None for g in gunler],
            "sicaklik": [float(sicaklik[g]) if sicaklik[g] > -100 else None for g in gunler],
            "kot_m": float(veri["geometry"]["coordinates"][2]),
        }
    except (KeyError, IndexError, TypeError, ValueError):
        raise SenaryoHatasi("NASA POWER beklenen biçimde yanıt vermedi") from None


def gecmis_coz(veri: dict, enlem: float) -> dict:
    yillar: dict[int, list] = {}
    try:
        seriler = veri["properties"]["parameter"]
        for gun, y in seriler["PRECTOTCORR"].items():
            s = seriler["T2M"][gun]
            if y >= 0 and s > -100:  # -999: veri yok
                aylar = yillar.setdefault(int(gun[:4]), [[] for _ in range(12)])
                aylar[int(gun[4:6]) - 1].append((float(y), float(s)))
    except (KeyError, TypeError, ValueError):
        raise SenaryoHatasi("NASA POWER beklenen biçimde yanıt vermedi") from None
    tam = {y: a for y, a in sorted(yillar.items()) if all(len(ay) >= 25 for ay in a)}
    if len(tam) < 10:
        raise SenaryoHatasi("NASA POWER'da bu yer için on yıllık kayıt yok")
    yagis = [
        [sum(x for x, _ in ay) / len(ay) * g for ay, g in zip(a, AY_GUN, strict=True)]
        for a in tam.values()
    ]
    sicaklik = [[sum(s for _, s in ay) / len(ay) for ay in a] for a in tam.values()]
    return {
        "yillar": list(tam),
        "katlar": yil_katlari(yagis, sicaklik, enlem),
        "yagis_mm": [sum(y) for y in yagis],
        "en_yagisli_gun_mm": [max(x for ay in a for x, _ in ay) for a in tam.values()],
    }


def akarsu_hucresi(enlem: float, boylam: float, beklenen_m3s: float | None) -> dict:
    """GloFAS'ta akarsuyun geçtiği 5 km'lik hücre: çevredeki 3 x 3 hücreden debisi beklenene en yakını.

    Akarsu çoğu zaman yan hücrededir; tıklanan hücre yalnız küçük bir dereyi gösterebilir. Karşılaştırma
    tek bir olağan yılın (HUCRE_YILI) ortalamasıyla yapılır: kurak yılda büyük akarsuyun hücresi yanlışlıkla
    küçük akarsuya uyuyordu. Ortadaki hücre en iyisine yakınsa o kalır."""
    if not beklenen_m3s or beklenen_m3s <= 0:
        return {"enlem": enlem, "boylam": boylam, "tasindi": False}
    yerler = [(round(enlem + i * HUCRE, 4), round(boylam + j * HUCRE, 4)) for i, j in HUCRE_SIRASI]
    sorgu = urllib.parse.urlencode(
        {
            "latitude": ",".join(str(e) for e, _ in yerler),
            "longitude": ",".join(str(b) for _, b in yerler),
            "daily": "river_discharge",
            "start_date": f"{HUCRE_YILI}-01-01",
            "end_date": f"{HUCRE_YILI}-12-31",
        }
    )
    veri = json.loads(_getir(f"{DEBI}?{sorgu}", "GloFAS akış"))
    try:
        dolu = [[q for q in v["daily"]["river_discharge"] if q is not None] for v in veri]
        if len(dolu) != len(yerler):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise SenaryoHatasi("GloFAS beklenen biçimde yanıt vermedi") from None
    sapma = [
        abs(math.log(max(1e-6, sum(q) / len(q)) / beklenen_m3s)) if q else math.inf for q in dolu
    ]
    if min(sapma) == math.inf:
        raise SenaryoHatasi("GloFAS'ta bu yer için akarsu debisi yok")
    k = sapma.index(min(sapma))
    if sapma[0] <= sapma[k] + math.log(1.3):  # ilk sıradaki ortadaki hücredir
        k = 0
    return {"enlem": yerler[k][0], "boylam": yerler[k][1], "tasindi": k > 0}


@lru_cache(maxsize=16)
def model_debisi(enlem: float, boylam: float, beklenen_m3s: float | None = None) -> dict:
    """Son 10 tam yılın aylık ortalama akarsu debisi: GloFAS, Open-Meteo üzerinden (5 km hücre).

    Beklenen ortalama debi verilirse akarsuyun geçtiği hücre çevreden aranır."""
    hucre = akarsu_hucresi(enlem, boylam, beklenen_m3s)
    enlem, boylam = hucre["enlem"], hucre["boylam"]
    yil = datetime.now(UTC).year
    sorgu = urllib.parse.urlencode(
        {
            "latitude": round(enlem, 4),
            "longitude": round(boylam, 4),
            "daily": "river_discharge",
            "start_date": f"{yil - 10}-01-01",
            "end_date": f"{yil - 1}-12-31",
        }
    )
    veri = json.loads(_getir(f"{DEBI}?{sorgu}", "GloFAS akış"))
    return debi_coz(veri) | {"yillar": f"{yil - 10}-{yil - 1}", "hucre": hucre}


def debi_coz(veri: dict) -> dict:
    aylar, hepsi, yil_ay = [[] for _ in range(12)], [], {}
    try:
        for gun, q in zip(veri["daily"]["time"], veri["daily"]["river_discharge"], strict=True):
            if q is not None:
                aylar[int(gun[5:7]) - 1].append(q)
                yil_ay.setdefault(gun[:7], []).append(q)
                hepsi.append(q)
    except (KeyError, TypeError, ValueError):
        raise SenaryoHatasi("GloFAS beklenen biçimde yanıt vermedi") from None
    if not all(aylar):
        raise SenaryoHatasi("GloFAS'ta bu yer için akarsu debisi yok")
    debi = [sum(a) / len(a) for a in aylar]
    hepsi.sort(reverse=True)
    # Ay içi iniş çıkış: her yılın o ayında standart sapma / ortalama, yılların kareli ortalaması
    kare = [[] for _ in range(12)]
    for ay, q in yil_ay.items():
        ort = sum(q) / len(q)
        kare[int(ay[5:7]) - 1].append(pvariance(q, ort) / ort**2 if ort > 0 else 0.0)
    return {
        "debi_m3s": debi,
        "ortalama_m3s": sum(d * g for d, g in zip(debi, AY_GUN, strict=True)) / sum(AY_GUN),
        # Debi süreklilik eğrisi: günlük debilerin büyükten küçüğe %0, %1, ... %100 noktaları
        "sureklilik_m3s": [hepsi[round(i / 100 * (len(hepsi) - 1))] for i in range(101)],
        "gunluk_degisim": [min(EN_BUYUK_DEGISIM, math.sqrt(sum(k) / len(k))) for k in kare],
    }


TASKIN_ILK_YIL = 1984  # GloFAS geçmişinin başı


@lru_cache(maxsize=16)
def yillik_taskinlar(enlem: float, boylam: float, beklenen_m3s: float | None = None) -> dict:
    """Her tam yılın en büyük günlük debisi: GloFAS modeli, ölçüm değildir."""
    hucre, son = akarsu_hucresi(enlem, boylam, beklenen_m3s), datetime.now(UTC).year - 1
    sorgu = urllib.parse.urlencode(
        {
            "latitude": round(hucre["enlem"], 4),
            "longitude": round(hucre["boylam"], 4),
            "daily": "river_discharge",
            "start_date": f"{TASKIN_ILK_YIL}-01-01",
            "end_date": f"{son}-12-31",
        }
    )
    return yillik_enbuyuk(json.loads(_getir(f"{DEBI}?{sorgu}", "GloFAS taşkın"))) | {"hucre": hucre}


def uzun_debi(enlem: float, boylam: float, beklenen_m3s: float | None, dun: date) -> dict:
    """GloFAS'ın bütün günlük geçmişi, düne kadar: {ilk, debi_m3s, hucre}."""
    hucre = akarsu_hucresi(enlem, boylam, beklenen_m3s)
    sorgu = urllib.parse.urlencode(
        {
            "latitude": round(hucre["enlem"], 4),
            "longitude": round(hucre["boylam"], 4),
            "daily": "river_discharge",
            "start_date": f"{TASKIN_ILK_YIL}-01-01",
            "end_date": dun.isoformat(),
        }
    )
    veri = json.loads(_getir(f"{DEBI}?{sorgu}", "GloFAS geçmişi"))
    try:
        gunler, debi = veri["daily"]["time"], veri["daily"]["river_discharge"]
        dolu = [k for k, q in enumerate(debi) if q is not None]
        if len(gunler) != len(debi) or not dolu:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise SenaryoHatasi("GloFAS'ta bu yer için günlük debi yok") from None
    return {"ilk": gunler[dolu[0]], "debi_m3s": debi[dolu[0] : dolu[-1] + 1], "hucre": hucre}


def yillik_enbuyuk(veri: dict) -> dict:
    """Günlük debilerden yılın en büyüğü. 330 günden az verisi olan yıl alınmaz, taşkını eksik gün gizleyebilir."""
    yillar = {}
    try:
        for gun, q in zip(veri["daily"]["time"], veri["daily"]["river_discharge"], strict=True):
            if q is not None:
                yillar.setdefault(int(gun[:4]), []).append(q)
    except (KeyError, TypeError, ValueError):
        raise SenaryoHatasi("GloFAS beklenen biçimde yanıt vermedi") from None
    dolu = {y: max(q) for y, q in sorted(yillar.items()) if len(q) >= 330 and max(q) > 0}
    if len(dolu) < 10:
        raise SenaryoHatasi("GloFAS'ta bu yer için en az 10 yıllık debi yok")
    return {"yillar": list(dolu), "yillik_m3s": list(dolu.values())}


def hava_tahmini(enlem: float, boylam: float) -> dict:
    """Son 7 gün ve gelecek 16 gün: günlük yağış (mm), sıcaklık. Open-Meteo üzerinden üç merkez.

    Avrupa (ECMWF), ABD (GFS) ve Alman (ICON) modelleri birlikte istenir; ortalaması tahmin, en azı ve
    en çoğu belirsizliktir. Çok modelli istek kabul edilmezse tek "en iyi" model alınır."""
    sorgu = {
        "latitude": round(enlem, 3),
        "longitude": round(boylam, 3),
        "daily": "precipitation_sum,temperature_2m_mean,precipitation_probability_max",
        "past_days": 7,
        "forecast_days": 16,
        "timezone": "Europe/Istanbul",
    }
    for modeller in ({"models": ",".join(MODELLER)}, {}):
        adres = f"{HAVA}?{urllib.parse.urlencode(sorgu | modeller)}"
        try:
            return hava_coz(json.loads(_getir(adres, "Hava tahmini")))
        except SenaryoHatasi as hata:
            if (
                not modeller
                or "sınırı" in str(hata)
                or "ulaşılamadı" in str(hata)
                and "(400)" not in str(hata)
            ):
                raise
    raise AssertionError


def hava_coz(veri: dict) -> dict:
    """Tek modelli yanıtta anahtar "precipitation_sum", çok modellide sonuna model adı eklenir."""
    try:
        g = veri["daily"]
        n = len(g["time"])

        def diziler(ad):
            d = [v for a, v in g.items() if a.startswith(ad)]
            if any(len(v) != n for v in d):
                raise ValueError
            # günlerin değerleri; modelin ulaşamadığı günler atlanır
            return [[v[i] for v in d if v[i] is not None] for i in range(n)], len(d)

        yagis, adet = diziler("precipitation_sum")
        sicaklik, sicaklik_adet = diziler("temperature_2m_mean")
        olasilik, _ = diziler("precipitation_probability_max")
        if not adet or not sicaklik_adet:
            raise ValueError
        return {
            "tarih": list(g["time"]),
            "yagis_mm": [round(sum(x) / len(x), 2) if x else None for x in yagis],
            "yagis_az_mm": [min(x) if len(x) > 1 else None for x in yagis],
            "yagis_cok_mm": [max(x) if len(x) > 1 else None for x in yagis],
            "sicaklik": [round(sum(x) / len(x), 1) if x else None for x in sicaklik],
            "olasilik": [max(x) if x else None for x in olasilik],
            "model_sayisi": adet,
            "kot_m": float(veri.get("elevation", 0)),
        }
    except (KeyError, TypeError, ValueError, AttributeError):
        raise SenaryoHatasi("Hava tahmini beklenen biçimde gelmedi") from None


SAATLIK_GECMIS_GUN, SAATLIK_ILERI_GUN = 7, 8  # bugün ileriye sayılır


def hava_saatlik(enlem: float, boylam: float) -> dict:
    """Son 7 gün, bugün ve gelecek 7 gün: saatlik yağış (mm) ve sıcaklık, üç modelin ortalaması."""
    sorgu = {
        "latitude": round(enlem, 3),
        "longitude": round(boylam, 3),
        "hourly": "precipitation,temperature_2m",
        "past_days": SAATLIK_GECMIS_GUN,
        "forecast_days": SAATLIK_ILERI_GUN,
        "timezone": "Europe/Istanbul",
        "models": ",".join(MODELLER),
    }
    adres = f"{HAVA}?{urllib.parse.urlencode(sorgu)}"
    return saatlik_coz(json.loads(_getir(adres, "Saatlik hava tahmini")))


def saatlik_coz(veri: dict) -> dict:
    try:
        g = veri["hourly"]
        n = len(g["time"])

        def ortalama(ad):
            d = [v for a, v in g.items() if a.startswith(ad)]
            if not d or any(len(v) != n for v in d):
                raise ValueError
            saatler = [[v[i] for v in d if v[i] is not None] for i in range(n)]
            return [round(sum(x) / len(x), 2) if x else None for x in saatler]

        yagis, sicaklik = ortalama("precipitation"), ortalama("temperature_2m")
        # Uzak günlerde modeller biter; son bilinen saatten sonrası atılır
        while n and yagis[n - 1] is None:
            n -= 1
        n -= n % 24
        if not n:
            raise ValueError
        return {
            "zaman": [z[:16] for z in g["time"][:n]],
            "yagis_mm": yagis[:n],
            "sicaklik": sicaklik[:n],
        }
    except (KeyError, TypeError, ValueError, AttributeError):
        raise SenaryoHatasi("Saatlik hava tahmini beklenen biçimde gelmedi") from None


def nehir_tahmini(
    enlem: float, boylam: float, beklenen_m3s: float | None = None, hucre: dict | None = None
) -> dict:
    """GloFAS'ın 30 günlük akarsu tahmini, aynı hücrenin 10 yıllık mevsim normaline oran olarak.

    Hücre 5 km olduğu için debinin kendisi değil, normale oranı kullanılır."""
    if (
        hucre
    ):  # daha önce seçilmiş hücre: aylık normal, günlük oynaklık ve tahmin aynı akarsudan gelir
        model = model_debisi(hucre["enlem"], hucre["boylam"])
    else:
        model = model_debisi(enlem, boylam, beklenen_m3s)
    sorgu = urllib.parse.urlencode(
        {
            "latitude": round(model["hucre"]["enlem"], 4),
            "longitude": round(model["hucre"]["boylam"], 4),
            "daily": "river_discharge_median,river_discharge_p25,river_discharge_p75",
            "past_days": 7,
            "forecast_days": 30,
        }
    )
    r = nehir_coz(json.loads(_getir(f"{DEBI}?{sorgu}", "GloFAS akış")), model["debi_m3s"])
    return r | {"hucre": model["hucre"], "gunluk_degisim": model.get("gunluk_degisim")}


def nehir_coz(veri: dict, normal_m3s: list[float]) -> dict:
    yil = ay_serisi(normal_m3s)
    sonuc = {"tarih": [], "oran": [], "oran_az": [], "oran_cok": []}
    try:
        g = veri["daily"]
        for gun, *q in zip(
            g["time"],
            g["river_discharge_median"],
            g["river_discharge_p25"],
            g["river_discharge_p75"],
            strict=True,
        ):
            n = float(yil[min(364, date.fromisoformat(gun).timetuple().tm_yday - 1)])
            if None in q or n < 0.02:
                continue
            o, az, cok = (min(EN_COK_ORAN, x / n) for x in q)
            sonuc["tarih"].append(gun)
            for ad, x in (("oran", o), ("oran_az", min(az, o)), ("oran_cok", max(cok, o))):
                sonuc[ad].append(round(x, 4))
    except (KeyError, TypeError, ValueError):
        raise SenaryoHatasi("GloFAS beklenen biçimde yanıt vermedi") from None
    if not sonuc["tarih"]:
        raise SenaryoHatasi("GloFAS'ta bu yer için akarsu tahmini yok")
    return sonuc


def barajlar(yalniz_kayitli: bool = False) -> dict | None:
    """Türkiye'deki barajlar ve HES'ler.

    Kurulum dosyasında hazır gelir (paket/baraj_listesi.py). Kaynak koddan çalışırken hazır liste
    yoksa OpenStreetMap'ten bir kez iner ve saklanır.
    """
    hazir = files("hesplan.uygulama") / "web" / "barajlar.json"
    dosya = depo.ana_klasor() / "harita-onbellek" / "barajlar.json"
    for kayit in (hazir, dosya):
        if kayit.is_file():
            return json.loads(kayit.read_text(encoding="utf-8"))
    if yalniz_kayitli:
        return None
    sorgu = (
        '[out:json][timeout:120];area["ISO3166-1"="TR"][admin_level=2]->.t;('
        'nwr["waterway"="dam"]["name"](area.t);'
        'nwr["power"="plant"]["plant:source"="hydro"](area.t);'
        ");out tags center;"
    )
    govde = urllib.parse.urlencode({"data": sorgu}).encode()
    sonuc = barajlar_coz(json.loads(_getir(HAT, "OpenStreetMap baraj", govde, 150)))
    dosya.parent.mkdir(parents=True, exist_ok=True)
    dosya.write_text(json.dumps(sonuc, ensure_ascii=False), encoding="utf-8")
    return sonuc


def barajlar_coz(veri: dict) -> dict:
    """[ad, enlem, boylam, tür, MW, yükseklik m]; tür: "baraj" veya "hes"."""
    liste = []
    for x in veri.get("elements", []):
        t, m = x.get("tags", {}), x.get("center", x)
        if "lat" not in m:
            continue
        hes = t.get("power") == "plant"
        guc, yuk = t.get("plant:output:electricity", ""), t.get("height", "")
        liste.append(
            [
                t.get("name"),
                round(m["lat"], 5),
                round(m["lon"], 5),
                "hes" if hes else "baraj",
                _olcu(guc, {"GW": 1000, "MW": 1, "KW": 0.001}) if hes else None,
                _olcu(yuk, {"M": 1, "": 1}),
            ]
        )
    if not liste:
        raise SenaryoHatasi("OpenStreetMap'ten baraj listesi boş geldi")
    return {
        "barajlar": sorted(liste, key=lambda x: (x[0] or "", x[1])),
        "tarih": datetime.now(UTC).date().isoformat(),
    }


def _olcu(metin: str, birimler: dict[str, float]) -> float | None:
    e = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*([A-Za-z]*)\s*", metin)
    if not e or e[2].upper() not in birimler:
        return None
    return round(float(e[1].replace(",", ".")) * birimler[e[2].upper()], 3)


def yakin_hat(enlem: float, boylam: float, guc_mw: float) -> dict:
    """En yakın iletim hatları (OpenStreetMap) ve o hatta bağlanmanın tam güçteki kaybı."""
    for yaricap in (15_000, 50_000):
        sorgu = (
            f'[out:json][timeout:30];way["power"~"^(line|minor_line)$"]["voltage"]'
            f"(around:{yaricap},{enlem:.4f},{boylam:.4f});out tags geom;"
        )
        govde = urllib.parse.urlencode({"data": sorgu}).encode()
        veri = json.loads(_getir(HAT, "OpenStreetMap", govde))
        hatlar = hat_coz(veri, enlem, boylam, guc_mw)
        if hatlar:
            return {"hatlar": hatlar, "yaricap_km": yaricap / 1000}
    return {"hatlar": [], "yaricap_km": 50}


def hat_coz(veri: dict, enlem: float, boylam: float, guc_mw: float) -> list[dict]:
    """Her gerilim için en yakın nokta; önerilen, kaybı %5'in altında kalan en yakın hattır."""
    en_yakin = {}
    for yol in veri.get("elements", []):
        gerilimler = [
            int(g) / 1000
            for g in yol.get("tags", {}).get("voltage", "").split(";")
            if g.strip().isdigit()
        ]
        if not gerilimler or not yol.get("geometry"):
            continue
        uzaklik, nokta = _yola_uzaklik(yol["geometry"], enlem, boylam)
        for kv in set(gerilimler):
            if kv >= 30 and (kv not in en_yakin or uzaklik < en_yakin[kv]["uzaklik_km"]):
                en_yakin[kv] = {
                    "kv": kv,
                    "uzaklik_km": uzaklik,
                    "enlem": nokta[0],
                    "boylam": nokta[1],
                }
    hatlar = sorted(en_yakin.values(), key=lambda h: h["uzaklik_km"])
    for h in hatlar:
        h["kayip_orani"] = hat_kaybi(guc_mw, h["uzaklik_km"], h["kv"])
    uygun = next((h for h in hatlar if h["kayip_orani"] <= 0.05), None)
    for h in hatlar:
        h["onerilen"] = h is uygun
    return hatlar


def _yola_uzaklik(geometri: list[dict], enlem: float, boylam: float):
    """Kırık çizgiye en kısa uzaklık (km) ve en yakın nokta; küçük alanda düzlem kabulüyle."""
    kx = math.radians(1) * YARICAP_KM * math.cos(math.radians(enlem))
    ky = math.radians(1) * YARICAP_KM
    p = [((g["lon"] - boylam) * kx, (g["lat"] - enlem) * ky) for g in geometri]
    en_iyi = (math.hypot(*p[0]), p[0])
    for (x0, y0), (x1, y1) in pairwise(p):
        dx, dy = x1 - x0, y1 - y0
        boy = dx * dx + dy * dy
        t = max(0.0, min(1.0, -(x0 * dx + y0 * dy) / boy)) if boy else 0.0
        n = (x0 + t * dx, y0 + t * dy)
        en_iyi = min(en_iyi, (math.hypot(*n), n))
    uzaklik, (x, y) = en_iyi
    return uzaklik, (enlem + y / ky, boylam + x / kx)
