"""Türkiye güneş ve rüzgâr göstergesi: yanıtlar sentetiktir, ağa çıkılmaz."""

import json
import urllib.parse
from datetime import date, timedelta

import numpy as np
import pytest

from hesplan import fiyat
from hesplan.senaryo import SenaryoHatasi
from hesplan.uygulama import epias, ulke_hava

BUGUN = date(2026, 3, 10)


def sahte_getir(istekler):
    """Her yerde son tahmin 500, bir gün önceki tahmin 100 + yer sırası."""

    def getir(adres, kaynak, veri=None, sure=40):
        s = {k: v[0] for k, v in urllib.parse.parse_qs(adres.split("?")[1]).items()}
        istekler.append(s)
        alan = s["hourly"].split(",")[0]
        ilk, son = date.fromisoformat(s["start_date"]), date.fromisoformat(s["end_date"])
        gunler = [ilk + timedelta(days=i) for i in range((son - ilk).days + 1)]
        zaman = [f"{g}T{h:02}:00" for g in gunler for h in range(24)]
        kat = 500 if alan.startswith("short") else 20
        return json.dumps(
            [
                {
                    "hourly": {
                        "time": zaman,
                        alan: [kat] * len(zaman),
                        f"{alan}_previous_day1": [100 + k if kat == 500 else 0] * len(zaman),
                    }
                    | {f"{alan}_previous_day{n}": [n] * len(zaman) for n in range(2, 8)}
                }
                for k in range(len(s["latitude"].split(",")))
            ]
        ).encode()

    return getir


def test_gecmis_onceki_tahminden_gelecek_son_tahminden(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    istekler = []
    monkeypatch.setattr(ulke_hava, "_getir", sahte_getir(istekler))
    ulke_hava.guncelle(BUGUN)
    g = ulke_hava.oku()
    # Ağırlıklar 0,25 0,15 0,15 0,20 0,15 0,10: 100 + 0,15 + 0,30 + 0,60 + 0,60 + 0,50
    assert g["gunes"]["2026-03-10"] == pytest.approx([102.15] * 24)
    assert g["gunes"]["2026-03-11"] == pytest.approx([500] * 24)
    assert g["ruzgar"]["2026-03-10"] == [0] * 24
    assert g["ruzgar"]["2026-03-11"] == pytest.approx([1] * 24)
    assert max(g["gunes"]) == "2026-03-17"
    ulke_hava.guncelle(BUGUN + timedelta(days=1))  # ikinci kez yalnız son günler istenir
    # İki veri için ikişer istek: bir gün önceki uzun geçmiş ve 2-7 gün önceki son 180 gün
    assert istekler[1]["start_date"] == (BUGUN - timedelta(days=180)).isoformat()
    assert istekler[4]["start_date"] == "2026-03-07"
    # 3 gün sonrası için 3 gün önceki tahmin, bugünkü (en son) tahmindir; 5 gün önceki, 5 gün öncekidir
    e = g["erken"]["gunes"]
    assert set(e) == {"2", "3", "4", "5", "6", "7"}
    assert e["3"]["2026-03-13"] == pytest.approx([500] * 24) and "2026-03-14" not in e["3"]
    assert e["5"]["2026-03-13"] == e["5"]["2026-03-01"] == [5] * 24


def test_turbin_payi():
    # (6^3 - 27) / (1728 - 27) = 0,1111
    assert ulke_hava.turbin_payi([2, 6, 12, 20, 26]) == pytest.approx(
        [0, 0.11111, 1, 1, 0], abs=1e-4
    )


def test_bozuk_yanit():
    with pytest.raises(SenaryoHatasi, match="beklenen biçimde"):
        ulke_hava.coz({"hourly": {}}, "gunes", BUGUN)


def test_epias_ruzgari_yarini_yoksa_hava_kullanilir(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    gun = lambda d: (BUGUN + timedelta(days=d)).isoformat()
    veri = {"ptf": {gun(0): [1] * 24}, "ruzgar": {gun(0): [7000] * 24}}
    epias._yaz(veri)
    (tmp_path / "epias" / "hava.json").write_text(
        json.dumps({"ruzgar": {gun(0): [0.4] * 24, gun(1): [0.5] * 24}})
    )
    s = epias.ptf_gecmisi(BUGUN)["saatlik"]
    assert s["ruzgar"]["degerler"] == [0.4] * 24 + [0.5] * 24
    epias._yaz(veri | {"ruzgar": {gun(0): [7000] * 24, gun(1): [6000] * 24}})
    s = epias.ptf_gecmisi(BUGUN)["saatlik"]
    assert s["ruzgar"]["degerler"] == [7000] * 24 + [6000] * 24
    assert "gunes" not in s


def test_uzak_gunun_tahmini_tuttugu_kadar_sayilir(tmp_path, monkeypatch):
    """Hedef = 1000 + 100 x sapma, uzak tahmin = 5 + sapma + hata; hata sapmayla ilişkisiz ve aynı boyda:
    en küçük kareler eğimi 100 x 1 / (1 + 1) = 50 olur."""
    gun = lambda d: (BUGUN + timedelta(days=d)).isoformat()
    # Dört günlük düzen: sapma +1 +1 -1 -1, hata +1 -1 +1 -1; çarpımlarının toplamı sıfır
    sapma, hata = [1, 1, -1, -1], [1, -1, 1, -1]
    gunler = range(-79, 1)
    hedef = {gun(d): [1000 + 100 * sapma[d % 4]] * 24 for d in gunler} | {gun(1): [900] * 24}
    uzak = {gun(d): [5 + sapma[d % 4] + hata[d % 4]] * 24 for d in gunler}
    hava = {"erken": {"ruzgar": {str(n): uzak | {gun(n): [8] * 24} for n in range(2, 8)}}}
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))

    def kur(hava, fiyat_gunleri=gunler, ruzgar=hedef):
        epias._yaz({"ptf": {gun(d): [1.0] * 24 for d in fiyat_gunleri}, "ruzgar": ruzgar})
        (tmp_path / "epias" / "hava.json").write_text(json.dumps(hava))
        veri = epias.ptf_gecmisi(BUGUN)
        g = fiyat.gecmis_kur(veri)
        return veri["saatlik"], g, fiyat._ileri_veri(g, 7)

    s, g, u = kur(hava)
    # Yarından sonrası yalnız ayrı bölümdedir; saklanan tahmin hamdır
    assert len(s["ruzgar"]["degerler"]) == 24 * 81 and s["ruzgar"]["erken"]["arsiv_gun"] == 80
    assert g.erken["ruzgar"][2, 82, 0] == 8
    assert np.isnan(g.erken["ruzgar"][2, 83]).all()  # dört gün sonrası üç gün önceden bilinemez
    u = u["ruzgar"][80:]
    assert u[0, 0] == 900  # yarın: hedefin kendisi
    # Uzak günler: sapma 8 - 5 = 3
    np.testing.assert_allclose(u[1:], 1000 + 50 * 3)
    assert fiyat._arsiv_eksik(g, 7) == []
    # Yarının fiyatı da biliniyorsa tahminin ilk günü öbür gündür: ilk sıra iki gün önceki tahmin olur
    _, g, u = kur(hava, range(-79, 2))
    assert len(g.fiyat) == 81 and len(g.erken["ruzgar"]) == 6
    # Yarın da ortak gün değildir (tahmini o gün için yapılmadı): ayar aynı kalır
    np.testing.assert_allclose(u["ruzgar"][81:87], 1150)


@pytest.mark.parametrize("son", [0, -3])  # fiyat bugün veya üç gün önce bitiyor
@pytest.mark.parametrize("arsiv", [0, 30, 100])
def test_sonraki_gunler_denemeye_sizmaz(tmp_path, monkeypatch, arsiv, son):
    """Yük ve rüzgâr yok; güneşin 100 geçmiş, 7 gelecek günü var. Geçmiş günler bir gün önceki tahmindir:
    eski bir denemede yarından sonrası olarak görülürse kopya olur."""
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    gun = lambda d: (BUGUN + timedelta(days=d)).isoformat()
    rng = np.random.default_rng(3)
    epias._yaz({"ptf": {gun(d): rng.uniform(1000, 3000, 24).tolist() for d in range(-99, son + 1)}})

    def kur():
        gunes = {gun(d): rng.uniform(0, 900, 24).tolist() for d in range(-99, 8)}
        uzak = {
            str(n): {gun(d): [400.0] * 24 for d in range(1 - arsiv, n + 1)} for n in range(2, 8)
        }
        hava = {"gunes": gunes, "erken": {"gunes": uzak}}
        (tmp_path / "epias" / "hava.json").write_text(
            json.dumps(hava if arsiv else hava | {"erken": {}})
        )
        return fiyat.gecmis_kur(epias.ptf_gecmisi(BUGUN))

    g = kur()
    assert g.bilinen_gun == 1  # yalnız fiyatın bittiği günün ertesi
    eski = fiyat._kes(g, 80)
    once = fiyat.birlesim(eski, 7), fiyat.ileri_birlesim(eski, 7)
    g.saatlik["gunes"][81:] += 500  # o gün bilinmeyen günler
    eski = fiyat._kes(g, 80)
    np.testing.assert_array_equal(fiyat.birlesim(eski, 7), once[0])
    np.testing.assert_array_equal(fiyat.ileri_birlesim(eski, 7), once[1])
    r = fiyat.tahmin_et(g, 7)
    if arsiv < 42:
        assert r["ileri_eksik"] == ["gunes"] and r["ileri"] is None
    else:
        assert r["ileri_eksik"] == [] and r["ileri"]
