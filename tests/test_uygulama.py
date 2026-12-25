import json
import socket
import urllib.error
import urllib.request

import pytest
from conftest import ORNEK

from hesplan.senaryo import SenaryoHatasi
from hesplan.uygulama import depo, model
from hesplan.uygulama.sunucu import Sunucu, ekran_dili


@pytest.fixture(autouse=True)
def klasor(tmp_path, monkeypatch):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path / "p"))
    return tmp_path / "p"


@pytest.fixture
def sunucu():
    s = Sunucu()
    s.baslat()
    yield s
    s.shutdown()
    s.server_close()


def iste(sunucu, yol, veri=None, **basliklar):
    basliklar.setdefault("X-Anahtar", sunucu.anahtar)
    istek = urllib.request.Request(
        f"http://127.0.0.1:{sunucu.server_port}{yol}",
        data=None if veri is None else json.dumps(veri).encode(),
        headers=basliklar,
    )
    try:
        with urllib.request.urlopen(istek) as y:
            return y.status, y.read().decode()
    except urllib.error.HTTPError as hata:
        return hata.code, hata.read().decode()


def test_ornekler_komut_satiriyla_ayni_sonucu_verir():
    assert model.calistir(depo.ornek_ac("tek"))["ozet"]["gelir_tl"] == pytest.approx(
        1_542_602.88, rel=1e-6
    )
    kaskat = model.calistir(depo.ornek_ac("kaskat"))
    assert kaskat["ozet"]["gelir_tl"] >= kaskat["ayri_gelir_tl"] > kaskat["duz"]["gelir_tl"]
    toplam = sum(sum(s["gelir"]) for s in kaskat["santraller"])
    assert toplam == pytest.approx(kaskat["ozet"]["gelir_tl"], rel=1e-5)


def test_kollu_ornek_suyu_korur_ve_ayri_plandan_iyidir():
    s = model.calistir(depo.ornek_ac("havza"))
    assert s["ozet"]["gelir_tl"] >= s["ayri_gelir_tl"] > s["duz"]["gelir_tl"]
    kaskat, plan, _, _ = model.coz(depo.ornek_ac("havza"))
    # hm3: bütün kollara giren + baştaki göl ve yol = çıkan + sondaki göl ve yol
    giren = 0.0036 * sum(sum(x.giris_m3s) for x in kaskat.santraller)
    ova, can = plan.santraller[3], kaskat.santraller[3].can_suyu_m3s
    cikan = 0.0036 * (sum(ova.turbin_m3s) + sum(ova.savak_m3s) + sum(can))
    bas = sum(x.rezervuar.baslangic_hm3 for x in kaskat.santraller) + 0.0036 * (66 + 24 + 76)
    son = sum(x.hacim_hm3[-1] for x in plan.santraller) + sum(plan.yolda_son_hm3)
    assert bas + giren == pytest.approx(son + cikan, abs=1e-6)


def test_yeni_proje_calisir():
    # Gelen 20, can suyu 2: günde 18 x 24 = 432 birim su. 3000 TL'lik 6 saatte 40 x 6 = 240,
    # kalan 192 birim 2000 TL'lik 8 saatte (en çok 320) kullanılır.
    gelir = 9.81 * 50 * 0.9 / 1000 * (240 * 3000 + 192 * 2000)
    proje = model.yeni_proje()
    sonuc = model.calistir(proje)
    # Ünite en az üç saat çalışır; verim eğrisi yüzünden gelir ideal türbinin altındadır
    unite = [0, *sonuc["santraller"][0]["unite"]]
    acilis = [t for t in range(1, 25) if unite[t] > unite[t - 1]]
    assert acilis and all(min(unite[t : t + 3]) >= unite[t] for t in acilis if t < 23)
    assert 0.9 * gelir < sonuc["ozet"]["gelir_tl"] < gelir
    assert sonuc["ozet"]["gelir_tl"] <= sonuc["ust_sinir_tl"]
    del proje["santraller"][0]["santral"]["makine"]
    assert model.calistir(proje)["ozet"]["gelir_tl"] == pytest.approx(gelir, rel=1e-6)


def test_makine_bilgisi():
    makine = {"turbin_tipi": "kaplan", "unite_sayisi": 2, "boru_kaybi_m": 1}
    b = model.makine_bilgisi(
        {"net_dusu_m": 21, "verim": 0.9, "turbin_maks_m3s": 40, "makine": makine}
    )
    # Tam yükte Kaplan: 1 - 3,5 x (1/3)^6 = 0,995199
    assert b["guc_mw"] == pytest.approx(9.81 * 40 * 20 * 0.9 * 0.995199 / 1000, rel=1e-5)
    assert (b["yuk"][0], b["yuk"][-1]) == (0.15, 1)


def test_kaskat_ekonomisi_toplam_enerjiyi_kullanir():
    proje = depo.ornek_ac("kaskat")
    proje["ekonomi"] = {
        "yatirim_tl": [1e9],
        "omur_yil": 30,
        "iskonto_orani": 0.08,
        "sabit_gider_tl_yil": 1e7,
        "gelir_gerceklesme_orani": 0.5,
        "yila_olcekle": True,
    }
    plan = model.calistir(proje)["ozet"]
    sonuc = model.ekonomi_hesapla(proje)
    assert sonuc["yillik_enerji_mwh"] == pytest.approx(plan["enerji_mwh"] * 8760 / 48)
    fiyat = 0.5 * plan["gelir_tl"] / plan["enerji_mwh"]
    assert sonuc["ortalama_fiyat_tl_mwh"] == pytest.approx(fiyat)
    proje["ekonomi"]["yila_olcekle"] = False
    with pytest.raises(SenaryoHatasi, match="48 saat"):
        model.ekonomi_hesapla(proje)


def test_kaydet_ac_ve_uzerine_yazma(klasor):
    proje = depo.ornek_ac("kaskat") | {"ad": "Dere: 1/2"}
    assert depo.kaydet(proje, False)["var"] is False
    assert depo.kaydet(proje, False)["var"] is True
    assert depo.ac("Dere: 1/2") == proje
    assert [p.name for p in klasor.iterdir()] == ["Dere- 1-2.hes.json"]


@pytest.mark.parametrize("ad", ["", "  ", "...", None])
def test_gecersiz_ad(ad):
    with pytest.raises(SenaryoHatasi, match="ad verin"):
        depo.kaydet(model.yeni_proje() | {"ad": ad}, False)


@pytest.mark.parametrize("ad", ["../../kacak", "C:\\x", "con", "a\nb"])
def test_ad_klasorden_cikamaz(klasor, ad):
    depo.kaydet(model.yeni_proje() | {"ad": ad}, False)
    (dosya,) = klasor.iterdir()
    assert dosya.name.lower() != "con.hes.json"


def test_bozuk_otomatik_kayit_acilisi_engellemez(klasor):
    depo.otomatik_kaydet(model.yeni_proje())
    assert depo.otomatik_ac() == model.yeni_proje()
    # Bozuk dosyada son sağlam açılışın hâli gelir, o da bozuksa yeni projeyle açılır
    for bozuk in ('{"yarim', "[]"):
        (klasor / depo.OTOMATIK).write_text(bozuk, encoding="utf-8")
        assert depo.otomatik_ac() == model.yeni_proje()
    for bozuk in ('{"yarim', "[]"):
        (klasor / depo.ONCEKI_OTOMATIK).write_text(bozuk, encoding="utf-8")
        assert depo.otomatik_ac() is None


@pytest.mark.parametrize(
    "bozma", [{"fiyat_tl_mwh": 5}, {"santraller": [{}]}, {"adim_saat": "1"}, {"surum": 3}]
)
def test_bozuk_proje_dosyasi_anlasilir_hata_verir(bozma):
    with pytest.raises(SenaryoHatasi):
        depo.denetle(model.yeni_proje() | bozma)


def test_rapor_dosyalari():
    klasor = depo.disa_aktar(depo.ornek_ac("yatirim"))
    assert {y.name for y in klasor.iterdir()} == {
        "rapor.html",
        "plan_1.csv",
        "formuller.csv",
        "ekonomi.html",
    }


def test_csv_donemi_dosyadan_bulur():
    v = model.csv_al("\ufeff" + ORNEK.with_suffix(".csv").read_text(encoding="utf-8"))
    assert (v["baslangic"], v["adim_saat"]) == ("2026-01-01T00:00+03:00", 1)
    assert len(v["fiyat_tl_mwh"]) == 24
    with pytest.raises(SenaryoHatasi, match="zaman"):
        model.csv_al("a,b\n1,2\n3,4")


def test_sunucu_yalniz_kendi_sayfasina_yanit_verir(sunucu):
    assert iste(sunucu, "/api/acilis", {})[0] == 200
    assert iste(sunucu, "/api/acilis", {}, **{"X-Anahtar": "yanlis"})[0] == 403
    assert iste(sunucu, "/api/acilis", {}, Host="kotu.example")[0] == 403
    assert iste(sunucu, "/?a=" + sunucu.anahtar)[0] == 200
    assert iste(sunucu, "/")[0] == 404
    assert iste(sunucu, "/../depo.py")[0] == 404
    for yol in ("/uygulama.js", "/grafik.js", "/uygulama.css"):
        kod, metin = iste(sunucu, yol)
        assert kod == 200 and "https://" not in metin


def test_hata_ekran_diliyle_gelir(sunucu):
    proje = model.yeni_proje()
    proje["santraller"][0]["rezervuar"]["baslangic_hm3"] = 9
    kod, metin = iste(sunucu, "/api/calistir", {"proje": proje})
    assert kod == 400
    hata = json.loads(metin)["hata"]
    assert "Santral 1: Başlangıç hacmi" in hata and "_hm3" not in hata
    assert ekran_dili("net_dusu_m pozitif olmalı: 0") == "Net düşü pozitif olmalı: 0"


def test_iptal_hesaptan_once_de_gelebilir(sunucu):
    proje = model.yeni_proje()
    proje["fiyat_tl_mwh"][0] = 1111.25
    assert iste(sunucu, "/api/iptal", {"is": "k1"})[0] == 200
    kod, metin = iste(sunucu, "/api/calistir", {"proje": proje, "is": "k1"})
    assert kod == 400 and json.loads(metin)["hata"] == "Hesap durduruldu"
    assert iste(sunucu, "/api/calistir", {"proje": proje, "is": "k2"})[0] == 200


def test_ptf_istekleri(sunucu):
    ptf = json.loads(iste(sunucu, "/api/ptf_ornek", {})[1])
    kod, metin = iste(sunucu, "/api/ptf_tahmin", {"ptf": ptf, "gun": 1})
    assert kod == 200 and len(json.loads(metin)["tahmin"]) == 24
    kod, metin = iste(sunucu, "/api/ptf_oku", {"metin": "2500\n2600", "baslangic": "2026-01-01"})
    assert kod == 400 and "24 saatlik" in json.loads(metin)["hata"]


def test_ayni_anda_gelen_baglantilar_kuyruga_sigar():
    s = Sunucu()  # başlatılmadı: hiçbir bağlantı henüz kabul edilmiyor
    acik = []
    try:
        for _ in range(40):
            acik.append(socket.create_connection(("127.0.0.1", s.server_port), timeout=2))
    finally:
        for b in acik:
            b.close()
        s.server_close()
    assert len(acik) == 40


def test_net_guc_motordan_gelir():
    # Q 10, H 100 m; verim 0,95, su ağırlığı 1,1, iletim 0,9. Motor çarpımı en çok 1 alır:
    # önce 0,95 x 1,1 = 1,045 yerine 1 -> 9,81 MW; sonra 0,95 x 1,1 x 0,9 = 0,9405 -> 9,226305 MW
    makine = {"turbin_tipi": "sabit", "su_agirligi_orani": 1.1}
    s = {"net_dusu_m": 100, "verim": 0.95, "turbin_maks_m3s": 10, "makine": makine}
    r = model.kurulu_guc(s | {"iletim_kaybi_orani": 0.1})
    assert (r["mw"], r["net_mw"]) == pytest.approx((9.81, 9.226305))
    # Olağan durumda net güç, yalnız iletim kaybı kadar azdır: 9,81 x 0,9 = 8,829
    r = model.kurulu_guc(s | {"verim": 0.9, "makine": None, "iletim_kaybi_orani": 0.1})
    assert (r["mw"], r["net_mw"]) == pytest.approx((8.829, 7.9461))
