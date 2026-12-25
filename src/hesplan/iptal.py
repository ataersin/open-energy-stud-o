"""Süren hesabı durdurma ve ilerlemesini bildirme.

Çözücü her çağrılmadan önce bakılır; başlamış bir çözüm yarıda kesilemez."""

import os
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

_yerel = threading.local()


class Is(threading.Event):
    """Süren bir hesap: verilince durur, ilerledikçe denenen seçenekleri sayar."""

    def __init__(self):
        super().__init__()
        self.biten, self.toplam = 0, None


class Iptal(Exception):
    """Kullanıcı hesabı durdurdu."""

    def __init__(self):
        super().__init__("Hesap durduruldu")


@contextmanager
def izle(isaret: threading.Event):
    """Bu iş parçacığındaki hesaplar, `isaret` verilince sıradaki çözümden önce durur."""
    onceki = getattr(_yerel, "isaret", None)
    _yerel.isaret = isaret
    try:
        yield
    finally:
        _yerel.isaret = onceki


def denetle() -> None:
    isaret = getattr(_yerel, "isaret", None)
    if isaret is not None and isaret.is_set():
        raise Iptal


def basla(toplam: int) -> None:
    """Hesabın deneyeceği seçenek sayısı. Atlanan seçenek olabileceği için üst sınırdır."""
    isaret = getattr(_yerel, "isaret", None)
    if isinstance(isaret, Is):
        isaret.biten, isaret.toplam = 0, toplam


def ilerle() -> None:
    """Bir seçenek daha bitti."""
    isaret = getattr(_yerel, "isaret", None)
    if isinstance(isaret, Is) and isaret.toplam:
        isaret.biten = min(isaret.biten + 1, isaret.toplam)


def kollarda(islev, girdiler):
    """Birbirinden bağımsız çözümleri işlemci çekirdeklerine dağıtır; sonuçlar girdilerin sırasıyla gelir.

    Hesap durdurulunca bekleyenler başlamaz."""
    isaret = getattr(_yerel, "isaret", None)

    def bir(girdi):
        with izle(isaret):
            denetle()
            return islev(girdi)

    havuz = ThreadPoolExecutor(min(4, os.cpu_count() or 1))
    try:
        yield from havuz.map(bir, girdiler)
    finally:
        havuz.shutdown(cancel_futures=True)
