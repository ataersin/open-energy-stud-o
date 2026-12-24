"""Proje dosyasını okur; üretim ve geliri elle yazılan değerden veya saatlik plandan alır."""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from hesplan.ekonomi import PROJE_ALANLARI, Proje
from hesplan.kaskat import Kaskat, KaskatSonucu, duz_isletme_kaskat, kaskat_oku
from hesplan.planlayici import planla_kaskat
from hesplan.senaryo import SenaryoHatasi, _alanlar, _sayi, senaryo_oku

YIL_SAAT = 8760
URETIM_ALANLARI = frozenset({"yillik_enerji_mwh", "ortalama_fiyat_tl_mwh"})
DOSYA_ALANLARI = frozenset({"senaryo_dosyasi", "kaskat_dosyasi"})


@dataclass(frozen=True)
class ProjeGirdisi:
    ana: Proje
    duz: Proje | None  # düz işletmenin geliriyle aynı proje; plan yoksa None
    notlar: tuple[str, ...]


def proje_oku(yol: str | Path) -> ProjeGirdisi:
    yol = Path(yol)
    try:
        veri = json.loads(yol.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise SenaryoHatasi(f"Proje dosyası bulunamadı: {yol}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as hata:
        raise SenaryoHatasi(f"{yol.name} geçerli bir JSON değil: {hata}") from None

    zorunlu = {"ad", "yatirim_tl", "omur_yil", "iskonto_orani", "sabit_gider_tl_yil"}
    _alanlar(veri, "proje", zorunlu | {"uretim"}, PROJE_ALANLARI - zorunlu - URETIM_ALANLARI)
    uretim = veri.pop("uretim")
    if not isinstance(veri["ad"], str):
        raise SenaryoHatasi("ad metin olmalı")
    if not isinstance(veri["yatirim_tl"], list):
        raise SenaryoHatasi("yatirim_tl yıllara göre liste olmalı, örneğin [1000000, 2000000]")
    veri["yatirim_tl"] = tuple(veri["yatirim_tl"])
    if "yenileme_tl" in veri:
        liste = veri["yenileme_tl"]
        if not isinstance(liste, list) or not all(
            isinstance(x, list) and len(x) == 2 for x in liste
        ):
            raise SenaryoHatasi("yenileme_tl [[yıl, tutar], ...] biçiminde olmalı")
        veri["yenileme_tl"] = tuple((yil, tutar) for yil, tutar in liste)

    if not isinstance(uretim, dict) or not uretim.keys() & DOSYA_ALANLARI:
        _alanlar(uretim, "uretim", set(URETIM_ALANLARI))
        return ProjeGirdisi(Proje(**veri, **uretim), None, ())

    kaynak = "kaskat_dosyasi" if "kaskat_dosyasi" in uretim else "senaryo_dosyasi"
    _alanlar(uretim, "uretim", {kaynak, "gelir_gerceklesme_orani"}, {"yila_olcekle"})
    if not isinstance(uretim[kaynak], str):
        raise SenaryoHatasi(f"{kaynak} metin olmalı")
    dosya = yol.parent / uretim[kaynak]
    if kaynak == "kaskat_dosyasi":
        kaskat = kaskat_oku(dosya)
    else:
        senaryo = senaryo_oku(dosya)
        kaskat = Kaskat(senaryo.ad, (senaryo,))
    oran, olcekle = uretim["gelir_gerceklesme_orani"], uretim.get("yila_olcekle") is True
    kat = yil_kati(kaskat, oran, olcekle)  # uzun hesaptan önce girdiyi denetler
    return plandan_girdi(veri, planla_kaskat(kaskat), duz_isletme_kaskat(kaskat), kat, oran)


def yil_kati(kaskat: Kaskat, oran: float, yila_olcekle: bool) -> float:
    """Dönem sonucunun bir yıla kaç kez sığdığını verir; oranlama açıkça istenmiş olmalıdır."""
    _sayi("gelir_gerceklesme_orani", oran)
    if not 0 < oran <= 1:
        raise SenaryoHatasi(f"gelir_gerceklesme_orani 0 ile 1 arasında olmalı: {oran}")
    saat = kaskat.santraller[0].adim_sayisi * kaskat.santraller[0].adim_saat
    if not (_bir_yil(saat) or yila_olcekle):
        raise SenaryoHatasi(
            f"Senaryo {saat:g} saat, bir yıl ise {YIL_SAAT} saat. Yıllık senaryo verin veya "
            'sonucun oranlanmasını kabul ediyorsanız "yila_olcekle": true yazın'
        )
    return YIL_SAAT / saat


def _bir_yil(saat: float) -> bool:
    return YIL_SAAT - 1e-6 <= saat <= YIL_SAAT + 24 + 1e-6


def plandan_girdi(
    veri: dict, plan: KaskatSonucu, duz: KaskatSonucu, kat: float, oran: float
) -> ProjeGirdisi:
    """Planın geliriyle ve karşılaştırma için düz işletmenin geliriyle iki proje kurar."""
    yuzde = f"{100 * oran:g}".replace(".", ",")
    notlar = [f"Gelir, fiyatı önceden bilen planın %{yuzde} kadarı alınarak hesaplandı."]
    if not _bir_yil(YIL_SAAT / kat):
        notlar.append(
            f"Üretim {YIL_SAAT / kat:g} saatlik senaryodan yıla oranlandı; "
            "mevsimleri temsil etmeyebilir."
        )
    ana = Proje(**veri, **_uretim(plan, kat, oran))
    ihlal = next((i for s in duz.santraller for i in s.ihlaller), None)
    if ihlal:
        notlar.append(f"Düz işletme sınırlara uymuyor ({ihlal.tur}), karşılaştırılmadı.")
        return ProjeGirdisi(ana, None, tuple(notlar))
    return ProjeGirdisi(ana, Proje(**veri, **_uretim(duz, kat, 1.0)), tuple(notlar))


def _uretim(sonuc: KaskatSonucu, kat: float, oran: float) -> dict[str, float]:
    """Yıllık enerji ile, geliri veren ortalama satış fiyatı."""
    if math.isclose(sonuc.enerji_mwh, 0, abs_tol=1e-9):
        raise SenaryoHatasi("Senaryoda hiç üretim yok, ekonomik analiz yapılamıyor")
    return {
        "yillik_enerji_mwh": sonuc.enerji_mwh * kat,
        "ortalama_fiyat_tl_mwh": oran * sonuc.gelir_tl / sonuc.enerji_mwh,
    }
