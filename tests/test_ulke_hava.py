"""Türkiye güneş ve rüzgâr göstergesi: yanıtlar sentetiktir, ağa çıkılmaz."""

import json
import urllib.parse
from datetime import date, timedelta

import pytest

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
    # İki veri için ikişer istek: bir gün önceki uzun geçmiş ve 2-7 gün önceki son 140 gün
    assert istekler[1]["start_date"] == (BUGUN - timedelta(days=140)).isoformat()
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
    r = ulke_hava.ileri_gunler(hedef, "ruzgar", hava, BUGUN + timedelta(days=1), BUGUN)
    assert len(r["degerler"]) == 7
    ilk = date.fromisoformat(r["ilk_gun"][:10])

    def oku(sira, g):
        return r["degerler"][sira][24 * ((BUGUN - ilk).days + g)]

    assert oku(0, 1) == 900  # yarın: hedefin kendisi
    assert oku(2, 3) == pytest.approx(1000 + 50 * 3)  # üç gün sonrası: sapma 8 - 5 = 3
    assert oku(2, 4) is None  # dört gün sonrası üç gün önceden bilinemez
    # Yarının fiyatı da biliniyorsa tahminin ilk günü öbür gündür: ilk sıra iki gün önceki tahmin olur
    r = ulke_hava.ileri_gunler(hedef, "ruzgar", hava, BUGUN + timedelta(days=2), BUGUN)
    assert len(r["degerler"]) == 6 and oku(0, 2) == pytest.approx(1150)
    # Kısa arşivle oran ölçülemez
    kisa = {
        "erken": {
            "ruzgar": {n: dict(list(x.items())[-30:]) for n, x in hava["erken"]["ruzgar"].items()}
        }
    }
    assert ulke_hava.ileri_gunler(hedef, "ruzgar", kisa, BUGUN + timedelta(days=1), BUGUN) is None

    # EPİAŞ'tan kurulan geçmişte yarından sonrası yalnız ayrı bölümdedir
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    epias._yaz({"ptf": {gun(d): [1.0] * 24 for d in gunler}, "ruzgar": hedef})
    (tmp_path / "epias" / "hava.json").write_text(json.dumps(hava))
    s = epias.ptf_gecmisi(BUGUN)["saatlik"]["ruzgar"]
    assert len(s["degerler"]) == 24 * 81 and len(s["erken"]["degerler"]) == 7
