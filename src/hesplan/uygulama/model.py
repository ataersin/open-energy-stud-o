"""Uygulamanın tek dosyalık proje modeli ile hesap çekirdeği arasındaki çeviri.

Proje, JSON'a yazılabilen bir sözlüktür:
ad, baslangic, adim_saat, fiyat_tl_mwh, santraller, ekonomi, calismalar, senaryolar ve etkin senaryonun kimliği (senaryo). Senaryolar: hesplan.uygulama.senaryolar

Tek kolda santraller yukarıdan aşağıya yazılır ve ulasim_saat, gecmis_birakilan_m3s alttaki santraldedir.
Kollar birleşiyorsa her santralin kimlik'i, suyunu bırakanın da bosaltim'ı vardır: hedef (alttaki
santralin kimliği), ulasim_saat, gecmis_birakilan_m3s. Kurallar: docs/kararlar/0039-havza-agi.md
"""

import json
import time
from dataclasses import asdict, replace
from datetime import datetime, timedelta
from functools import lru_cache
from itertools import pairwise

import numpy as np

from hesplan import plan_denetimi, tarama
from hesplan.ekonomi import PROJE_ALANLARI, degerlendir, duyarlilik
from hesplan.fizik import guc_mw
from hesplan.formuller import iz
from hesplan.kaskat import Baglanti, Kaskat, KaskatSonucu, baglanti_kur, duz_isletme_kaskat
from hesplan.makine import (
    TIPLER,
    dusu_ve_verim,
    etiket_gucu_mw,
    kurulu_guc_mw,
    net_guc_mw,
    santral_gucu_mw,
)
from hesplan.planlayici import CozumYok, planla_ayri_ayri, planla_kaskat
from hesplan.proje import URETIM_ALANLARI, ProjeGirdisi, plandan_girdi, yil_kati
from hesplan.senaryo import (
    Rezervuar,
    Santral,
    Senaryo,
    SenaryoHatasi,
    _alanlar,
    _sayi,
    _zaman,
    seri_coz,
)
from hesplan.uniteler import anma_gucleri, guc_egrileri, net_dusu
from hesplan.uygulama import senaryolar
from hesplan.uygulama.senaryolar import MODEL_ALANLARI

SANTRAL_ALANLARI = {"ad", "santral", "rezervuar", "giris_m3s", "can_suyu_m3s"}


def yeni_proje() -> dict:
    """Bir günlük, hemen çalıştırılabilen başlangıç projesi."""
    return {
        "surum": senaryolar.SURUM,
        "ad": "Yeni proje",
        "baslangic": "2026-01-01T00:00+03:00",
        "adim_saat": 1,
        "fiyat_tl_mwh": [1000.0] * 8 + [2000.0] * 8 + [3000.0] * 6 + [1000.0] * 2,
        "santraller": [
            {
                "ad": "Santral 1",
                "santral": {
                    "net_dusu_m": 50,
                    "verim": 0.9,
                    "turbin_maks_m3s": 40,
                    "makine": {"turbin_tipi": "francis", "unite_sayisi": 2},
                },
                "rezervuar": {"min_hm3": 1, "maks_hm3": 5, "baslangic_hm3": 3},
                "giris_m3s": [20.0] * 24,
                "can_suyu_m3s": [2.0] * 24,
            }
        ],
        "ekonomi": None,
        "calismalar": [],
        "senaryolar": [senaryolar.baz_senaryo()],
        "senaryo": senaryolar.BAZ,
    }


def projeye_cevir(kaskat: Kaskat, ekonomi: dict | None = None) -> dict:
    ilk = kaskat.santraller[0]
    santraller = []
    kollu = [(b.ust, b.alt) for b in kaskat.baglantilar] != list(
        pairwise(range(len(kaskat.santraller)))
    )
    for i, s in enumerate(kaskat.santraller):
        kayit = {
            "ad": s.ad,
            "santral": {k: v for k, v in asdict(s.santral).items() if k != "makine" or v},
            "rezervuar": asdict(s.rezervuar),
            "giris_m3s": list(s.giris_m3s),
            "can_suyu_m3s": list(s.can_suyu_m3s),
        }
        if kollu:
            kayit |= {"kimlik": f"s{i + 1}", "bosaltim": None}
        for b in kaskat.baglantilar:
            gecmis = b.gecmis_birakilan_m3s
            yol = {
                "ulasim_saat": b.ulasim_saat,
                "gecmis_birakilan_m3s": gecmis[0] if len(set(gecmis)) == 1 else list(gecmis),
            }
            if kollu and b.ust == i:
                kayit["bosaltim"] = {"hedef": f"s{b.alt + 1}", **yol}
            elif not kollu and b.alt == i:
                kayit |= yol
        santraller.append(kayit)
    return {
        "surum": senaryolar.SURUM,
        "ad": kaskat.ad,
        "baslangic": ilk.baslangic.isoformat(timespec="minutes"),
        "adim_saat": ilk.adim_saat,
        "fiyat_tl_mwh": list(ilk.fiyat_tl_mwh),
        "santraller": santraller,
        "ekonomi": ekonomi,
        "calismalar": [],
        "senaryolar": [senaryolar.baz_senaryo()],
        "senaryo": senaryolar.BAZ,
    }


def kaskata_cevir(proje: dict) -> Kaskat:
    if not isinstance(proje, dict):
        raise SenaryoHatasi("Bu dosya bir HES Planlayıcı projesi değil")
    if eksik := set(MODEL_ALANLARI) - proje.keys():
        raise SenaryoHatasi(f"Proje dosyası eksik: {', '.join(sorted(eksik))}")
    if not isinstance(proje["santraller"], list) or not proje["santraller"]:
        raise SenaryoHatasi("Modelde en az bir santral olmalı")
    baslangic = _zaman(proje["baslangic"], "Başlangıç")
    senaryolar, baglantilar = [], []
    kollu = any(isinstance(s, dict) and "bosaltim" in s for s in proje["santraller"])
    for i, s in enumerate(proje["santraller"]):
        yer = f"{i + 1}. santral"
        if kollu:
            _alanlar(s, yer, SANTRAL_ALANLARI | {"kimlik"}, {"bosaltim"})
        else:
            ek = {"ulasim_saat"} if i else set()
            _alanlar(
                s,
                yer,
                SANTRAL_ALANLARI | ek,
                {"kimlik"} | ({"gecmis_birakilan_m3s"} if i else set()),
            )
        if not isinstance(s["ad"], str) or not s["ad"].strip():
            raise SenaryoHatasi(f"{yer}: ad boş olamaz")
        for ad in ("giris_m3s", "can_suyu_m3s"):
            if not isinstance(s[ad], list) or len(s[ad]) != len(proje["fiyat_tl_mwh"]):
                raise SenaryoHatasi(
                    f"{s['ad']}: {ad} {len(proje['fiyat_tl_mwh'])} adım olmalı (fiyat serisi kadar)"
                )
        try:
            senaryo = Senaryo(
                ad=s["ad"],
                baslangic=baslangic,
                adim_saat=proje["adim_saat"],
                santral=Santral(**s["santral"]),
                rezervuar=Rezervuar(**s["rezervuar"]),
                giris_m3s=s["giris_m3s"],
                can_suyu_m3s=s["can_suyu_m3s"],
                fiyat_tl_mwh=proje["fiyat_tl_mwh"],
            )
        except SenaryoHatasi as hata:
            raise SenaryoHatasi(f"{s['ad']}: {hata}") from None
        except TypeError:
            raise SenaryoHatasi(f"{s['ad']}: santral veya rezervuar alanları eksik") from None
        senaryolar.append(senaryo)
        if i and not kollu:
            baglantilar.append(
                baglanti_kur(
                    s["ulasim_saat"], s.get("gecmis_birakilan_m3s"), senaryo.adim_saat, s["ad"]
                )
            )
    if kollu:
        baglantilar = _bosaltimlar(proje["santraller"], proje["adim_saat"])
    return Kaskat(proje["ad"], tuple(senaryolar), tuple(baglantilar), kollu=kollu)


def _bosaltimlar(santraller: list[dict], adim_saat: float) -> list[Baglanti]:
    """Santrallerin bosaltim kayıtlarından bağlantılar."""
    kimlikler = [s["kimlik"] for s in santraller]
    if not all(isinstance(k, str) and k for k in kimlikler) or len(set(kimlikler)) < len(kimlikler):
        raise SenaryoHatasi("Her santralin boş olmayan, ayrı bir kimliği olmalı")
    sonuc = []
    for i, s in enumerate(santraller):
        if (b := s.get("bosaltim")) is None:
            continue
        _alanlar(b, f"{s['ad']} boşaltımı", {"hedef", "ulasim_saat"}, {"gecmis_birakilan_m3s"})
        if b["hedef"] not in kimlikler:
            raise SenaryoHatasi(f"{s['ad']}: suyunu bıraktığı santral modelde yok")
        yol = baglanti_kur(b["ulasim_saat"], b.get("gecmis_birakilan_m3s"), adim_saat, s["ad"])
        sonuc.append(replace(yol, ust=i, alt=kimlikler.index(b["hedef"])))
    return sonuc


def coz(proje: dict) -> tuple[Kaskat, KaskatSonucu, KaskatSonucu | None, KaskatSonucu]:
    """Kaskat, ortak plan, ayrı ayrı plan (tek santralde veya olanaksızsa None), düz işletme."""
    return _coz(json.dumps({k: proje.get(k) for k in MODEL_ALANLARI}, sort_keys=True))


@lru_cache(maxsize=12)  # ekonomi ve rapor, son çalışmayı yeniden çözmesin
def _coz(metin: str):
    kaskat = kaskata_cevir(json.loads(metin))
    plan = planla_kaskat(kaskat)
    ayri = None
    if len(kaskat.santraller) > 1:
        try:
            ayri = planla_ayri_ayri(kaskat)
        except CozumYok:
            pass
    return kaskat, plan, ayri, duz_isletme_kaskat(kaskat)


def calistir(proje: dict) -> dict:
    """Simülasyon. Rezervuarda dusu_egrisi varsa düşü göl seviyesiyle değişir."""
    basla = time.perf_counter()
    kaskat, plan, ayri, duz = coz(proje)
    ihlal = next((i for s in duz.santraller for i in s.ihlaller), None)
    denetim = plan_denetimi.denetle(kaskat, plan)
    return {
        "zaman": [z.strftime("%d.%m %H:%M") for z in kaskat.santraller[0].zamanlar],
        "adim_saat": kaskat.santraller[0].adim_saat,
        "fiyat": list(kaskat.santraller[0].fiyat_tl_mwh),
        "santraller": [
            {
                "ad": s.ad,
                "ustten": _kisalt(plan.ustten_gelen_m3s[i]),
                "giris": list(s.giris_m3s),
                "turbin": _kisalt(r.turbin_m3s),
                "savak": _kisalt(r.savak_m3s),
                "hacim": _kisalt(r.hacim_hm3),
                "guc": _kisalt(r.guc_mw),
                "gelir": _kisalt(r.gelir_adim_tl),
                "acilis": list(r.start_adim),
                "gider": _kisalt(r.gider_adim_tl),
                "disari": _kisalt(_turbin_disi(s, r)),
                **_unite_serileri(s, r),
                "ilk_hacim": s.rezervuar.baslangic_hm3,
                "min_hacim": s.rezervuar.min_hm3,
                "maks_hacim": s.rezervuar.maks_hm3,
                "ozet": {
                    "gelir_tl": r.gelir_tl,
                    "enerji_mwh": r.enerji_mwh,
                    "savak_hm3": r.savak_hm3,
                    "start_sayisi": r.start_sayisi,
                    "start_gideri_tl": r.start_gideri_tl,
                    "son_hacim_hm3": r.son_hacim_hm3,
                    **_su_gostergeleri(s, r),
                },
            }
            for i, (s, r) in enumerate(zip(kaskat.santraller, plan.santraller, strict=True))
        ],
        "ozet": {
            "gelir_tl": plan.gelir_tl,
            "enerji_mwh": plan.enerji_mwh,
            "savak_hm3": sum(r.savak_hm3 for r in plan.santraller),
            "yolda_ilk_hm3": sum(plan.yolda_ilk_hm3),
            "yolda_son_hm3": sum(plan.yolda_son_hm3),
            "hacim_artigi_m3": plan.hacim_artigi_m3,
            "start_sayisi": sum(r.start_sayisi for r in plan.santraller),
            "start_gideri_tl": sum(r.start_gideri_tl for r in plan.santraller),
            "ortalama_guc_mw": plan.enerji_mwh
            / (len(kaskat.santraller[0].fiyat_tl_mwh) * kaskat.santraller[0].adim_saat),
            "en_buyuk_guc_mw": max(
                map(sum, zip(*(r.guc_mw for r in plan.santraller), strict=True))
            ),
            "ihlaller": [m["ad"] for m in denetim["maddeler"] if m["durum"] == "kaldi"],
        },
        # Uzun dönemde sınır ünite kurallarını saymadığı için gevşektir, gösterilmez.
        "ust_sinir_tl": plan.ust_sinir_tl if _sinir_kanitli(kaskat) else None,
        "sabit_dusu_plani_tl": plan.sabit_dusu_plani_tl,  # düşü değişmez sanılarak yapılan planın gerçek geliri
        "ayri_gelir_tl": ayri.gelir_tl if ayri else None,
        "duz": {"gelir_tl": duz.gelir_tl, "ihlal": ihlal.tur if ihlal else None},
        "denetim": denetim,
        "kunye": {"motor": senaryolar.MOTOR},
        "sure_s": time.perf_counter() - basla,
    }


def simulasyon(proje: dict, kaynaklar: list) -> dict:
    """Projeye kaydedilecek sonuç: plan, o andaki ekonomi girdisi ve sonucu, kaynaklar ve künye."""
    ekonomi = proje.get("ekonomi")
    sonuc = calistir(proje) | {"ekonomi": ekonomi and ekonomi_kaydi(proje, ekonomi)}
    kunye = {
        "ozet_surumu": senaryolar.OZET_SURUMU,
        "motor": senaryolar.MOTOR,
        "ayarlar": senaryolar.AYARLAR,
        "kaynaklar": kaynaklar,
    }
    sonuc["kunye"] = kunye
    return sonuc | {"kunye": kunye | {"ozet": senaryolar.ozet({"model": proje, "sonuc": sonuc})}}


def _sinir_kanitli(kaskat: Kaskat) -> bool:
    """Üç ve daha çok farklı ünitenin güç eğrisi aramayla bulunduğundan üst sınırı kanıtlı değildir."""
    makineler = [s.santral.makine for s in kaskat.santraller]
    cok = any(m and len(m.uniteler or ()) > 2 for m in makineler)
    return kaskat.santraller[0].adim_sayisi <= 240 and not cok


def ekonomi_kaydi(proje: dict, ekonomi: dict) -> dict:
    kayit = {"girdi": ekonomi, "hata": None}
    try:
        r = ekonomi_hesapla(proje)
    except SenaryoHatasi as hata:  # örneğin kısa dönem yıla oranlanmadı; plan yine geçerlidir
        return kayit | {"hata": str(hata)}
    alanlar = ("npv_tl", "irr", "lcoe_tl_mwh", "geri_odeme_yil")
    return kayit | {k: r["ana"][k] for k in alanlar}


def deneme(proje: dict, katlar: dict, santral: int) -> dict:
    """Girdileri katsayılarla değişen modelin planı; yalnız özet değerler."""
    yeni = tarama.uygula({k: proje[k] for k in MODEL_ALANLARI}, katlar, santral)
    plan = planla_kaskat(kaskata_cevir(yeni))
    tek = next(iter(katlar.items()), None)
    return {
        "deger": tarama.deger(proje, *tek, santral) if tek else None,
        "gelir_tl": plan.gelir_tl,
        "enerji_mwh": plan.enerji_mwh,
        "savak_hm3": sum(r.savak_hm3 for r in plan.santraller),
    }


def hesap_izi(proje: dict, sonuc: dict, santral: int, adim: int) -> dict:
    """Kayıttaki plan yeniden çözülmeden, bir adımında kullanılan formüller ve sayıları."""
    kaskat = kaskata_cevir(proje)
    return iz(
        kaskat, sonuc["santraller"], santral, adim, sonuc["ozet"]["gelir_tl"], sonuc.get("ekonomi")
    )


def _turbin_disi(senaryo: Senaryo, sonuc) -> list[float]:
    """Türbinden geçmeden bırakılan su, m3/s: savak ve ayrı yoldan verilen can suyu."""
    baypas = senaryo.santral.can_suyu_yolu == "baypas"
    can = senaryo.can_suyu_m3s if baypas else [0.0] * senaryo.adim_sayisi
    return [a + b for a, b in zip(sonuc.savak_m3s, can, strict=True)]


def _su_gostergeleri(senaryo: Senaryo, sonuc) -> dict:
    """Türbinden geçen su, bırakılması istenen can suyu ve suyun ortalama geliri."""
    hm3 = 0.0036 * senaryo.adim_saat
    turbin = hm3 * sum(sonuc.turbin_m3s)
    return {
        "turbin_hm3": turbin,
        "can_suyu_hm3": hm3 * sum(senaryo.can_suyu_m3s),
        # 1 hm3 = 1000 bin m3
        "su_geliri_tl_bin_m3": sonuc.gelir_tl / (1000 * turbin) if turbin > 1e-9 else None,
    }


def _unite_serileri(senaryo: Senaryo, sonuc) -> dict:
    s, rez = senaryo.santral, senaryo.rezervuar
    hacim = [rez.baslangic_hm3, *sonuc.hacim_hm3]
    brut = [rez.dusu((a + b) / 2) for a, b in pairwise(hacim)]
    if sonuc.unite is None:
        return {"dusu": _kisalt(brut)} if rez.dusu_egrisi else {}
    if sonuc.unite_debisi_m3s:
        dusu = [net_dusu(s, q, h) for q, h in zip(sonuc.turbin_m3s, brut, strict=True)]
        return {
            "unite": list(sonuc.unite),
            "dusu": _kisalt(dusu),
            "verim": _kisalt(  # debiyle ağırlıklı ortalama
                p / guc_mw(q, h, 1.0) if q > 0 and h > 0 else 0.0
                for p, q, h in zip(sonuc.guc_mw, sonuc.turbin_m3s, dusu, strict=True)
            ),
            "unite_adlari": [u.kimlik for u in s.makine.uniteler],
            "unite_debi": [_kisalt(x) for x in sonuc.unite_debisi_m3s],
            "unite_guc": [_kisalt(x) for x in sonuc.unite_gucu_mw],
            "unite_etiket_mw": _kisalt(anma_gucleri(s)),
        }
    degerler = [
        dusu_ve_verim(s, q, u, h) if u else (s.net_dusu_m if h is None else h, 0.0)
        for h, q, u in zip(brut, sonuc.turbin_m3s, sonuc.unite, strict=True)
    ]
    return {
        "unite": list(sonuc.unite),
        "dusu": _kisalt(d for d, _ in degerler),
        "verim": _kisalt(v for _, v in degerler),
    }


def makine_bilgisi(veri: dict) -> dict:
    """Makine bölümündeki çizim ve özet için, girilen değerlerin sonucu."""
    santral = Santral(**veri)
    makine = santral.makine
    if makine.uniteler:
        return _farkli_makine_bilgisi(santral)
    dusu_araligi = TIPLER[makine.turbin_tipi][2]
    en_az = makine.en_az_debi_orani
    oranlar = [en_az + (1 - en_az) * i / 40 for i in range(41)]
    return {
        "yuk": oranlar,
        "verim": [santral.verim * makine.goreli_verim(x, santral.net_dusu_m) for x in oranlar],
        "en_az_debi_orani": en_az,
        "boru_kaybi_m": makine.boru_kaybi(santral.turbin_maks_m3s),
        "kuyruk_yukselmesi_m": makine.kuyruk_yukselmesi(santral.turbin_maks_m3s),
        "guc_mw": santral_gucu_mw(santral, santral.turbin_maks_m3s, makine.unite_sayisi),
        "kurulu_guc_mw": kurulu_guc_mw(santral),
        "net_guc_mw": net_guc_mw(santral),
        "dusu_araligi_m": dusu_araligi,
    }


def _farkli_makine_bilgisi(santral: Santral) -> dict:
    """Çalışabilir ünitelerle, santralin toplam yüküne göre ulaşılan en yüksek verim ve güçler."""
    makine, tam = santral.makine, santral.turbin_maks_m3s
    egriler = guc_egrileri(santral)
    if not egriler:  # hepsi bakımda, arızalı veya anma düşüsünde çalışamıyor: üretim yok
        egriler = [((), np.zeros(1), np.zeros(1))]
    alt, ust = min(q[0] for _, q, _ in egriler), max(q[-1] for _, q, _ in egriler)
    yuk, verim = [], []
    for k in range(61):
        x = alt + (ust - alt) * k / 60
        p = max((float(np.interp(x, q, p, -1, -1)) for _, q, p in egriler), default=-1)
        if p > 0:  # yasak bölgelerin arasında boşluk kalabilir
            yuk.append(x / tam)
            verim.append(p / guc_mw(x, net_dusu(santral, x, None), 1.0))
    return {
        "yuk": yuk,
        "verim": verim,
        "en_az_debi_orani": alt / tam,
        "boru_kaybi_m": makine.boru_kaybi(tam),
        "kuyruk_yukselmesi_m": makine.kuyruk_yukselmesi(tam),
        "guc_mw": max(float(p[-1]) for _, _, p in egriler),
        "kurulu_guc_mw": kurulu_guc_mw(santral),
        "net_guc_mw": net_guc_mw(santral),
        "etiket_mw": etiket_gucu_mw(santral),
        "uniteler": [
            {"kimlik": u.kimlik, "etiket_mw": g, "debi_min_m3s": u.debi_min_m3s}
            for u, g in zip(makine.uniteler, anma_gucleri(santral), strict=True)
        ],
        "dusu_araligi_m": None,
    }


def kurulu_guc(veri: dict) -> dict:
    """Ekranda gösterilen en büyük güç, iletimden önce ve sonra; makinesi seçilmemiş santralde de çalışır."""
    santral = Santral(**veri)
    return {"mw": kurulu_guc_mw(santral), "net_mw": net_guc_mw(santral)}


def _kisalt(seri) -> list[float]:
    """Dosya büyümesin diye yedi anlamlı basamak; özetler tam sonuçtan gelir."""
    return [float(f"{x:.7g}") for x in seri]


def ekonomi_girdisi(proje: dict) -> ProjeGirdisi:
    ekonomi = proje.get("ekonomi")
    zorunlu = {"yatirim_tl", "omur_yil", "iskonto_orani", "sabit_gider_tl_yil"}
    ek = {"gelir_gerceklesme_orani", "yila_olcekle"}
    _alanlar(
        ekonomi,
        "ekonomi",
        zorunlu | {"gelir_gerceklesme_orani"},
        (PROJE_ALANLARI - zorunlu - URETIM_ALANLARI - {"ad"}) | ek,
    )
    veri = {k: v for k, v in ekonomi.items() if k not in ek}
    veri |= {"ad": proje["ad"], "yatirim_tl": tuple(veri["yatirim_tl"])}
    if "yenileme_tl" in veri:
        veri["yenileme_tl"] = tuple((yil, tutar) for yil, tutar in veri["yenileme_tl"])
    oran = ekonomi["gelir_gerceklesme_orani"]
    kat = yil_kati(kaskata_cevir(proje), oran, ekonomi.get("yila_olcekle") is True)
    _, plan, _, duz = coz(proje)
    return plandan_girdi(veri, plan, duz, kat, oran)


def ekonomi_hesapla(proje: dict) -> dict:
    girdi = ekonomi_girdisi(proje)
    ana = degerlendir(girdi.ana)
    return {
        "yillik_enerji_mwh": girdi.ana.yillik_enerji_mwh,
        "ortalama_fiyat_tl_mwh": girdi.ana.ortalama_fiyat_tl_mwh,
        "ana": asdict(ana) | {"net_tl": [y.net_tl for y in ana.yillar]},
        "duz_npv_tl": degerlendir(girdi.duz).npv_tl if girdi.duz else None,
        "duyarlilik": duyarlilik(girdi.ana),
        "notlar": list(girdi.notlar),
    }


def csv_al(metin: str) -> dict:
    """CSV serisini okur; başlangıç ve adım süresini ilk iki satırdan bulur."""
    satirlar = metin.lstrip("\ufeff").splitlines()
    if len(satirlar) < 3:
        raise SenaryoHatasi("Seri dosyasında başlık ve en az iki satır olmalı")
    ayirac = ";" if ";" in satirlar[0] else ","
    basliklar = [b.strip() for b in satirlar[0].split(ayirac)]
    if "zaman" not in basliklar:
        raise SenaryoHatasi("Seri dosyasında zaman sütunu yok")
    sutun = basliklar.index("zaman")
    zamanlar = []
    for no in (1, 2):
        hucreler = satirlar[no].split(ayirac)
        yer = f"{no + 1}. satır"
        if sutun >= len(hucreler):
            raise SenaryoHatasi(f"{yer}: zaman sütunu boş")
        zamanlar.append(_zaman(hucreler[sutun], yer))
    adim_saat = (zamanlar[1] - zamanlar[0]) / timedelta(hours=1)
    if adim_saat <= 0:
        raise SenaryoHatasi("Seri dosyasında zaman artarak gitmeli")
    seriler = seri_coz("\n".join(satirlar), "Seri dosyası", zamanlar[0], adim_saat)
    return {
        "baslangic": zamanlar[0].isoformat(timespec="minutes"),
        "adim_saat": adim_saat,
        **{ad: list(seri) for ad, seri in seriler.items()},
    }


def zamanlar(baslangic: str, adim_saat: float, adet: int) -> list[str]:
    """Veri tablosunun satır başlıkları."""
    _sayi("adim_saat", adim_saat)
    ilk: datetime = _zaman(baslangic, "Başlangıç")
    adim = timedelta(hours=adim_saat)
    return [(ilk + i * adim).strftime("%d.%m.%Y %H:%M") for i in range(adet)]


def gelenli_senaryo(kaskat: Kaskat, plan: KaskatSonucu, i: int) -> Senaryo:
    """Giriş serisine üstten gelen suyu ekler (dosyaya yazmak için)."""
    s = kaskat.santraller[i]
    toplam = zip(s.giris_m3s, plan.ustten_gelen_m3s[i], strict=True)
    return replace(s, giris_m3s=tuple(a + b for a, b in toplam))
