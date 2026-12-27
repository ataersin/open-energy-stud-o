"""Hava ve PTF tahminiyle işletme takvimi: günlük gelen su tahmini ve saatlik üretim planı.

Kurallar ve kabuller: docs/kararlar/0009-isletme-takvimi.md
"""

import math
from collections import Counter
from datetime import date, datetime, timedelta

import numpy as np

from hesplan import fiyat, kot, masa, tatil
from hesplan.denetim import SenaryoHatasi, _sayi
from hesplan.fizibilite import AY, ay_serisi, yil_fiyati
from hesplan.havza import AY_GUN, YERALTI_PAYI
from hesplan.kaskat import su_yolu_sirasi

HIZLI_GUN = 3.0  # yağıştan gelen suyun akarsuda boşalma süresi, gün
ERIME_MM_DERECE = 3.0  # kar erimesi, mm / derece / gün
EN_COK_KAT = 10.0  # aşırı yağışta hızlı akış payının üst sınırı
# Yalnız son günlerin yağışına bakan hesabın normalden sapmasından alınan pay. Tamamı alınınca 84
# akarsunun 57'sinde mevsim normalinden kötü çıktı (0041)
YALNIZ_YAGIS_PAYI = 1 / 3
UFUKLAR = (1, 3, 7, 30)
OLCUM_ETKISI_GUN = 60  # bundan uzak ölçümün etkisi binde ikinin altındadır, kullanılmaz


def gelen_su(
    akis_m3s: list[float],
    gunler: list[date],
    yagis_normal_mm: list[float] | None = None,
    hava: dict | None = None,
    bugunku_akis_m3s: float | None = None,
) -> list[float]:
    """Günlük gelen su, m3/s.

    Mevsim normali Q'nun %40'ı yeraltından gelir ve yağıştan etkilenmez. %60'ı, son günlerin
    yağışının mevsim normaline oranıyla çarpılır; oran üç günlük doğrusal depodan geçer. Sıcaklık 0
    derecenin altındaysa yağış kar sayılır ve birikir; hava ısınınca derece başına günde
    ERIME_MM_DERECE erir ve o günün yağmuruna eklenir. Hava tahmini olmayan gün normaldir."""
    yil = ay_serisi(akis_m3s)
    normal = [float(yil[min(364, g.timetuple().tm_yday - 1)]) for g in gunler]
    oranlar = [1.0] * len(gunler)
    if hava and yagis_normal_mm and sum(yagis_normal_mm) > 0:
        kayit = {
            date.fromisoformat(t): (y, s)
            for t, y, s in zip(hava["tarih"], hava["yagis_mm"], hava["sicaklik"], strict=True)
            if y is not None
        }
        # Kurak ayın normali sıfıra yakınsa tek yağış akışı uçurmasın diye yıl ortalamasının beşte biri
        taban = sum(yagis_normal_mm) / 365.25 / 5
        depo, kar, ilk = 1.0, 0.0, min([*kayit, gunler[0]])
        a = 1 - math.exp(-1 / HIZLI_GUN)
        for i in range((gunler[-1] - ilk).days + 1):
            g = ilk + timedelta(days=i)
            kat = 1.0
            if g in kayit:
                y, s = kayit[g]
                gunluk = max(taban, yagis_normal_mm[g.month - 1] / AY_GUN[g.month - 1])
                if s is not None and s < 0:
                    kar, y = kar + y, 0.0
                elif s is not None:
                    erime = min(kar, ERIME_MM_DERECE * s)
                    kar, y = kar - erime, y + erime
                kat = y / gunluk
            depo += a * (min(EN_COK_KAT, kat) - depo)
            if g >= gunler[0]:
                oranlar[(g - gunler[0]).days] = depo
    q = [n * (YERALTI_PAYI + (1 - YERALTI_PAYI) * o) for n, o in zip(normal, oranlar, strict=True)]
    return _olcumle(q, bugunku_akis_m3s)


def _olcumle(q: list[float], olculen: float | None, sira: int = 0) -> list[float]:
    """Tahmini `sira`ncı günün ölçümüne oturtur; fark o günden uzaklaştıkça on günde yavaşça kaybolur."""
    if olculen is None:
        return q
    _sayi("Bugünkü akış", olculen)
    if olculen < 0:
        raise SenaryoHatasi("Bugünkü akış negatif olamaz")
    if q[sira] <= 0:
        return q
    fark = olculen / q[sira] - 1
    return [x * (1 + fark * math.exp(-abs(i - sira) / 10)) for i, x in enumerate(q)]


def su_tahmini(g: dict, gunler: list[date]) -> dict:
    """Gelen su tahmini ve aralığı, m3/s: {"orta", "az", "cok", "kaynak"}.

    İki tahmin birleştirilir: yağıştan hesaplanan akış ve GloFAS'ın normale oranı. İkisi de olan
    günde orta, ikisinin ortalamasıdır; aralık en düşük ve en yüksek tahmindir. Yağıştan hesap,
    `yagis_modeli` varsa yağmur ve kar modelinin oranıdır (0041); yoksa son günlerin yağışından
    bulunan sapmanın üçte biridir. Ölçüme göre ayarlanmış akış modeli varsa (0035) onun günlerinde yalnız o kullanılır. Yağışın az ve çok
    hali hava modellerinin arasındaki farktır. Hiç tahmin olmayan gün normaldir, aralığı yoktur; son
    yağışların etkisi o günlere azalarak taşınır. `kaynak`, her gün gerçekten kullanılan tahminlerdir.
    `bugunku_akis_m3s` ölçümünün günü `olcum_tarihi`dir; yoksa `gunler`in ilk günüdür."""
    istenen, olcum_sirasi = gunler, 0
    if g.get("bugunku_akis_m3s") is not None and g.get("olcum_tarihi"):
        olcum = date.fromisoformat(g["olcum_tarihi"])
        if max((gunler[0] - olcum).days, (olcum - gunler[-1]).days) > OLCUM_ETKISI_GUN:
            g = g | {"bugunku_akis_m3s": None}
        else:  # ölçüm günü istenen günlerin dışındaysa aradaki günler de hesaplanır
            ilk, son = min(olcum, gunler[0]), max(olcum, gunler[-1])
            gunler = [ilk + timedelta(days=i) for i in range((son - ilk).days + 1)]
            olcum_sirasi = (olcum - ilk).days
    akis, normal_yagis = g["akis_m3s"], g.get("yagis_normal_mm")
    hava, nehir, olculen = g.get("hava"), g.get("nehir"), g.get("bugunku_akis_m3s")
    if not (normal_yagis and sum(normal_yagis) > 0):
        hava = None
    if hava:
        orta = gelen_su(akis, gunler, normal_yagis, hava)
        uc = {}
        for ad in ("az", "cok"):
            dizi = hava.get(f"yagis_{ad}_mm") or [None] * len(hava["tarih"])
            secilen = [y if x is None else x for x, y in zip(dizi, hava["yagis_mm"], strict=True)]
            uc[ad] = gelen_su(akis, gunler, normal_yagis, hava | {"yagis_mm": secilen})
        normal = gelen_su(akis, gunler)
        orta, uc["az"], uc["cok"] = (
            [n + YALNIZ_YAGIS_PAYI * (x - n) for x, n in zip(q, normal, strict=True)]
            for q in (orta, uc["az"], uc["cok"])
        )
        ilk_hava, son_hava = min(hava["tarih"]), max(hava["tarih"])
    else:
        orta, ilk_hava, son_hava = gelen_su(akis, gunler), "", ""
        uc = {"az": list(orta), "cok": list(orta)}
    # Her günün kaynağı: o gün gerçekten kullanılan tahminler
    kaynaklar = [["yağış tahmini"] if ilk_hava <= d.isoformat() <= son_hava else [] for d in gunler]
    yil = ay_serisi(akis)
    if yagis_modeli := g.get("yagis_modeli"):
        sira = {t: i for i, t in enumerate(yagis_modeli["tarih"])}
        for n, d in enumerate(gunler):
            if (i := sira.get(d.isoformat())) is not None:
                normal = float(yil[min(364, d.timetuple().tm_yday - 1)])
                uc["az"][n], orta[n], uc["cok"][n] = (
                    normal * yagis_modeli[k][i] for k in ("oran_az", "oran", "oran_cok")
                )
                kaynaklar[n] = ["yağmur ve kar modeli"]
    if nehir:
        sira = {t: i for i, t in enumerate(nehir["tarih"])}
        for n, d in enumerate(gunler):
            i = sira.get(d.isoformat())
            if i is None:
                continue
            normal = float(yil[min(364, d.timetuple().tm_yday - 1)])
            az, o, cok = (normal * nehir[k][i] for k in ("oran_az", "oran", "oran_cok"))
            if kaynaklar[n]:  # o gün yağış tahmini de var
                az, o, cok = min(az, uc["az"][n]), (o + orta[n]) / 2, max(cok, uc["cok"][n])
            orta[n], uc["az"][n], uc["cok"][n] = o, az, cok
            kaynaklar[n].append("GloFAS akarsu tahmini")
    model = g.get("model")
    if model:  # havzanın ölçümüne göre ayarlanmış model öbür tahminlerin yerine geçer
        sira = {t: i for i, t in enumerate(model["tarih"])}
        for n, d in enumerate(gunler):
            if (i := sira.get(d.isoformat())) is not None:
                orta[n], uc["az"][n], uc["cok"][n] = (model[k][i] for k in ("orta", "az", "cok"))
                kaynaklar[n] = ["ayarlanmış akış modeli"]
    orta, az, cok = (_olcumle(q, olculen, olcum_sirasi) for q in (orta, uc["az"], uc["cok"]))
    if len(gunler) != len(istenen):
        sec = [(d - gunler[0]).days for d in istenen]
        orta, az, cok, kaynaklar = ([x[i] for i in sec] for x in (orta, az, cok, kaynaklar))
    sayilar = Counter(" ve ".join(k) or "mevsim normali" for k in kaynaklar)
    kaynak = ", ".join(k if len(sayilar) == 1 else f"{k} ({x} gün)" for k, x in sayilar.items())
    return {
        "orta": orta,
        "az": [min(x, y) for x, y in zip(az, orta, strict=True)],
        "cok": [max(x, y) for x, y in zip(cok, orta, strict=True)],
        "kaynak": kaynak,
    }


def fiyat_tahmini(
    ptf: dict | None, ortalama: float | None, ilk: date, gun: int, yollar: list | None = None
) -> dict:
    """İstenen günlerin 24 saatlik fiyatları. Geçmiş eskiyse aradaki günler de tahmin edilir.

    `yollar` verilirse olası fiyat yolları (gün x 24) eklenir; bilinen fiyat her yolda aynıdır."""
    ham = None if yollar is None else []
    if not ptf:
        if ortalama is None:
            raise SenaryoHatasi("PTF geçmişi yapıştırın veya ortalama fiyat yazın")
        _sayi("Ortalama fiyat", ortalama)
        yil, kaynak = yil_fiyati(None, ortalama)
        gunler = [(ilk + timedelta(days=i)).timetuple().tm_yday for i in range(gun)]
        return {
            "fiyat": [yil[min(364, g - 1)].tolist() for g in gunler],
            "kaynak": kaynak,
            "uyari": "Gerçek PTF geçmişi yok; saatlik fiyatlar örnek biçimdir.",
        }
    g = _fiyat_gecmisi(ptf, ilk)
    bosluk = (ilk - g.son.date()).days
    if bosluk < 0:  # geçmiş bu günleri içeriyor
        bas = len(g.fiyat) + bosluk
        if bas < 0:
            raise SenaryoHatasi("Başlangıç günü PTF geçmişinden önce")
        bilinen = g.fiyat[bas : bas + gun].tolist()
        eksik = gun - len(bilinen)
        if eksik:
            t = fiyat.tahmin_et(g, eksik, ham)["tahmin"]
            if ham:
                yollar.extend(np.vstack([*bilinen, y]) for y in ham)
            bilinen += np.reshape(t, (-1, 24)).tolist()
        kaynak, on_gun = "geçmişteki gerçek fiyat ve tahmin", _on_gun(ptf)
        if on_gun and ilk <= on_gun < ilk + timedelta(days=gun):
            kaynak += f"; {on_gun:%d.%m} fiyatı kesinleşmedi, değişebilir"
        return {"fiyat": bilinen, "kaynak": kaynak, "uyari": None}
    if bosluk + gun > 366:
        raise SenaryoHatasi("PTF geçmişi çok eski. Daha yeni fiyatları yapıştırın")
    t = fiyat.tahmin_et(g, bosluk + gun, ham)
    if ham:
        yollar.extend(y[bosluk:] for y in ham)
    seri = np.reshape(t["tahmin"], (-1, 24))[bosluk:].tolist()
    uyari = f"PTF geçmişi {bosluk} gün önce bitiyor; tahmin zayıflar." if bosluk > 7 else None
    return {"fiyat": seri, "kaynak": t["yontem"], "uyari": uyari}


def _on_gun(ptf: dict) -> date | None:
    """EPİAŞ'ın ilk fiyatını açıkladığı, itiraz süresi bitmemiş gün."""
    return date.fromisoformat(ptf["on_gun"]) if ptf.get("on_gun") else None


def _fiyat_gecmisi(ptf: dict, ilk: date) -> fiyat.Gecmis:
    if ptf.get("sentetik"):  # uydurma geçmişin tarihi yoktur; başlangıçtan bir gün önce bitirilir
        once = timedelta(days=len(ptf["fiyat_tl_mwh"]) // 24)
        yeni = {"ilk_gun": f"{ilk - once}T00:00+03:00"}
        ptf = ptf | yeni | ({"etken": ptf["etken"] | yeni} if ptf.get("etken") else {})
    return fiyat.gecmis_kur(ptf)


def ptf_tablosu(g: dict) -> dict:
    """Piyasa ekranının tablosu: `ilk` günden başlayan `gun` günün saatlik PTF'si ve eminliği.

    `durum`: kesin, on (açıklandı ama itiraz süresi bitmedi) veya tahmin. İlk ikisinde açıklanan fiyat, sonuncuda `fiyat_tahmini` ile aynı tahmin vardır: tablodaki
    fiyat, o günlerin planında kullanılan fiyattır."""
    ilk, gun = date.fromisoformat(g["ilk"]), g["gun"]
    if gun not in range(1, 15):
        raise SenaryoHatasi("Fiyat tablosu 1 ile 14 gün arasında olabilir")
    h = _fiyat_gecmisi(g["ptf"], ilk)
    bosluk = (ilk - h.son.date()).days
    if bosluk + gun > 366:
        raise SenaryoHatasi("PTF geçmişi çok eski. Daha yeni fiyatları yapıştırın")
    if len(h.fiyat) + min(0, bosluk) < 0:
        raise SenaryoHatasi("Başlangıç günü PTF geçmişinden önce")
    bilinen = h.fiyat[len(h.fiyat) + bosluk :][:gun].tolist() if bosluk < 0 else []
    once, t, gunler = max(0, bosluk), None, []
    if len(bilinen) < gun:
        t = fiyat.tahmin_et(h, once + gun - len(bilinen))
    for i in range(gun):
        d = ilk + timedelta(days=i)
        satir = {
            "tarih": d.isoformat(),
            "tur": tatil.ADLAR[tatil.gun_turu(d)],
            "durum": "tahmin" if i >= len(bilinen) else "on" if d == _on_gun(g["ptf"]) else "kesin",
        }
        satir |= {"p10": None, "p90": None, "eminlik": None, "yanilma": None}
        if satir["durum"] != "tahmin":
            gunler.append(satir | {"fiyat": bilinen[i]})
            continue
        k = once + i - len(bilinen)
        dilim = slice(24 * k, 24 * k + 24)
        satir["fiyat"] = t["tahmin"][dilim]
        if t["p10"]:
            satir |= {"p10": t["p10"][dilim], "p90": t["p90"][dilim]}
            satir["eminlik"] = {tl: x[k] for tl, x in t["eminlik"].items()}
            satir["yanilma"] = t["deneme"]["gun_mae"][k]
        gunler.append(satir)
    alanlar = (
        "yontem",
        "secim",
        "mae",
        "basit_mae",
        "kapsama",
        "deneme_sayisi",
        "kullanilan_ek",
        "ileri",
        "ileri_eksik",
    )
    return {
        "gunler": gunler,
        "tahmin": t and {k: t[k] for k in alanlar},
        "son_bilinen": (h.son - timedelta(days=1)).date().isoformat(),
        "eski_gun": once,
    }


def takvim(g: dict, calistir) -> dict:
    """Bugünden başlayan günlük, haftalık veya aylık plan. calistir: uygulamanın hesap işlevi."""
    gun = g["gun"]
    if gun not in UFUKLAR:
        raise SenaryoHatasi("Plan 1, 3, 7 veya 30 gün olabilir")
    ilk = date.fromisoformat(g["baslangic"])
    gunler = [ilk + timedelta(days=i) for i in range(gun)]
    f = fiyat_tahmini(g.get("ptf"), g.get("ortalama_fiyat_tl_mwh"), ilk, gun)
    kayit, su, son, can_m3s, ort = _santral_kaydi(g, gunler)
    akis = su["orta"]
    proje = {
        "ad": "Üretim planı",
        "baslangic": f"{ilk}T00:00+03:00",
        "adim_saat": 1,
        "fiyat_tl_mwh": [x for d in f["fiyat"] for x in d],
        "santraller": [kayit],
    }
    r = calistir(proje)
    aralik = None
    if max(c - a for a, c in zip(su["az"], su["cok"], strict=True)) > 1e-9:
        aralik = _su_araligi(g, proje, su, son, can_m3s, ort, calistir, r["ozet"])
    s = r["santraller"][0]
    guc = np.reshape(s["guc"], (gun, 24))
    hava = dict(zip((g.get("hava") or {}).get("tarih", []), range(10**6), strict=False))
    satirlar = []
    for i, d in enumerate(gunler):
        j = hava.get(d.isoformat())
        satirlar.append(
            {
                "tarih": d.isoformat(),
                "yagis_mm": g["hava"]["yagis_mm"][j] if j is not None else None,
                "sicaklik": g["hava"]["sicaklik"][j] if j is not None else None,
                "gelen_m3s": akis[i],
                "gelen_az_m3s": su["az"][i],
                "gelen_cok_m3s": su["cok"][i],
                "fiyat_tl_mwh": float(np.mean(f["fiyat"][i])),
                "enerji_mwh": float(guc[i].sum()),
                "gelir_tl": float(np.sum(s["gelir"][24 * i : 24 * i + 24])),
                "calisma_saati": int((guc[i] > 1e-6).sum()),
                "araliklar": _araliklar(guc[i]),
                "son_hacim_hm3": s["hacim"][24 * i + 23],
                "savak_hm3": float(np.sum(s["savak"][24 * i : 24 * i + 24]) * 0.0036),
            }
        )
    return {
        "gunler": satirlar,
        "sonuc": r,
        "proje": proje,
        "fiyat_kaynagi": f["kaynak"],
        "uyari": f["uyari"],
        "su_kaynagi": su["kaynak"],
        "aralik": aralik,
        "son_hacim_hm3": son,
    }


def _santral_kaydi(g: dict, gunler: list[date]):
    """Bir santralin plan girdisi: (kayıt, su tahmini, dönem sonu hacmi, can suyu, ortalama akış)."""
    su = su_tahmini(g, gunler)
    akis = su["orta"]
    ort = float(np.bincount(AY, ay_serisi(g["akis_m3s"]), 12) @ np.ones(12) / 365)
    can_m3s = g.get("can_suyu_orani", 0.1) * ort
    can = [min(q, can_m3s) for q in akis]
    rez = g["rezervuar"] | {"baslangic_hm3": g["baslangic_hm3"]}
    rez["dusu_egrisi"] = g.get("dusu_egrisi")
    son = g.get("son_hacim_hm3")
    if son is None:
        son = _son_hacim(rez, akis, can, ort)
    if g.get("kural") and rez["maks_hm3"] - rez["min_hm3"] > 1e-6:
        son = _kurala_uy(g, rez, gunler, su, can_m3s, son)
    kayit = {
        "ad": g.get("ad") or "Santral",
        "santral": g["santral"],
        "rezervuar": rez | {"son_min_hm3": son},
        "giris_m3s": np.repeat(akis, 24).tolist(),
        "can_suyu_m3s": np.repeat(can, 24).tolist(),
    }
    return kayit, su, son, can_m3s, ort


def _kurala_uy(g, rez, gunler, su, can_m3s, son) -> float:
    """Rezervuarı kural eğrisinin bu günlerdeki bandına daraltır (0021). Dönem sonu hacmini verir.

    Bant dönem boyunca tek aralıktır. Göl bandın dışındaysa veya az suda bandı tutmak
    olanaksızsa aralık, tutulabilen seviyeye kadar açılır."""
    b = kot.bant(g | g["kural"] | {"turbin_maks_m3s": g["santral"]["turbin_maks_m3s"]})
    sira = [min(364, d.timetuple().tm_yday - 1) for d in gunler]
    bitis = (sira[-1] + 1) % 365
    az, v, en_dusuk = su["az"], rez["baslangic_hm3"], rez["baslangic_hm3"]
    for q in az:
        v = min(rez["maks_hm3"], v + (q - min(q, can_m3s)) * 0.0864)
        en_dusuk = min(en_dusuk, v)
    alt = min(float(min(b["alt"][sira].min(), b["alt"][bitis])), en_dusuk)
    ust = max(float(max(b["ust"][sira].max(), b["ust"][bitis])), rez["baslangic_hm3"])
    can = [min(q, can_m3s) for q in az]
    rez["min_hm3"], rez["maks_hm3"] = alt, max(ust, alt + 1e-6)
    taban = min(float(b["alt"][bitis]), _tutulabilir(rez, az, can))
    if g.get("son_hacim_hm3") is None:  # göl üst sınırın üstündeyse sınıra kadar inebilir
        son = min(son, max(taban, float(b["ust"][bitis])))
    return min(max(son, taban, alt), rez["maks_hm3"])


def ortak(g: dict, calistir) -> dict:
    """Aynı havzadaki bütün santrallerin birlikte planı ve ilk gün için ortak teklif.

    Üstteki santralin bıraktığı su, yolculuk süresi sonunda alttakine gelir. `baglantilar`: ust, alt
    (santrallerin sırası) ve ulasim_saat; yoksa her santral bir öncekinin altındadır."""
    gun, girdiler = g["gun"], g["santraller"]
    if gun not in (1, 3, 7):
        raise SenaryoHatasi("Ortak plan 1, 3 veya 7 gün olabilir")
    if len(girdiler) < 2:
        raise SenaryoHatasi("Ortak plan için en az iki santral gerekir")
    ilk = date.fromisoformat(g["baslangic"])
    gunler = [ilk + timedelta(days=i) for i in range(gun)]
    f = fiyat_tahmini(g.get("ptf"), g.get("ortalama_fiyat_tl_mwh"), ilk, gun)
    adet = len(girdiler)
    baglar = g.get("baglantilar")
    if baglar is None:  # boş liste, santraller ayrı nehirlerde demektir
        baglar = [
            {"ust": i - 1, "alt": i, "ulasim_saat": girdiler[i].get("ulasim_saat", 0)}
            for i in range(1, adet)
        ]
    adlar = [s.get("ad") or f"{i + 1}. santral" for i, s in enumerate(girdiler)]
    kayitlar, akis, canlar = [None] * adet, [None] * adet, [None] * adet
    for i in su_yolu_sirasi(adlar, [(b["ust"], b["alt"]) for b in baglar]):
        s = girdiler[i]
        kayit, su, son, can_m3s, _ = _santral_kaydi(s, gunler)
        toplam = np.array(su["orta"])
        can = np.minimum(can_m3s, toplam)
        kollar = [b["ust"] for b in baglar if b["alt"] == i]
        if kollar:  # santralin akışı üstten geleni de içerir; kendi suyu aradaki farktır
            ara = np.maximum(0.0, toplam - sum(akis[k] for k in kollar))
            can = np.minimum(can, ara + sum(canlar[k] for k in kollar))
            kayit |= {
                "giris_m3s": np.repeat(ara, 24).tolist(),
                "can_suyu_m3s": np.repeat(can, 24).tolist(),
            }
            if s.get("son_hacim_hm3") is None:  # üstteki göl dolarken alttaki de dolamayabilir
                kayit["rezervuar"]["son_min_hm3"] = min(son, s["baslangic_hm3"])
        akis[i], canlar[i] = toplam, can
        kayitlar[i] = kayit | {"kimlik": f"s{i}", "bosaltim": None}
    for b in baglar:
        kayitlar[b["ust"]]["bosaltim"] = {
            "hedef": f"s{b['alt']}",
            "ulasim_saat": b["ulasim_saat"],
            "gecmis_birakilan_m3s": float(akis[b["ust"]][0]),  # yoldaki su: üstün bugünkü akışı
        }
    fiyat_dizi = [x for d in f["fiyat"] for x in d]
    r = calistir(
        {
            "ad": "Ortak plan",
            "baslangic": f"{ilk}T00:00+03:00",
            "adim_saat": 1,
            "fiyat_tl_mwh": fiyat_dizi,
            "santraller": kayitlar,
        }
    )
    santraller = []
    for s, y in zip(girdiler, r["santraller"], strict=True):
        t = s["santral"]
        guc = np.array(y["guc"])
        teklifi = masa.teklif(
            {
                "fiyat": fiyat_dizi,
                "guc": guc.tolist(),
                "hacim": y["hacim"],
                "maks_hm3": s["rezervuar"]["maks_hm3"],
                "guc_maks": max(
                    9.81e-3 * t["turbin_maks_m3s"] * t["net_dusu_m"] * t["verim"], float(guc.max())
                ),
                "mwh_hm3": 9.81 / 3.6 * t["net_dusu_m"] * t["verim"],
                "start_gideri_tl": _acma_gideri(t.get("makine") or {}),
            }
        )
        santraller.append(
            {
                "ad": s.get("ad") or "Santral",
                "guc": guc.tolist(),
                "hacim": y["hacim"],
                "gelir_tl": float(np.sum(y["gelir"])),
                "enerji_mwh": float(guc.sum()),
                "teklif": teklifi,
            }
        )
    return {
        "gun": ilk.isoformat(),
        "gun_sayisi": gun,
        "fiyat": fiyat_dizi,
        "fiyat_kaynagi": f["kaynak"],
        "santraller": santraller,
        "gelir_tl": r["ozet"]["gelir_tl"],
        "saatler": _ortak_saatler([s["teklif"]["satirlar"] for s in santraller]),
    }


def _ortak_saatler(teklifler: list[list[dict]]) -> list[dict]:
    """Her saatin basamaklı satış teklifi: fiyat yükseldikçe daha çok santral satar."""
    sonuc = []
    for saat in range(24):
        satirlar = [(i, x) for i, t in enumerate(teklifler) for x in t if x["saat"] == saat]
        toplam, basamak = 0.0, []
        for _, x in sorted(satirlar, key=lambda ix: ix[1]["taban_tl_mwh"]):
            toplam = round(toplam + x["mwh"], 1)
            if basamak and basamak[-1][0] == x["taban_tl_mwh"]:
                basamak[-1][1] = toplam
            else:
                basamak.append([x["taban_tl_mwh"], toplam])
        if basamak:
            sonuc.append(
                {
                    "saat": saat,
                    "mwh": toplam,
                    "basamak": basamak,
                    "santral_mwh": {i: x["mwh"] for i, x in satirlar},
                }
            )
    return sonuc


def _son_hacim(rez: dict, akis: list[float], can: list[float], ort: float) -> float:
    """Dönem sonunda istenen hacim. Kurak mevsimde akışın ortalamadan eksiği depodan karşılanır,
    ama kullanılabilir hacim en az 120 güne yayılır. Bol suda hacim en az korunur."""
    gelen = sum(akis) / len(akis)
    gun = len(akis)
    bas = rez["baslangic_hm3"]
    cekis = min(max(0.0, ort - gelen) * gun * 0.0864, (bas - rez["min_hm3"]) * gun / 120)
    acik = max(0.0, sum(c - q for c, q in zip(can, akis, strict=True)) * 0.0864)
    return max(rez["min_hm3"], bas - max(cekis, acik))


def _acma_gideri(makine: dict) -> float:
    """Teklifte karşılanacak açma gideri, TL. Farklı ünitelerde açıp durdurması en pahalı ünite."""
    if not makine.get("uniteler"):
        return makine.get("start_gideri_tl") or 0
    return max(
        (u.get("start_gideri_tl") or 0) + (u.get("durdurma_gideri_tl") or 0)
        for u in makine["uniteler"]
    )


def _su_araligi(g, proje, su, son, can_m3s, ort, calistir, ozet) -> dict:
    """Az ve çok suda gelir ve üretim. Ünite kuralı ve verim eğrisi olmayan hızlı planla üç durum
    hesaplanır; asıl plan bu üçün birbirine oranıyla çarpılır."""
    st = proje["santraller"][0]
    sade = {k: v for k, v in st["santral"].items() if k != "makine"}

    def hesapla(akis):
        can = [min(q, can_m3s) for q in akis]
        if g.get("son_hacim_hm3") is None:
            hedef = _son_hacim(st["rezervuar"], akis, can, ort)
        else:
            hedef = min(son, _tutulabilir(st["rezervuar"], akis, can))
        x = st | {
            "santral": sade,
            "rezervuar": st["rezervuar"] | {"son_min_hm3": hedef},
            "giris_m3s": np.repeat(akis, 24).tolist(),
            "can_suyu_m3s": np.repeat(can, 24).tolist(),
        }
        return calistir(proje | {"santraller": [x]})["ozet"]

    orta = hesapla(su["orta"])
    sonuc = {}
    for ad in ("az", "cok"):
        o = hesapla(su[ad])
        sonuc[ad] = {
            k: ozet[k] * o[k] / orta[k] if orta[k] > 0 and ozet[k] > 0 else o[k]
            for k in ("gelir_tl", "enerji_mwh")
        }
    return sonuc


def _tutulabilir(rez: dict, akis: list[float], can: list[float]) -> float:
    """Yalnız can suyu bırakılırsa dönem sonunda kalabilecek en yüksek hacim."""
    v = rez["baslangic_hm3"]
    for q, c in zip(akis, can, strict=True):
        v = min(rez["maks_hm3"], v + (q - c) * 0.0864)
    return max(rez["min_hm3"], v)


def _araliklar(guc) -> list[list[int]]:
    """Çalışılan saat aralıkları: [[başlangıç, bitiş], ...]."""
    acik = [bool(x > 1e-6) for x in guc]
    sonuc = []
    for saat, a in enumerate(acik):
        if a and (saat == 0 or not acik[saat - 1]):
            sonuc.append([saat, saat + 1])
        elif a:
            sonuc[-1][1] = saat + 1
    return sonuc


def bugun() -> str:
    """Türkiye'de bugünün tarihi."""
    return (datetime.now(fiyat.TR)).date().isoformat()
