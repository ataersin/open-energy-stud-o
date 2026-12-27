"""Farklı üniteler (docs/kararlar/0033). Beklenen değerler elle veya buradaki bağımsız sayımla bulunur."""

import json
import math
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from itertools import pairwise, product
from types import SimpleNamespace

import numpy as np
import pytest
from test_fizibilite import girdi as _fizibilite_girdisi

from hesplan import (
    ceyrek,
    degisken_dusu,
    dinamik,
    dogrusal_model,
    fizibilite,
    gun_ici,
    masa,
    tarama,
    unite,
)
from hesplan.degisken_dusu import planla_degisken
from hesplan.denetim import SenaryoHatasi, SureBitti
from hesplan.formuller import iz
from hesplan.iz_rapor import izler
from hesplan.kaskat import Kaskat, simule_kaskat
from hesplan.makine import Makine, etiket_gucu_mw, kurulu_guc_mw, net_guc_mw, santral_gucu_mw
from hesplan.plan_denetimi import denetle
from hesplan.planlayici import CozumYok, planla, planla_kaskat
from hesplan.senaryo import Rezervuar, Santral, Senaryo
from hesplan.simulator import duz_isletme, simule_et
from hesplan.unite import zarf_plani
from hesplan.uniteler import (
    Unite,
    olceklenmis,
    ortalama_verim,
    paylastir,
    toplam_debi_m3s,
    unite_gucleri_mw,
)
from hesplan.uygulama import depo, model, senaryolar

TR = timezone(timedelta(hours=3))
A = {"kimlik": "A", "turbin_tipi": "sabit", "verim": 0.9, "debi_min_m3s": 4, "debi_maks_m3s": 8}
B = {"kimlik": "B", "turbin_tipi": "sabit", "verim": 0.8, "debi_min_m3s": 3, "debi_maks_m3s": 6}
TABLO = {"debi_m3s": [2, 6, 10], "dusu_m": [40, 60], "verim": [[0.6, 0.8, 0.7], [0.7, 0.9, 0.86]]}


def santral(*uniteler, dusu=50, iletim=0.0, **makine):
    u = tuple(Unite(**x) for x in uniteler)
    return Santral(
        dusu,
        ortalama_verim(u),
        toplam_debi_m3s(u),
        makine=Makine(uniteler=u, **makine),
        iletim_kaybi_orani=iletim,
    )


def senaryo(s, fiyat, giris, bas=1.0, en_az=0.5, en_cok=2.0, son=1.0, egri=None):
    n = len(fiyat)
    return Senaryo(
        "deneme",
        datetime(2026, 1, 1, tzinfo=TR),
        1,
        s,
        Rezervuar(en_az, en_cok, bas, son, dusu_egrisi=egri),
        (float(giris),) * n,
        (0.0,) * n,
        tuple(map(float, fiyat)),
    )


def test_iki_farkli_unitede_debi_paylasimi():
    # 9,81 x 50 = 490,5 kW/(m3/s). İyi ünite dolar: 8 x 0,9 + 4 x 0,8 = 10,4 -> 5,1012 MW
    # Eşit bölünseydi 6 x 0,9 + 6 x 0,8 = 10,2 -> 5,0031 MW
    s = santral(A, B)
    q, p = paylastir(s, (0, 1), [12.0])
    assert q[0] == pytest.approx([8, 4], abs=1e-6)
    assert p[0] == pytest.approx(5.1012, abs=1e-6)
    assert sum(unite_gucleri_mw(s, (6, 6))) == pytest.approx(5.0031, abs=1e-6)
    # 9 m3/s: B en az debisinin altına inemez
    assert paylastir(s, (0, 1), [9.0])[0][0] == pytest.approx([6, 3], abs=1e-6)
    # 6,9 m3/s iki üniteye yetmez
    assert paylastir(s, (0, 1), [6.9])[1][0] == -np.inf


def test_hesap_izinde_unite_satirlari_gucu_verir():
    # A: 9,81 x 8 x 50 x 0,9 / 1000 = 3,5316 MW, etiketi 3 MW. B: 9,81 x 4 x 50 x 0,8 / 1000 = 1,5696 MW
    s = santral(A | {"etiket_mw": 3}, B)
    kaskat = Kaskat("x", (senaryo(s, [2000, 1000], 12),))
    r = simule_kaskat(kaskat, [([12.0] * 2, [0.0] * 2, [(8.0, 4.0)] * 2)]).santraller
    satirlar = {x["kimlik"]: x for x in izler(kaskat, r)[0]["satirlar"]}
    z = satirlar["HES-UNITE-01"]
    assert z["sonuc"] == z["yerine"] == pytest.approx(4.5696, abs=1e-9)
    assert "HES-GUC-01" not in satirlar  # tek verimli denklem bu santrali anlatmaz
    assert "A: Q = 8 m³/s, η = 0,9, P_h = 3,5316 MW, P_s = 3 MW, güç 3 MW" in z["not"]
    assert "B: Q = 4 m³/s, η = 0,8, P_h = 1,5696 MW, sınır yok" in z["not"]
    assert all(x["tutuyor"] for x in satirlar.values())


def test_hicbir_unite_calisamazken_su_savaklanir():
    ariza = {"durum": "ariza"}
    s = santral(A | ariza, B | {"durum": "bakim"})
    x = senaryo(s, [1000, 2000], 5, bas=1.0, en_az=1.0, en_cok=1.0)
    plan = planla(x)
    assert plan.turbin_m3s == pytest.approx([0, 0]) and plan.savak_m3s == pytest.approx([5, 5])
    assert plan.unite_debisi_m3s == ((0.0, 0.0),) * 2 and plan.gelir_tl == 0
    assert plan.hacim_hm3 == pytest.approx([1, 1]) and not plan.ihlaller
    assert duz_isletme(x).savak_m3s == pytest.approx([5, 5])
    # Savak 4 m3/s geçiriyorsa 1 m3/s'ye yer yoktur
    with pytest.raises(CozumYok):
        planla(replace(x, santral=replace(s, savak_maks_m3s=4)))
    r = model.makine_bilgisi(
        {
            "net_dusu_m": 50,
            "verim": ortalama_verim(s.makine.uniteler),
            "turbin_maks_m3s": 14,
            "makine": {"uniteler": [A | ariza, B | ariza]},
        }
    )
    assert r["guc_mw"] == 0 and r["verim"] == []


def test_eksi_fiyatta_zorunlu_su_en_az_gucle_gecer():
    # 12 m3/s geçmek zorunda. 8 + 4: 5,1012 MW; 6 + 6: 5,0031 MW, saatte 98,1 TL daha az zarar
    s = replace(santral(A, B), savak_maks_m3s=0)
    x = senaryo(s, [-1000, 1000], 12, bas=1.0, en_az=1.0, en_cok=1.0)
    plan = planla(x)
    assert plan.unite_debisi_m3s[0] == pytest.approx((6, 6), abs=1e-6)
    assert plan.unite_debisi_m3s[1] == pytest.approx((8, 4), abs=1e-6)
    assert plan.gelir_adim_tl == pytest.approx([-5003.1, 5101.2], rel=1e-6)


@pytest.mark.parametrize("fiyat", [[900, -800, -1500, 1200, -300], [-200, -900, 400, -50, -1000]])
def test_eksi_fiyatli_plan_sayimla_ayni(fiyat):
    a = A | {"start_gideri_tl": 300, "en_az_calisma_saat": 2}
    b = B | {"durdurma_gideri_tl": 100, "yasak_bolgeler": [[3.5, 5]], "en_az_calisma_saat": 1}
    kat = 0.0018  # 0,5 m3/s x 1 saat; giriş 10 m3/s, savak yok
    s = replace(santral(a, b), savak_maks_m3s=0)
    x = senaryo(s, fiyat, 10, 6 * kat, 0.0, 12 * kat, 4 * kat)
    birimler = [(range(8, 17), 0.9, 300, 0, 2, 1), ((6, 7, 10, 11, 12), 0.8, 0, 100, 1, 1)]
    en_iyi = en_iyi_sayimla(fiyat, 20, 6, 0, 12, 4, birimler)
    kaskat = planla_kaskat(Kaskat("k", (x,)))
    plan = kaskat.santraller[0]
    assert not plan.ihlaller
    ciro = 5 * 5.1 * max(map(abs, fiyat))
    assert plan.gelir_tl >= en_iyi - 1.5e-3 * ciro
    assert kaskat.ust_sinir_tl >= en_iyi - 1e-6 * ciro


def test_anma_dususunde_calisamayan_unite_yuksek_golde_calisir():
    # Anma 50 m, üniteler 60-70 m ister, göl 65 m verir: 9,81 x 65 x (8 x 0,9 + 4 x 0,8) / 1000
    dusu = {"dusu_min_m": 60, "dusu_maks_m": 70, "etiket_mw": 9}
    s = santral(A | dusu, B | dusu)
    x = senaryo(s, [1000], 12, bas=1.0, en_az=1.0, en_cok=1.0 + 1e-9, egri=((0, 65), (2, 65)))
    plan = planla(x)
    assert plan.guc_mw[0] == pytest.approx(6.63156, abs=1e-6) and not plan.ihlaller
    # Tersi: anma düşüsünde çalışan ünite göl yüksekken sınırının dışındadır, çalıştırılmaz
    b = B | {"dusu_maks_m": 55}
    x = replace(x, santral=santral(A | {"etiket_mw": 9}, b))
    plan = planla(x)
    assert plan.unite_debisi_m3s[0] == pytest.approx((8, 0)) and not plan.ihlaller
    assert plan.guc_mw[0] == pytest.approx(9.81 * 65 * 8 * 0.9 / 1000)


def test_dusu_siniri_her_adimda_gol_hacmiyle_gozetilir():
    # Başlangıçta 50 m; üniteler en az 59 m ister. Savak yok, 15 m3/s gelir, göl en çok 0,036 hm3 artar.
    # A: Q = 6 iken göl 1,0324, ortalama 1,0162 hm3, düşü 50 + 20 x 0,0162 / 0,036 = 59 m
    dusu = {"dusu_min_m": 59, "dusu_maks_m": 70, "etiket_mw": 9}
    s = replace(santral(A | dusu, B | dusu), savak_maks_m3s=0)
    egri = ((1, 50), (1.036, 70))
    x = senaryo(s, [1000], 15, bas=1.0, en_az=1.0, en_cok=1.036, egri=egri)
    plan = planla(x)
    assert not plan.ihlaller and plan.unite_debisi_m3s[0] == pytest.approx((6, 0), abs=1e-3)
    assert plan.guc_mw[0] == pytest.approx(9.81 * 6 * 59 * 0.9 / 1000, rel=1e-4)
    # Göl en çok 58 m veriyorsa üniteler hiç çalışamaz ve su sığmaz
    olmaz = replace(x, rezervuar=replace(x.rezervuar, dusu_egrisi=((1, 40), (1.036, 58))))
    with pytest.raises(CozumYok, match="düşü sınırları"):
        planla(olmaz)


@pytest.mark.parametrize("sinir", ["dusu", "tablo"])
@pytest.mark.parametrize(
    ("alt", "ust", "olur"), [(60, 70, True), (50, 60, True), (60.01, 70, False)]
)
def test_dusu_sinirinin_tam_ucu_izinlidir(sinir, alt, ust, olur):
    # Göl sabit, net düşü tam 60 m; savak yok, 12 m3/s geçmek zorunda: 8 + 4 ile 6,12144 MW
    def unite(u, eta):
        if sinir == "dusu":
            return u | {"dusu_min_m": alt, "dusu_maks_m": ust, "etiket_mw": 9}
        q = [u["debi_min_m3s"], u["debi_maks_m3s"]]
        tablo = {"debi_m3s": q, "dusu_m": [alt, ust], "verim": [[eta] * 2] * 2}
        return {k: v for k, v in u.items() if k != "verim"} | {"performans": tablo, "etiket_mw": 9}

    s = replace(santral(unite(A, 0.9), unite(B, 0.8)), savak_maks_m3s=0)
    x = senaryo(s, [1000], 12, bas=1.0, en_az=1.0, en_cok=1.0 + 1e-9, egri=((0, 60), (2, 60)))
    if not olur:
        with pytest.raises(CozumYok):
            planla(x)
        return
    plan = planla(x)
    assert not plan.ihlaller and plan.unite_debisi_m3s[0] == pytest.approx((8, 4), abs=1e-3)
    assert plan.guc_mw[0] == pytest.approx(9.81 * 60 * (8 * 0.9 + 4 * 0.8) / 1000, rel=1e-5)


@pytest.mark.parametrize(("fiyat", "debiler"), [(1000, (8, 4)), (-1000, (6, 6))])
def test_paylasim_ilk_denetimden_once_adimin_kendi_dususuyle_yapilir(fiyat, debiler):
    # 20 m3/s gelir, göl 1'den 1,0288 hm3'e dolar: 12 m3/s geçer, ortalama düşü 65 m.
    # Başlangıçtaki 50 m'de hiçbir ünite çalışamaz; A'nın 6-7,5 m3/s arası yasak
    dusu = {"dusu_min_m": 60, "dusu_maks_m": 70, "etiket_mw": 9}
    s = santral(A | dusu | {"yasak_bolgeler": [[6, 7.5]]}, B | dusu)
    egri = ((1, 50), (1.0288, 80))
    x = senaryo(
        replace(s, savak_maks_m3s=0), [fiyat], 20, bas=1.0, en_az=1.0, en_cok=1.0288, egri=egri
    )
    x = replace(x, rezervuar=replace(x.rezervuar, son_min_hm3=1.0288))
    plan = planla(x)
    assert not plan.ihlaller and plan.unite_debisi_m3s[0] == pytest.approx(debiler, abs=1e-3)
    beklenen = 9.81 * 65 * (debiler[0] * 0.9 + debiler[1] * 0.8) / 1000
    assert plan.guc_mw[0] == pytest.approx(beklenen, rel=1e-4)


def test_gol_sinirin_iki_yanindayken_yalniz_izinli_adimda_calisir():
    # B 52 m'nin altında çalışamaz; göl boşalırken düşü 55'ten 45 m'ye iner
    s = santral(A, B | {"dusu_min_m": 52, "en_az_calisma_saat": 1})
    x = senaryo(s, [1000] * 6, 0, bas=1.2, en_az=1.0, en_cok=1.2, egri=((1.0, 45), (1.2, 55)))
    plan = planla(x)
    assert not plan.ihlaller
    hacim = [1.2, *plan.hacim_hm3]
    dusuler = [45 + 50 * ((a + b) / 2 - 1.0) for a, b in pairwise(hacim)]
    b = [q[1] for q in plan.unite_debisi_m3s]
    assert any(q > 0 for q in b) and all(
        h >= 52 - 1e-4 for h, q in zip(dusuler, b, strict=True) if q
    )
    assert min(dusuler) < 52


def test_es_unitede_sinirin_ustundeki_zorunlu_su_gecer():
    # Net 60 - 12 = 48 m: 8,47584 MW; sınır 2 x 9,81 x 10 x 47 x 0,9 / 1000 = 8,29926 MW
    m = Makine("sabit", unite_sayisi=2, boru_kaybi_m=12)
    s = Santral(50, 0.9, 20, makine=m, savak_maks_m3s=0)
    x = senaryo(s, [1000], 20, bas=1.0, en_az=1.0, en_cok=1.0 + 1e-9, egri=((0, 60), (2, 60)))
    plan = planla(x)
    assert plan.turbin_m3s[0] == pytest.approx(20, abs=1e-5) and not plan.ihlaller
    assert plan.enerji_mwh == pytest.approx(8.29926, rel=1e-6)


def test_performans_tablosunun_kosesindeki_guc_sinirin_altinda_kalir():
    # 9,81 x 7,35 x 50 x 0,95 / 1000 = 3,42491625 MW; verim düşüyle değişmez
    tablo = {"debi_m3s": [4, 7.35, 8], "dusu_m": [40, 60], "verim": [[0.7, 0.95, 0.7]] * 2}
    s = santral({"kimlik": "T", "debi_min_m3s": 4, "debi_maks_m3s": 8, "performans": tablo})
    for q in np.arange(4, 8.001, 0.05):
        alt, ust = (sum(unite_gucleri_mw(s, (q,), h)) for h in (50, 50.01))
        assert ust >= alt - 1e-9
    assert sum(unite_gucleri_mw(s, (7.35,), 50)) == pytest.approx(3.42491625, rel=1e-9)
    assert sum(unite_gucleri_mw(s, (7.35,), 50.01)) == pytest.approx(3.42491625, rel=1e-6)


@pytest.mark.parametrize("farkli", [False, True])
def test_debi_sabitken_dusu_artinca_guc_azalmaz(farkli):
    """#54: ortak boruda tek ünite çalışırken jeneratör sınırı gücü aşağı sıçratmaz."""
    if farkli:  # tam debide 12 m kayıp; A tek başına 8 m3/s: 50 - 12 (8/14)^2 = 46,08163 m
        s = santral(A, B, boru_kaybi_m=12)
        beklenen = 9.81 * 8 * 46.0816326531 * 0.9 / 1000

        def guc(h, tek=True):
            return sum(unite_gucleri_mw(s, (8, 0) if tek else (8, 6), h))
    else:  # iki eş ünite, tek ünite 10 m3/s: 50 - 12 / 4 = 47 m
        s = Santral(50, 0.9, 20, makine=Makine("sabit", unite_sayisi=2, boru_kaybi_m=12))
        beklenen = 9.81 * 10 * 47 * 0.9 / 1000

        def guc(h, tek=True):
            return santral_gucu_mw(s, 10 if tek else 20, 1 if tek else 2, h)

    assert guc(50) == pytest.approx(beklenen, rel=1e-9)
    for tek in (True, False):
        seri = [guc(h, tek) for h in np.arange(45, 70, 0.01)]
        assert min(np.diff(seri)) >= -1e-9
    assert guc(65) == pytest.approx(beklenen, rel=1e-9)  # sınır, tek ünitenin anma düşüsündeki gücü
    if farkli:  # plan eğrisi de aynı sınırı kullanır
        assert paylastir(s, (0,), [8.0], [50.01])[1][0] == pytest.approx(beklenen, rel=1e-9)


def test_uc_unitede_paylasim_sayimla_ayni():
    """Yasak bölge, eğri verim, etiket sınırı ve ortak boru; bütün paylaşımlar tek tek denenir."""
    egriler = [
        ([0.3, 0.6, 1.0], [0.70, 0.92, 0.88]),
        ([0.3, 0.8, 1.0], [0.60, 0.90, 0.89]),
        ([0.2, 0.7, 1.0], [0.75, 0.86, 0.80]),
    ]
    maks, en_az, yasak = [5, 8, 11], [1.5, 2.4, 2.2], [(3, 3.6), (4, 5), None]
    s = santral(
        *(
            {
                "kimlik": f"U{i}",
                "turbin_tipi": "ozel",
                "verim": max(e[1]),
                "verim_egrisi": list(zip(*e, strict=True)),
                "debi_maks_m3s": m,
                "debi_min_m3s": a,
                "yasak_bolgeler": [y] if y else [],
                "etiket_mw": 5.5 if i == 1 else None,
            }
            for i, (e, m, a, y) in enumerate(zip(egriler, maks, en_az, yasak, strict=True))
        ),
        dusu=90,
        boru_kaybi_m=6,
    )
    adim = 0.05
    eksen = [np.arange(round(a / adim), round(m / adim) + 1) * adim for a, m in zip(en_az, maks)]
    for toplam in (6.1, 8.0, 11.35, 14.0, 17.5, 21.0, 23.6):
        net = 90 - 6 * (toplam / 24) ** 2

        def guc(i, q, net=net):
            p = 9.81 / 1000 * q * net * np.interp(q / maks[i], *egriler[i])
            if yasak[i]:
                p = np.where((q > yasak[i][0] + 1e-9) & (q < yasak[i][1] - 1e-9), -np.inf, p)
            return np.minimum(p, 5.5) if i == 1 else p

        q0, q1 = np.meshgrid(eksen[0], eksen[1], indexing="ij")
        q2 = toplam - q0 - q1
        uygun = (q2 >= en_az[2] - 1e-9) & (q2 <= maks[2] + 1e-9)
        en_iyi = np.where(uygun, guc(0, q0) + guc(1, q1) + guc(2, q2), -np.inf).max()
        q, p = paylastir(s, (0, 1, 2), [toplam])
        assert sum(q[0]) == pytest.approx(toplam, abs=1e-9)
        # Kafes 0,05 m3/s: sürekli çözüm ondan kötü olamaz, ancak azıcık iyi olabilir
        assert en_iyi - 1e-6 <= p[0] <= en_iyi * 1.002
        assert sum(unite_gucleri_mw(s, q[0])) == pytest.approx(p[0], rel=1e-6)


def test_performans_tablosu_dort_nokta_arasinda_dogrusal():
    # 4 m3/s ve 45 m: 40 m satırında 0,70; 60 m satırında 0,80; dörtte biri 0,725
    u = Unite("T", 10, debi_min_m3s=2, performans=TABLO)
    assert u.performans.oku(4, 45) == pytest.approx(0.725)
    assert u.verim == 0.9
    s = santral({"kimlik": "T", "debi_maks_m3s": 10, "debi_min_m3s": 2, "performans": TABLO})
    # 50 m: 6 m3/s için (0,8 + 0,9) / 2 = 0,85
    assert unite_gucleri_mw(s, (6,))[0] == pytest.approx(9.81 * 6 * 50 * 0.85 / 1000)


def test_performans_tablosunun_disinda_plan_yok_simulator_bildirir():
    s = santral(
        {"kimlik": "T", "debi_maks_m3s": 10, "debi_min_m3s": 2, "performans": TABLO}, dusu=70
    )
    assert paylastir(s, (0,), [6.0])[1][0] == -np.inf
    x = senaryo(s, [1000], 6)
    sonuc = simule_et(x, [6], [0], [(6.0,)])
    (ihlal,) = sonuc.ihlaller
    assert (ihlal.tur, ihlal.birim) == ("düşü performans tablosunun dışında (T)", "m")
    assert ihlal.miktar == pytest.approx(10)
    # Kenardaki verimle hesaplanır: 60 m satırında 0,90
    assert sonuc.guc_mw[0] == pytest.approx(9.81 * 6 * 70 * 0.9 / 1000)
    x = replace(x, rezervuar=Rezervuar(0.5, 1.0, 1.0, 1.0))
    plan = planla(x)  # plan üniteyi çalıştırmaz, suyu savaklar
    assert plan.enerji_mwh == 0 and plan.savak_m3s == pytest.approx([6]) and not plan.ihlaller
    with pytest.raises(CozumYok):
        planla(replace(x, santral=replace(s, savak_maks_m3s=0)))


def en_iyi_sayimla(fiyat, giris_birim, bas, en_az, en_cok, son, uniteler, birim=0.5):
    """Bağımsız sayım: debiler 0,5 m3/s katı, her adımda bütün ünite debileri denenir.

    `uniteler`: (izinli debi katları, verim, start, durdurma, en az çalışma, en az duruş). Durum:
    göldeki su (kat x adım) ve her ünitenin (çalışıyor mu, kaç adımdır) bilgisi."""
    kw = 9.81 * 50 * birim / 1000
    baslangic = {(bas, tuple((False, 99) for _ in uniteler)): 0.0}
    for f in fiyat:
        yeni = {}
        for (su, durum), gelir in baslangic.items():
            for debiler in product(*((0, *u[0]) for u in uniteler)):
                kalan = su + giris_birim - sum(debiler)
                if not en_az <= kalan <= en_cok:
                    continue
                g, sonraki = gelir, []
                for q, u, (acik, sure) in zip(debiler, uniteler, durum, strict=True):
                    if (q > 0) != acik:
                        if sure < (u[4] if acik else u[5]):
                            break
                        g -= u[3] if acik else u[2]
                        sonraki.append((q > 0, 1))
                    else:
                        sonraki.append((acik, min(sure + 1, 99)))
                    g += f * kw * q * u[1]
                else:
                    k = (kalan, tuple(sonraki))
                    if g > yeni.get(k, -np.inf):
                        yeni[k] = g
        baslangic = yeni
    return max(g for (su, _), g in baslangic.items() if su >= son)


@pytest.mark.parametrize(
    "fiyat",
    [[900, 2000, 300, 1800, 2200], [1500, 200, 1600, 250, 1400], [500, 520, 2500, 480, 510]],
)
def test_iki_farkli_uniteli_plan_sayimla_ayni(fiyat):
    a = A | {"start_gideri_tl": 900, "en_az_calisma_saat": 2, "en_az_durus_saat": 1}
    b = B | {
        "start_gideri_tl": 150,
        "durdurma_gideri_tl": 100,
        "en_az_calisma_saat": 1,
        "en_az_durus_saat": 2,
        "yasak_bolgeler": [[3.5, 5]],
    }
    # Hacimler 0,5 m3/s x 1 saat = 0,0018 hm3 katıdır; giriş 5 m3/s
    kat = 0.0018
    x = senaryo(santral(a, b), fiyat, 5, 20 * kat, 0.0, 40 * kat, 14 * kat)
    en_iyi = en_iyi_sayimla(
        fiyat,
        10,
        20,
        0,
        40,
        14,
        [(range(8, 17), 0.9, 900, 0, 2, 1), ((6, 7, 10, 11, 12), 0.8, 150, 100, 1, 2)],
    )
    kaskat = planla_kaskat(Kaskat("k", (x,)))
    plan = kaskat.santraller[0]
    assert not plan.ihlaller
    # Sabit verimde en iyi plan 0,5 m3/s katlarına oturur; eğri paylaşımı %0,1 parçalara bölünür
    assert plan.gelir_tl == pytest.approx(en_iyi, rel=1.5e-3)
    assert kaskat.ust_sinir_tl >= en_iyi - 1e-6 * en_iyi


def test_ayni_iki_unite_eski_modelle_ayni_plani_verir(ornek):
    """Geçiş: eş ünitelerle yazılmış model, tek tek yazılınca aynı geliri vermeli."""
    ortak = {"en_az_calisma_saat": 2, "en_az_durus_saat": 1, "start_gideri_tl": 1500}
    eski = ornek(santral={"makine": Makine("francis", 2, boru_kaybi_m=2, **ortak)})
    s = eski.santral
    u = {"debi_maks_m3s": s.turbin_maks_m3s / 2, "verim": s.verim, **ortak}
    makine = Makine(
        uniteler=[u | {"kimlik": "U1"}, u | {"kimlik": "U2"}], boru_kaybi_m=2, bastaki_unite=0
    )
    yeni = replace(eski, santral=replace(s, makine=makine))
    a, b = planla(eski), planla(yeni)
    # Farklı ünitelerde yük eşit bölünmek zorunda değildir; gelir ancak azıcık artabilir
    assert a.gelir_tl * (1 - 1e-4) <= b.gelir_tl <= a.gelir_tl * 1.005
    n = eski.adim_sayisi
    q = s.turbin_maks_m3s * 0.8
    esit = simule_et(yeni, [q] * n, [0] * n, [(q / 2, q / 2)] * n)
    assert esit.guc_mw == pytest.approx(simule_et(eski, [q] * n, [0] * n, [2] * n).guc_mw)
    assert kurulu_guc_mw(yeni.santral) == pytest.approx(kurulu_guc_mw(eski.santral), rel=1e-6)


def test_arizali_unite_calismaz_ve_sinir_ihlalleri_bildirilir():
    s = santral(A | {"durum": "ariza"}, B)
    x = senaryo(s, [1000, 2000, 1500], 4)
    plan = planla(x)
    assert all(q[0] == 0 for q in plan.unite_debisi_m3s) and plan.enerji_mwh > 0
    b2 = B | {"yasak_bolgeler": [[4, 5]], "en_az_calisma_saat": 2, "dusu_min_m": 55}
    x = replace(x, santral=santral(A | {"durum": "bakim"}, b2))
    sonuc = simule_et(x, [4.4 + 4, 0, 0], [0] * 3, [(4.0, 4.4), (0.0, 0.0), (0.0, 0.0)])
    assert {i.tur for i in sonuc.ihlaller} == {
        "çalışamayacak ünite çalışıyor (A)",
        "ünite erken durdu (A)",
        "ünite erken durdu (B)",
        "ünite yasak bölgede (B)",
        "ünite en az düşünün altında (B)",
    }
    kaskat = Kaskat("k", (x,))
    bitmis = simule_kaskat(kaskat, [sonuc.plan])
    maddeler = {m["ad"]: m["durum"] for m in denetle(kaskat, bitmis)["maddeler"]}
    assert maddeler["Türbin debisi"] == maddeler["Ünite düşü sınırları"] == "kaldi"
    assert maddeler["Ünite süreleri"] == "kaldi"


def test_uretim_net_guc_ve_etiket_ayridir():
    # A: 9,81 x 8 x 50 x 0,9 x 0,95 = 3,35502 MW jeneratörde; etiketi 3 MW. İletimde %2 kayıp
    s = santral(
        A | {"etiket_mw": 3, "jenerator_verimi": 0.95},
        B | {"iletim_kaybi_orani": 0.1},
        iletim=0.02,
    )
    b = 9.81 * 6 * 50 * 0.8 / 1000
    assert etiket_gucu_mw(s) == pytest.approx(3 + b)
    assert kurulu_guc_mw(s) == pytest.approx(3 + b)
    assert net_guc_mw(s) == pytest.approx(3 * 0.98 + b * 0.9)
    assert unite_gucleri_mw(s, (8, 6)) == pytest.approx((3 * 0.98, b * 0.9))


def test_acma_kapama_giderleri_gelirden_duser():
    a = A | {"start_gideri_tl": 700, "durdurma_gideri_tl": 50, "en_az_calisma_saat": 1}
    b = B | {"start_gideri_tl": 30, "baslangicta_calisiyor": True}
    x = senaryo(santral(a, b), [1000] * 4, 6)
    r = simule_et(x, [8, 0, 8, 3], [0] * 4, [(8, 0), (0, 0), (8, 0), (0, 3)])
    # A iki kez açılır, iki kez durur; B başta durur (gideri yok), sonda açılır
    assert r.start_gideri_tl == 2 * 700 + 2 * 50 + 30
    assert r.start_sayisi == 3
    assert r.start_adim == (1, 0, 1, 1)
    assert r.gider_adim_tl == (700, 50, 700, 50 + 30)
    # Hesap izi açma ve durdurma giderini ayrı yazar: 2. saatte yalnız A durur
    seri = {"turbin": r.turbin_m3s, "savak": r.savak_m3s, "hacim": r.hacim_hm3, "guc": r.guc_mw}
    seri |= {"gelir": r.gelir_adim_tl, "unite": r.unite, "unite_debi": r.unite_debisi_m3s}
    for t, giderler in enumerate([(700, 0), (0, 50), (700, 0), (30, 50)]):
        z = iz(Kaskat("k", (x,)), [seri | {"ustten": [0] * 4}], 0, t, r.gelir_tl)["satirlar"]
        z = {y["kimlik"]: y for y in z}
        assert "HES-GELIR-01" not in z
        g = z["HES-GELIR-02"]
        assert tuple(g["degerler"][3:]) == giderler and g["tutuyor"]
        assert g["yerine"] == pytest.approx(1000 * r.guc_mw[t] - sum(giderler))
    assert g["not"] == "A durdu (50 TL), B açıldı (30 TL)."
    enerji = 9.81 * 50 / 1000 * (16 * 0.9 + 3 * 0.8)
    assert r.gelir_tl == pytest.approx(enerji * 1000 - r.start_gideri_tl)
    assert not r.ihlaller


def _golu_kucuk_santral(n=120):
    fiyat = [2300 - 500 * math.cos(2 * math.pi * (k - 3) / 24) + 40 * (k % 5) for k in range(n)]
    s = Santral(54, 0.9, 40, makine=Makine("francis", 4))
    egri = [[0.9, 45], [1.8, 54], [3, 62]]
    rez = Rezervuar(0.9, 3, 2.1, 1.95, dusu_egrisi=egri)
    bas = datetime(2027, 1, 1, tzinfo=TR)
    return Senaryo("k", bas, 1.0, s, rez, [18.0] * n, [1.8] * n, fiyat)


@pytest.mark.parametrize("olay", ["ilk_yarim", "son_yarim", "son_bos", "hepsi_tam"])
def test_yarim_kalan_arama_uygun_plani_korur_ve_soylenir(olay):
    """Yarım kalan arama hangi turda olursa olsun, dönen plan ilk uygun plandan kötü olmaz ve
    yaklaşık olduğu yazar."""
    k = Kaskat("k", (_golu_kucuk_santral(),))
    asil, cagri = [], []

    def coz(aday):
        cagri.append(aday)
        if len(cagri) > 1 and olay == "son_bos":
            raise SureBitti("süre")
        if not asil:
            asil.append(planla_kaskat(aday))
        # Sonraki turlar ilk planı yineler: daha iyi değildir, yine de bayrağı kaybolmaz
        return replace(
            asil[0], sure_doldu=olay == ("ilk_yarim" if len(cagri) == 1 else "son_yarim")
        )

    r = planla_degisken(k, coz)
    assert len(cagri) >= 2
    assert not r.ihlal_var and r.gelir_tl == pytest.approx(r.sabit_dusu_plani_tl)
    assert r.sure_doldu is (olay != "hepsi_tam")


def _sahte_saat(monkeypatch, milp_s, lp_s):
    """Saati yalnız çözücüler ilerletir. Verilen süre sınırına varan çözüm yarım kalır."""
    saat, sinirlar = [0.0], []

    def sar(asil, sure):
        def coz(*a, options, **kw):
            sinir = options.get("time_limit", math.inf)
            sinirlar.append((saat[0], sinir))
            gecen = sure(options)
            saat[0] += min(gecen, sinir)
            if asil is milp:
                options = options | {"mip_rel_gap": 0.02}
            r = asil(*a, options=options | {"time_limit": 60}, **kw)
            if gecen >= sinir:
                r.status = 1
                if asil is linprog:
                    r.x = None
            return r

        return coz

    milp, linprog = unite.milp, dogrusal_model.linprog
    for modul in (unite, degisken_dusu, dogrusal_model):
        monkeypatch.setattr(modul, "time", SimpleNamespace(monotonic=lambda: saat[0]))
    monkeypatch.setattr(unite, "milp", sar(milp, milp_s))
    monkeypatch.setattr(dogrusal_model, "linprog", sar(linprog, lp_s))
    return saat, sinirlar


@pytest.mark.parametrize("milp_s, lp_s", [(99, 0), (3, 0.9), (0.5, 1.5), (7.5, 0.01)])
def test_haftalik_planin_butun_cozumleri_tek_butceyi_paylasir(monkeypatch, milp_s, lp_s):
    """Ünite kararı da doğrusal çözümler de aynı 20 saniyeden yer; biterse eldeki plan kalır."""
    saat, sinirlar = _sahte_saat(monkeypatch, lambda _: milp_s, lambda _: lp_s)
    r = planla_kaskat(Kaskat("k", (_golu_kucuk_santral(),)))
    assert degisken_dusu.BUTCE_S == 20 and saat[0] <= 20 + 1e-9
    assert all(an + sinir <= 20 + 1e-9 for an, sinir in sinirlar) and len(sinirlar) > 3
    assert r.sure_doldu and not r.ihlal_var


def test_ilk_plan_kisa_surede_cikmazsa_eski_yol_kendi_suresiyle_denenir(monkeypatch):
    k = Kaskat("k", (_golu_kucuk_santral(),))
    saat = [0.0]
    sahte = SimpleNamespace(monotonic=lambda: saat[0])
    monkeypatch.setattr(degisken_dusu, "time", sahte)
    ayarlar, asil = [], planla_kaskat(k)

    def coz(aday):
        ayarlar.append(aday.plan_ayari)
        if len(ayarlar) == 1:
            saat[0] += 16  # eski yolun 12 saniyelik tur süresinden uzun
            raise SureBitti("süre")
        saat[0] += 5
        return asil

    r = planla_degisken(k, coz)
    # Eski yol kendi başlangıcından ölçülür: 5, 10 ve 15. saniyede biten üç çözüm
    assert ayarlar[0] is not None and ayarlar[1:] == [None] * 3
    assert r.sure_doldu and not r.ihlal_var


def test_uzun_planda_bir_pencerenin_suresi_dolarsa_soylenir(monkeypatch):
    sayac, gercek = [], unite.milp

    def milp(*a, options, **kw):
        sayac.append(1)
        r = gercek(*a, options=options | {"mip_rel_gap": 0.02}, **kw)
        r.status = int(len(sayac) == 1 and yarim)
        return r

    monkeypatch.setattr(unite, "milp", milp)
    k = Kaskat("k", (_golu_kucuk_santral(264),))
    for yarim in (True, False):
        sayac.clear()
        r = planla_kaskat(k)
        assert r.sure_doldu is yarim and not r.ihlal_var and len(sayac) > 1


def test_unite_kararsiz_turlar_gereksiz_savak_sanmaz():
    """Su boldur ve göl dolmaz: hızlı planın hacmi, su dengesinin verdiği hacimdir; savak yoktur."""
    s = _golu_kucuk_santral()
    ((q, v),) = zarf_plani(
        Kaskat("k", (replace(s, rezervuar=replace(s.rezervuar, dusu_egrisi=None)),))
    )
    beklenen = 2.1 + np.cumsum(18.0 - 1.8 - q) * 0.0036
    assert v == pytest.approx(beklenen, abs=1e-5)


def test_degisken_dusude_paylasim_gercek_dusuyle_yapilir():
    a = {"kimlik": "T", "debi_maks_m3s": 10, "debi_min_m3s": 2, "performans": TABLO}
    s = santral(a, B)
    x = senaryo(s, [900, 2000, 2100, 800, 1700, 600], 9, egri=((0.5, 42), (2.0, 56)))
    r = planla_degisken(Kaskat("k", (x,)), planla_kaskat).santraller[0]
    assert not r.ihlaller
    hacim = [1.0, *r.hacim_hm3]
    for t, debiler in enumerate(r.unite_debisi_m3s):
        acik = tuple(i for i, q in enumerate(debiler) if q > 0)
        if not acik:
            continue
        brut = 42 + 14 * ((hacim[t] + hacim[t + 1]) / 2 - 0.5) / 1.5
        en_iyi = paylastir(s, acik, [r.turbin_m3s[t]], [brut])[1][0]
        assert r.guc_mw[t] == pytest.approx(en_iyi, rel=1e-6)


@pytest.mark.parametrize("taban", [1500, 500])  # 500: fiyat bazı saatlerde eksiye düşer
def test_uzun_donem_ve_duz_isletme_kurallara_uyar(taban):
    a = A | {"en_az_calisma_saat": 3, "en_az_durus_saat": 2, "start_gideri_tl": 400}
    s = santral(a, a | {"kimlik": "A2"}, B | {"yasak_bolgeler": [[3.5, 4.5]]}, boru_kaybi_m=2)
    fiyat = [taban + 900 * np.sin(t / 3.7) + 200 * np.cos(t * 1.3) for t in range(300)]
    x = senaryo(s, fiyat, 9)
    kaskat, duz = planla_kaskat(Kaskat("k", (x,))), duz_isletme(x)
    plan = kaskat.santraller[0]
    assert not plan.ihlaller and not duz.ihlaller
    assert duz.gelir_tl < plan.gelir_tl <= kaskat.ust_sinir_tl


@pytest.mark.parametrize(
    ("degisen", "mesaj"),
    [
        ({"debi_min_m3s": 9}, "A ünitesi: debi_min"),
        ({"durum": "tatil"}, "durum"),
        ({"yasak_bolgeler": [[3, 5]]}, "yasak bölge"),
        ({"yasak_bolgeler": [[5, 6], [5.5, 7]]}, "üst üste"),
        ({"dusu_min_m": 60, "dusu_maks_m": 50}, "dusu_min_m"),
        ({"verim": 0.8, "performans": TABLO}, "verim ayrıca yazılmaz"),
        ({"verim": None, "performans": TABLO | {"debi_m3s": [2, 4, 6]}}, "kapsamalı"),
        ({"verim": None, "performans": TABLO | {"dusu_m": [60, 40]}}, "artan"),
        ({"verim": None, "performans": TABLO | {"verim": [[0.5, 0.6, 0.7]]}}, "her düşü"),
        ({"verim_egrisi": [[0, 0.5], [1, 0.9]]}, "ozel"),
        ({"kimlik": "B"}, "farklı olmalı"),
        ({"durum": "ariza", "baslangicta_calisiyor": True}, "çalışıyor olamaz"),
    ],
)
def test_unite_girdi_hatalari(degisen, mesaj):
    with pytest.raises(SenaryoHatasi, match=mesaj):
        Makine(uniteler=[A | degisen, B])


def test_santral_toplami_unitelerle_tutmali():
    m = Makine(uniteler=[A, B])
    with pytest.raises(SenaryoHatasi, match="turbin_maks_m3s, ünitelerin .* 14 "):
        Santral(50, 0.857, 12, makine=m)
    with pytest.raises(SenaryoHatasi, match="verim, ünitelerin"):
        Santral(50, 0.95, 14, makine=m)
    # Eş ünite varsayan hesaplar sessizce yanlış sonuç vermez
    with pytest.raises(SenaryoHatasi, match="yalnız eş ünitelerle"):
        santral_gucu_mw(santral(A, B), 10, 2)


def test_json_dosyasindan_okunur():
    veri = json.loads(json.dumps({"uniteler": [A, B | {"yasak_bolgeler": [[4, 5]]}]}))
    m = Makine.sozlukten(veri)
    assert m == Makine(uniteler=[A, B | {"yasak_bolgeler": [[4, 5]]}])
    assert (m.unite_sayisi, m.uniteler[1].araliklar) == (2, ((3, 4.0), (5.0, 6)))


def iki_uniteli_proje():
    p = depo.ornek_ac("tek")
    s = p["santraller"][0]["santral"]
    q = s["turbin_maks_m3s"]
    uniteler = [
        {"kimlik": "Büyük", "debi_maks_m3s": 0.7 * q, "verim": 0.92, "start_gideri_tl": 500},
        {
            "kimlik": "Küçük",
            "debi_maks_m3s": 0.3 * q,
            "verim": 0.86,
            "turbin_tipi": "kaplan",
            "durdurma_gideri_tl": 80,
        },
    ]
    m = {k: v for k, v in (s.get("makine") or {}).items() if k.startswith("boru")}
    s |= {
        "makine": m | {"uniteler": uniteler},
        "verim": 0.7 * 0.92 + 0.3 * 0.86,
        "turbin_maks_m3s": 0.7 * q + 0.3 * q,
    }
    return p


def test_proje_sonucu_hesap_izi_ve_dosyalari(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    p = iki_uniteli_proje()
    kayit = model.simulasyon(p, {})
    s = kayit["santraller"][0]
    assert s["unite_adlari"] == ["Büyük", "Küçük"]
    # Sonuç tablosunun serileri: göl değişimi = gelen - türbin - savak - ayrı can suyu; gelir = satış - gider
    onceki = s["ilk_hacim"]
    for t, son in enumerate(s["hacim"]):
        su = s["giris"][t] + s["ustten"][t] - s["turbin"][t] - s["savak"][t] - s["can_ayri"][t]
        assert son - onceki == pytest.approx(su * 0.0036, abs=2e-5)
        assert s["gelir"][t] == pytest.approx(
            s["guc"][t] * kayit["fiyat"][t] - s["gider"][t], rel=1e-6, abs=0.01
        )
        onceki = son
    assert sum(s["acilis"]) == s["ozet"]["start_sayisi"]
    for t, (q, g) in enumerate(zip(s["unite_debi"], s["unite_guc"], strict=True)):
        assert sum(q) == pytest.approx(
            s["turbin"][t], abs=2e-5
        )  # seriler 7 anlamlı basamakla saklanır
        assert sum(g) == pytest.approx(
            s["guc"][t], abs=2e-5
        )  # seriler 7 anlamlı basamakla saklanır
        satirlar = model.hesap_izi(p, kayit, 0, t)["satirlar"]
        assert all(x["tutuyor"] for x in satirlar)
        assert ("HES-UNITE-01" in {x["kimlik"] for x in satirlar}) == (sum(q) > 0)
    klasor = depo.disa_aktar(p, None)
    (csv,) = [y for y in klasor.rglob("*.csv") if "Büyük_m3s;Büyük_mw" in y.read_text("utf-8-sig")]
    satirlar = [x.split(";") for x in csv.read_text("utf-8-sig").splitlines()]
    assert {len(x) for x in satirlar} == {len(satirlar[0])}


@pytest.mark.parametrize(
    ("yol", "ayri", "artis"), [("baypas", 2.0, 0.018), ("turbin", 0.0, 0.0252)]
)
def test_can_suyu_kalemi_iki_kez_dusulmez(yol, ayri, artis):
    """1 saat: gelen 20, türbin 10, savak 3, can suyu 2 m3/s. Türbin yolunda can suyu türbinin içindedir."""
    s = replace(
        senaryo(santral(A | {"debi_maks_m3s": 10}), [1000], 20, bas=1.0), can_suyu_m3s=(2.0,)
    )
    s = replace(s, santral=replace(s.santral, can_suyu_yolu=yol))
    r = simule_et(s, [10], [3], [(10,)])
    assert model._ayri_can_suyu(s) == [ayri]
    assert r.hacim_hm3[0] - 1.0 == pytest.approx(artis)
    assert (20 - 10 - 3 - ayri) * 0.0036 == pytest.approx(artis)


def test_taranamayan_unite_girdisi_acik_hata_verir():
    santral_ = iki_uniteli_proje()["santraller"][0]["santral"]
    with pytest.raises(SenaryoHatasi, match="taranamaz"):
        tarama.uygula({"santraller": [{"santral": santral_}]}, {"verim": 1.1})


# ---- Yıllık, günlük ve dinamik hesaplar ----
def yillik(*uniteler, akis=12.0, **ek):
    """50 m düşü, neredeyse hiç göl hacmi yok: gelen su aynı gün geçer."""
    u = [Unite(**x) for x in uniteler]
    s = {
        "net_dusu_m": 50,
        "verim": ortalama_verim(u),
        "turbin_maks_m3s": toplam_debi_m3s(u),
        "makine": {"uniteler": list(uniteler)},
    }
    golsuz = {"min_hm3": 1, "maks_hm3": 1.0001}
    return _fizibilite_girdisi() | {"santral": s, "akis_m3s": [akis] * 12, "rezervuar": golsuz} | ek


ES = [{"kimlik": k, "turbin_tipi": "francis", "verim": 0.9, "debi_maks_m3s": 5} for k in "AB"]


def es_unite(g):
    """ES listesinin eş ünite yazılışı."""
    makine = {"turbin_tipi": "francis", "unite_sayisi": 2}
    return g | {"santral": g["santral"] | {"makine": makine}}


def test_farkli_unitelerle_yillik_uretim():
    # 12 m3/s: 8 + 4 paylaşımıyla 5,1012 MW, bütün yıl. Bugünkü arıza yıllık hesaba girmez
    for a in (A, A | {"durum": "ariza"}):
        r = fizibilite.fizibilite(yillik(a, B))
        assert r["enerji_mwh"] == pytest.approx(5.1012 * 8760, rel=1e-6)
    es, ayri = es_unite(yillik(*ES, akis=6.0)), yillik(*ES, akis=6.0)
    es, ayri = (fizibilite.fizibilite(x) for x in (es, ayri))
    assert ayri["guc_mw"] == pytest.approx(es["guc_mw"], rel=1e-3)
    assert ayri["enerji_mwh"] == pytest.approx(es["enerji_mwh"], rel=1e-3)


def test_olceklenen_uniteler_orantili():
    iki = olceklenmis([Unite(**(A | {"yasak_bolgeler": [[5, 6]]})), Unite(**B)], 28)
    assert [(u.debi_min_m3s, u.debi_maks_m3s) for u in iki] == [(8, 16), (6, 12)]
    assert iki[0].yasak_bolgeler == ((10, 12),)


@pytest.mark.parametrize(("duran", "kalan_mw"), [("A", 2.3544), ("B", 3.5316)])
def test_bakimda_oteki_unite_calisir(duran, kalan_mw):
    # B tek başına 6 m3/s: 9,81 x 50 x 6 x 0,8 = 2,3544 MW. A tek başına 8 m3/s: 3,5316 MW
    r = masa.bakim(yillik(A, B, bakim_gun=10, bakim_unitesi=duran))
    # Fiyat aydan aya oynar, yıl ortalaması 2000 TL/MWh
    kayip = (5.1012 - kalan_mw) * 240 * 2000
    assert np.mean([x["kayip_tl"] for x in r["satirlar"]]) == pytest.approx(kayip, rel=0.02)
    with pytest.raises(SenaryoHatasi, match="ünite yok: C"):
        masa.bakim(yillik(A, B, bakim_unitesi="C"))


def gunluk(*uniteler, **ek):
    return yillik(*uniteler) | {
        "hacim_hm3": 1.0,
        "son_hacim_hm3": 1.0,
        "bilinen_fiyat": [2000.0] * 48,
        "baslangic": "2026-03-10",
        "saat": 0,
        "calisan": ["A", "B"],
        "sure_saat": 24,
        **ek,
    }


def test_gun_ici_plan_farkli_unitelerle():
    r = gun_ici.simdiki_plan(gunluk(A, B))
    assert r["unite_adlari"] == ["A", "B"] and r["unite"] == [2] * 48
    assert np.array(r["unite_debi"]) == pytest.approx(np.tile([8, 4], (48, 1)), abs=0.05)
    # Göldeki 100 m3'lük pay bir saatte en çok 0,028 m3/s, B'nin verimiyle 0,011 MW oynatır
    assert r["guc"] == pytest.approx([5.1012] * 48, abs=0.011)
    assert sum(r["guc"]) == pytest.approx(5.1012 * 48, rel=1e-4)
    # Tek başına en çok: A 3,5316 ve B 2,3544 MW; en az: 4 ve 3 m3/s'de 1,7658 ve 1,1772 MW
    assert r["unite_en_cok_mw"] == pytest.approx([3.5316, 2.3544])
    assert r["unite_en_az_mw"] == pytest.approx([1.7658, 1.1772])
    # A daha verimli: tek başına yettiği yere kadar o, sonra ikisi birlikte
    assert [x["ad"] for x in r["paylasim"]["araliklar"]] == ["B", "A", "A + B"]
    with pytest.raises(SenaryoHatasi, match="bakımda veya arızalı"):
        gun_ici.simdiki_plan(gunluk(A | {"durum": "bakim"}, B))


def test_gun_ici_ayri_yazilan_es_uniteler_ayni_plani_verir():
    fiyat = [3000.0 if 17 <= k % 24 < 23 else 1000.0 for k in range(48)]
    gol = {"min_hm3": 1.0, "maks_hm3": 3.0}
    g = gunluk(*ES, bilinen_fiyat=fiyat, rezervuar=gol, akis_m3s=[3.0] * 12)
    g |= {"hacim_hm3": 2.0, "son_hacim_hm3": 2.0, "calisan": []}
    ayri, es = gun_ici.simdiki_plan(g), gun_ici.simdiki_plan(es_unite(g) | {"unite": 0})
    assert ayri["unite"] == es["unite"]
    assert sum(ayri["gelir"]) == pytest.approx(sum(es["gelir"]), rel=2e-3)


def test_su_yetmeyince_duran_unite():
    # A + B en az 7 m3/s ister. 6,5'te A kalır (2,868 MW, B 6 m3/s ile 2,354 MW); 3,5'te yalnız B olur
    t = gun_ici._Tesis(santral(A, B), None, 1.0, 0.0)
    ikisi = (True, True)
    assert gun_ici._suya_uydur(t, ikisi, 9.0) == (ikisi, 9.0)
    assert gun_ici._suya_uydur(t, ikisi, 6.5) == ((True, False), 6.5)
    assert gun_ici._suya_uydur(t, ikisi, 3.5) == ((False, True), 3.5)
    assert gun_ici._suya_uydur(t, ikisi, 2.0) == ((False, False), 0.0)


def test_ceyrek_saatte_farkli_unite_sinirlari():
    # Büyük 4, küçük 2 MW. İkinci saatte yalnız küçük çalışır; toplam enerji saatlik planla aynıdır
    g = {"guc": [5, 1.5, 1.5], "fiyat": [1000, 3000, 1000], "rampa_orani": 0.05}
    r = ceyrek.program(
        g | {"unite": [[1, 1], [0, 1], [0, 1]], "unite_mw": [4, 2], "en_az_mw": [2, 1]}
    )
    yuk = np.array(r["guc"]).reshape(3, 4)
    assert yuk.mean(axis=1) == pytest.approx([5, 1.5, 1.5])
    assert (yuk[1:] <= 2 + 1e-9).all() and (yuk[0] <= 6 + 1e-9).all()
    es = g | {"unite_mw": 2, "en_az_mw": 1, "guc": [3, 1.5, 1.5]}
    bir = ceyrek.program(es | {"unite": [2, 1, 1]})
    iki = ceyrek.program(
        es | {"unite": [[1, 1], [0, 1], [0, 1]], "unite_mw": [2, 2], "en_az_mw": [1, 1]}
    )
    assert iki["guc"] == pytest.approx(bir["guc"])


def test_dinamikte_secilen_unite():
    g = yillik(A, B)
    r = dinamik.turbin_ici(g | {"dinamik": {"unite": "B"}})
    assert r["debi_m3s"] == 6 and r["satirlar"][-1]["mw"] == pytest.approx(2.3544)
    assert dinamik.turbin_ici(g)["debi_m3s"] == 8  # seçilmediyse en büyüğü
    with pytest.raises(SenaryoHatasi, match="ünite yok: C"):
        dinamik.turbin_ici(g | {"dinamik": {"unite": "C"}})
    ayri = yillik(*ES)
    ayri["santral"]["makine"] |= {"boru_capi_m": 2, "boru_boyu_m": 200}
    es = es_unite(ayri)
    es["santral"]["makine"] |= {"boru_capi_m": 2, "boru_boyu_m": 200}
    ayri, es = dinamik.dinamik(ayri), dinamik.dinamik(es)
    for k in ("tm_s", "devir_dk", "en_yuksek_hiz", "basinc_artisi"):
        assert ayri[k] == pytest.approx(es[k])


def test_senaryo_farki_uniteyi_kimlikle_bulur():
    once, sonra = iki_uniteli_proje(), iki_uniteli_proje()
    u = sonra["santraller"][0]["santral"]["makine"]["uniteler"]
    u.reverse()
    u[0]["durum"] = "bakim"
    (fark,) = senaryolar.farklar(once, sonra)
    assert (fark["yer"], fark["ad"], fark["sonra"]) == ("1. santral, Küçük", "Durum", "bakim")
