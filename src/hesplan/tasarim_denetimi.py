"""Yeni santralin parçaları birbirini tutuyor mu? Boru, yük atma, taşkın ve gövde tek listede.

Her satır, ilgili ekranın kendi hesabından gelir; burada yeni bir fizik kuralı yoktur.
Kurallar: docs/kararlar/0067-tasarim-denetimi.md
"""

import copy
import math

from hesplan import govde, taskin
from hesplan.denetim import SenaryoHatasi
from hesplan.dinamik import dinamik
from hesplan.fizibilite import EN_COK_HIZ_M_S, EN_COK_KAYIP, _oku
from hesplan.makine import boru_kaybi_m

IZIN_HIZ, IZIN_BASINC = 0.5, 0.3  # Santral dinamiği ekranının başlangıç sınırları
VOLAN_KATI = 1.5  # volanla artırılabilecek atalet
CAP_ADIMI, CAP_KATI = 1.05, 1.5  # boru bu adımlarla, önerinin en çok bu katına kadar genişletilir
SAVAK_PAYI = 0.8  # savağın net genişliği / tepe uzunluğu; kalanı orta ayak ve yanlar
KAPAK_ORANI, KAPAK_ALT_M, KAPAK_UST_M = 0.6, 2.0, 15.0  # kapak yüksekliği / gövde yüksekliği
KAPAK_ENI_M, EN_GENIS_KAPAK_M, EN_COK_KAPAK = 12.0, 15.0, 50
EN_GENIS_SAVAK_M = 2000.0  # taşkın hesabının kabul ettiği en geniş savak


def _boru(g):
    o = _oku(g)
    if not o["cap"] or not o["boy"]:
        return None
    bir = o["debi"] / o["adet"]
    kayip = boru_kaybi_m(bir, o["cap"], o["boy"], o["puruz"], o["yerel_k"], o["sicaklik"])
    return 4 * bir / math.pi / o["cap"] ** 2, kayip / o["brut"]


def _govde(g, yukselme):
    # Gövde hesabı en çok 30 m yükselmeyi inceler; daha çoğu zaten taşkın satırında uygunsuzdur
    a = g["govde"] if yukselme is None else g["govde"] | {"taskin_yukselme_m": min(30.0, yukselme)}
    return govde.hesapla(
        a | {"tepe_payi_m": g["taskin"]["tepe_payi_m"]} | _kesit(g["hesap"]["baraj"])
    )


def _kesit(b):
    alanlar = ("tip", "yukseklik_m", "taban_orani", "memba_egimi", "mansap_egimi")
    return {k: b.get(k) for k in alanlar}


def _yuzde(x):
    return f"%{100 * x:.0f}"


def _m(x, basamak=1):
    return f"{x:.{basamak}f}".replace(".", ",")


def _satir(ekran, ad, deger, sinir, tamam, neden=""):
    return {
        "ekran": ekran,
        "ad": ad,
        "deger": deger,
        "sinir": sinir,
        "tamam": tamam,
        "neden": "" if tamam else neden,
    }


def denetle(g: dict) -> dict:
    """g: {"hesap": yıllık hesabın girdisi, "dinamik": .., "taskin": .., "govde": ..}, hepsi ekranlardaki
    gibi. Hesaplanamayan satırın `tamam` değeri None'dır."""
    h, satirlar = g["hesap"], []
    boru = _boru(h)
    if boru:
        hiz, kayip = boru
        satirlar += [
            _satir(
                "suyolu",
                "Borudaki su hızı",
                f"{_m(hiz)} m/s",
                f"en çok {EN_COK_HIZ_M_S:g} m/s",
                hiz <= EN_COK_HIZ_M_S + 1e-9,
                "Çapı büyütün.",
            ),
            _satir(
                "suyolu",
                "Boruda kaybolan düşü",
                _yuzde(kayip),
                f"en çok {_yuzde(EN_COK_KAYIP)}",
                kayip <= EN_COK_KAYIP + 1e-9,
                "Çapı büyütün.",
            ),
        ]
        satirlar += _yuk_atma(h, g.get("dinamik") or {})
    else:
        satirlar.append(_satir("suyolu", "Boru", "yazılmadı", "", None, "Çap ve boyu yazın."))
    try:
        t = taskin.deneme(g["taskin"])
    except SenaryoHatasi as e:
        return {"satirlar": [*satirlar, _satir("taskin", "Taşkın", "-", "", None, str(e))]}
    yil, s = f"{g['taskin']['tekerrur']:,.0f}".replace(",", "."), t["secili"]
    r = _govde(g, s["yukselme_m"])
    genislik, tepe_boyu = g["taskin"]["savak_genisligi_m"], h["baraj"]["tepe_boyu_m"]
    satirlar += [
        _satir(
            "taskin",
            f"{yil} yıllık taşkında baraj tepesine kalan",
            f"{_m(s['kalan_m'])} m",
            f"en az {_m(r['hava_payi_m'])} m",
            s["kalan_m"] >= r["hava_payi_m"] - 0.05,
            "Savağı genişletin, kapaklı yapın veya tepeyi yükseltin."
            if s["genislik_m"]
            else "2 km genişlikte savak da yetmiyor. Tepeyi yükseltin veya taşkın girdisini denetleyin.",
        ),
        _satir(
            "taskin",
            "Savak genişliği",
            f"{_m(genislik)} m",
            f"en çok {_m(SAVAK_PAYI * tepe_boyu)} m",
            genislik <= SAVAK_PAYI * tepe_boyu + 1e-6,
            "Savak gövdeye sığmıyor. Kapaklı savak daha dar olur.",
        ),
        _satir(
            "govde",
            "Gövdenin kayma, devrilme ve deprem hesabı",
            "yeterli" if r["guvenli"] else "yetersiz",
            "bütün durumlarda yeterli",
            r["guvenli"],
            "Gövdeyi genişletin.",
        ),
    ]
    return {"satirlar": satirlar}


def _yuk_atma(h, ek):
    izin_h, izin_b = ek.get("izin_hiz") or IZIN_HIZ, ek.get("izin_basinc") or IZIN_BASINC
    try:
        r = dinamik(h | {"dinamik": ek | {"olay": "yuk_atma", "yuk": 1.0}})
    except SenaryoHatasi as e:
        return [_satir("dinamik", "Şebeke koparsa", "-", "", None, str(e))]
    neden = "Kapanma süresini ayarlayın, boruyu genişletin veya denge bacası ekleyin."
    return [
        _satir(
            "dinamik",
            f"Şebeke koparsa türbin {ad}",
            _yuzde(x),
            f"en çok {_yuzde(izin)}",
            x <= izin + 1e-6,
            neden,
        )
        for ad, x, izin in (
            ("hızının artışı", r["en_yuksek_hiz"] - 1, izin_h),
            ("önündeki basıncın artışı", r["basinc_artisi"], izin_b),
        )
    ]


def tuttur(g: dict) -> dict:
    """Uygunsuz parçaları değiştirir: yazılacak değerler ve değişikliklerin listesi.

    Düzeltilemeyen parça olduğu gibi kalır; sonucu `denetle` söyler."""
    g = copy.deepcopy(g)
    yaz, degisen = {"makine": {}, "dinamik": {}, "taskin": {}, "baraj": {}}, []
    if _boru(g["hesap"]):
        _yolu_tuttur(g, yaz, degisen)
    _govde_ve_savagi_tuttur(g, yaz, degisen)
    return yaz | {"degisen": degisen}


def _yolu_tuttur(g, yaz, degisen):
    h, ek = g["hesap"], {k: v for k, v in (g.get("dinamik") or {}).items() if k != "olay"}
    if all(s["tamam"] for s in _yuk_atma(h, ek)) and _yeter(h):
        return
    m, ilk = h["santral"]["makine"], h["santral"]["makine"]["boru_capi_m"]
    dogal, cap = None, ilk
    while cap <= ilk * CAP_KATI + 1e-9:
        m["boru_capi_m"] = cap
        r = dinamik(h | {"dinamik": ek | {"olay": "yuk_atma", "yuk": 1.0}})
        dogal = dogal or r["tm_s"]
        volan = r["gereken_tm_s"] and r["gereken_tm_s"] <= VOLAN_KATI * dogal
        if _yeter(h) and (r["uygun"] or volan):
            break
        cap = math.floor(cap * CAP_ADIMI * 10 + 1) / 10
    else:
        m["boru_capi_m"] = ilk
        return
    if cap != ilk:
        yaz["makine"]["boru_capi_m"] = cap
        degisen.append(f"Boru çapı {_m(ilk)} m yerine {_m(cap)} m")
    sure = r["uygun"][0] if r["uygun"] else r["en_kisa_basinc_s"]
    yaz["dinamik"]["kapanma_s"] = round(sure, 1)
    degisen.append(f"Türbin vanası {_m(sure)} saniyede kapanır")
    if not r["uygun"]:
        tm = math.ceil(r["gereken_tm_s"] * 10 + 1) / 10
        yaz["dinamik"]["tm_s"] = tm
        degisen.append(f"Volanla atalet süresi {_m(dogal)} saniyeden {_m(tm)} saniyeye çıkar")
    g["dinamik"] = ek | yaz["dinamik"]


def _yeter(h):
    hiz, kayip = _boru(h)
    return hiz <= EN_COK_HIZ_M_S + 1e-9 and kayip <= EN_COK_KAYIP + 1e-9


def _govde_ve_savagi_tuttur(g, yaz, degisen):
    t, b = g["taskin"], g["hesap"]["baraj"]
    hava = math.ceil(_govde(g, 0.0)["hava_payi_m"] * 10) / 10
    izin = t["tepe_payi_m"] - t["hava_payi_m"]  # suyun yükselebileceği pay korunur
    if t["hava_payi_m"] < hava:
        yaz["taskin"] |= {"hava_payi_m": hava, "tepe_payi_m": round(izin + hava, 1)}
        t |= yaz["taskin"]
        degisen.append(f"Baraj tepesi dolu gölden {_m(t['tepe_payi_m'])} m yukarıda")
    s = taskin.deneme(t)["secili"]
    if (
        s["kalan_m"] < t["hava_payi_m"] - 0.05
        or t["savak_genisligi_m"] > SAVAK_PAYI * b["tepe_boyu_m"]
    ):
        _savak(t, b, s, yaz, degisen)
        t |= yaz["taskin"]
    r = _govde(g, taskin.deneme(t)["secili"]["yukselme_m"])
    if r["guvenli"]:
        return
    if r["tip"] == "beton" and r["gereken_oran"]:
        yeni = {"taban_orani": r["gereken_oran"]}
        metin = f"Gövde tabanı {_m(r['gereken_oran'] * b['yukseklik_m'])} m"
    elif r["tip"] != "beton" and r["gereken"]["memba"] and r["gereken"]["mansap"]:
        # İki basamağa yukarı yuvarlanır; aşağı yuvarlanan eğim sınırın altında kalır
        yeni = {
            f"{y}_egimi": max(1.0, math.ceil(100 * r["gereken"][y] - 1e-9) / 100)
            for y in ("memba", "mansap")
        }
        metin = f"Gövde eğimleri {_m(yeni['memba_egimi'], 2)} ve {_m(yeni['mansap_egimi'], 2)}"
    else:
        return
    yaz["baraj"] |= yeni
    degisen.append(metin)


def _savak(t, b, s, yaz, degisen):
    genislik, t = s["genislik_m"], dict(t)
    kapakli = genislik is None or genislik > SAVAK_PAYI * b["tepe_boyu_m"]
    if kapakli and not t.get("kapak_m"):  # kapaksız savak gövdeye sığmıyor
        kapak = min(KAPAK_UST_M, max(KAPAK_ALT_M, round(KAPAK_ORANI * b["yukseklik_m"])))
        t |= {"kapak_m": kapak, "kapak_sayisi": 1, "kapali_kapak": 0}
        genislik = taskin.deneme(t)["secili"]["genislik_m"]
    if genislik is None or genislik > EN_GENIS_SAVAK_M:
        return  # hiçbir savak yetmiyor: ölçü değişmez, denetimde uygunsuz kalır
    genislik = math.ceil(genislik * 10) / 10
    yeni = {"savak_genisligi_m": genislik}
    if t.get("kapak_m"):
        adet = min(EN_COK_KAPAK, math.ceil(genislik / KAPAK_ENI_M))
        adet = max(int(t.get("kapak_sayisi") or 1), adet)
        if genislik / adet > EN_GENIS_KAPAK_M:
            return  # bu kadar geniş kapak yapılamaz
        yeni |= {"kapak_m": t["kapak_m"], "kapak_sayisi": adet}
        yeni["kapali_kapak"] = t.get("kapali_kapak") or 0
        degisen.append(f"{adet} kapaklı savak: toplam {_m(genislik)} m, {t['kapak_m']:g} m yüksek")
    else:
        degisen.append(f"Savak genişliği {_m(genislik)} m")
    yaz["taskin"] |= yeni
    # Haritadan gelen tepe uzunluğu araziden ölçülmüştür, değiştirilmez
    if genislik > SAVAK_PAYI * b["tepe_boyu_m"] and b["tip"] == "beton" and not b.get("egri"):
        b["tepe_boyu_m"] = yaz["baraj"]["tepe_boyu_m"] = float(math.ceil(genislik / SAVAK_PAYI))
        degisen.append(f"Gövde uzunluğu savak sığsın diye {b['tepe_boyu_m']:g} m")
