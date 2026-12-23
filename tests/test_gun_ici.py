"""Gün içi plan: elle bulunabilen kararlar, sınırlar ve bağımsız arama."""

import itertools

import numpy as np
import pytest

from hesplan import gun_ici
from hesplan.senaryo import SenaryoHatasi

# Sabit verim, ünite başına 10 m3/s ve 100 m: tam yükte 8,829 MW (verim 0,9)
TEMEL = {
    "santral": {
        "net_dusu_m": 100,
        "verim": 0.9,
        "turbin_maks_m3s": 20,
        "makine": {
            "turbin_tipi": "sabit",
            "unite_sayisi": 2,
            "en_az_debi_orani": 0.5,
            "en_az_calisma_saat": 3,
            "en_az_durus_saat": 1,
        },
    },
    "rezervuar": {"min_hm3": 1.0, "maks_hm3": 3.0},
    "hacim_hm3": 2.0,
    "son_hacim_hm3": 2.0,
    "akis_m3s": [5.0] * 12,
    "can_suyu_orani": 0,
    "ortalama_fiyat_tl_mwh": 2000,
    "baslangic": "2026-03-10",
    "saat": 0,
    "unite": 0,
    "sure_saat": 24,
}
MW = 9.81 * 100 * 0.9 / 1000


def fiyatli(saatler, yuksek=3000.0, dusuk=1000.0):
    return [yuksek if k % 24 in saatler else dusuk for k in range(48)]


def test_su_pahali_saatlerde_kullanilir():
    """48 saatte 5 m3/s: 240 saat-m3/s su, 12 tam yük saati. Pahalı 12 saate tam sığar."""
    r = gun_ici.simdiki_plan(TEMEL | {"bilinen_fiyat": fiyatli(range(17, 23))})
    beklenen = [2 if 17 <= k % 24 < 23 else 0 for k in range(48)]
    assert r["unite"] == beklenen
    assert sum(r["gelir"]) == pytest.approx(12 * 20 * MW * 3000, rel=1e-3)
    assert r["hacim"][-1] == pytest.approx(2.0, abs=1e-5)


def test_yeni_acilan_unite_uc_saat_dolmadan_durmaz():
    """Saat 10'da bir saattir çalışan ünite, fiyat düşük olsa da iki saat daha çalışır."""
    g = TEMEL | {"bilinen_fiyat": fiyatli(range(17, 23)), "saat": 10, "unite": 1}
    yeni = gun_ici.simdiki_plan(g | {"sure_saat": 1})
    eski = gun_ici.simdiki_plan(g | {"sure_saat": 5})
    assert yeni["unite"][:3] == [1, 1, 0]
    assert eski["unite"][0] == 0


def test_olculen_akis_plani_degistirir():
    g = TEMEL | {"bilinen_fiyat": fiyatli(range(17, 23))}
    az, cok = (gun_ici.simdiki_plan(g | {"akis_simdi_m3s": x}) for x in (2, 15))
    assert az["akis"][0] == 2 and cok["akis"][0] == 15
    assert abs(cok["akis"][-1] - 5) < 0.2 * 10  # fark iki günde büyük ölçüde kaybolur
    assert sum(cok["guc"]) > sum(az["guc"])


def test_satilan_uretimden_ancak_kazanc_bedeli_asarsa_sapilir():
    """Satılan saatler 10-16. Pahalı saat %5 daha kârlı: sapma bedeli iki yönlü %3 ise değmez."""
    fiyat = [2000.0] * 48
    fiyat[17:23] = [2100.0] * 6
    satilan = [2 * 10 * MW if 10 <= k < 16 else 0.0 for k in range(24)]
    g = TEMEL | {"bilinen_fiyat": fiyat, "satilan_mw": satilan}
    sadik = gun_ici.simdiki_plan(g | {"sapma_orani": 0.03})
    kayan = gun_ici.simdiki_plan(g | {"sapma_orani": 0.0})
    assert sadik["guc"][10:16] == pytest.approx([2 * 10 * MW] * 6, rel=1e-3)
    assert sum(kayan["guc"][17:23]) > 0.9 * 6 * 2 * 10 * MW


def test_plan_kaba_aramayla_ayni_geliri_bulur():
    """Tek üniteli küçük örnek: bütün açık-kapalı dizileri denenir (son 8 saat, tam veya yarım yük)."""
    s = TEMEL["santral"]
    g = TEMEL | {
        "santral": s | {"turbin_maks_m3s": 10, "makine": s["makine"] | {"unite_sayisi": 1}},
        "akis_m3s": [0.0] * 12,
        "hacim_hm3": 1.0 + 40 * 0.0036,  # 4 tam yük saati
        "son_hacim_hm3": 1.0,
        "saat": 23,
    }
    p = [0.0] * 48
    p[24:32] = [900, 2500, 1000, 2600, 800, 2400, 2300, 700]
    r = gun_ici.simdiki_plan(g | {"bilinen_fiyat": p})
    en_iyi = 0.0
    for dizi in itertools.product((0, 5, 10), repeat=8):
        if sum(dizi) > 40:
            continue
        acik = [0] + [int(q > 0) for q in dizi] + [0]
        bas = [i for i in range(1, 10) if acik[i] > acik[i - 1]]
        son = [i for i in range(1, 10) if acik[i] < acik[i - 1]]
        if any(b - a < 3 for a, b in zip(bas, son, strict=True) if b < 9):
            continue
        en_iyi = max(en_iyi, sum(q * MW * f for q, f in zip(dizi, p[24:32], strict=True)))
    assert sum(r["gelir"]) >= en_iyi * (1 - 1e-3)
    assert sum(r["gelir"]) <= 40 * MW * 2600


def test_yuk_tablosu_en_verimli_unite_sayisini_verir():
    """Her debide seçilen ünite sayısının gücü, öteki sayılarınkinden az değildir."""
    from hesplan.senaryo import Santral

    s = Santral(80, 0.9, 45, makine={"turbin_tipi": "francis", "unite_sayisi": 3})
    t = gun_ici.yuk_tablosu(s)
    assert [a["unite"] for a in t["araliklar"]] == [1, 2, 3]
    for i, q in enumerate(t["debi"]):
        secilen = next(a["unite"] for a in t["araliklar"] if a["bas_m3s"] <= q <= a["son_m3s"])
        digerleri = [v[i] for v in t["verim"] if v[i] is not None]
        assert t["verim"][secilen - 1][i] == max(digerleri)


def test_uygula_su_yetmezse_uniteyi_azaltir_ve_taskini_turbine_verir():
    t, _ = gun_ici._oku(TEMEL)
    y = gun_ici._Gidis([1.0 + 7 * 0.0036], [2], [], [], [])
    gun_ici._uygula(t, y, 20, 2, 0.0, 0.0)  # yalnız 7 m3/s'lik su var; iki ünite en az 10 ister
    assert (y.unite[-1], y.zorunlu) == (1, 1)
    assert y.turbin[-1] == pytest.approx(7) and y.hacim[-1] == pytest.approx(1.0)
    y = gun_ici._Gidis([3.0], [1], [], [], [])
    gun_ici._uygula(t, y, 6, 1, 25.0, 0.0)  # göl dolu: ünite tam yüke çıkar, 15 m3/s savaklanır
    assert y.turbin[-1] == pytest.approx(10) and y.savak[-1] == pytest.approx(15)
    assert y.hacim[-1] == pytest.approx(3.0)


def test_deneme_hatasiz_tahminde_uc_isletme_ayni():
    r = gun_ici.deneme(TEMEL | {"su_hatasi": 0, "fiyat_hatasi": 0, "deneme_gunu": 1})
    gelir = [r["ozet"][ad]["gelir_tl"] for ad in ("sabit", "yenilenen", "bilen")]
    assert max(gelir) == pytest.approx(min(gelir), rel=5e-3)


def test_deneme_su_dengesi_ve_ust_sinir():
    r = gun_ici.deneme(TEMEL | {"deneme_gunu": 3, "su_hatasi": 0.4, "tohum": 7})
    a = r["ayrinti"]
    for ad in ("sabit", "yenilenen", "bilen"):
        v = np.array([2.0, *a[ad]["hacim"]])
        assert v.min() >= 1 - 1e-9 and v.max() <= 3 + 1e-9
        # Sabit düşüde türbin suyu = güç / katsayı; savak yoksa hacim farkını verir
        q = np.array(a[ad]["guc"]) / MW
        savak = r["gunler"][0]["sonuc"][ad]["savak_hm3"]
        assert v[-1] - v[0] == pytest.approx((sum(a["akis"]) - q.sum()) * 0.0036 - savak, abs=1e-6)
    for d in r["gunler"]:
        s = {k: x["toplam_tl"] for k, x in d["sonuc"].items()}
        assert s["bilen"] >= max(s["sabit"], s["yenilenen"]) * (1 - 5e-3)


@pytest.mark.parametrize(
    "ek", [{"saat": 24}, {"unite": 3}, {"hacim_hm3": 9}, {"bilinen_fiyat": [1.0] * 49}]
)
def test_gecersiz_girdi(ek):
    with pytest.raises(SenaryoHatasi):
        gun_ici.simdiki_plan(TEMEL | ek)


def test_goldeki_suyun_seviye_degeri_plana_girer():
    """Fiyat hep aynıyken göl yüksek tutulur: üretim dönemin sonuna kayar ve sabit düşülü plandan çok
    enerji çıkar."""
    g = TEMEL | {"bilinen_fiyat": [2000.0] * 48}
    egri = {"dusu_egrisi": [[1.0, 60.0], [2.0, 100.0], [3.0, 140.0]]}
    r = gun_ici.simdiki_plan(g | egri)
    assert sum(r["turbin"][24:]) > sum(r["turbin"][:24])
    # Suyun tamamı hep orta seviyede kullanılsaydı çıkacak enerji
    assert sum(r["guc"]) > 240 * MW * 1.01
