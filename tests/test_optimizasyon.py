"""İşletme optimizasyonu (docs/kararlar/0057). Beklenen değerler elle veya buradaki bağımsız sayımla bulunur."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from itertools import pairwise, product
from types import SimpleNamespace

import numpy as np
import pytest

from hesplan import optimizasyon
from hesplan.denetim import PlanBulunamadi, SenaryoHatasi, SureBitti
from hesplan.kaskat import Kaskat
from hesplan.makine import Makine, santral_gucu_mw
from hesplan.planlayici import CozumYok, planla
from hesplan.senaryo import Rezervuar, Santral, Senaryo
from hesplan.simulator import simule_et
from hesplan.uniteler import Unite, unite_gucleri_mw

TR = timezone(timedelta(hours=3))


def unite(ad="A", q=10.0, **ek):
    """Tek yükte (q) çalışan, verimi 0,9 olan ünite: açıkken gücü 9,81 x q x 50 x 0,9 / 1000 MW'tır."""
    taban = {"en_az_calisma_saat": 0, "en_az_durus_saat": 0, "turbin_tipi": "sabit"}
    return Unite(ad, q, 0.9, debi_min_m3s=q, **taban | ek)


def senaryo(uniteler, fiyat, adim=1.0, son=4.0, bas_saat=0, giris=0.0, **makine):
    n = len(fiyat)
    s = Santral(
        50, 0.9, sum(u.debi_maks_m3s for u in uniteler), makine=Makine(uniteler=uniteler, **makine)
    )
    return Senaryo(
        "deneme",
        datetime(2026, 1, 1, bas_saat, tzinfo=TR),
        adim,
        s,
        Rezervuar(1.0, 9.0, 5.0, son),
        (giris,) * n,
        (0.0,) * n,
        tuple(map(float, fiyat)),
    )


def uygun_mu(dizi, k, adim, gun_siniri):
    """Bir ünitenin aç kapa dizisi kurallara uyuyor mu? Programdan ayrı, blok blok sayım."""
    basta, sure = k["basta"], k["sure"]
    if any(x and t in k["kapali"] for t, x in enumerate(dizi)):
        return False
    bloklar, onceki = [[basta, sure, 0]], basta
    for t, x in enumerate(dizi):
        if x == onceki:
            bloklar[-1][1] += adim
        else:
            bloklar.append([x, adim, t])
            onceki = x
    for no, (acik, boy, bas) in enumerate(bloklar):
        son_blok = no == len(bloklar) - 1
        bitis = bas + round((boy - (sure if no == 0 else 0)) / adim)
        # Plan başlamadan dolmuş süre, ünite hemen duruyorsa planın ihlali değildir
        if acik and bitis > bas and boy > k["cok_calisma"] + 1e-9:
            return False
        if not acik:
            kapali = [t for t in k["kapali"] if bas <= t < bitis]
            # Kapalı saatten sonra duruş süresi yeniden başlar
            parca = [bas - 1, *kapali, bitis]
            # Ünite hemen açılıyorsa plandan önceki duruş planın ihlali değildir
            bosluk = [
                (b - a - 1) * adim + (sure if no == 0 and i == 0 else 0)
                for i, (a, b) in enumerate(pairwise(parca))
                if b - a > 1
            ]
            if max(bosluk, default=0) > k["cok_durus"] + 1e-9:
                return False
        en_az = k["az_calisma" if acik else "az_durus"]
        zorunlu = acik and bitis in k["kapali"]  # arıza en az süreyi beklemez
        if not son_blok and boy < en_az - 1e-9 and not zorunlu:
            return False
    acilis = [b for a, _, b in bloklar[1:] if a]
    return all(
        sum((b < gun_siniri) == once for b in acilis) <= k["baslatma"] for once in (True, False)
    )


@pytest.mark.parametrize("tohum", range(120))
def test_kurallarla_en_iyi_plan_butun_olasiliklarin_en_iyisidir(tohum):
    """İki ünitenin 7 adımdaki bütün aç kapa dizileri sayılır; en çok gelir programınkiyle aynıdır."""
    r = np.random.default_rng(tohum)
    n, adim, bas_saat = 7, float(r.choice([0.5, 1.0])), 0
    bas_saat = 24 - int(3 * adim) if r.random() < 0.5 else 0  # gün sınırı planın içinde olabilir
    gun_siniri = round((24 - bas_saat) / adim)
    fiyat = r.integers(-200, 4000, n).astype(float)
    kurallar, uniteler = [], []
    for ad, q in (("A", 10.0), ("B", 14.0)):
        az_c, az_d = adim * r.integers(0, 5), adim * r.integers(0, 4)
        ilk = int(r.integers(0, n))
        k = {
            "az_calisma": az_c,
            "az_durus": az_d,
            "cok_calisma": max(az_c, adim * r.integers(2, 6)),
            "cok_durus": max(az_d, adim * r.integers(3, 8)),
            "baslatma": int(r.integers(1, 3)),
            "basta": bool(r.integers(2)),
            "sure": adim * float(r.choice([0, 0.1, 0.5, 1, 1.7, 3])),  # adımın katı olmayabilir
            "kapali": {ilk, ilk + 1} if r.random() < 0.6 else set(),
            "su": float(r.choice([0, 3000])),
            "ac": float(r.integers(0, 3000)),
            "dur": float(r.integers(0, 1000)),
            "q": q,
        }
        # Sınırlar adımın katı olmayabilir, adımdan kısa da olabilir
        if r.random() < 0.3:
            k["cok_calisma"] = max(az_c, adim * float(r.choice([0.25, 0.5, 1.5, 2.7])))
        if r.random() < 0.15:
            k["cok_durus"] = max(az_d, adim * float(r.choice([0.5, 2.5, 4.4])))
        kurallar.append(k)
        uniteler.append(
            unite(
                ad,
                q,
                en_az_calisma_saat=az_c,
                en_az_durus_saat=az_d,
                en_cok_calisma_saat=k["cok_calisma"],
                en_cok_durus_saat=k["cok_durus"],
                en_cok_baslatma=k["baslatma"],
                baslangicta_calisiyor=k["basta"],
                bastaki_sure_saat=k["sure"],
                kapali_saatler=((ilk * adim, (ilk + 2) * adim),) if k["kapali"] else (),
                baslatma_su_m3=k["su"],
                start_gideri_tl=k["ac"],
                durdurma_gideri_tl=k["dur"],
            )
        )
    su_hakki = float(r.integers(3, 12)) * 10 * 3600 * adim  # m3
    s = senaryo(tuple(uniteler), fiyat, adim, 5.0 - su_hakki / 1e6, bas_saat)

    adaylar = []
    for k in kurallar:
        liste = []
        for d in product((False, True), repeat=n):
            if not uygun_mu(d, k, adim, gun_siniri):
                continue
            onceki = np.r_[k["basta"], d[:-1]].astype(bool)
            acilan = int((np.array(d) & ~onceki).sum())
            duran = int((~np.array(d) & onceki).sum())
            mw = 9.81 * k["q"] * 50 * 0.9 / 1000
            gelir = mw * adim * float(np.dot(d, fiyat)) - acilan * k["ac"] - duran * k["dur"]
            liste.append((gelir, sum(d) * k["q"] * 3600 * adim + acilan * k["su"]))
        adaylar.append(liste)
    gelirler = [a + b for (a, x), (b, y) in product(*adaylar) if x + y <= su_hakki + 1e-3]
    if not gelirler:
        with pytest.raises(CozumYok):
            planla(s)
        return
    plan = planla(s)
    assert not plan.ihlaller
    assert plan.gelir_tl == pytest.approx(max(gelirler), abs=max(2.0, 1e-4 * abs(max(gelirler))))


def test_simulator_kural_ihlallerini_kendisi_bulur():
    u = unite(
        en_cok_calisma_saat=2, en_cok_durus_saat=2, en_cok_baslatma=1, kapali_saatler=((5.5, 6.5),)
    )
    s = senaryo((u,), [1000] * 8)
    # Adım:     0  1   2   3  4  5   6  7
    acik = [10, 10, 10, 0, 0, 0, 10, 0]
    turler = {
        (i.tur, i.adim) for i in simule_et(s, acik, [0] * 8, [(float(q),) for q in acik]).ihlaller
    }
    assert ("ünite çok uzun çalıştı (A)", 2) in turler  # üçüncü saat
    assert ("kapalı saatte çalışıyor (A)", 6) in turler  # 5.30-6.30, 5. ve 6. adımı kapatır
    assert ("günlük açılış sınırı aşıldı (A)", 6) in turler  # 0. adımdan sonra ikinci açılış
    assert not any("çok uzun durdu" in t for t, _ in turler)  # 3 ve 4: iki saat; 5 kapalı


def test_ariza_plan_icinde_baslayan_calismayi_da_bitirir():
    """En az 3 saat çalışması gereken ünite, 1. saatte başlayacak arızadan önce 1 saat çalışabilir."""
    u = unite(en_az_calisma_saat=3, kapali_saatler=((1, 3),))
    plan = planla(senaryo((u,), [1000, 0, 0, 0], son=1.0))
    assert plan.turbin_m3s[0] == pytest.approx(10)
    assert not plan.ihlaller
    # Arıza yokken aynı erken kapanma ihlaldir
    s = senaryo((replace(u, kapali_saatler=()),), [1000, 0, 0, 0], son=1.0)
    r = simule_et(s, [10, 0, 0, 0], [0] * 4, [(10.0,), (0.0,), (0.0,), (0.0,)])
    assert [(i.tur, i.adim) for i in r.ihlaller] == [("ünite erken durdu (A)", 1)]


@pytest.mark.parametrize(("sure", "serbest"), [(0, False), (5 / 60, False), (1, True)])
@pytest.mark.parametrize("calisiyor", [True, False])
def test_bastaki_kisa_sure_tam_saat_sayilmaz(sure, serbest, calisiyor):
    """En az süre 1 saat. Çalışan ünite eksi fiyatta hemen durmak, duran ünite pahalı saatte hemen açılmak ister."""
    u = unite(
        en_az_calisma_saat=1 if calisiyor else 0,
        en_az_durus_saat=0 if calisiyor else 1,
        baslangicta_calisiyor=calisiyor,
        bastaki_sure_saat=sure,
    )
    s = senaryo((u,), [-1000 if calisiyor else 1000] * 2, son=1.0)
    plan = planla(s)
    assert not plan.ihlaller
    degisti = (plan.turbin_m3s[0] > 0) != calisiyor
    assert degisti == serbest
    ilk = 0.0 if calisiyor else 10.0
    r = simule_et(s, [ilk] * 2, [0, 0], [(ilk,)] * 2)
    assert bool(r.ihlaller) != serbest


def test_acilis_suyu_planda_ve_simulatorde_harcanir():
    """Bir açılış 3600 m3 ister: 1 saatlik adımda 1 m3/s. İki ünitenin suyu 2 saat çalışmaya yeter."""
    u = unite(baslatma_su_m3=3600)
    s = senaryo((u,), [100, 3000, 3000, 100], son=5 - (2 * 10 + 1) * 3600 / 1e6)
    plan = planla(s)
    assert [q > 0 for q in plan.turbin_m3s] == [False, True, True, False]
    assert plan.savak_m3s[1] == pytest.approx(1, abs=1e-5)
    eksik = simule_et(s, plan.turbin_m3s, [0] * 4, plan.unite_debisi_m3s)
    assert [i.tur for i in eksik.ihlaller] == ["açılış suyu geçmedi"]


def test_birlikte_calisan_unite_siniri():
    uniteler = (unite("A"), unite("B"))
    s = senaryo(uniteler, [3000, 3000], son=1.0)
    assert planla(s).unite == (2, 2)
    s = senaryo(uniteler, [3000, 3000], son=1.0, en_cok_unite=1)
    plan = planla(s)
    assert plan.unite == (1, 1)
    iki = simule_et(s, [20, 20], [0, 0], [(10.0, 10.0)] * 2)
    assert {i.tur for i in iki.ihlaller} == {"çok ünite birlikte çalışıyor"}


def test_isletme_tavani_verim_egrisini_degistirmez():
    tam = Unite("A", 20, 0.9, "francis")
    dar = replace(tam, isletme_maks_m3s=15.0)
    a, b = (Santral(50, 0.9, 20, makine=Makine(uniteler=(u,))) for u in (tam, dar))
    assert unite_gucleri_mw(a, [14.0]) == unite_gucleri_mw(b, [14.0])
    assert max(planla(senaryo((dar,), [3000] * 3, son=1.0)).turbin_m3s) == pytest.approx(15)
    s = senaryo((dar,), [3000], son=1.0)
    assert [i.tur for i in simule_et(s, [16], [0], [(16.0,)]).ihlaller] == [
        "ünite kapasitesi aşıldı (A)"
    ]
    with pytest.raises(SenaryoHatasi):
        replace(tam, isletme_maks_m3s=21.0)


def test_es_uniteler_tek_tek_yazilinca_guc_degismez():
    s = Santral(
        80, 0.91, 30, makine=Makine(turbin_tipi="francis", unite_sayisi=3, boru_kaybi_m=2.0)
    )
    t = optimizasyon.tek_tek(s)
    for n, q in ((1, 7.0), (2, 17.0), (3, 30.0)):
        ayri = [q / n if k < n else 0.0 for k in range(3)]
        assert sum(unite_gucleri_mw(t, ayri)) == pytest.approx(santral_gucu_mw(s, q, n), rel=1e-9)


# ---------------------------------------------------------------- ekran girdisi

GIRDI = {
    "ad": "Deneme",
    "akis_m3s": [12.0] * 12,
    "can_suyu_orani": 0.1,
    "santral": {
        "net_dusu_m": 80,
        "verim": 0.9,
        "turbin_maks_m3s": 40,
        "makine": {"turbin_tipi": "francis", "unite_sayisi": 2, "start_gideri_tl": 5000},
    },
    "rezervuar": {"min_hm3": 2, "maks_hm3": 8},
    "baslangic_hm3": 5,
    "son_hacim_hm3": 5,
    "ptf": None,
    "ortalama_fiyat_tl_mwh": 2800,
}


def girdi(**k):
    o = {"zaman": "2026-12-27T12:30", "adim_dk": 15, "gun": 1, "mod": "dengeli"}
    return GIRDI | {"optimizasyon": o | k}


def test_on_iki_bucukta_baslayan_ceyrek_saatlik_plan():
    r = optimizasyon.calistir(girdi())
    a = r["adimlar"]
    assert len(a) == 46  # 12:30'dan 24:00'e 11,5 saat
    assert (a[0]["zaman"][:16], a[1]["zaman"][:16]) == ("2026-12-27T12:30", "2026-12-27T12:45")
    assert len(r["saatler"]) == 12  # ilk saat yarım
    assert r["saatler"][0]["mwh"] == pytest.approx(a[0]["mwh"] + a[1]["mwh"])
    # Gelir = güç x süre x fiyat - açılış gideri. Su dengesi: 12 m3/s gelir, göl aynı kalır; onda biri
    # can suyudur ve baypastan geçer
    ciro = sum(x["mw"] * 0.25 * x["ptf"] for x in a)
    assert r["ozet"]["gelir_tl"] == pytest.approx(ciro - 5000 * r["ozet"]["baslatma"], abs=1)
    cikan = sum(x["turbin_m3s"] + x["savak_m3s"] for x in a) * 900 / 1e6
    assert cikan == pytest.approx(0.9 * 12 * 11.5 * 3600 / 1e6, abs=1e-4)
    assert r["ozet"]["baslatma"] == sum(x["tur"] == "basla" for x in r["olaylar"])
    # Fiyat üstünlüğü: su pahalı saatlere saklanır
    assert r["ozet"]["satis_ptf"] > r["ozet"]["ptf"]


@pytest.mark.parametrize(
    ("dk", "baslangic", "adim"), [(20, "12:40", 34), (30, "12:30", 23), (60, "13:00", 11)]
)
def test_baslangic_adima_yuvarlanir(dk, baslangic, adim):
    r = optimizasyon.kurallar(girdi(adim_dk=dk))
    assert r["bas"][11:16] == baslangic
    assert r["adim_sayisi"] == adim


def test_ariza_ve_kayitli_kural_plana_girer():
    r = optimizasyon.calistir(
        girdi(
            bugun=[{"kapali": [["2026-12-27T17:00", "2026-12-27T21:15"]]}, {"kullan": False}],
            kurallar=[{"min_m3s": 12, "maks_m3s": 16, "en_az_calisma_saat": 1}],
        )
    )
    for x in r["adimlar"]:
        a, b = x["uniteler_m3s"]
        assert b == 0
        assert a == 0 or 12 - 1e-6 <= a <= 16 + 1e-6
        if "17:00" <= x["zaman"][11:16] < "21:15":
            assert a == 0
    assert any(x["uniteler_m3s"][0] > 0 for x in r["adimlar"])
    assert r["kurallar"][1]["kapali"]


def test_turler_kendi_kurallarina_uyar():
    sinir = {"koruyucu": 1, "dengeli": 2, "agresif": 4}
    for mod, en_cok in sinir.items():
        r = optimizasyon.calistir(girdi(mod=mod, gun=2))
        acilis = {}
        for x in r["olaylar"]:
            if x["tur"] == "basla":
                k = x["unite"], x["zaman"][:10]
                acilis[k] = acilis.get(k, 0) + 1
        assert max(acilis.values()) <= en_cok
        if mod == "koruyucu":
            sureler = [x["sure_saat"] for x in r["olaylar"] if x["tur"] == "dur"]
            assert min(sureler) >= 4


def test_koruyucu_kayitli_uzun_sureyi_kisaltmaz():
    g = girdi(mod="koruyucu", kurallar=[{"en_az_calisma_saat": 6}, {"en_az_calisma_saat": 1}])
    metin = [" ".join(u["maddeler"]) for u in optimizasyon.kurallar(g)["uniteler"]]
    assert "en az 6 saat çalışır" in metin[0]
    assert "en az 4 saat çalışır" in metin[1]


def test_verim_bolgesi_elle_bulunanla_ayni():
    """Verim eğrisi: %40 yükte 0,72, %60'ta 0,90, %100'de 0,80. En iyinin %95'i 0,855'tir."""
    makine = {
        "turbin_tipi": "ozel",
        "unite_sayisi": 1,
        "en_az_debi_orani": 0.4,
        "verim_egrisi": [[0.4, 0.72], [0.6, 0.9], [1.0, 0.8]],
    }
    s = {"net_dusu_m": 50, "verim": 0.9, "turbin_maks_m3s": 10, "makine": makine}
    b = optimizasyon.uniteler(s)["uniteler"][0]["bolge"]
    assert b["en_iyi_m3s"] == pytest.approx(6, abs=0.05)
    assert b["alt_m3s"] == pytest.approx(4 + 2 * (0.855 - 0.72) / 0.18, abs=0.06)
    assert b["ust_m3s"] == pytest.approx(6 + 4 * (0.9 - 0.855) / 0.1, abs=0.06)
    assert b["en_iyi_mw"] == pytest.approx(9.81 * 6 * 50 * 0.9 / 1000, rel=0.01)


def test_engel_olan_kural_soylenir():
    """Göl dolu ve boşaltılamıyor değil: ünite 1 saatten çok duramaz ama 6 saat kapanmalı."""
    g = girdi(
        kurallar=[{"en_cok_calisma_saat": 1, "en_az_calisma_saat": 1, "en_cok_durus_saat": 1}] * 2,
        baslatma=0,
    )
    with pytest.raises(SenaryoHatasi, match="Engel olan kural"):
        optimizasyon.calistir(g)


@pytest.mark.parametrize(
    "ek",
    [
        {"adim_dk": 10},
        {"adim_dk": 15, "gun": 3},
        {"mod": "hizli"},
        {"zaman": "bozuk"},
        {"bugun": [{"kullan": False}, {"kullan": False}]},
        {"kurallar": [{"min_m3s": 18, "maks_m3s": 12}]},
        {"bugun": [{"kapali": [["2026-12-27T17:00", "2026-12-27T16:00"]]}]},
    ],
)
def test_gecersiz_girdi_anlasilir_hata_verir(ek):
    with pytest.raises(SenaryoHatasi):
        optimizasyon.calistir(girdi(**ek))


def test_saatlik_gelen_su_plana_girer():
    zaman = [f"2026-12-27T{h:02d}:00" for h in range(24)]
    r = optimizasyon.calistir(
        girdi(saatlik={"zaman": zaman, "gelen_m3s": [float(h) for h in range(24)]})
    )
    assert [x["gelen_m3s"] for x in r["saatler"]] == [float(h) for h in range(12, 24)]


@pytest.mark.parametrize("mod", ["koruyucu", "dengeli", "agresif"])
@pytest.mark.parametrize("yol", ["bakim", "kullanma"])
def test_calismayacak_unite_hicbir_turde_plani_bozmaz(mod, yol):
    ortak = {"debi_maks_m3s": 20, "verim": 0.9, "turbin_tipi": "francis"}
    b = {"kimlik": "B"} | ortak | ({"durum": "bakim"} if yol == "bakim" else {})
    g = girdi(
        mod=mod, bugun=[{}, {"kullan": yol == "bakim"}], kurallar=[{}, {"en_cok_durus_saat": 1}]
    )
    g["santral"] = g["santral"] | {"makine": {"uniteler": [{"kimlik": "A"} | ortak, b]}}
    r = optimizasyon.calistir(g)
    assert all(x["uniteler_m3s"][1] == 0 for x in r["adimlar"])
    assert any(x["uniteler_m3s"][0] > 0 for x in r["adimlar"])


def test_yasak_bolge_calisma_araligiyla_kesisir():
    """Ünite 4-20 m3/s, 8-12 yasak."""
    u = {"kimlik": "A", "debi_min_m3s": 4, "debi_maks_m3s": 20, "verim": 0.9}
    u |= {"turbin_tipi": "sabit", "yasak_bolgeler": [[8, 12]]}

    def coz(alt, ust):
        g = girdi(kurallar=[{"min_m3s": alt, "maks_m3s": ust}])
        g["santral"] = g["santral"] | {"turbin_maks_m3s": 20, "makine": {"uniteler": [u]}}
        return {x["uniteler_m3s"][0] for x in optimizasyon.calistir(g)["adimlar"]} - {0.0}

    with pytest.raises(SenaryoHatasi, match="yasak bölgede"):
        coz(10, 11)
    assert min(coz(10, 15)) >= 12 - 1e-6
    assert all(6 - 1e-6 <= q <= 8 + 1e-6 or 12 - 1e-6 <= q <= 14 + 1e-6 for q in coz(6, 14))


@pytest.mark.parametrize(("adim", "acik"), [(1.0, 0), (0.25, 1)])
def test_adimdan_kisa_calisma_suresi(adim, acik):
    """En çok 15 dakika çalışabilen ünite 60 dakikalık adımda açılmaz, 15 dakikalıkta bir adım çalışır."""
    fiyat = [3000] + [-50] * 3
    plan = planla(senaryo((unite(en_cok_calisma_saat=0.25),), fiyat, adim))
    assert not plan.ihlaller
    assert sum(q > 0 for d in plan.unite_debisi_m3s for q in d) == acik


@pytest.mark.parametrize(("adim", "acik"), [(1.0, 4), (0.25, 2)])
def test_adimdan_kisa_durus_suresi(adim, acik):
    """En çok 15 dakika durabilen ünite 60 dakikalık adımda hiç duramaz, 15 dakikalıkta bir atlayarak durur."""
    plan = planla(senaryo((unite(en_cok_durus_saat=0.25),), [-100] * 4, adim))
    assert not plan.ihlaller
    assert sum(q > 0 for d in plan.unite_debisi_m3s for q in d) == acik


def test_adimdan_kisa_sure_ekranda_soylenir():
    g = girdi(adim_dk=60, kurallar=[{"en_cok_calisma_saat": 0.25, "en_az_calisma_saat": 0}])
    maddeler = optimizasyon.kurallar(g)["uniteler"][0]["maddeler"]
    assert any("60 dakikalık adımdan kısa: ünite çalışamaz" in m for m in maddeler)


def test_elle_yazilan_son_hacim_gevsetilmez():
    """23:00-24:00 arası 1 m3/s: göl 4 hm3'ten en çok 4,0036 hm3'e çıkar; 5 hm3 için 0,9964 eksiktir."""
    g = girdi(zaman="2026-12-27T23:00", adim_dk=60)
    g |= {"baslangic_hm3": 4.0, "akis_m3s": [1.0] * 12, "can_suyu_orani": 0.0}
    g["rezervuar"] = g["rezervuar"] | {"min_hm3": 2.0, "maks_hm3": 8.0}
    for is_ in (optimizasyon.kurallar, optimizasyon.calistir):
        with pytest.raises(SenaryoHatasi, match=r"5,0000.*4,0036 hm³ olur, 0,9964 hm³ eksik"):
            is_(g | {"son_hacim_hm3": 5.0})
    # Ulaşılabilir hedef aynen uygulanır
    r = optimizasyon.calistir(g | {"son_hacim_hm3": 4.003})
    assert r["adimlar"][-1]["hacim_hm3"] >= 4.003 - 1e-6


def test_mevsimden_gelen_son_hacim_inerse_soylenir(monkeypatch):
    g = girdi(zaman="2026-12-27T23:00", adim_dk=60)
    g |= {"baslangic_hm3": 4.0, "akis_m3s": [1.0] * 12, "can_suyu_orani": 0.0}
    g["rezervuar"] = g["rezervuar"] | {"min_hm3": 2.0, "maks_hm3": 8.0}
    assert optimizasyon.kurallar(g | {"son_hacim_hm3": 4.0})["son_uyari"] is None
    monkeypatch.setattr(optimizasyon.isletme, "_son_hacim", lambda *a: 4.05)
    uyari = optimizasyon.kurallar(g | {"son_hacim_hm3": None})["son_uyari"]
    assert "4,0500" in uyari and "4,0036" in uyari


def test_saatlik_ve_gunluk_su_ayni_olcume_baglanir():
    """Normal 10, bugünkü ölçüm 20 m3/s, geçmiş 7 ve gelecek 2 gün yağışsız: bugün 20, günde 1.728.000 m3."""
    from hesplan.uygulama.sunucu import ISLEMLER

    zaman = [
        (datetime(2026, 12, 20) + timedelta(hours=h)).isoformat("T", "minutes") for h in range(216)
    ]
    su = {"akis_m3s": [10.0] * 12, "bugunku_akis_m3s": 20.0, "olcum_tarihi": "2026-12-27"}
    hava = {"zaman": zaman, "yagis_mm": [0.0] * 216, "sicaklik": [8.0] * 216}
    s = ISLEMLER["saatlik_akis"]({"su": su, "hava": hava, "alan_km2": 100.0})
    gun = {
        g: [q for z, q in zip(s["zaman"], s["gelen_m3s"], strict=True) if z[:10] == g]
        for g in ("2026-12-27", "2026-12-28")
    }
    assert sum(gun["2026-12-27"]) * 3600 == pytest.approx(1_728_000, rel=1e-9)
    yarin = 10 * (1 + np.exp(-0.1))
    assert np.mean(gun["2026-12-28"]) == pytest.approx(yarin)
    # Plan ertesi gün başlasa da ölçüm kendi gününde kalır
    gunler = [datetime(2026, 12, 28).date()]
    assert optimizasyon.isletme.su_tahmini(su, gunler)["orta"] == pytest.approx([yarin])
    # Çok eski ölçüm kullanılmaz
    eski = su | {"olcum_tarihi": "2026-06-01"}
    assert optimizasyon.isletme.su_tahmini(eski, gunler)["orta"] == pytest.approx([10.0])


def _gecmis(son_gun):
    """100 günlük geçmiş; fiyat hafta günü ve saatle değişir, küçük bir oynama da vardır."""
    r, ilk = np.random.default_rng(3), son_gun - timedelta(days=99)
    f = [
        2000 + 100 * ((ilk.weekday() + g) % 7) + 40 * abs(12 - s) + r.normal(0, 60)
        for g in range(100)
        for s in range(24)
    ]
    return {"ilk_gun": f"{ilk:%Y-%m-%d}T00:00+03:00", "fiyat_tl_mwh": f}


@pytest.mark.parametrize("fark", [-3, -1, 0])
def test_haftalik_tablo_ile_plan_ayni_fiyati_kullanir(fark):
    """Tablo 27 Aralık'ta başlar; geçmiş 3 gün eski, dünkü veya ilk günü de içeriyor olabilir."""
    ilk = datetime(2026, 12, 27)
    ptf = _gecmis(ilk + timedelta(days=fark))
    t = optimizasyon.isletme.ptf_tablosu({"ptf": ptf, "ilk": "2026-12-27", "gun": 7})
    assert [g["tarih"] for g in t["gunler"]] == [
        f"{ilk + timedelta(days=i):%Y-%m-%d}" for i in range(7)
    ]
    assert [g["durum"] for g in t["gunler"]] == ["kesin" if fark == 0 else "tahmin"] + [
        "tahmin"
    ] * 6
    assert t["eski_gun"] == max(0, -fark - 1)
    assert t["gunler"][5]["tur"] != "Normal gün"  # 1 Ocak
    if fark == 0:
        assert t["gunler"][0]["fiyat"] == ptf["fiyat_tl_mwh"][-24:]
        assert t["gunler"][0]["eminlik"] is None
    g = girdi(zaman="2026-12-27T00:00", adim_dk=30, gun=7) | {"ptf": ptf}
    r = optimizasyon.calistir(g)
    assert len(r["adimlar"]) == 336
    assert [x["ptf"] for x in r["saatler"]] == pytest.approx(
        [x for d in t["gunler"] for x in d["fiyat"]]
    )
    # Kurallar gün sınırlarında da tutar: her gün en çok iki açılış
    acilis = [x["zaman"][:10] for x in r["olaylar"] if x["tur"] == "basla" and x["unite"] == "U1"]
    assert max(acilis.count(d) for d in acilis) <= 2


def test_on_fiyat_kesin_sayilmaz():
    ptf = _gecmis(datetime(2026, 12, 27)) | {"on_gun": "2026-12-27"}
    g = optimizasyon.isletme.ptf_tablosu({"ptf": ptf, "ilk": "2026-12-27", "gun": 2})["gunler"]
    assert (g[0]["durum"], g[0]["eminlik"], g[0]["fiyat"]) == (
        "on",
        None,
        ptf["fiyat_tl_mwh"][-24:],
    )

    def kaynak(ilk):
        return optimizasyon.isletme.fiyat_tahmini(ptf, None, ilk, 1)["kaynak"]

    assert "27.12 fiyatı kesinleşmedi" in kaynak(date(2026, 12, 27))
    assert "kesinleşmedi" not in kaynak(date(2026, 12, 26))


# ---------------------------------------------------------------- ortak plan


def ortak_isler(monkeypatch, senaryolar):
    """`ortak`a ekran girdisi yerine hazır senaryolar verir; su yolu ve can suyu kuralları aynen çalışır."""
    dengeli = optimizasyon.MODLAR["dengeli"]
    isler = [
        optimizasyon._Is(s, dengeli, round(60 * s.adim_saat), s.baslangic, {"birlikte": None})
        for s in senaryolar
    ]
    sira = iter(isler)
    monkeypatch.setattr(optimizasyon, "_hazirla", lambda *_: next(sira))
    return [{"ad": s.ad, "son_hacim_hm3": 1.0, "optimizasyon": {}} for s in senaryolar]


@pytest.mark.parametrize("en_az", [0, 3])
def test_ortak_plan_butun_acma_kapama_dizilerinin_en_iyisi(monkeypatch, en_az):
    """İki santral, 9 saat, 2 saat yolculuk, 20:00'de başlar: 2^18 dizinin hepsi burada ayrıca denenir."""
    n, gecikme, hm3 = 9, 2, 0.0036
    fiyat = np.array([900, 3000, 2500, 400, 300, 2800, 2600, 500, 1500.0])
    # Üstte 5 saatlik su var. Alttaki göl küçük: üstten geleni bir-iki saatten çok tutamaz
    bas = {"baslangicta_calisiyor": False, "bastaki_sure_saat": 9.0, "en_az_calisma_saat": en_az}
    ust = senaryo((unite("Ü", 10, **bas),), fiyat, son=5.0 - 5 * 10 * hm3, bas_saat=20)
    alt = senaryo((unite("L", 12, **bas),), fiyat, son=5.0, bas_saat=20)
    alt = replace(alt, ad="alt", rezervuar=Rezervuar(4.98, 5.06, 5.0, 5.0))
    ust, alt = (
        replace(s, santral=replace(s.santral, savak_maks_m3s=0.0, net_dusu_m=h))
        for s, h in ((ust, 50), (alt, 30))
    )
    g = ortak_isler(monkeypatch, [ust, alt])
    r = optimizasyon.ortak(
        {"santraller": g, "baglantilar": [{"ust": 0, "alt": 1, "ulasim_saat": gecikme}]}
    )

    diziler = np.array(list(product((0, 1), repeat=n)))

    def sureli(d):  # açılan ünite plan bitmeden durursa en az süreyi doldurmuş olmalı
        bloklar = "".join(map(str, d)).split("0")
        son = len(bloklar) - 1
        return all(not b or len(b) >= en_az or i == son for i, b in enumerate(bloklar))

    uygun = diziler[[sureli(d) for d in diziler]]
    hacim_u = 5 - np.cumsum(uygun, axis=1) * 10 * hm3
    ustler = uygun[(hacim_u.min(axis=1) >= 1 - 1e-9) & (hacim_u[:, -1] >= 5 - 50 * hm3 - 1e-9)]
    en_iyi = -np.inf
    k = 9.81e-3 * 0.9
    for u in ustler:
        gelen = np.r_[[0] * gecikme, 10 * u[:-gecikme]]  # plandan önce yolda su yok
        v = 5 + np.cumsum(gelen - 12 * uygun, axis=1) * hm3
        iyi = (v.min(axis=1) >= 4.98 - 1e-9) & (v.max(axis=1) <= 5.06 + 1e-9)
        iyi &= v[:, -1] >= 5.0 - 1e-9
        if iyi.any():
            altin = (uygun[iyi] @ fiyat).max()
            en_iyi = max(en_iyi, k * (10 * 50 * (u @ fiyat) + 12 * 30 * altin))
    assert en_iyi > 0
    assert r["gelir_tl"] == pytest.approx(en_iyi, rel=1e-3)
    # Alttakine giden su, üsttekinin iki saat önce bıraktığıdır; iki göl de her adımda dengededir
    a, b = r["santraller"]
    birakilan = [x["turbin_m3s"] + x["savak_m3s"] for x in a["adimlar"]]
    assert b["ustten_m3s"] == pytest.approx([0, 0, *birakilan[:-2]])
    v = 5.0
    for x in b["adimlar"]:
        v += (x["gelen_m3s"] - x["turbin_m3s"] - x["savak_m3s"]) * hm3
        assert x["hacim_hm3"] == pytest.approx(v, abs=1e-6)
    if r["ayri_tl"] is not None:
        assert r["gelir_tl"] >= r["ayri_tl"]


def test_ortak_planda_ara_havzanin_suyu_iki_kez_sayilmaz():
    """Alttaki santralin akışı üsttekini de içerir: 12 + 8 = 20 m3/s. Toplam su bundan çok olamaz."""
    o = {"zaman": "2026-12-27T00:00", "adim_dk": 60, "gun": 1, "sakla": True}
    ust = GIRDI | {"ad": "Üst", "optimizasyon": o}
    alt = GIRDI | {"ad": "Alt", "akis_m3s": [20.0] * 12, "optimizasyon": o}
    r = optimizasyon.ortak(
        {"santraller": [ust, alt], "baglantilar": [{"ust": 0, "alt": 1, "ulasim_saat": 2}]}
    )
    a, b = r["santraller"]
    cikan = [x["turbin_m3s"] + x["savak_m3s"] for x in a["adimlar"]]
    # Can suyu yatağa ayrıca bırakılır: 1,2 m3/s. Yoldaki su, üsttekinin doğal akışı 12 m3/s'dir
    beklenen = [12, 12, *[x + 1.2 for x in cikan[:-2]]]
    assert b["ustten_m3s"] == pytest.approx(beklenen, abs=1e-6)
    assert [x["gelen_m3s"] for x in b["adimlar"]] == pytest.approx(
        [8 + x for x in beklenen], abs=1e-6
    )
    # Karneye giden kayıt aynı planı yeniden kurar
    from hesplan import hafta_karnesi

    k = b["karne_kaydi"]
    assert k["ustten"] == ["Üst"]
    s = simule_et(hafta_karnesi._senaryo(k), k["turbin_m3s"], k["savak_m3s"], k["unite_debisi_m3s"])
    assert s.gelir_tl == pytest.approx(b["ozet"]["gelir_tl"]) and not s.ihlaller


def test_ortak_plan_tek_santralle_veya_farkli_saatle_kurulmaz():
    o = {"zaman": "2026-12-27T00:00", "adim_dk": 60, "gun": 1}
    with pytest.raises(SenaryoHatasi, match="en az iki"):
        optimizasyon.ortak({"santraller": [GIRDI | {"optimizasyon": o}], "baglantilar": []})
    iki = [
        GIRDI | {"optimizasyon": o | {"zaman": z}} for z in ("2026-12-27T00:00", "2026-12-27T05:00")
    ]
    with pytest.raises(SenaryoHatasi, match="aynı saatten"):
        optimizasyon.ortak({"santraller": iki, "baglantilar": []})


def test_ortak_planda_alttakinin_can_suyu_azaltilmaz():
    """İkisinin doğal akışı 12 m3/s, ara havza yok. Üst can suyu 1,2, alt 3 m3/s, yol 2 saat."""
    o = {"zaman": "2026-12-27T00:00", "adim_dk": 60, "gun": 1, "sakla": True}
    ust = GIRDI | {"ad": "Üst", "optimizasyon": o}
    alt = GIRDI | {"ad": "Alt", "can_suyu_orani": 0.25, "optimizasyon": o}
    r = optimizasyon.ortak(
        {"santraller": [ust, alt], "baglantilar": [{"ust": 0, "alt": 1, "ulasim_saat": 2}]}
    )
    a, b = r["santraller"]
    assert b["karne_kaydi"]["can_suyu_m3s"] == pytest.approx([3.0] * 24)
    cikan = [x["turbin_m3s"] + x["savak_m3s"] + 1.2 for x in a["adimlar"]]
    gelen = [12, 12, *cikan[:-2]]
    assert b["ustten_m3s"] == pytest.approx(gelen, abs=1e-6)
    # Su dengesi: göl 5 hm3 ile başlar; can suyu yatağa ayrıca bırakılır
    kalan = 5 + 0.0036 * sum(
        q - x["turbin_m3s"] - x["savak_m3s"] - 3 for q, x in zip(gelen, b["adimlar"], strict=True)
    )
    assert b["adimlar"][-1]["hacim_hm3"] == pytest.approx(kalan, abs=1e-6)


def _iki_saatlik_su(monkeypatch, mod):
    """Üstte iki saatlik su var. Fiyat 3000, 2000, 2500; ünite 4,4145 MW, açılış 1500 TL."""
    fiyat, hm3 = [3000, 2000, 2500], 0.0036
    bas = {"baslangicta_calisiyor": False, "bastaki_sure_saat": 9.0}
    ust = senaryo((unite("Ü", 10, start_gideri_tl=1500, **bas),), fiyat, son=5 - 20 * hm3)
    alt = replace(senaryo((unite("L", 10, start_gideri_tl=1e6, **bas),), fiyat, son=1.0), ad="alt")
    santraller = ortak_isler(monkeypatch, [ust, alt])
    hazir = optimizasyon._hazirla
    monkeypatch.setattr(
        optimizasyon, "_hazirla", lambda *a: replace(hazir(*a), mod=optimizasyon.MODLAR[mod])
    )
    return {"santraller": santraller, "baglantilar": [{"ust": 0, "alt": 1, "ulasim_saat": 0}]}


# Ayrı iki saat: 4,4145 x 5500 - 2 x 1500 = 21.279,75. Art arda iki saat: 4,4145 x 5000 - 1500 = 20.572,50
AYRI_SAATLER, ART_ARDA = 21279.75, 20572.5


@pytest.mark.parametrize(("mod", "beklenen"), [("koruyucu", ART_ARDA), ("dengeli", AYRI_SAATLER)])
def test_ortak_ve_ayri_plan_ayni_olcuyle_kiyaslanir(monkeypatch, mod, beklenen):
    """Koruyucu türde ikinci açılış 3000 sayılır, kazancı 2207 TL'dir: geliri yüksek plan yine seçilmez."""
    g = _iki_saatlik_su(monkeypatch, mod)

    def gercek_giderle(isler, kaskat):
        return optimizasyon.yurut(
            kaskat,
            lambda k, s: optimizasyon.planla_kaskat(Kaskat(s.ad, (s,))).santraller[0].plan,
        )

    monkeypatch.setattr(optimizasyon, "_tek_tek_coz", gercek_giderle)
    r = optimizasyon.ortak(g)
    assert r["ayri_tl"] == pytest.approx(AYRI_SAATLER)
    assert r["gelir_tl"] == pytest.approx(beklenen)
    if mod == "koruyucu":
        assert not r["ayri_secildi"]


def test_ortak_cozucunun_suresi_biterse_tek_tek_plan_kullanilir(monkeypatch):
    g = _iki_saatlik_su(monkeypatch, "dengeli")
    asil = optimizasyon.planla_kaskat

    def suresi_biten(k, en_cok=1):
        if len(k.santraller) > en_cok:
            raise SureBitti("Süre içinde plan bulunamadı")
        return asil(k)

    monkeypatch.setattr(optimizasyon, "planla_kaskat", suresi_biten)
    r = optimizasyon.ortak(g)
    assert r["ayri_secildi"] and r["cozum_farki"] is None
    assert r["gelir_tl"] == r["ayri_tl"] == pytest.approx(AYRI_SAATLER)
    # İkisinin de süresi biterse neden süredir, kurallar değil
    g = _iki_saatlik_su(monkeypatch, "dengeli")
    monkeypatch.setattr(optimizasyon, "planla_kaskat", lambda k: suresi_biten(k, 0))
    with pytest.raises(SureBitti, match="Süre içinde"):
        optimizasyon.ortak(g)


def test_ortak_planda_su_gercekten_yetmezse_eksik_yazilir(monkeypatch):
    # Hiç su gelmiyor, alttaki göl en düşük seviyede ve can suyu 3 m3/s
    fiyat = [1000.0] * 3
    ust, alt = senaryo((unite("Ü"),), fiyat, son=5.0), senaryo((unite("L"),), fiyat, son=1.0)
    ust = replace(ust, rezervuar=Rezervuar(5.0, 9.0, 5.0, 5.0))
    alt = replace(alt, ad="alt", rezervuar=Rezervuar(1, 9, 1, 1), can_suyu_m3s=(3.0,) * 3)
    g = ortak_isler(monkeypatch, [ust, alt])
    with pytest.raises(PlanBulunamadi, match="alt: .*Can suyu 3 adımda yetmiyor.*3.000 m3/s"):
        optimizasyon.ortak(
            {"santraller": g, "baglantilar": [{"ust": 0, "alt": 1, "ulasim_saat": 0}]}
        )


def test_cozucu_sure_bitince_olanaksiz_demez(monkeypatch):
    from hesplan import unite as u

    monkeypatch.setattr(u, "SURE_SINIRI_S", 0.0)
    monkeypatch.setattr(u, "milp", lambda *a, **k: SimpleNamespace(status=1, x=None, message=""))
    with pytest.raises(SureBitti):
        optimizasyon.calistir(girdi())


def test_ortak_planda_can_suyu_gecikmeli_dogal_akisa_gore():
    """Akış ikinci saatte 12'den 1 m3/s'ye iner, yol 2 saat: alta 12, 12, 12, 1... varır; hedef 3 m3/s."""
    zaman = [f"2026-12-27T{h:02}:00" for h in range(24)]
    saatlik = {"zaman": zaman, "gelen_m3s": [12.0] + [1.0] * 23}
    o = {"zaman": "2026-12-27T00:00", "adim_dk": 60, "gun": 1, "sakla": True, "saatlik": saatlik}
    ust = GIRDI | {"ad": "Üst", "son_hacim_hm3": 4.5, "optimizasyon": o}
    alt = ust | {"ad": "Alt", "can_suyu_orani": 0.25}
    r = optimizasyon.ortak(
        {"santraller": [ust, alt], "baglantilar": [{"ust": 0, "alt": 1, "ulasim_saat": 2}]}
    )
    a, b = r["santraller"]
    assert a["karne_kaydi"]["can_suyu_m3s"] == pytest.approx([1.2] + [1.0] * 23)
    assert b["karne_kaydi"]["can_suyu_m3s"] == pytest.approx([3.0] * 3 + [1.0] * 21)


def _hedefli_iki_gol(alt_hedef):
    """İkisine de 1 m3/s doğal akış, ara havza ve can suyu yok. Üst 6 hm3 (en az 5), alt 5 hm3 ile başlar."""
    o = {"zaman": "2026-12-27T00:00", "adim_dk": 60, "gun": 1}
    taban = GIRDI | {"akis_m3s": [1.0] * 12, "can_suyu_orani": 0, "optimizasyon": o}
    ust = taban | {"ad": "Üst", "baslangic_hm3": 6, "rezervuar": {"min_hm3": 5, "maks_hm3": 9}}
    alt = taban | {"ad": "Alt", "son_hacim_hm3": alt_hedef}
    alt["rezervuar"] = {"min_hm3": 2, "maks_hm3": 9}
    baglantilar = [{"ust": 0, "alt": 1, "ulasim_saat": 0}]
    return {"santraller": [ust, alt], "baglantilar": baglantilar}


def test_alttakinin_hedefi_ustten_gelen_suyla_tutulur():
    g = _hedefli_iki_gol(5.2)
    # Tek başına en çok 5 + 1 x 86400 / 10^6 = 5,0864 hm3 olabilirdi
    with pytest.raises(SenaryoHatasi, match="5,0864"):
        optimizasyon.calistir(g["santraller"][1])
    a, b = (x["adimlar"] for x in optimizasyon.ortak(g)["santraller"])
    assert a[-1]["hacim_hm3"] >= 5 - 1e-6 and b[-1]["hacim_hm3"] >= 5.2 - 1e-6
    cikan = 0.0036 * sum(x["turbin_m3s"] + x["savak_m3s"] for x in b)
    assert a[-1]["hacim_hm3"] + b[-1]["hacim_hm3"] == pytest.approx(11.0864 - cikan, abs=1e-6)


def test_alttakinin_tutulamayan_hedefi_eksigiyle_yazilir():
    # Üstteki en çok 6 + 0,0864 - 5 = 1,0864 hm3 bırakır: alt en çok 6,0864, hedef 6,2 hm3
    with pytest.raises(PlanBulunamadi, match="Son hacim hedefi 0.1136 hm3 eksik"):
        optimizasyon.ortak(_hedefli_iki_gol(6.2))
