"""Süren hesabı durdurma. Çözücü her çağrılmadan önce bakılır; başlamış bir çözüm yarıda kesilemez."""

import threading
from contextlib import contextmanager

_yerel = threading.local()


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
