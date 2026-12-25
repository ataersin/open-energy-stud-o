"""HiGHS çözücüsünü hiç kapanmayan iş parçacıklarında çalıştırır.

HiGHS, kendisini ilk çağıran her iş parçacığına yardımcı parçacıklar bağlar ve o parçacık kapanırken
Windows'ta bunları beklemeden bırakır. Uygulama her isteği yeni bir parçacıkta karşıladığı için bu,
her hesabın sonunda yinelenir ve seyrek olarak bütün süreci çökertir. Çözümler burada toplanınca
çözücüyü kullanan parçacık kapanmaz.
"""

import os
import threading
from concurrent.futures import Future
from queue import SimpleQueue

from scipy import optimize

KOL = min(4, os.cpu_count() or 1)

_kuyruk: SimpleQueue = SimpleQueue()
_kilit = threading.Lock()
_kollar: list[threading.Thread] = []


def _calis() -> None:
    while True:
        gelecek, islev, a, k = _kuyruk.get()
        try:
            gelecek.set_result(islev(*a, **k))
        except BaseException as e:  # noqa: BLE001 - hata çağıran parçacıkta yükselir
            gelecek.set_exception(e)
        del gelecek, islev, a, k  # beklerken büyük matrisler bellekte kalmasın


def _coz(islev, a, k):
    with _kilit:
        if not _kollar:
            for i in range(KOL):
                # daemon: uygulama kapanırken süren çözüm beklenmez
                _kollar.append(threading.Thread(target=_calis, name=f"cozucu-{i}", daemon=True))
                _kollar[-1].start()
    gelecek: Future = Future()
    _kuyruk.put((gelecek, islev, a, k))
    return gelecek.result()


def linprog(*a, **k):
    """scipy.optimize.linprog; aynı girdi ve sonuç."""
    return _coz(optimize.linprog, a, k)


def milp(*a, **k):
    """scipy.optimize.milp; aynı girdi ve sonuç."""
    return _coz(optimize.milp, a, k)
