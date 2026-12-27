"""Senaryolar: proje dosyasının sürüm geçişi, simülasyon künyesi ve iki senaryonun farkı.

Projenin üst düzeyindeki alanlar etkin senaryonun girdisidir; öbür senaryoların girdisi kendi kaydında
durur. Kurallar: docs/kararlar/0030-senaryolar.md
"""

import hashlib
import json
from importlib.metadata import version
from importlib.resources import files

from hesplan import dogrusal_model, unite
from hesplan.senaryo import SenaryoHatasi

SURUM = 2
OZET_SURUMU = 1  # özetin kapsamı değişirse artar; başka sürümdeki kayıt yeniden çözülmelidir
BAZ = "baz"
# Etkin senaryonun girdisi olmayan, bütün projeye ait alanlar
ORTAK_ALANLAR = {"surum", "ad", "yol", "calismalar", "senaryolar", "senaryo", "kosular", "haftalar"}
MODEL_ALANLARI = ("ad", "baslangic", "adim_saat", "fiyat_tl_mwh", "santraller")
HESAP_DISI = {"cli.py", "rapor.py", "kaskat_rapor.py", "ekonomi_rapor.py", "__init__.py"}


# ---- Proje dosyası ----
def baz_senaryo() -> dict:
    return {"id": BAZ, "ad": "Baz senaryo", "aciklama": "", "ust": None, "zaman": None}


def yukselt(proje: dict) -> dict:
    """Sürüm 1 dosyayı sürüm 2'ye çevirir; model ve sonuçlar değişmez, hepsi baz senaryonun olur."""
    surum = proje.get("surum")
    if surum == 1:
        proje.setdefault("calismalar", [])
        for c in proje["calismalar"]:
            c["senaryo"] = BAZ
        proje |= {"surum": SURUM, "senaryolar": [baz_senaryo()], "senaryo": BAZ}
    elif surum != SURUM:
        raise SenaryoHatasi("Bu proje dosyası uygulamanın başka bir sürümüyle yazılmış")
    return proje


def denetle(proje: dict) -> None:
    """Senaryo kayıtlarının tutarlı olduğunu denetler, kaydı değişmiş simülasyonları işaretler."""
    kayitlar = proje["senaryolar"]
    kimlikler = [s["id"] for s in kayitlar]
    if len(set(kimlikler)) != len(kimlikler) or proje["senaryo"] not in kimlikler:
        raise SenaryoHatasi("Proje dosyasındaki senaryo kayıtları birbirini tutmuyor")
    for s in kayitlar:
        etkin = s["id"] == proje["senaryo"]
        if not isinstance(s["ad"], str) or etkin == isinstance(s.get("girdi"), dict):
            raise SenaryoHatasi("Proje dosyasındaki bir senaryonun girdisi eksik")
        if s["ust"] is not None and s["ust"] not in kimlikler:
            raise SenaryoHatasi("Proje dosyasındaki bir senaryonun üst senaryosu yok")
        _zincir(s, {x["id"]: x["ust"] for x in kayitlar})
    for c in proje["calismalar"]:
        if c["senaryo"] not in kimlikler:
            raise SenaryoHatasi("Proje dosyasındaki bir simülasyonun senaryosu yok")
        kunye = c["sonuc"].get("kunye") or {}
        c.pop("degismis", None)
        if kunye.get("ozet_surumu") == OZET_SURUMU and kunye.get("ozet") != ozet(c):
            c["degismis"] = True


def _zincir(senaryo: dict, ustler: dict) -> None:
    gorulen, kimlik = set(), senaryo["id"]
    while kimlik is not None:
        if kimlik in gorulen:
            raise SenaryoHatasi("Proje dosyasında senaryolar birbirinin üstü olarak yazılmış")
        gorulen.add(kimlik)
        kimlik = ustler[kimlik]


# ---- Simülasyon künyesi ----
def ozet(kayit: dict) -> str:
    """Kaydın model ve sonucunun parmak izi; sonuç ekonomi, kaynak, motor ve ayarları da taşır.

    Dışarıda yalnız özetin kendisi kalır. Ekrandan geçen sayıda 1 ile 1.0 aynı sayılır."""
    model, sonuc = kayit["model"], kayit["sonuc"]
    veri = [
        {k: model.get(k) for k in MODEL_ALANLARI},
        sonuc | {"kunye": {k: v for k, v in sonuc["kunye"].items() if k != "ozet"}},
    ]
    metin = json.dumps(_duz(veri), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(metin.encode()).hexdigest()[:16]


def deneme_kunyesi(model: dict) -> dict:
    """Taramanın yeniden üretilebilmesi için: temel modelin parmak izi, ayarlar ve sayı üreteci."""
    metin = json.dumps(
        _duz({k: model.get(k) for k in MODEL_ALANLARI}), sort_keys=True, ensure_ascii=False
    )
    return {
        "model": hashlib.sha256(metin.encode()).hexdigest()[:16],
        "ayarlar": AYARLAR,
        "uretec": f"NumPy {version('numpy')}, PCG64",
    }


def _duz(x):
    if isinstance(x, dict):
        return {k: _duz(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_duz(v) for v in x]
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x) + 0.0  # -0.0 da 0.0 olur
    return x


def parmak_izi() -> str:
    """Hesap kodunun parmak izi. Paketlenmiş uygulamada kaynak yoktur, paketlerken yazılan okunur."""
    paket = files("hesplan")
    kaynaklar = sorted(
        (y for y in paket.iterdir() if y.name.endswith(".py") and y.name not in HESAP_DISI),
        key=lambda y: y.name,
    )
    if not kaynaklar:
        yapi = paket / "yapi.txt"
        return yapi.read_text(encoding="utf-8").strip() if yapi.is_file() else "bilinmiyor"
    toplam = hashlib.sha256()
    for y in (*kaynaklar, paket / "uygulama" / "model.py"):
        toplam.update(y.read_text(encoding="utf-8").encode())  # satır sonu her sistemde aynı
    return toplam.hexdigest()[:12]


def _motor() -> dict:
    return {
        "surum": version("hesplan"),
        "parmak_izi": parmak_izi(),
        "cozucu": f"HiGHS (SciPy {version('scipy')})",
    }


MOTOR = _motor()
AYARLAR = {
    "goreli_aralik": unite.GORELI_ARALIK,
    "sure_siniri_s": unite.SURE_SINIRI_S,
    "tek_seferde_adim": unite.TEK_SEFERDE_ADIM,
    **dogrusal_model.COZUCU_AYARLARI,
}


# ---- İki senaryonun farkı ----
# Alan: (ekrandaki ad, birim, çarpan)
ALANLAR = {
    "baslangic": ("Başlangıç", "", 1),
    "adim_saat": ("Adım süresi", "saat", 1),
    "fiyat_tl_mwh": ("Fiyat serisi", "TL/MWh", 1),
    "net_dusu_m": ("Net düşü", "m", 1),
    "verim": ("En yüksek verim", "%", 100),
    "turbin_maks_m3s": ("En büyük türbin debisi", "m³/s", 1),
    "savak_maks_m3s": ("Savak kapasitesi", "m³/s", 1),
    "can_suyu_yolu": ("Can suyu yolu", "", 1),
    "iletim_kaybi_orani": ("İletim kaybı", "%", 100),
    "turbin_tipi": ("Türbin tipi", "", 1),
    "unite_sayisi": ("Ünite sayısı", "adet", 1),
    "en_az_debi_orani": ("En az yük", "%", 100),
    "en_az_calisma_saat": ("Açılınca en az çalışma", "saat", 1),
    "en_az_durus_saat": ("Durunca en az bekleme", "saat", 1),
    "start_gideri_tl": ("Bir açılışın gideri", "TL", 1),
    "bastaki_unite": ("Başta çalışan ünite", "adet", 1),
    "jet_sayisi": ("Jet sayısı", "adet", 1),
    "verim_egrisi": ("Verim eğrisi", "", 1),
    "boru_kaybi_m": ("Boru kaybı", "m", 1),
    "boru_capi_m": ("Boru çapı", "m", 1),
    "boru_boyu_m": ("Boru boyu", "m", 1),
    "boru_adedi": ("Boru sayısı", "adet", 1),
    "isale_capi_m": ("Tünel çapı", "m", 1),
    "isale_boyu_m": ("Tünel boyu", "m", 1),
    "isale_puruzlulugu_mm": ("Tünel pürüzlülüğü", "mm", 1),
    "yerel_kayip_k": ("Yerel kayıp katsayısı", "", 1),
    "boru_puruzlulugu_mm": ("Boru pürüzlülüğü", "mm", 1),
    "asinma_kaybi_orani": ("Aşınma kaybı", "%", 100),
    "su_agirligi_orani": ("Suyun ağırlık oranı", "", 1),
    "min_hm3": ("En az göl hacmi", "hm³", 1),
    "maks_hm3": ("En çok göl hacmi", "hm³", 1),
    "baslangic_hm3": ("Başlangıç göl hacmi", "hm³", 1),
    "son_min_hm3": ("Dönem sonu en az göl hacmi", "hm³", 1),
    "dusu_egrisi": ("Düşü eğrisi", "", 1),
    "giris_m3s": ("Gelen su serisi", "m³/s", 1),
    "can_suyu_m3s": ("Can suyu serisi", "m³/s", 1),
    "ulasim_saat": ("Suyun ulaşım süresi", "saat", 1),
    "gecmis_birakilan_m3s": ("Önceden bırakılan debi", "m³/s", 1),
    "kimlik": ("Kimlik", "", 1),
    "hedef": ("Suyunu bıraktığı santral", "", 1),
    "debi_maks_m3s": ("En çok debi", "m³/s", 1),
    "debi_min_m3s": ("En az debi", "m³/s", 1),
    "dusu_min_m": ("En az düşü", "m", 1),
    "dusu_maks_m": ("En çok düşü", "m", 1),
    "etiket_mw": ("Etiket gücü", "MW", 1),
    "jenerator_verimi": ("Jeneratör verimi", "%", 100),
    "durum": ("Durum", "", 1),
    "yasak_bolgeler": ("Yasak bölgeler", "m³/s", 1),
    "durdurma_gideri_tl": ("Bir durdurmanın gideri", "TL", 1),
    "baslangicta_calisiyor": ("Dönem başında çalışıyor", "", 1),
    "debi_m3s": ("Performans tablosu, debiler", "m³/s", 1),
    "dusu_m": ("Performans tablosu, düşüler", "m", 1),
    "yatirim_tl": ("Yatırım", "TL", 1),
    "omur_yil": ("İşletme süresi", "yıl", 1),
    "iskonto_orani": ("Reel iskonto oranı", "%", 100),
    "gelir_gerceklesme_orani": ("Gelir gerçekleşme oranı", "%", 100),
    "sabit_gider_tl_yil": ("Yıllık sabit gider", "TL", 1),
    "degisken_gider_tl_mwh": ("Değişken gider", "TL/MWh", 1),
    "vergi_orani": ("Vergi oranı", "%", 100),
    "amortisman_yil": ("Amortisman süresi", "yıl", 1),
    "zarar_devir_yil": ("Zarar devir süresi", "yıl", 1),
    "hurda_tl": ("Hurda değeri", "TL", 1),
    "yenileme_tl": ("Yenileme", "", 1),
    "yila_olcekle": ("Bir yıla oranla", "", 1),
    "ad": ("Ad", "", 1),
}
# Modelin dışındaki kayıtlar tek tek değil, bölüm olarak bildirilir
BOLUMLER = {
    "taslak": "Santral modeli (henüz kurulmadı)",
    "ptf": "Fiyat geçmişi",
    "tesisler": "Tesis ayrıntıları (gövde, hat, akış, işletme)",
    "fizibilite": "Maliyet ve karar ayarları",
    "harita": "Harita seçimi",
    "ayar": "Hesap ayarları",
    "finans": "Kredi ve destek koşulları",
    "seri_kaynagi": "Serilerin kaynağı",
}
# Yazılmamış sayılan değerler. Öbür varsayılanları ekran, karşılaştırmadan önce iki girdide de yazar.
ESDEGER = [("sabit_dusu", False)]
GORUNUM = {"sema_yeri", "seri_izi"}  # çizimdeki yer ve iç işaretler girdi değildir
SERILER = {"fiyat_tl_mwh", "giris_m3s", "can_suyu_m3s", "gecmis_birakilan_m3s"}


def farklar(once: dict, sonra: dict) -> list[dict]:
    """İkinci girdinin birinciden ayrıldığı yerler: yer, ad, birim, once, sonra."""
    satirlar = []
    for alan in ("baslangic", "adim_saat", "fiyat_tl_mwh"):
        _karsilastir(satirlar, "Bütün santraller", alan, once[alan], sonra[alan])
    a, b = once["santraller"], sonra["santraller"]
    if len(a) != len(b):
        satirlar.append(_satir("Bütün santraller", "Santral sayısı", "adet", len(a), len(b)))
    for i, (x, y) in enumerate(zip(a, b, strict=False)):
        _gez(satirlar, f"{i + 1}. santral", x, y)
    if _duz(once.get("ekonomi")) != _duz(sonra.get("ekonomi")):
        _gez(satirlar, "Ekonomi", once.get("ekonomi") or {}, sonra.get("ekonomi") or {})
    islenen = ORTAK_ALANLAR | set(MODEL_ALANLARI) | {"ekonomi"}
    for alan in sorted((once.keys() | sonra.keys()) - islenen):
        x, y = (_sade(p.get(alan)) for p in (once, sonra))
        if x != y:
            yazilan = ["yazılmadı" if z is None else "yazıldı" for z in (x, y)]
            if yazilan[0] == yazilan[1]:
                yazilan = [None, None]
            satirlar.append(_satir("Diğer", BOLUMLER.get(alan, alan), "", *yazilan))
    return satirlar


def _gez(satirlar, yer, a: dict, b: dict) -> None:
    for k in dict.fromkeys([*a, *b]):
        x, y = a.get(k), b.get(k)
        if isinstance(x, dict) or isinstance(y, dict):
            _gez(satirlar, yer, x or {}, y or {})
        elif k == "uniteler":
            _uniteler(satirlar, yer, x or [], y or [])
        else:
            _karsilastir(satirlar, yer, k, x, y)


def _uniteler(satirlar, yer, a: list[dict], b: list[dict]) -> None:
    """Üniteler sırayla değil kimlikle eşlenir."""
    once, sonra = ({u.get("kimlik"): u for u in liste} for liste in (a, b))
    for kimlik in dict.fromkeys([*once, *sonra]):
        if kimlik in once and kimlik in sonra:
            _gez(satirlar, f"{yer}, {kimlik}", once[kimlik], sonra[kimlik])
        else:
            var = [None if kimlik not in x else "var" for x in (once, sonra)]
            satirlar.append(_satir(yer, f"{kimlik} ünitesi", "", *var))


def _karsilastir(satirlar, yer, alan, x, y) -> None:
    if _duz(x) == _duz(y):
        return
    ad, birim, carpan = ALANLAR.get(alan, (alan, "", 1))
    if alan in SERILER and isinstance(x, list) and isinstance(y, list) and x and y:
        ortak = f"{sum(p != q for p, q in zip(x, y, strict=False))} adım farklı"
        if len(x) != len(y):
            ortak = f"{len(x)} adım yerine {len(y)} adım"
        satirlar.append(
            _satir(yer, f"{ad}, ortalama ({ortak})", birim, sum(x) / len(x), sum(y) / len(y))
        )
        return
    olcek = lambda v: v * carpan if carpan != 1 and isinstance(v, (int, float)) else v
    if isinstance(x, list) or isinstance(y, list):
        if alan == "yatirim_tl":
            x, y, ad = sum(x or [0]), sum(y or [0]), "Yatırım toplamı"
        else:
            x = y = None
    satirlar.append(_satir(yer, ad, birim, olcek(x), olcek(y)))


def _satir(yer, ad, birim, once, sonra) -> dict:
    return {"yer": yer, "ad": ad, "birim": birim, "once": once, "sonra": sonra}


def _sade(x):
    """Boş kayıt ile hiç yazılmamış alan aynıdır; düşü ayarı yazılmadıysa göl seviyesini izler."""
    if isinstance(x, dict):
        sade = {k: _sade(v) for k, v in x.items() if (k, v) not in ESDEGER and k not in GORUNUM}
        return {k: v for k, v in sade.items() if v is not None} or None
    if isinstance(x, list):
        return [_sade(v) for v in x] or None
    return _duz(x)
