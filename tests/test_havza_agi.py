"""Kolları birleşen akarsular: su dengesi, ortak plan, bağlantı denetimi ve proje dosyası."""

import json
from dataclasses import replace
from datetime import datetime
from itertools import product
from random import Random

import pytest

from hesplan.formuller import iz
from hesplan.kaskat import Baglanti, Kaskat, simule_kaskat
from hesplan.makine import Makine
from hesplan.planlayici import planla_kaskat
from hesplan.senaryo import Rezervuar, Santral, Senaryo, SenaryoHatasi
from hesplan.uygulama import model

BIRIM = 0.0036  # 1 m3/s debinin bir saatteki hm3 karşılığı


def santral(ad, giris, fiyat, dusu=100.0, turbin=2.0, maks=3, bas=1, makine=None, egri=None):
    """Hacimler BIRIM cinsinden: 1 birim, 1 m3/s'nin bir saatte getirdiği sudur."""
    return Senaryo(
        ad=ad,
        baslangic=datetime.fromisoformat("2026-01-01T00:00+03:00"),
        adim_saat=1,
        santral=Santral(dusu, 0.9, turbin, makine=makine),
        rezervuar=Rezervuar(0, maks * BIRIM, bas * BIRIM, son_min_hm3=0, dusu_egrisi=egri),
        giris_m3s=tuple(map(float, giris)),
        can_suyu_m3s=(0.0,) * len(giris),
        fiyat_tl_mwh=tuple(map(float, fiyat)),
    )


def iki_kol(fiyat, girisler=((1, 1, 0), (2, 0, 0), (0, 0, 0)), dusuler=(100.0, 60.0, 40.0), **ek):
    """Yukarı A ve Yukarı B, Aşağı'da birleşir. A'nın suyu bir saatte, B'ninki hemen gelir."""
    adlar = ("Yukarı A", "Yukarı B", "Aşağı")
    return Kaskat(
        "İki kol",
        tuple(
            santral(ad, g, fiyat, d, turbin=q, **ek)
            for ad, g, d, q in zip(adlar, girisler, dusuler, (2.0, 2.0, 3.0), strict=True)
        ),
        (Baglanti(1, (1.0,), 0, 2), Baglanti(0, (), 1, 2)),
    )


def test_iki_kolun_suyu_birlesir_elle():
    kaskat = iki_kol([1000] * 3, maks=9)
    # A 1-2-0, B 2-1-0 bırakır; A'dan dönem öncesi 1 m3/s yoldadır.
    # Aşağı'ya gelen: 1+2, 1+1, 2+0. Aşağı 2-2-2 türbinler, 1 savaklar.
    r = simule_kaskat(
        kaskat,
        [([1, 2, 0], [0] * 3), ([2, 1, 0], [0] * 3), ([2, 2, 2], [0, 0, 1])],
    )
    assert r.ustten_gelen_m3s == ((0, 0, 0), (0, 0, 0), (3, 2, 2))
    assert [x / BIRIM for x in r.santraller[2].hacim_hm3] == pytest.approx([2, 2, 1])
    assert r.yolda_ilk_hm3 == pytest.approx((BIRIM, 0))
    assert r.yolda_son_hm3 == pytest.approx((0, 0))  # A üçüncü saatte su bırakmadı
    assert r.hacim_artigi_m3 == pytest.approx(0, abs=1e-6)
    # 9,81 kN/m3 × 0,9 × debi × düşü, 1000 TL/MWh
    assert r.gelir_tl == pytest.approx(9.81 * 0.9 * (3 * 100 + 3 * 60 + 6 * 40), rel=1e-12)


def en_iyi_gelir_sayarak(fiyat, girisler, dusuler, gecmis, tavan=(2, 2, 3), maks=3, bas=1):
    """Bütün tam sayılı planları dener. Doldurulamayan su savaklanır; savak serbesttir ve suyun
    bekletilmesi yalnız gölün sınırıyla kısıtlıdır. Hesap motorundan hiçbir şey kullanmaz."""
    n = len(fiyat)

    def kollar(giris, q_maks):
        """(türbin, bırakılan) dizileri."""
        for q in product(range(q_maks + 1), repeat=n):
            for s in product(range(maks + 1), repeat=n):
                v = bas
                for t in range(n):
                    v += giris[t] - q[t] - s[t]
                    if not 0 <= v <= maks:
                        break
                else:
                    yield q, tuple(a + b for a, b in zip(q, s, strict=True))

    def gelir(q, h):
        return 9.81e-3 * 0.9 * h * sum(p * x for p, x in zip(fiyat, q, strict=True))

    def sade(liste, h):  # aynı suyu bırakan planlardan en çok kazandıranı yeter
        en = {}
        for q, b in liste:
            en[b] = max(en.get(b, -1e9), gelir(q, h))
        return en

    a, b = (sade(kollar(girisler[i], tavan[i]), dusuler[i]) for i in (0, 1))
    gelenler = {}
    for (x, gx), (y, gy) in product(a.items(), b.items()):
        gelen = tuple((gecmis if t == 0 else x[t - 1]) + y[t] for t in range(n))
        gelenler[gelen] = max(gelenler.get(gelen, -1e9), gx + gy)
    en = -1e9
    for gelen, ustteki in gelenler.items():
        toplam = [u + g for u, g in zip(gelen, girisler[2], strict=True)]
        # Alttaki santralde savak yalnız göl taşarken gerekir; türbin debisi seçilir
        durumlar = {bas: 0.0}
        for t in range(n):
            yeni = {}
            for v, para in durumlar.items():
                for q in range(tavan[2] + 1):
                    kalan = v + toplam[t] - q
                    for son in range(min(maks, kalan) + 1) if kalan >= 0 else ():
                        k = para + 9.81e-3 * 0.9 * dusuler[2] * fiyat[t] * q
                        yeni[son] = max(yeni.get(son, -1e9), k)
            durumlar = yeni
        en = max(en, ustteki + max(durumlar.values(), default=-1e9))
    return en


@pytest.mark.parametrize("tohum", range(12))
def test_ortak_plan_butun_planlar_sayilarak(tohum):
    r = Random(tohum)
    fiyat = [r.choice([-200, 300, 1000, 1700, 2900]) for _ in range(3)]
    girisler = [[r.randint(0, 2) for _ in range(3)] for _ in range(3)]
    dusuler = [r.choice([20.0, 60.0, 150.0]) for _ in range(3)]
    plan = planla_kaskat(iki_kol(fiyat, girisler, dusuler))
    beklenen = en_iyi_gelir_sayarak(fiyat, girisler, dusuler, gecmis=1)
    assert plan.gelir_tl == pytest.approx(beklenen, rel=1e-6, abs=1e-3)
    assert plan.hacim_artigi_m3 == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("nasil", ["sade", "uniteli", "goller"])
def test_listedeki_sira_sonucu_degistirmez(nasil):
    """Aynı ağ, santraller ters sırada yazılınca aynı planı verir."""
    makine = Makine("francis", 1, start_gideri_tl=5) if nasil != "sade" else None
    egri = ((0, 90.0), (3 * BIRIM, 100.0)) if nasil == "goller" else None
    girisler = [[1, 2, 1, 0, 1, 1], [1, 1, 1, 1, 0, 0], [0, 1, 0, 0, 1, 0]]
    duz = iki_kol([500, 900, 2500, 1200, 3000, 400], girisler, makine=makine, egri=egri)
    s, b = duz.santraller, duz.baglantilar
    ters = Kaskat("Ters", s[::-1], (replace(b[1], ust=1, alt=0), replace(b[0], ust=2, alt=0)))
    x, y = planla_kaskat(duz), planla_kaskat(ters)
    assert x.gelir_tl == pytest.approx(y.gelir_tl, rel=2e-3 if nasil == "goller" else 1e-6)
    assert not x.ihlal_var and not y.ihlal_var
    assert ters.sira == [1, 2, 0]


def test_baglanti_yeri_yazilmazsa_yukaridan_asagiya():
    s = [santral(ad, [1, 1], [100, 100]) for ad in "ABC"]
    zincir = Kaskat("Z", tuple(s), (Baglanti(0, ()), Baglanti(0, ())))
    assert [(b.ust, b.alt) for b in zincir.baglantilar] == [(0, 1), (1, 2)]
    assert zincir.su_yolu(0) == [0, 1, 2]


def test_baglantisiz_iki_nehir_ayri_ayri_cozulur():
    a, b = santral("A", [1, 1], [100, 300]), santral("B", [2, 0], [100, 300], dusu=50.0)
    ikisi = planla_kaskat(Kaskat("İki nehir", (a, b), (), kollu=True))
    ayri = [planla_kaskat(Kaskat(s.ad, (s,))).gelir_tl for s in (a, b)]
    assert ikisi.gelir_tl == pytest.approx(sum(ayri), rel=1e-9)


@pytest.mark.parametrize(
    "baglar, mesaj",
    [
        ([(0, 1), (0, 2)], "iki kola ayrılması desteklenmiyor"),
        ([(0, 1), (1, 0)], "Su kendi üstüne dönüyor: A, B"),
        ([(1, 1)], "kendisine bağlanamaz"),
        ([(0, 5)], "modeldeki bir santral olmalı"),
    ],
)
def test_desteklenmeyen_ag_cozulmez(baglar, mesaj):
    s = tuple(santral(ad, [1, 1], [100, 100]) for ad in "ABC")
    with pytest.raises(SenaryoHatasi, match=mesaj):
        Kaskat("K", s, tuple(Baglanti(0, (), u, a) for u, a in baglar))


def test_proje_dosyasi_gidis_donus():
    kaskat = iki_kol([500, 900, 2500])
    proje = json.loads(json.dumps(model.projeye_cevir(kaskat)))
    assert [s["bosaltim"] and s["bosaltim"]["hedef"] for s in proje["santraller"]] == [
        "s3",
        "s3",
        None,
    ]
    geri = model.kaskata_cevir(proje)
    assert geri.baglantilar == kaskat.baglantilar
    assert geri.santraller == kaskat.santraller
    assert model.calistir(proje)["ozet"]["gelir_tl"] == pytest.approx(
        planla_kaskat(kaskat).gelir_tl, rel=1e-9
    )


def test_tek_kol_eski_dosya_bicimiyle_yazilir():
    s = tuple(santral(ad, [1, 1], [100, 100]) for ad in "AB")
    proje = model.projeye_cevir(Kaskat("Z", s, (Baglanti(1, (2.0,)),)))
    assert proje["santraller"][1]["ulasim_saat"] == 1
    assert all("bosaltim" not in x and "kimlik" not in x for x in proje["santraller"])


@pytest.mark.parametrize(
    "bozan, mesaj",
    [
        (lambda s: s[0]["bosaltim"].update(hedef="yok"), "modelde yok"),
        (lambda s: s[1].update(kimlik="s1"), "ayrı bir kimliği"),
        (lambda s: s[2].update(bosaltim=dict(s[0]["bosaltim"], hedef="s1")), "kendi üstüne"),
        (lambda s: s[0].update(ulasim_saat=1), "ulasim_saat"),
    ],
)
def test_bozuk_proje_agi_reddedilir(bozan, mesaj):
    proje = model.projeye_cevir(iki_kol([1, 2, 3]))
    bozan(proje["santraller"])
    with pytest.raises(SenaryoHatasi, match=mesaj):
        model.kaskata_cevir(proje)


def test_hesap_izi_iki_kolu_da_yazar():
    kaskat = iki_kol([500, 900, 2500])
    plan = planla_kaskat(kaskat)
    seriler = [
        {
            "turbin": r.turbin_m3s,
            "savak": r.savak_m3s,
            "hacim": r.hacim_hm3,
            "guc": r.guc_mw,
            "gelir": r.gelir_adim_tl,
            "unite": r.unite,
            "ustten": plan.ustten_gelen_m3s[i],
        }
        for i, r in enumerate(plan.santraller)
    ]
    for t in range(3):
        z = iz(kaskat, seriler, 2, t, plan.gelir_tl)
        satir = next(s for s in z["satirlar"] if s["kimlik"] == "HES-KASKAT-01")
        assert satir["tutuyor"]
        assert "Yukarı A" in satir["not"] and "Yukarı B" in satir["not"]
