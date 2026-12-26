from dataclasses import replace
from datetime import date, datetime, timedelta
from itertools import pairwise

import numpy as np
import pytest

from hesplan import fiyat, tatil
from hesplan.fiyat import TR, Gecmis, gecmis_kur, metinden, tahmin_et
from hesplan.kaskat import Kaskat
from hesplan.senaryo import SenaryoHatasi

PAZARTESI = datetime(2026, 1, 5, tzinfo=TR)


def gunluk(degerler):
    """Her günü tek fiyat olan geçmiş; ilk gün pazartesi."""
    return Gecmis(PAZARTESI, np.repeat(np.array(degerler, float)[:, None], 24, axis=1))


def test_tarihli_metin_okunur():
    satir = ["Tarih;Saat;PTF (TL/MWh);PTF (USD/MWh)"]
    satir += [f"0{1 + i // 24}.03.2026;{i % 24:02d}:00;1.{i:03d},50;30,1" for i in range(48)]
    v = metinden("\n".join(satir))
    assert v["ilk_gun"] == "2026-03-01T00:00+03:00"
    assert v["fiyat_tl_mwh"] == [1000.5 + i for i in range(48)]


def test_iso_tarih_ve_eksik_saat():
    satir = [f"2026-03-01T{i:02d}:00:00+03:00\t{100 * i}" for i in range(24) if i != 5]
    v = metinden("\n".join(satir))
    assert v["fiyat_tl_mwh"][5] == 500
    assert "1 eksik saat" in v["notlar"][0]


def test_yalniz_fiyat_baslangic_ister():
    metin = "PTF\n" + "\n".join(["2.500,75"] * 30)
    with pytest.raises(SenaryoHatasi, match="tarihini"):
        metinden(metin)
    v = metinden(metin, "2026-02-01")
    assert v["fiyat_tl_mwh"] == [2500.75] * 24
    assert "Son gün" in v["notlar"][0]


@pytest.mark.parametrize(
    ("metin", "mesaj"),
    [
        ("01.03.2026 00:00 5\n01.03.2026 00:00 6", "iki kez"),
        ("01.03.2026 00:00 5\n01.03.2026 09:00 6", "boşluk"),
        ("01.03.2026 00:00 5\n01.03.2026 01:00 yok", "2. satır"),
        ("", "fiyat yok"),
    ],
)
def test_hatali_metin(metin, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        metinden(metin)


def test_benzer_gun_kurali():
    # Son gün pazar (7). Pazartesi geçen pazartesi (1), salı bir önceki tahmin (1),
    # cumartesi geçen cumartesi (6), pazar geçen pazar (7)
    t = fiyat.benzer_gun(gunluk([1, 2, 3, 4, 5, 6, 7]), 7)
    assert t[:, 0].tolist() == [1, 1, 1, 1, 1, 6, 7]


def test_haftalarin_ortalamasi():
    # Pazartesiler 10, 20, 30, 40: ortalama 25
    seri = [h * 10 + g for h in (1, 2, 3, 4) for g in range(7)]
    assert fiyat.haftalarin_ortalamasi(gunluk(seri), 2)[:, 3].tolist() == [25, 26]


def test_profil_gun_tipini_ayirir():
    # Hafta içi 100, cumartesi 80, pazar 50; tahmin pazartesiden başlar
    t = fiyat.mevsim_profili(gunluk([100] * 5 + [80, 50]), 7)
    assert t[:, 0].tolist() == [100] * 5 + [80, 50]


def test_regresyon_dogrusal_kurali_ogrenir():
    # Her gün bir öncekinin 0,5 katı + 500 + bilinen haftalık etki
    rng, p = np.random.default_rng(0), [1000.0]
    for _ in range(1, 400):
        p.append(0.5 * p[-1] + 500 + rng.normal(0, 100))
    t = fiyat.regresyon(gunluk(p), 1)[0, 0]
    assert t == pytest.approx(0.5 * p[-1] + 500, abs=40)


def test_tahmin_gelecegi_gormez():
    g = gecmis_kur(fiyat.sentetik_gecmis(120))
    bozuk = replace(g, fiyat=np.vstack([g.fiyat[:100], g.fiyat[100:] * 5]))
    for _, yontem in fiyat.YONTEMLER.values():
        np.testing.assert_array_equal(
            yontem(fiyat._kes(g, 100), 3), yontem(fiyat._kes(bozuk, 100), 3)
        )


def test_tahmin_hata_payi_ve_secim():
    g = gecmis_kur(fiyat.sentetik_gecmis())
    s = tahmin_et(g, 1)
    assert s["mae"] == min(x for _, x in s["yontemler"])
    assert len(s["tahmin"]) == 24
    assert all(a <= t <= b for a, t, b in zip(s["p10"], s["tahmin"], s["p90"], strict=True))
    assert datetime.fromisoformat(s["baslangic"]) == datetime(2025, 1, 1, tzinfo=TR) + timedelta(
        400
    )
    yil = tahmin_et(g, 365)
    assert len(yil["tahmin"]) == 8760 and yil["ortalamalar"]["birim"] == "Ay"


def test_sabit_fiyatta_hata_sifir():
    s = tahmin_et(gunluk([700] * 60), 7)
    assert s["mae"] == pytest.approx(0, abs=1e-6)
    assert s["p90"] == pytest.approx([700] * 168)


def test_kisa_gecmis_reddedilir():
    with pytest.raises(SenaryoHatasi, match="14 günlük"):
        tahmin_et(gunluk([1] * 13), 1)


def test_gerceklesme_orani(ornek):
    # Aynı gün tekrarlanınca tahmin kusursuzdur, oran 1 olur
    gun = np.array(ornek().fiyat_tl_mwh)
    kaskat = Kaskat("k", (ornek(),))
    tekrar = Gecmis(PAZARTESI, np.tile(gun, (30, 1)))
    assert fiyat.gerceklesme_orani(tekrar, kaskat)["oran"] == pytest.approx(1, abs=1e-6)
    oran = fiyat.gerceklesme_orani(gecmis_kur(fiyat.sentetik_gecmis(90)), kaskat)["oran"]
    assert 0.5 < oran < 1


def test_bayram_gunleri():
    turler = {
        date(2026, 3, 20): 2,
        date(2026, 3, 19): 3,
        date(2027, 5, 19): 2,
        date(2027, 5, 15): 3,
    }
    turler |= {date(2026, 10, 29): 1, date(2026, 10, 30): 4, date(2026, 5, 27): 2}
    # 1 Ocak ve 29 Ekim 2026 perşembe: ertesi cuma tatille hafta sonu arasında kalır
    turler |= {date(2026, 1, 2): 4, date(2026, 12, 23): 0}
    assert {g: tatil.gun_turu(g) for g in turler} == turler
    assert tatil.etkin_gun(date(2026, 3, 20)) == 6 and tatil.etkin_gun(date(2026, 12, 23)) == 2


def test_kapsamli_tatili_ve_etkeni_ogrenir():
    """Bilinen kural: 1000 + 10 x (dünkü gaz - 100) - 400 tatilde. Tahmin bu kurala yaklaşmalı."""
    ilk = datetime(2024, 9, 1, tzinfo=fiyat.TR)
    gun = (datetime(2026, 4, 23, tzinfo=fiyat.TR) - ilk).days  # ertesi gün resmî tatil perşembe
    rng = np.random.default_rng(3)
    gaz = 100 + 20 * np.sin(np.arange(gun) / 9) + rng.normal(0, 3, gun)
    bos = np.array([tatil.etkin_gun((ilk + timedelta(days=i)).date()) == 6 for i in range(gun)])
    seviye = 1000 + 10 * (np.r_[gaz[0], gaz[:-1]] - 100) - 400 * bos
    veri = {
        "ilk_gun": ilk.isoformat(),
        "fiyat_tl_mwh": np.repeat(seviye, 24).tolist(),
        "etken": {"ilk_gun": ilk.isoformat(), "degerler": {"gaz": gaz.tolist()}},
    }
    g = gecmis_kur(veri)
    beklenen = 1000 + 10 * (gaz[-1] - 100) - 400
    assert fiyat.kapsamli(g, 1).mean() == pytest.approx(beklenen, abs=90)
    assert abs(fiyat.benzer_gun(g, 1).mean() - beklenen) > 250


def test_bant_ve_kapsama():
    r = tahmin_et(gecmis_kur(fiyat.sentetik_gecmis()), 1)
    assert 0.65 < r["kapsama"] < 0.92  # hedef %80
    assert r["mae"] < 0.85 * r["basit_mae"]
    assert len(r["deneme"]["gunler"]) == r["deneme_sayisi"]
    assert sum(x for _, x in r["neden"]) == pytest.approx(np.mean(r["tahmin"]), rel=0.05)


def test_senaryo_ve_tavan():
    v = fiyat.sentetik_gecmis(120)
    temel = np.array(tahmin_et(gecmis_kur(v), 1)["tahmin"])
    ayar = {"senaryo": {"gaz": 0.2}, "esneklik": {"gaz": 0.5}, "tavan_tl_mwh": 2600}
    r = tahmin_et(gecmis_kur(v | {"ayar": ayar}), 1)
    # %20 artış, 0,5 esneklik: 1,2^0,5 = 1,0954
    assert r["tahmin"] == pytest.approx(np.minimum(temel * 1.0954, 2600), rel=1e-3)
    assert max(r["p90"]) <= 2600
    with pytest.raises(SenaryoHatasi):
        tahmin_et(gecmis_kur(v | {"ayar": {"senaryo": {"gaz": -1}}}), 1)


def test_esneklik_olculur():
    """Fiyat = sabit x gaz^0,4 ile üretilen geçmişten 0,4'e yakın değer çıkmalı."""
    gun = 700
    gaz = 100 * np.exp(0.4 * np.sin(np.arange(gun) / 40))
    veri = {
        "ilk_gun": "2024-01-01",
        "fiyat_tl_mwh": np.repeat(300 * gaz**0.4, 24).tolist(),
        "etken": {"ilk_gun": "2024-01-01", "degerler": {"gaz": gaz.tolist()}},
    }
    assert fiyat.esneklik_olc(gecmis_kur(veri))["gaz"] == pytest.approx(0.4, abs=0.02)


def test_etken_tablosu_okunur():
    e = fiyat.etken_oku(
        "Tarih\tDoğal gaz\tDolar\n01.12.2026\t14.000\t51,2\n03.12.2026\t15.000\t51,4"
    )
    assert e["degerler"]["gaz"] == [14000, 14500, 15000]
    assert e["degerler"]["kur"] == pytest.approx([51.2, 51.3, 51.4])
    for metin in (
        "Tarih\tRüzgâr\n01.12.2026\t5",
        "Tarih\tGaz\n01.12.2026\t-5",
        "Tarih\tGaz\nbos\t5",
    ):
        with pytest.raises(SenaryoHatasi):
            fiyat.etken_oku(metin)


@pytest.mark.parametrize("duzey", [0, 1, 4500, 1e6])
def test_uc_fiyatlarda_tahmin_sinirda_kalir(duzey):
    f = np.full((60, 24), float(duzey))
    f[::3, 12:15] = 0
    g = gecmis_kur({"ilk_gun": "2026-01-01", "fiyat_tl_mwh": f.ravel().tolist()})
    for ufuk in (1, 7, 30, 365):
        r = tahmin_et(g, ufuk)
        for ad in ("tahmin", "p10", "p90"):
            x = np.array(r[ad] or [0])
            assert np.isfinite(x).all() and x.min() >= 0 and x.max() <= duzey
    fiyat.cozumle(g)


@pytest.mark.parametrize(
    ("gun", "istenen", "ufuk", "yontem", "secim", "uymayan"),
    [
        (60, "regresyon", 365, "Mevsim", "uzun_donem", "Regresyon"),
        (60, "regresyon", 1, "Regresyon", "istenen", None),
        (14, None, 1, "Son dört hafta", "kisa_gecmis", None),
        (14, "kapsamli", 1, "Son dört hafta", "kisa_gecmis", "Kapsamlı"),
        (60, None, 1, None, "deneme", None),
    ],
)
def test_yontemin_nasil_secildigi_yazilir(gun, istenen, ufuk, yontem, secim, uymayan):
    r = np.random.default_rng(1)
    g = replace(gunluk(1000 + r.normal(0, 50, gun)), ayar={"yontem": istenen} if istenen else {})
    s = tahmin_et(g, ufuk)
    assert s["secim"] == secim
    assert yontem is None or s["yontem"].startswith(yontem)
    assert (s["uymayan_yontem"] or "").startswith(uymayan or "")
    assert (s["uymayan_yontem"] is None) == (uymayan is None)


def test_kisa_gecmiste_aralik_ve_kapsama():
    r = np.random.default_rng(2)
    deger = 1000 + r.normal(0, 50, 60)
    kisa, az, yeterli = (tahmin_et(gunluk(deger[:n]), 1) for n in (14, 17, 40))
    assert kisa["p10"] is None and kisa["deneme_sayisi"] == 0
    assert az["p10"] and az["deneme_sayisi"] == 3 and az["kapsama"] is None
    assert yeterli["p10"] and yeterli["kapsama"] is not None


def test_kullanilan_ek_veri_yuklenenden_ayridir():
    r = np.random.default_rng(3)
    g = gunluk(1000 + r.normal(0, 50, 80))
    yuk = {"yuk": r.normal(30_000, 500, (81, 24))}  # yarın biliniyor
    ek = replace(g, saatlik=yuk, ayar={"yontem": "kapsamli"})
    assert tahmin_et(ek, 1)["kullanilan_ek"] == ["yuk"]
    assert tahmin_et(replace(ek, saatlik={"yuk": yuk["yuk"][:80]}), 1)["kullanilan_ek"] == []
    assert tahmin_et(replace(ek, ayar={"yontem": "profil"}), 1)["kullanilan_ek"] == []


@pytest.mark.parametrize(
    ("ayar", "veriden", "carpan"),
    [
        # log-log ridge esnekliği 1/1,02: 2 ** 0,9804
        ({"senaryo": {"gaz": 1.0}}, ["gaz"], 2 ** (1 / 1.02)),
        ({"senaryo": {"gaz": 1.0}, "esneklik": {"gaz": 0.5}}, [], 2**0.5),
        ({}, [], 1.0),
    ],
)
def test_senaryoda_esnekligi_olculen_etken_yazilir(ayar, veriden, carpan):
    gaz = np.repeat(100.0 + np.arange(26), 7)
    g = replace(gunluk(10 * gaz), etken={"gaz": gaz})
    s = tahmin_et(replace(g, ayar={"yontem": "profil", "tavan_tl_mwh": 1e5} | ayar), 1)
    assert s["kullanilan_ek"] == []
    assert s["senaryo"]["veriden"] == veriden
    assert s["senaryo"]["carpan"] == pytest.approx(carpan, rel=1e-3)


def test_eminlik_elle_sayilanla_ayni():
    """Üç denemenin iki günü: hatalar tek tek sayılır. Yaşlar 0, 20, 40 gün: ağırlıklar 4/7, 2/7, 1/7."""
    r = np.random.default_rng(5)
    hata = r.normal(0, 200, (3, 2, 24))
    yas, agirlik = np.array([40, 20, 0]), [1 / 7, 2 / 7, 4 / 7]
    e = fiyat._yakinlik(hata, yas, 150)
    gun = [sum(a * np.abs(hata[k, d]).mean() for k, a in enumerate(agirlik)) for d in range(2)]
    for d, s in ((0, 0), (1, 13)):
        beklenen = 0.0
        for k, a in enumerate(agirlik):
            for d2 in range(2):
                for s2 in (s - 1, s, (s + 1) % 24):
                    beklenen += a / 6 * (1.25 * abs(hata[k, d2, s2]) / gun[d2] * gun[d] <= 150)
        assert e[d, s] == pytest.approx(beklenen)


def test_eminlik_yanilma_payiyla_artar():
    r = tahmin_et(gecmis_kur(fiyat.sentetik_gecmis()), 7)
    dizi = [np.array(r["eminlik"][str(tl)]) for tl in (100, 200, 300, 500)]
    assert all(x.shape == (7, 24) and (x >= 0).all() and (x <= 1 + 1e-9).all() for x in dizi)
    assert all((b >= a).all() for a, b in pairwise(dizi))
