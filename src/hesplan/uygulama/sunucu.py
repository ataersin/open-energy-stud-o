"""Ekranları ve hesap isteklerini yalnız bu bilgisayara sunan küçük sunucu."""

import base64
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path

from hesplan import (
    ceyrek,
    denge,
    dinamik,
    finansman,
    fiyat,
    fiyat_riski,
    fizibilite,
    formuller,
    gol,
    govde,
    gun_ici,
    hafta_karnesi,
    havza,
    havza_verimi,
    isletme,
    kot,
    masa,
    mevsim_tahmini,
    oneri,
    optimizasyon,
    risk,
    saatlik_akis,
    su_degeri,
    su_ozellikleri,
    su_yolu_onerisi,
    tarama,
    tasarim_denetimi,
    taskin,
    turbin_secimi,
    uzlastirma,
    yagis_akis,
    yagmur_kar,
)
from hesplan.denetim import _sayi
from hesplan.iptal import Iptal, Is, izle
from hesplan.makine import TIPLER
from hesplan.planlayici import CozumYok
from hesplan.senaryo import SenaryoHatasi
from hesplan.su_yolu import MALZEMELER, YEREL
from hesplan.uygulama import (
    belge,
    cevrim_ici,
    depo,
    epias,
    gecmis,
    guncelleme,
    model,
    olcum,
    senaryolar,
    tercihler,
    ulke_hava,
    veri_dosyasi,
)

gunluk = logging.getLogger(__name__)
TURKIYE = timezone(timedelta(hours=3))
AKIS_GECMISI_YIL = 25  # akış tahmininde havası denenen yıllar
DOSYALAR = {
    "/uygulama.js": "text/javascript",
    "/sayioku.js": "text/javascript",
    "/kabuk.js": "text/javascript",
    "/komutlar.js": "text/javascript",
    "/sekmeler.js": "text/javascript",
    "/grafikarac.js": "text/javascript",
    "/izgara.js": "text/javascript",
    "/rapor.js": "text/javascript",
    "/cizelge.js": "text/javascript",
    "/verial.js": "text/javascript",
    "/alanbilgi.js": "text/javascript",
    "/denetci.js": "text/javascript",
    "/kilavuz.js": "text/javascript",
    "/katman.js": "text/javascript",
    "/olcu.js": "text/javascript",
    "/dil.js": "text/javascript",
    "/en.json": "application/json",
    "/kosular.js": "text/javascript",
    "/yenilikler.js": "text/javascript",
    "/yenilikler.json": "application/json",
    "/gunluk.js": "text/javascript",
    "/simge.svg": "image/svg+xml",
    "/tema.css": "text/css",
    "/gol.js": "text/javascript",
    "/gecmis.js": "text/javascript",
    "/ag.js": "text/javascript",
    "/topoloji.js": "text/javascript",
    "/temel.js": "text/javascript",
    "/senaryo.js": "text/javascript",
    "/formul.js": "text/javascript",
    "/tarama.js": "text/javascript",
    "/uniteler.js": "text/javascript",
    "/olcumkural.js": "text/javascript",
    "/grafik.js": "text/javascript",
    "/uygulama.css": "text/css",
    "/kabuk.css": "text/css",
    "/arazi.js": "text/javascript",
    "/arazi-isci.js": "text/javascript",
    "/harita.js": "text/javascript",
    "/uc_boyut.js": "text/javascript",
    "/karo-isci.js": "text/javascript",
    "/kesit.js": "text/javascript",
    "/ikon.js": "text/javascript",
    "/ekranlar.js": "text/javascript",
    "/takvim.js": "text/javascript",
    "/plansecimi.js": "text/javascript",
    "/baslangic.js": "text/javascript",
    "/neden.js": "text/javascript",
    "/suyolu.js": "text/javascript",
    "/dinamik.js": "text/javascript",
    "/turbinsecim.js": "text/javascript",
    "/masa.js": "text/javascript",
    "/gip.js": "text/javascript",
    "/kotlar.js": "text/javascript",
    "/karne.js": "text/javascript",
    "/bugun.js": "text/javascript",
    "/haftakarne.js": "text/javascript",
    "/scada.js": "text/javascript",
    "/govde.js": "text/javascript",
    "/denge.js": "text/javascript",
    "/sudegeri.js": "text/javascript",
    "/yagmur.js": "text/javascript",
    "/mevsim.js": "text/javascript",
    "/fiyatriski.js": "text/javascript",
    "/yagisakis.js": "text/javascript",
    "/finans.js": "text/javascript",
    "/suozellik.js": "text/javascript",
    "/gunici.js": "text/javascript",
    "/ptf.js": "text/javascript",
    "/ayarlar.js": "text/javascript",
    "/taskin.js": "text/javascript",
    "/tasarimdenetimi.js": "text/javascript",
    "/teknikcizim.js": "text/javascript",
    "/piyasa.js": "text/javascript",
    "/ptfgun.js": "text/javascript",
    "/ptfhafta.js": "text/javascript",
    "/plantablo.js": "text/javascript",
    "/optimizasyon.js": "text/javascript",
    "/turkiye.json": "application/json",
    "/akarsular.json": "application/json",
}
EN_BUYUK_ISTEK = 200_000_000
# Hata mesajlarındaki dosya alanı adlarının ekrandaki karşılıkları
ALAN_ADLARI = {
    "net_dusu_m": "Net düşü",
    "verim": "Verim",
    "turbin_maks_m3s": "En büyük türbin debisi",
    "savak_maks_m3s": "Savak kapasitesi",
    "can_suyu_yolu": "Can suyu yolu",
    "turbin_tipi": "Türbin tipi",
    "unite_sayisi": "Ünite sayısı",
    "en_az_debi_orani": "En az yük",
    "en_az_calisma_saat": "Açılınca en az çalışma",
    "en_az_durus_saat": "Durunca en az bekleme",
    "start_gideri_tl": "Bir açılışın gideri",
    "bastaki_unite": "Başta çalışan ünite",
    "jet_sayisi": "Jet sayısı",
    "verim_egrisi": "Verim eğrisi",
    "boru_kaybi_m": "Boru kaybı",
    "boru_capi_m": "Boru çapı",
    "boru_boyu_m": "Boru boyu",
    "boru_adedi": "Boru sayısı",
    "isale_capi_m": "Tünel çapı",
    "isale_boyu_m": "Tünel boyu",
    "isale_puruzlulugu_mm": "Tünel pürüzlülüğü",
    "boru_puruzlulugu_mm": "Boru pürüzlülüğü",
    "asinma_kaybi_orani": "Aşınma kaybı",
    "su_agirligi_orani": "Suyun ağırlık oranı",
    "iletim_kaybi_orani": "İletim kaybı",
    "min_hm3": "En az hacim",
    "maks_hm3": "En çok hacim",
    "baslangic_hm3": "Başlangıç hacmi",
    "son_min_hm3": "Dönem sonu en az hacim",
    "giris_m3s": "Gelen su",
    "can_suyu_m3s": "Can suyu",
    "fiyat_tl_mwh": "Fiyat",
    "adim_saat": "Adım süresi",
    "ulasim_saat": "Suyun ulaşım süresi",
    "gecmis_birakilan_m3s": "Önceden bırakılan debi",
    "debi_maks_m3s": "En çok debi",
    "debi_min_m3s": "En az debi",
    "dusu_min_m": "En az düşü",
    "dusu_maks_m": "En çok düşü",
    "jenerator_verimi": "Jeneratör verimi",
    "yasak_bolgeler": "Yasak bölgeler",
    "isletme_maks_m3s": "İşletmede en çok debi",
    "en_cok_calisma_saat": "Aralıksız en çok çalışma",
    "en_cok_durus_saat": "Aralıksız en çok duruş",
    "en_cok_baslatma": "Günde en çok başlatma",
    "baslatma_su_m3": "Bir açılışta harcanan su",
    "bastaki_sure_saat": "Şu anki durumun süresi",
    "kapali_saatler": "Kapalı saatler",
    "en_cok_unite": "Birlikte çalışacak ünite",
    "durdurma_gideri_tl": "Bir durdurmanın gideri",
    "yatirim_tl": "Yatırım",
    "omur_yil": "İşletme süresi",
    "iskonto_orani": "İskonto oranı",
    "sabit_gider_tl_yil": "Yıllık sabit gider",
    "degisken_gider_tl_mwh": "Değişken gider",
    "vergi_orani": "Vergi oranı",
    "amortisman_yil": "Amortisman süresi",
    "zarar_devir_yil": "Zarar devir süresi",
    "hurda_tl": "Hurda değeri",
    "yenileme_tl": "Yenileme",
    "gelir_gerceklesme_orani": "Gelir gerçekleşme oranı",
}


def ekran_dili(mesaj: str) -> str:
    mesaj = mesaj.replace('"yila_olcekle": true yazın', '"Bir yıla oranla" kutusunu işaretleyin')
    return re.sub(r"[a-z0-9_]+", lambda m: ALAN_ADLARI.get(m[0], m[0]), mesaj)


def _disa_aktar(istek):
    klasor = depo.disa_aktar(istek["proje"], istek.get("kayit"))
    if istek.get("goster"):
        try:
            depo.klasoru_goster(klasor)
        except OSError:  # dosyalar yazıldı; klasör penceresi açılamasa da yolu ekranda yazar
            gunluk.exception("Klasör gösterilemedi")
    return {"klasor": str(klasor)}


_isler: dict[str, threading.Event] = {}


def _isaret(kimlik: str) -> Is:
    """İptal isteği hesaptan önce gelse de kaybolmasın diye işareti ilk gelen oluşturur."""
    return _isler.setdefault(kimlik, Is())


def _durdurulabilir(islem):
    """İstekteki `is` kimliğiyle sonradan durdurulabilen hesap."""

    def calis(istek):
        kimlik = istek.get("is")
        if kimlik is None:
            return islem(istek)
        try:
            with izle(_isaret(kimlik)):
                return islem(istek)
        finally:
            _isler.pop(kimlik, None)

    return calis


def _is_durumu(istek):
    """Süren hesapta biten ve denenecek seçenek sayısı; sayılamayan hesapta toplam boştur."""
    isi = _isler.get(istek["is"])
    return {"biten": isi.biten if isi else 0, "toplam": isi.toplam if isi else None}


def _belge_yaz(istek):
    """Ekranda hazırlanan raporu veya tabloyu projenin rapor klasörüne yazar."""
    yol = depo.belge_yaz(istek["proje_adi"], istek["ad"], istek["metin"])
    if istek.get("goster"):
        try:
            depo.klasoru_goster(yol.parent)
        except OSError:
            gunluk.exception("Klasör gösterilemedi")
    return {"dosya": str(yol)}


def _coz(metin: str) -> bytes:
    try:
        return base64.b64decode(metin, validate=True)
    except ValueError:
        raise SenaryoHatasi("Dosya okunamadı") from None


def _goster(istek: dict, klasor) -> None:
    if istek.get("goster"):
        try:
            depo.klasoru_goster(klasor)
        except OSError:
            gunluk.exception("Klasör gösterilemedi")


def _belge(istek: dict) -> dict:
    """Ekranlardan toplanan raporu veya tabloyu PDF ve Excel olarak yazar."""
    ad = depo.dosya_adi(istek["ad"] + (f" - {istek['senaryo']}" if istek.get("senaryo") else ""))
    klasor = depo.rapor_klasoru(istek["proje_adi"])
    if istek.get("koru"):  # önceki dosya ezilmez
        ilk, k = ad, 2
        while any((klasor / f"{ad}.{b}").exists() for b in istek["bicimler"]):
            ad, k = f"{ilk} ({k})", k + 1
    yollar = belge.yaz(istek["belge"], istek["bicimler"], klasor, ad)
    _goster(istek, klasor)
    return {"dosyalar": [str(y) for y in yollar]}


def _cizim_yaz(istek: dict) -> dict:
    yol = depo.cizim_yaz(istek["proje_adi"], istek["ad"], istek["uzanti"], _coz(istek["veri"]))
    _goster(istek, yol.parent)
    return {"dosya": str(yol)}


def _akis(i):
    sicaklik = havza.sicaklik_tasi(i["sicaklik"], i["olcum_kotu"], i["hedef_kot"])
    noktalar = i.get("havza_noktalari")
    if noktalar is not None:
        if not isinstance(noktalar, list) or len(noktalar) > havza_verimi.EN_COK_NOKTA:
            raise SenaryoHatasi("Yağış alanının noktaları okunamadı")
        for n in noktalar:
            if not isinstance(n, list) or len(n) != 2:
                raise SenaryoHatasi("Yağış alanının noktaları okunamadı")
            for x in n:
                _sayi("Yağış alanının noktası", x)
    return havza.aylik_akis(
        i["yagis_mm"],
        sicaklik,
        i["enlem"],
        i["alan_km2"],
        i.get("boylam"),
        noktalar,
        i["hedef_kot"],
        i.get("hucre_yagisi") is not False,
    )


def _havza_akisi(i: dict) -> float:
    """Havzanın yayımlanan ortalama akışı, mm/yıl; bilinmiyorsa Türkiye düzeyinde kabul."""
    h = havza_verimi.akis_derinligi(i["enlem"], i["boylam"], 0) if "boylam" in i else None
    return h["havza_mm"] if h else oneri.ILK_AKIS_MM


def _ptf_dosya(i: dict) -> dict:
    try:
        dosyalar = [(d["ad"], base64.b64decode(d["veri"], validate=True)) for d in i["dosyalar"]]
    except ValueError:
        raise SenaryoHatasi("Dosya okunamadı") from None
    return fiyat.dosyalardan(dosyalar, i.get("ptf"))


def _akis_duzeltme(i: dict) -> dict:
    v = i["veri"]
    son = date.fromisoformat(v["ilk_gun"]) + timedelta(days=len(v["yagis_mm"]) - 1)
    hucre = cevrim_ici.gunluk_hava(i["enlem"], i["boylam"], v["ilk_gun"], son.isoformat())
    return yagis_akis.hava_duzeltme(v, hucre)


def _akis_tahmin(i: dict) -> dict:
    bugun = datetime.now(TURKIYE).date()
    hava = cevrim_ici.gunluk_hava(
        i["enlem"], i["boylam"], f"{bugun.year - AKIS_GECMISI_YIL}-01-01", bugun.isoformat()
    )
    return yagis_akis.topluluk(i | {"gecmis": hava})


@lru_cache(maxsize=8)
def _son_yillarin_havasi(enlem: float, boylam: float, bugun: date) -> dict:
    ilk = f"{bugun.year - yagmur_kar.GECMIS_YIL}-01-01"
    return cevrim_ici.gunluk_hava(enlem, boylam, ilk, bugun.isoformat())


def _mevsim_tahmini(i: dict) -> dict:
    """Kayıt verilmezse GloFAS'ın geçmişi alınır; projenin aylık akışına oranla kullanılır."""
    if i.get("kayit"):
        k = {"ilk": i["kayit"]["ilk"], "debi_m3s": i["kayit"]["debi_m3s"], "hucre": None}
    else:
        dun = date.fromisoformat(isletme.bugun()) - timedelta(days=1)
        k = cevrim_ici.uzun_debi(i["enlem"], i["boylam"], i.get("beklenen_m3s"), dun)
    return mevsim_tahmini.tahmin(date.fromisoformat(k["ilk"]), k["debi_m3s"]) | {
        "hucre": k["hucre"],
        "kayit_ilk": k["ilk"],
    }


def _yagmur_kar(i: dict) -> dict:
    hava = _son_yillarin_havasi(i["enlem"], i["boylam"], datetime.now(TURKIYE).date())
    return yagmur_kar.tahmin(i | {"gecmis": hava})


def _yedekle(i: dict) -> dict:
    r = gecmis.yedekle()
    if i.get("goster"):
        try:
            depo.klasoru_goster(Path(r["yol"]).parent)
        except OSError:
            pass  # klasör açılamasa da yedek yazıldı
    return r


def _saatlik_akis(i: dict) -> dict:
    """Üretim planının günlük su tahminini saatlik yağışla saatlere böler."""
    gunler = sorted({date.fromisoformat(z[:10]) for z in i["hava"]["zaman"]})
    su = isletme.su_tahmini(i["su"], gunler)
    gunluk = {"tarih": [d.isoformat() for d in gunler]} | {k: su[k] for k in ("orta", "az", "cok")}
    ek = {k: i.get(k) for k in ("toplanma_saat", "akis_payi")}
    sonuc = saatlik_akis.saatlik(
        {"hava": i["hava"], "gunluk": gunluk, "alan_km2": i["alan_km2"], **ek}
    )
    return sonuc | {"kaynak": su["kaynak"]}


ISLEMLER = {
    "acilis": lambda i: {
        "yeni": model.yeni_proje(),
        "ornekler": [{"kod": k, "ad": a} for k, a in depo.ORNEKLER.items()],
        "klasor": str(depo.ana_klasor()),
        "son": depo.otomatik_ac(),
        "bugun": isletme.bugun(),
        "otomatik_hava": not os.environ.get("HESPLAN_CEVRIMDISI"),
        "motor": senaryolar.MOTOR,
        "yapi": guncelleme.yapi(),
        "ozet_surumu": senaryolar.OZET_SURUMU,
        "tarama": tarama.PARAMETRELER,
        "formuller": formuller.kayitlar(),
        "yerel_kayip": YEREL,
        "ptf_tavan": fiyat.AZAMI_FIYAT_TL_MWH,
        "boru_malzemeleri": list(MALZEMELER.values()),
        "birim": fizibilite.BIRIM,
        "finans": asdict(finansman.Kosullar()),
        "yekdem": finansman.YEKDEM,
        "kurallar": uzlastirma.kural_listesi(),
        "turbinler": [[ad, *aralik, k] for k, (ad, _, aralik) in TIPLER.items() if aralik],
    },
    "projeler": lambda i: depo.listele(),
    "ornek": lambda i: depo.ornek_ac(i["kod"]),
    "ac": lambda i: depo.ac_izli(i["ad"]),
    "proje_gecmisi": lambda i: gecmis.listele(i["ad"]) | {"yedekler": gecmis.yedekler()},
    "gecmis_ac": lambda i: gecmis.ac(i["ad"], i["no"]),
    "gecmis_isaretle": lambda i: gecmis.isaretle(i["ad"], i["no"], i["metin"]),
    "gecmis_fark": lambda i: gecmis.farklar(i["ad"], i["no"], i["proje"]),
    "yedekle": _yedekle,
    "yedek_geri_al": lambda i: gecmis.geri_al(i.get("dosya_adi"), i.get("veri_b64")),
    "denetle": lambda i: depo.denetle(i["proje"]),
    "paylas": lambda i: depo.paylas(i["proje"], i["sonuclar"] is True, i["fiyatlar"] is True),
    "kaydet": lambda i: depo.kaydet(i["proje"], i.get("uzerine_yaz") is True, i.get("iz")),
    "otomatik": lambda i: depo.otomatik_kaydet(i["proje"]),
    "calistir": _durdurulabilir(lambda i: model.simulasyon(i["proje"], i.get("kaynaklar", []))),
    "hesap_izi": lambda i: model.hesap_izi(i["proje"], i["sonuc"], i["santral"], i["adim"]),
    "deneme": _durdurulabilir(lambda i: model.deneme(i["model"], i["katlar"], i["santral"])),
    "tarama_ornekle": lambda i: tarama.ornekle(i["adet"], i["tohum"], i["sapma"], i["korelasyon"]),
    "tarama_kunyesi": lambda i: senaryolar.deneme_kunyesi(i["model"]),
    "tarama_dagilim": lambda i: tarama.dagilim(i["degerler"]),
    "iptal": lambda i: _isaret(i["is"]).set(),
    "is_durumu": _is_durumu,
    "guncelleme_bak": lambda i: guncelleme.bak(),
    "guncelleme_indir": lambda i: guncelleme.indir(),
    "guncelleme_durum": lambda i: guncelleme.durum(),
    "guncelleme_kur": lambda i: guncelleme.kur(),
    "tercihler": lambda i: tercihler.oku(),
    "tercih_yaz": lambda i: tercihler.yaz(i["ad"], i["deger"]),
    "senaryo_farki": lambda i: senaryolar.farklar(i["once"], i["sonra"]),
    "ekonomi": lambda i: model.ekonomi_hesapla(i["proje"]),
    "makine": lambda i: model.makine_bilgisi(i["santral"]),
    "ptf_oku": lambda i: fiyat.metinden(i["metin"], i.get("baslangic")),
    "ptf_dosya": _ptf_dosya,
    "ptf_etken": lambda i: fiyat.etken_oku(i["metin"]),
    "ptf_analiz": lambda i: fiyat.cozumle(fiyat.gecmis_kur(i["ptf"])),
    "ptf_ornek": lambda i: fiyat.sentetik_gecmis(),
    "ptf_tahmin": lambda i: fiyat.tahmin_et(fiyat.gecmis_kur(i["ptf"]), i["gun"]),
    "ptf_tablosu": isletme.ptf_tablosu,
    "ptf_oran": lambda i: fiyat.gerceklesme_orani(
        fiyat.gecmis_kur(i["ptf"]), model.kaskata_cevir(i["proje"])
    ),
    "epias_durum": lambda i: epias.durum(),
    "epias_giris": lambda i: epias.giris(i["kullanici"], i["sifre"], i.get("hatirla") is True),
    "epias_cikis": lambda i: epias.cikis(),
    "epias_cek": lambda i: epias.cek(i["seri"], i["gun"]),
    "ulke_hava": lambda i: ulke_hava.guncelle(),
    "epias_goster": lambda i: epias.goster(i["gun"]),
    "epias_ptf": lambda i: epias.ptf_gecmisi(),
    "kurulu_guc": lambda i: model.kurulu_guc(i["santral"]),
    "iklim": lambda i: cevrim_ici.iklim(i["enlem"], i["boylam"]),
    "akis": _akis,
    "gol_dolum": gol.dolum,
    "model_debisi": lambda i: cevrim_ici.model_debisi(
        i["enlem"], i["boylam"], i.get("beklenen_m3s")
    ),
    "mevsim_tahmini": _mevsim_tahmini,
    "yillik_taskinlar": lambda i: cevrim_ici.yillik_taskinlar(
        i["enlem"], i["boylam"], i.get("beklenen_m3s")
    ),
    "tamamla": lambda i: oneri.tamamla(i["yazilan"], i["yeni"] is True, i["kur_tl_usd"]),
    "start_gideri": lambda i: {"tl": oneri.start_gideri_tl(i["unite_mw"], i["kur_tl_usd"])},
    "ilk_yukseklik": lambda i: {
        "m": oneri.ilk_yukseklik_m(
            i["egri"], i["dere_kotu_m"], i["alan_km2"], i["en_cok_m"], _havza_akisi(i)
        )
    },
    "hat": lambda i: cevrim_ici.yakin_hat(i["enlem"], i["boylam"], i["guc_mw"]),
    "hava": lambda i: cevrim_ici.hava_tahmini(i["enlem"], i["boylam"]),
    "yagmur_kar": _yagmur_kar,
    "hava_saatlik": lambda i: cevrim_ici.hava_saatlik(i["enlem"], i["boylam"]),
    "saatlik_akis": lambda i: _saatlik_akis(i),
    "yagis_debisi": lambda i: isletme.su_tahmini(
        {"akis_m3s": i["akis_m3s"], "yagis_modeli": i["yagis_modeli"]},
        [date.fromisoformat(t) for t in i["yagis_modeli"]["tarih"]],
    ),
    "nehir": lambda i: cevrim_ici.nehir_tahmini(
        i["enlem"], i["boylam"], i.get("beklenen_m3s"), i.get("hucre")
    ),
    "barajlar": lambda i: cevrim_ici.barajlar(i.get("kayitli") is True),
    "fizibilite": _durdurulabilir(fizibilite.fizibilite),
    "finansman": finansman.santral_finansmani,
    "boru_egrisi": fizibilite.boru_egrisi,
    "su_ozellikleri": su_ozellikleri.incele,
    "optimizasyon": _durdurulabilir(optimizasyon.calistir),
    "optimizasyon_ortak": _durdurulabilir(optimizasyon.ortak),
    "optimizasyon_kiyas": _durdurulabilir(optimizasyon.turleri_kiyasla),
    "optimizasyon_kurallari": optimizasyon.kurallar,
    "optimizasyon_uniteler": lambda i: optimizasyon.uniteler(i["santral"]),
    "gun_ici": gun_ici.simdiki_plan,
    "gun_ici_deneme": gun_ici.deneme,
    "su_yolu": fizibilite.su_yolu_incele,
    "teklif": masa.teklif,
    "ortak_teklif": lambda i: isletme.ortak(i, model.calistir),
    "gip": gun_ici.gip,
    "ceyrek": ceyrek.program,
    "hafta_karnesi": _durdurulabilir(hafta_karnesi.karne),
    "ptf_karne": lambda i: fiyat.karne(fiyat.gecmis_kur(i["ptf"])),
    "govde": govde.hesapla,
    "olcum": olcum.oku,
    "kotlar": kot.kotlar,
    "denge": denge.denge,
    "kot_seyir": kot.seyir,
    "su_degeri": su_degeri.su_degeri,
    "gerceklesen": masa.gerceklesen,
    "bakim": masa.bakim,
    "belge_yaz": _belge_yaz,
    "belge": _belge,
    "cizim_yaz": _cizim_yaz,
    "tablo_oku": lambda i: {"sayfalar": veri_dosyasi.oku(i["ad"], _coz(i["veri"]))},
    "dinamik": dinamik.dinamik,
    "turbin_ici": dinamik.turbin_ici,
    "turbin_secimi": turbin_secimi.karsilastir,
    "verim_tepesi": turbin_secimi.tepe,
    "tasarim": _durdurulabilir(fizibilite.tasarim),
    "debi_onerisi": _durdurulabilir(fizibilite.debi_onerisi),
    "boru_onerisi": su_yolu_onerisi.oner,
    "gecmis": lambda i: cevrim_ici.gecmis(i["enlem"], i["boylam"]),
    "risk": risk.risk,
    "dolma": risk.dolma,
    "taskin": taskin.deneme,
    "tasarim_denetimi": tasarim_denetimi.denetle,
    "tasarim_tuttur": tasarim_denetimi.tuttur,
    "akis_dosya": lambda i: yagis_akis.tablo_oku(
        fiyat.dosya_metni(i["ad"], base64.b64decode(i["veri"], validate=True))
    ),
    "akis_ayarla": yagis_akis.ayarla,
    "akis_duzeltme": _akis_duzeltme,
    "akis_tahmin": _akis_tahmin,
    "takvim": _durdurulabilir(lambda i: isletme.takvim(i, model.calistir)),
    "fiyat_riski": _durdurulabilir(lambda i: fiyat_riski.fiyat_riski(i, model.calistir)),
    "csv": lambda i: model.csv_al(i["metin"]),
    "zamanlar": lambda i: model.zamanlar(i["baslangic"], i["adim_saat"], i["adet"]),
    "disa_aktar": _disa_aktar,
    "nabiz": lambda i: {},
}


def _dizi(x):
    """json.dumps için numpy dizisi ve sayısı."""
    return x.tolist()


class Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    # Ekran açılırken 30'a yakın dosya birden istenir. Varsayılan 5'lik kuyruk dolunca Windows
    # bağlantıyı reddeder ve ekran açılmaz.
    request_queue_size = 128

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Istek)
        self.anahtar = secrets.token_urlsafe(24)
        self.son_istek = time.monotonic()

    @property
    def adres(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/?a={self.anahtar}"

    def baslat(self) -> None:
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def handle_error(self, request, client_address):
        # Ekran yanıtı beklemeden kapandıysa hata değildir
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(request, client_address)


class _Istek(BaseHTTPRequestHandler):
    server: Sunucu

    def log_message(self, *_):  # pencereli sürümde stderr yoktur
        pass

    def _yanit(self, kod: int, govde: bytes, tur: str) -> None:
        self.send_response(kod)
        self.send_header("Content-Type", tur + "; charset=utf-8")
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(govde)

    def _json(self, kod: int, veri) -> None:
        self._yanit(
            kod, json.dumps(veri, ensure_ascii=False, default=_dizi).encode(), "application/json"
        )

    def _yerel(self) -> bool:
        """Başka bir sitenin bu sunucuya ad çözümleme oyunuyla ulaşmasını önler."""
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        yol, _, sorgu = self.path.partition("?")
        web = files("hesplan.uygulama") / "web"
        if not self._yerel():
            self._yanit(403, b"", "text/plain")
        elif yol == "/" and secrets.compare_digest(sorgu, f"a={self.server.anahtar}"):
            self._yanit(200, (web / "index.html").read_bytes(), "text/html")
        elif yol.startswith("/karo/"):
            self._karo(yol)
        elif yol == "/akarsular.json" and not (web / yol[1:]).is_file():
            self._yanit(200, b"null", "application/json")  # yalnız kurulum dosyasında bulunur
        elif yol in DOSYALAR:
            self._yanit(200, (web / yol[1:]).read_bytes(), DOSYALAR[yol])
        else:
            self._yanit(404, b"", "text/plain")

    def _karo(self, yol: str) -> None:
        """Yükseklik karosu: /karo/zoom/x/y. Yalnız uygulamanın kendi penceresi isteyebilir."""
        eslesme = re.fullmatch(r"/karo/(\d{1,2})/(\d{1,5})/(\d{1,5})", yol)
        if not eslesme or not secrets.compare_digest(
            self.headers.get("X-Anahtar", ""), self.server.anahtar
        ):
            return self._yanit(404, b"", "text/plain")
        try:
            self._yanit(200, cevrim_ici.karo(*map(int, eslesme.groups())), "image/png")
        except (SenaryoHatasi, OSError) as hata:
            self._yanit(502, str(hata).encode(), "text/plain")

    def do_POST(self):
        self.server.son_istek = time.monotonic()
        anahtar = self.headers.get("X-Anahtar", "")
        if not self._yerel() or not secrets.compare_digest(anahtar, self.server.anahtar):
            return self._json(403, {"hata": "Bu istek uygulamadan gelmedi"})
        islem = ISLEMLER.get(self.path.removeprefix("/api/"))
        if islem is None:
            return self._json(404, {"hata": "Bilinmeyen işlem"})
        uzunluk = int(self.headers.get("Content-Length") or 0)
        if uzunluk > EN_BUYUK_ISTEK:
            return self._json(413, {"hata": "Dosya çok büyük"})
        try:
            self._json(200, islem(json.loads(self.rfile.read(uzunluk) or b"{}")))
        except (SenaryoHatasi, CozumYok, Iptal) as hata:
            tur = {SenaryoHatasi: "girdi", CozumYok: "cozumsuz"}.get(type(hata), "durduruldu")
            self._json(400, {"hata": ekran_dili(str(hata)), "tur": tur})
        except OSError as hata:
            self._json(400, {"hata": f"Dosya yazılamadı veya okunamadı: {hata}"})
        except Exception:  # noqa: BLE001 - hata ekranda ve günlükte görünsün
            gunluk.exception("Beklenmeyen hata: %s", self.path)
            self._json(
                500, {"hata": "Beklenmeyen bir hata oldu. Projeyi kaydedip yeniden deneyin."}
            )
