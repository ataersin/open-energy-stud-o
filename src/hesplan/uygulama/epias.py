"""EPİAŞ Şeffaflık Platformu'ndan GÖP, GİP ve dengeleme piyasası verisi.

Kullanıcının kendi ücretsiz hesabıyla çalışır. Şifre yalnız EPİAŞ'ın giriş adresine gider; diske ancak
kullanıcı isterse ve Windows'un kullanıcıya özel şifrelemesiyle yazılır. Gelen fiyatlar bu bilgisayardaki
klasörde saklanır, depoya girmez. Adresler ve kabuller: docs/kararlar/0017-epias-ve-arayuz.md
"""

import calendar
import json
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

from hesplan.denetim import SenaryoHatasi
from hesplan.fiyat import AZAMI_FIYAT_TL_MWH, TR
from hesplan.uygulama import depo, ulke_hava

GIRIS = "https://giris.epias.com.tr/cas/v1/tickets"
TABAN = "https://seffaflik.epias.com.tr/electricity-service/v1/"
BILET_SAAT = 1.5  # giriş bileti iki saat geçerli; dolmadan yenilenir
KESIN_GUN = 7  # bundan eski ve tam günler yeniden istenmez
SAKLA_GUN = 1200
# ad: (adres, değerin yanıttaki olası adları)
SERILER = {
    "ptf": ("markets/dam/data/mcp", ("price", "mcp")),
    "gip": ("markets/idm/data/weighted-average-price", ("wap",)),
    "smf": ("markets/bpm/data/system-marginal-price", ("systemMarginalPrice", "smp")),
    "gop_mwh": ("markets/dam/data/clearing-quantity", ("matchedBids", "matchedOffers")),
    "gip_tl": ("markets/idm/data/trade-value", ("tradeValue", "volume")),
    "yuk": ("consumption/data/load-estimation-plan", ("lep", "loadEstimationPlan")),
    "ruzgar": (
        "renewables/data/res-generation-and-forecast",
        ("forecast", "forecastValue", "expectedGeneration", "windForecast"),
    ),
}
ON_PTF = ("markets/dam/data/interim-mcp", ("price", "interimMcp", "marketTradePrice", "mcp"))
SAAT_ALANLARI = {"hour", "time", "period", "id"}

_kilit = threading.Lock()
_oturum: dict = {}


def _iste(adres: str, veri: bytes, basliklar: dict) -> str:
    istek = urllib.request.Request(
        adres, veri, {"User-Agent": "HES-Planlayici/1.0", **basliklar}, method="POST"
    )
    try:
        with urllib.request.urlopen(istek, timeout=40) as yanit:
            return yanit.read().decode("utf-8")
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, TimeoutError, ConnectionError) as hata:
        raise SenaryoHatasi(
            "EPİAŞ'a ulaşılamadı. İnternet bağlantısını denetleyip yeniden deneyin "
            f"({getattr(hata, 'reason', hata)})"
        ) from None


def giris(kullanici: str, sifre: str, hatirla: bool = False) -> dict:
    kullanici = (kullanici or "").strip()
    if not kullanici or not sifre:
        raise SenaryoHatasi("EPİAŞ kullanıcı adınızı (e-posta) ve şifrenizi yazın")
    bilet = _bilet_al(kullanici, sifre)
    with _kilit:
        _oturum.update(kullanici=kullanici, sifre=sifre, bilet=bilet, zaman=datetime.now())
    if hatirla:
        _sakla(kullanici, sifre)
    return durum()


def _bilet_al(kullanici: str, sifre: str) -> str:
    govde = urllib.parse.urlencode({"username": kullanici, "password": sifre}).encode()
    basliklar = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "text/plain"}
    try:
        yanit = _iste(GIRIS, govde, basliklar).strip()
    except urllib.error.HTTPError as hata:
        if hata.code in (400, 401, 403):
            raise SenaryoHatasi(
                "EPİAŞ girişi kabul etmedi. E-posta ve şifreyi denetleyin"
            ) from None
        raise SenaryoHatasi(f"EPİAŞ giriş sayfası yanıt vermedi ({hata.code})") from None
    if not yanit.startswith("TGT-"):
        raise SenaryoHatasi("EPİAŞ giriş yanıtı tanınmadı")
    return yanit


def cikis() -> dict:
    with _kilit:
        _oturum.clear()
    _sifre_dosyasi().unlink(missing_ok=True)
    return durum()


def durum() -> dict:
    if not _oturum and (kayit := _oku_sifre()):
        with _kilit:
            _oturum.update(kullanici=kayit[0], sifre=kayit[1])
    return {
        "giris": bool(_oturum),
        "kullanici": _oturum.get("kullanici"),
        "hatirlanabilir": sys.platform == "win32",
    }


def _bilet(yenile: bool = False) -> str:
    durum()
    if not _oturum:
        raise SenaryoHatasi("Önce EPİAŞ hesabınızla giriş yapın")
    with _kilit:
        zaman = _oturum.get("zaman")
        eski = zaman is None or datetime.now() - zaman > timedelta(hours=BILET_SAAT)
        if yenile or eski:
            _oturum["bilet"] = _bilet_al(_oturum["kullanici"], _oturum["sifre"])
            _oturum["zaman"] = datetime.now()
        return _oturum["bilet"]


def _veri_iste(yol: str, govde: dict) -> list[dict]:
    veri = json.dumps(govde).encode()
    for deneme in (0, 1):
        basliklar = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "TGT": _bilet(yenile=deneme > 0),
        }
        try:
            return _satirlar(json.loads(_iste(TABAN + yol, veri, basliklar)))
        except urllib.error.HTTPError as hata:
            if hata.code in (401, 403) and not deneme:
                continue  # bilet erken dolmuş olabilir
            if hata.code == 429:
                raise SenaryoHatasi("EPİAŞ istek sınırı doldu, biraz sonra deneyin") from None
            raise SenaryoHatasi(f"EPİAŞ bu veriyi vermedi ({hata.code})") from None
        except json.JSONDecodeError:
            raise SenaryoHatasi("EPİAŞ yanıtı okunamadı") from None
    raise AssertionError


def _satirlar(yanit) -> list[dict]:
    """Yanıtın içindeki, tarihli satırlardan oluşan ilk liste."""
    if isinstance(yanit, list):
        return [x for x in yanit if isinstance(x, dict) and "date" in x]
    if isinstance(yanit, dict):
        for x in [yanit.get("items"), *yanit.values()]:
            if isinstance(x, list | dict) and (satirlar := _satirlar(x)):
                return satirlar
    return []


def _deger(satir: dict, adlar: tuple[str, ...]) -> float | None:
    for ad in adlar:
        if isinstance(satir.get(ad), int | float):
            return float(satir[ad])
    if any(ad in satir for ad in adlar):
        return None
    sayilar = [
        v
        for k, v in satir.items()
        if isinstance(v, int | float)
        and not isinstance(v, bool)
        and k not in SAAT_ALANLARI
        and not k.lower().endswith(("usd", "eur"))
    ]
    if len(sayilar) != 1:
        raise SenaryoHatasi("EPİAŞ yanıtındaki değer alanı tanınmadı")
    return float(sayilar[0])


def gunlere_ayir(satirlar: list[dict], adlar: tuple[str, ...]) -> dict[str, list]:
    """{"2026-01-31": [24 değer]}; gelmeyen saat None kalır."""
    gunler: dict[str, list] = {}
    for s in satirlar:
        try:
            t = datetime.fromisoformat(str(s["date"]))
        except ValueError:
            raise SenaryoHatasi("EPİAŞ yanıtındaki tarih okunamadı") from None
        t = t.astimezone(TR) if t.tzinfo else t
        if (v := _deger(s, adlar)) is not None:
            gunler.setdefault(t.date().isoformat(), [None] * 24)[t.hour] = v
    return gunler


def _zaman(g: date) -> str:
    return f"{g}T00:00:00+03:00"


def _aylar(ilk: date, son: date):
    while ilk <= son:
        ay_sonu = ilk.replace(day=calendar.monthrange(ilk.year, ilk.month)[1])
        yield ilk, min(son, ay_sonu)
        ilk = ay_sonu + timedelta(days=1)


def _eksik_aralik(kayit: dict, ilk: date, son: date, bugun: date) -> tuple[date, date] | None:
    """Saklanan günler atlanınca istenmesi gereken aralık."""
    gunler = [ilk + timedelta(days=i) for i in range((son - ilk).days + 1)]
    kesin = bugun - timedelta(days=KESIN_GUN)
    eksik = [g for g in gunler if g > kesin or None in kayit.get(g.isoformat(), [None])]
    return (eksik[0], eksik[-1]) if eksik else None


def cek(ad: str, gun: int, bugun: date | None = None) -> dict:
    """Bir serinin son `gun` gününü günceller. PTF'de yarının fiyatı açıklandıysa o da alınır."""
    if ad not in SERILER or not 1 <= gun <= SAKLA_GUN:
        raise SenaryoHatasi("Bilinmeyen EPİAŞ verisi")
    bugun = bugun or datetime.now(TR).date()
    yol, adlar = SERILER[ad]
    veri = _oku()
    kayit = veri.setdefault(ad, {})
    aralik = _eksik_aralik(kayit, bugun - timedelta(days=gun - 1), bugun, bugun)
    yeni: dict[str, list] = {}
    for ilk, son in _aylar(*aralik) if aralik else ():
        govde = {"startDate": _zaman(ilk), "endDate": _zaman(son)}
        yeni |= gunlere_ayir(_veri_iste(yol, govde), adlar)
    on = {}
    if ad in ("ptf", "yuk", "ruzgar"):  # yarının verisi günün belli saatinden sonra açıklanır
        yarin = bugun + timedelta(days=1)
        govde = {"startDate": _zaman(yarin), "endDate": _zaman(yarin)}
        yeni |= _varsa(yol, govde, adlar, yarin)
        if ad == "ptf" and yarin.isoformat() not in yeni:
            on = _varsa(ON_PTF[0], {"startDate": _zaman(yarin)}, ON_PTF[1], yarin)
    with _kilit:
        veri = _oku()  # başka istek araya girdiyse onun yazdığı kaybolmasın
        eski = veri.setdefault(ad, {})
        # Boş gelen saat, daha önce alınmış değeri silmez
        kayit = eski | {
            g: [e if y is None else y for y, e in zip(v, eski.get(g, [None] * len(v)), strict=True)]
            for g, v in yeni.items()
        }
        en_eski = (bugun - timedelta(days=SAKLA_GUN)).isoformat()
        veri[ad] = {g: v for g, v in sorted(kayit.items()) if g >= en_eski}
        if ad == "ptf":
            veri["on_ptf"] = on
        simdi = datetime.now(TR).isoformat(timespec="minutes")
        veri.setdefault("denendi", {})[ad] = simdi
        if any(x is not None for v in yeni.values() for x in v):
            veri.setdefault("alindi", {})[ad] = simdi
        _yaz(veri)
    return {"gun": len(yeni)}


def _varsa(yol: str, govde: dict, adlar: tuple[str, ...], gun: date) -> dict:
    try:
        gelen = gunlere_ayir(_veri_iste(yol, govde), adlar).get(gun.isoformat())
    except SenaryoHatasi:  # henüz açıklanmamış gün için hata dönebilir
        return {}
    return {gun.isoformat(): gelen} if gelen and None not in gelen else {}


def goster(gun: int, bugun: date | None = None) -> dict:
    """Ekrandaki dönem: saatlik seriler (yoksa None) ve bugün ile yarının durumu."""
    bugun = bugun or datetime.now(TR).date()
    veri = _oku()
    gunler = [(bugun - timedelta(days=gun - 1 - i)).isoformat() for i in range(gun)]
    seriler = {
        ad: [x for g in gunler for x in veri.get(ad, {}).get(g, [None] * 24)]
        for ad in SERILER
        if ad != "gip_tl"
    }
    hacim = [x for g in gunler for x in veri.get("gip_tl", {}).get(g, [None] * 24)]
    # EPİAŞ GİP'in işlem hacmini TL verir; ortalama fiyata bölününce miktar bulunur
    seriler["gip_mwh"] = [
        h / f if h is not None and f else None for h, f in zip(hacim, seriler["gip"], strict=True)
    ]

    def zaman(
        tur: str, ad: str
    ) -> str | None:  # GİP miktarı iki seriden bulunur: eskisi geçerlidir
        z = [veri.get(tur, {}).get(k) for k in (("gip", "gip_tl") if ad == "gip_mwh" else (ad,))]
        return None if None in z else min(z)

    kalite = {
        ad: {
            "alindi": zaman("alindi", ad),
            "denendi": zaman("denendi", ad),
            "eksik": sum(x is None for x in seri),
            # Azami fiyatın üstü veya eksi değer büyük olasılıkla birim ya da kaynak hatasıdır
            "supheli": sum(
                x is not None and (x < 0 or (ad == "ptf" and x > AZAMI_FIYAT_TL_MWH)) for x in seri
            ),
        }
        for ad, seri in seriler.items()
    }
    yarin = (bugun + timedelta(days=1)).isoformat()
    ptf = veri.get("ptf", {})
    kesin, on = ptf.get(yarin), veri.get("on_ptf", {}).get(yarin)

    def gun_verisi(g: date) -> dict:
        ad = g.isoformat()
        return {"gun": ad, "fiyat": ptf.get(ad), "gip": veri.get("gip", {}).get(ad)}

    return {
        "gunler": gunler,
        "seriler": seriler,
        "kalite": kalite,
        "dun": gun_verisi(bugun - timedelta(days=1)),
        "bugun": gun_verisi(bugun),
        "yarin": {
            "gun": yarin,
            "fiyat": kesin or on,
            "durum": "kesin" if kesin else "on" if on else None,
        },
    }


def ptf_gecmisi(bugun: date | None = None) -> dict:
    """Tahminin kullandığı kesintisiz geçmiş; varsa yarının açıklanan fiyatı da içindedir."""
    bugun = bugun or datetime.now(TR).date()
    veri = _oku()
    yarin = (bugun + timedelta(days=1)).isoformat()
    ptf = {g: v for g, v in veri.get("on_ptf", {}).items() if g == yarin} | veri.get("ptf", {})
    dizi = _kesintisiz({g: v for g, v in ptf.items() if None not in v})
    if not dizi:
        raise SenaryoHatasi("EPİAŞ'tan alınmış PTF yok")
    sonuc = {
        "ilk_gun": f"{min(dizi)}T00:00+03:00",
        "fiyat_tl_mwh": [x for g in sorted(dizi) for x in dizi[g]],
        "kaynak": "epias",
    }
    if yarin in dizi and yarin not in veri.get("ptf", {}):
        sonuc["on_gun"] = yarin  # ilk fiyat: itiraz süresi bitene kadar değişebilir
    if saatlik := _ek_veriler(veri, max(dizi), bugun):
        sonuc["saatlik"] = saatlik
    return sonuc


def _ek_veriler(veri: dict, son_fiyat: str, bugun: date) -> dict:
    """Yük ve rüzgâr EPİAŞ'tan, güneş (ve EPİAŞ'ta yarını yoksa rüzgâr) hava tahmininden gelir."""
    hava = ulke_hava.oku()
    diziler = {ad: _kesintisiz(_dolu(veri.get(ad, {}))) for ad in ("yuk", "ruzgar")}
    if not diziler["ruzgar"] or max(diziler["ruzgar"]) <= son_fiyat:
        diziler["ruzgar"] = _kesintisiz(hava.get("ruzgar", {})) or diziler["ruzgar"]
    diziler["gunes"] = _kesintisiz(hava.get("gunes", {}))
    sonuc, ilk_tahmin = {}, date.fromisoformat(son_fiyat) + timedelta(days=1)
    # Düz seri, fiyatın bittiği günün ertesinde (en çok yarın) biter. Sonrası daha uzak tahmindir ve ayrı tutulur ki
    # denemede yarınki kadar iyi sanılmasın. Fiyat birkaç gün geride kaldıysa da eski denemeler böylece kopya görmez
    son = min(bugun + timedelta(days=1), ilk_tahmin).isoformat()
    for ad, hepsi in diziler.items():
        if d := {g: v for g, v in hepsi.items() if g <= son}:
            erken = ad != "yuk" and ulke_hava.ileri_gunler(d, ad, hava, ilk_tahmin, bugun)
            sonuc[ad] = {
                "ilk_gun": f"{min(d)}T00:00+03:00",
                "degerler": [x for g in sorted(d) for x in d[g]],
            } | ({"erken": erken} if erken else {})
    return sonuc


def _dolu(gunler: dict[str, list]) -> dict[str, list]:
    return {g: v for g, v in gunler.items() if None not in v}


def _kesintisiz(gunler: dict[str, list]) -> dict[str, list]:
    """Son günden geriye, ilk boşluğa kadar olan günler."""
    if not gunler:
        return {}
    g, sonuc = date.fromisoformat(max(gunler)), {}
    while g.isoformat() in gunler:
        sonuc[g.isoformat()] = gunler[g.isoformat()]
        g -= timedelta(days=1)
    return sonuc


# ---- Bu bilgisayardaki dosyalar ----
def _dosya():
    return depo.ana_klasor() / "epias" / "veri.json"


def _oku() -> dict:
    try:
        return json.loads(_dosya().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _yaz(veri: dict) -> None:
    yol = _dosya()
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_suffix(".yeni")
    gecici.write_text(json.dumps(veri), encoding="utf-8")
    gecici.replace(yol)


def _sifre_dosyasi():
    return depo.ana_klasor() / "epias" / "giris.bin"


def _sakla(kullanici: str, sifre: str) -> None:
    if sys.platform != "win32":
        raise SenaryoHatasi("Şifre yalnız Windows'ta güvenle saklanabilir; giriş bu kez geçerli")
    yol = _sifre_dosyasi()
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_bytes(_koru(json.dumps([kullanici, sifre]).encode()))


def _oku_sifre() -> list[str] | None:
    if sys.platform != "win32":
        return None
    try:
        kayit = json.loads(_koru(_sifre_dosyasi().read_bytes(), coz=True))
    except (OSError, ValueError):  # dosya yok, bozuk veya başka kullanıcıya ait
        return None
    return kayit


def _koru(veri: bytes, coz: bool = False) -> bytes:
    """Windows DPAPI: şifrelenen veriyi yalnız aynı Windows kullanıcısı açabilir."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("boy", wintypes.DWORD), ("veri", ctypes.POINTER(ctypes.c_char))]

    girdi = Blob(len(veri), ctypes.cast(ctypes.c_char_p(veri), ctypes.POINTER(ctypes.c_char)))
    cikti = Blob()
    kripto = ctypes.WinDLL("crypt32", use_last_error=True)
    islev = kripto.CryptUnprotectData if coz else kripto.CryptProtectData
    if not islev(ctypes.byref(girdi), None, None, None, None, 0, ctypes.byref(cikti)):
        raise OSError(ctypes.get_last_error(), "Windows şifrelemesi çalışmadı")
    try:
        return ctypes.string_at(cikti.veri, cikti.boy)
    finally:
        cekirdek = ctypes.WinDLL("kernel32")
        cekirdek.LocalFree.argtypes = [ctypes.c_void_p]
        cekirdek.LocalFree(ctypes.cast(cikti.veri, ctypes.c_void_p))
