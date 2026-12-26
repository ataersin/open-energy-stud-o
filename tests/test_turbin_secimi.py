"""Beklenen değerler elle veya yayımlanmış sınırlardan bulunur (docs/kararlar/0051)."""

import math
from dataclasses import replace

import numpy as np
import pytest

from hesplan import turbin_secimi
from hesplan.degisken_dusu import planla_degisken
from hesplan.denetim import SenaryoHatasi
from hesplan.kaskat import Kaskat
from hesplan.makine import Makine, santral_gucu_mw
from hesplan.planlayici import planla_kaskat
from hesplan.senaryo import Rezervuar, Santral
from hesplan.verim import dusulu_verim, goreli_verim


@pytest.mark.parametrize(
    ("dusu", "debi", "uygun"),
    [
        (600, 2, {"pelton"}),
        (120, 20, {"pelton", "francis"}),
        (100, 200, {"francis"}),
        (30, 60, {"francis", "kaplan", "uskur"}),
        (8, 100, {"kaplan", "uskur"}),
        (15, 2, {"kaplan", "uskur", "capraz"}),
        (40, 0.1, {"capraz"}),
        (1500, 5, set()),
    ],
)
def test_noktaya_uygun_tipler(dusu, debi, uygun):
    assert {
        t for t in turbin_secimi.TIP_SIRASI if not turbin_secimi.aday(t, debi, dusu)["neden"]
    } == uygun


def test_francis_devri_ve_capi_elle():
    # 80 m, 30 m3/s: nQE = 1,924/80^0,512 = 0,2041; n = 0,2041 (784,8)^0,75 / sqrt(30) = 5,525 dev/s
    # 50/5,525 = 9,05 -> 9 çift kutup, 333,3 dev/dk; nQE = 5,5556 x 5,4772 / 148,27 = 0,20523
    # çap = 84,5 (0,31 + 2,488 x 0,20523) sqrt(80) / 333,33 = 1,860 m
    a = turbin_secimi.aday("francis", 30, 80)
    assert a["devir_dk"] == pytest.approx(3000 / 9)
    assert a["nqe"] == pytest.approx(0.20523, abs=2e-4)
    assert a["cap_m"] == pytest.approx(1.860, abs=2e-3)


def test_harita_ile_nokta_denetimi_ayni_sonucu_verir():
    h = turbin_secimi.harita()
    for tip, satirlar in h.items():
        assert len(satirlar) == 48, tip  # düşü aralığının tamamında çalışan bir debi vardır
        for dusu, az, cok in satirlar[4:-4:8]:
            orta = math.sqrt(az * cok)
            assert not turbin_secimi.aday(tip, orta, dusu * 1.0001)["neden"], (tip, dusu)
            if cok < 900:
                assert turbin_secimi.aday(tip, cok * 1.3, dusu)["neden"], (tip, dusu)


def test_yillik_uretim_elle():
    # Yarı yıl 10, yarı yıl 3 m3/s; 100 m. Pelton, 1 ünite, 2 jet, 10 m3/s.
    # Tepe 0,664: x=1 -> 1 - 1,36 (0,336/0,664)^6,4; x=0,3 -> 1 - 1,36 (0,364/0,664)^6,4
    tam = 1 - 1.36 * (0.336 / 0.664) ** 6.4
    az = 1 - 1.36 * (0.364 / 0.664) ** 6.4
    beklenen = 8760 * 9.81e-3 * 100 * 0.90 * 0.96 * (10 * tam + 3 * az) / 2
    r = turbin_secimi.yillik("pelton", 1, 10, 100, np.r_[np.full(50, 10.0), np.full(50, 3.0)], 2)
    assert r["enerji_mwh"] == pytest.approx(beklenen, rel=1e-4)
    assert r["kullanilan_su"] == 1
    # En az yükün altındaki su kullanılamaz: 0,9 < %10 x 10
    r = turbin_secimi.yillik("pelton", 1, 10, 100, np.r_[np.full(50, 10.0), np.full(50, 0.9)], 2)
    assert r["kullanilan_su"] == pytest.approx(10 / 10.9)


def test_az_suda_iki_unite_tekten_cok_uretir():
    g = {"debi_m3s": 60, "dusu_m": 80, "sureklilik_m3s": np.linspace(100, 5, 101).tolist()}
    r = turbin_secimi.karsilastir(g)
    francis = {s["unite"]: s for s in r["satirlar"] if s["tip"] == "francis"}
    # Tek ünite 24 m3/s altında duramaz, iki ünite 12'ye kadar iner
    assert francis[1]["en_az_m3s"] == pytest.approx(24)
    assert francis[2]["en_az_m3s"] == pytest.approx(12)
    assert francis[2]["enerji_mwh"] > francis[1]["enerji_mwh"]
    en_cok = max(s.get("enerji_mwh", 0) for s in r["satirlar"])
    secilen = next(
        s
        for s in r["satirlar"]
        if (s["tip"], s["unite"]) == (r["oneri"]["tip"], r["oneri"]["unite"])
    )
    assert secilen["enerji_mwh"] >= 0.985 * en_cok
    assert not any(
        s.get("enerji_mwh", 0) >= 0.985 * en_cok and s["unite"] < secilen["unite"]
        for s in r["satirlar"]
    )
    with pytest.raises(SenaryoHatasi, match="pozitif"):
        turbin_secimi.karsilastir(g | {"dusu_m": 0})


def test_dusu_etkisi_yayimlanmis_sinirlara_uyar():
    def en_iyi(tip, oran):
        m = Makine(tip)
        return max(dusulu_verim(m, x, oran * 100, 100) for x in np.linspace(0.05, 1, 400)) / max(
            goreli_verim(m, x, 100) for x in np.linspace(0.05, 1, 400)
        )

    # IEA 3.1: Francis tepesi %94-95, %65 düşüde %75'e iner -> oran 0,79-0,80
    assert en_iyi("francis", 0.65) == pytest.approx(0.794, abs=0.01)
    # Pervane: %60 düşüde 15 puan, %140 düşüde 2-5 puan kayıp (tepe %91-92)
    pervane = Makine("uskur", dusuye_gore_verim=True)
    assert 0.91 * (1 - pervane.dusu_carpani(60, 100)) == pytest.approx(0.15, abs=0.01)
    assert 0.02 <= 0.91 * (1 - pervane.dusu_carpani(140, 100)) <= 0.05
    # Pelton: kepçe hızı su hızının yarısından ayrılınca verim 4 f (1 - f), f = 0,5 sqrt(Hd/H)
    f = 0.5 / math.sqrt(0.8)
    assert en_iyi("pelton", 0.8) == pytest.approx(4 * f * (1 - f), abs=1e-3)
    assert en_iyi("francis", 1) == 1


def test_dusuye_gore_verim_acilmadan_guc_degismez():
    kapali = Santral(100, 0.9, 30, makine=Makine("francis", 1))
    acik = replace(kapali, makine=Makine("francis", 1, dusuye_gore_verim=True))
    for q in (15, 22, 30):
        assert santral_gucu_mw(acik, q, 1) == pytest.approx(santral_gucu_mw(kapali, q, 1))
        # Tasarım düşüsünden uzakta verim azalır; 20 m3/s, 70 m düşünün en verimli debisine yakındır
    oran = santral_gucu_mw(acik, 22, 1, 70) / santral_gucu_mw(kapali, 22, 1, 70)
    r = math.sqrt(100 / 70)
    m = kapali.makine
    beklenen = (
        (1 - 3.6 * (r - 1) ** 2) * goreli_verim(m, 22 / 30 * r, 100) / goreli_verim(m, 22 / 30, 100)
    )
    assert oran == pytest.approx(beklenen, rel=1e-9)


def test_plan_dusuye_gore_verimi_hesaba_katar(ornek):
    """Aynı santralde plan, düşü etkisini bilerek yapılınca bilmeden yapılandan az kazanmaz."""
    n = 48
    fiyat = tuple(2000 + 900 * math.sin(2 * math.pi * k / 24) for k in range(n))
    makine = Makine("francis", 2, en_az_calisma_saat=1, dusuye_gore_verim=True)
    s = replace(
        ornek(),
        santral=Santral(60, 0.9, 40, makine=makine),
        rezervuar=Rezervuar(1, 12, 8, 1, dusu_egrisi=((0, 30), (4, 48), (12, 70))),
        giris_m3s=(15.0,) * n,
        can_suyu_m3s=(0.0,) * n,
        fiyat_tl_mwh=fiyat,
    )
    bilmez = replace(s, santral=replace(s.santral, makine=replace(makine, dusuye_gore_verim=False)))
    bilen = planla_degisken(Kaskat("a", (s,), ()), planla_kaskat).santraller[0]
    kor = planla_degisken(Kaskat("a", (bilmez,), ()), planla_kaskat).santraller[0]
    from hesplan.simulator import simule_et

    gercek = simule_et(s, *kor.plan)  # bilmeden yapılan planın gerçek geliri
    assert not bilen.ihlaller
    assert bilen.gelir_tl >= gercek.gelir_tl * (1 - 1e-4)
    # Göl boşalırken geçen debi, o düşüde açık kanattan geçebilecek debiyi aşmaz
    hacim = np.r_[s.rezervuar.baslangic_hm3, bilen.hacim_hm3]
    dusu = np.interp((hacim[:-1] + hacim[1:]) / 2, *np.array(s.rezervuar.dusu_egrisi).T)
    tavan = 40 * np.sqrt(np.minimum(1, dusu / 60))
    assert (np.array(bilen.turbin_m3s) <= tavan * 1.03).all()


def test_verim_tepesi_tablosu():
    santral = {
        "net_dusu_m": 100,
        "verim": 0.9,
        "turbin_maks_m3s": 40,
        "makine": {"turbin_tipi": "francis", "unite_sayisi": 2},
    }
    r = turbin_secimi.tepe({"santral": santral})
    assert r["debi_m3s"][0] == pytest.approx(8) and r["debi_m3s"][-1] == pytest.approx(20)
    en_iyi = max(v for satir in r["verim"] for v in satir if v is not None)
    assert en_iyi == pytest.approx(90, abs=0.2)
    j = next(j for j, satir in enumerate(r["verim"]) if en_iyi in satir)
    assert r["dusu_m"][j] == pytest.approx(100, abs=2)
    # %60 düşüde kanat tam açıkken 20 x sqrt(0,6) = 15,5 m3/s geçer
    dolu = [q for q, v in zip(r["debi_m3s"], r["verim"][0], strict=True) if v is not None]
    assert max(dolu) == pytest.approx(15.49, abs=0.35)
    santral["makine"] = {"turbin_tipi": "sabit"}
    with pytest.raises(SenaryoHatasi, match="Verim tepesi"):
        turbin_secimi.tepe({"santral": santral})


def test_sifir_derece_su_on_bes_sayilmaz():
    """Soğuk suyun buhar basıncı daha düşüktür: 0 derecede türbin 15 dereceden yükseğe konabilir."""
    ortak = {"debi_m3s": 30, "dusu_m": 80, "sureklilik_m3s": [30.0] * 12}
    soguk, ilik = (
        next(
            s["kurulum_m"]
            for s in turbin_secimi.karsilastir(ortak | {"sicaklik_c": c})["satirlar"]
            if s["tip"] == "francis" and s["unite"] == 1
        )
        for c in (0, 15)
    )
    # Buhar basıncı 0,61 ve 1,71 kPa: fark 1,10 / 9,81 = 0,11 m
    assert soguk - ilik == pytest.approx(0.11, abs=0.02)
