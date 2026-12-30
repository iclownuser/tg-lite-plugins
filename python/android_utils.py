"""Minimal, crash-safe Android utilities for tg-lite-plugins."""
from __future__ import annotations

import threading
import traceback
from typing import Any, Callable

try:
    from android.util import Log as _AndroidLog
except Exception:
    _AndroidLog = None

try:
    from android.view import View as _View
    from java import dynamic_proxy as _dynamic_proxy
    from java.lang import Runnable as _JRunnable
    from org.telegram.messenger import AndroidUtilities as _AndroidUtilities
except Exception:
    _View = None
    _dynamic_proxy = None
    _JRunnable = None
    _AndroidUtilities = None

TAG = "TgLitePlugins"


def log(message: Any) -> None:
    text = str(message)
    if _AndroidLog is not None:
        chunk = 3500
        for i in range(0, max(1, len(text)), chunk):
            _AndroidLog.d(TAG, text[i : i + chunk])
    else:
        print(f"[{TAG}] {text}")


if _dynamic_proxy is not None and _JRunnable is not None:
    class R(_dynamic_proxy(_JRunnable)):
        def __init__(self, fn: Callable[[], Any]):
            super().__init__()
            self._fn = fn

        def run(self) -> None:
            try:
                self._fn()
            except Exception as exc:
                log(f"Error in Runnable: {exc}\n{traceback.format_exc()}")

    class OnClickListener(_dynamic_proxy(_View.OnClickListener)):
        def __init__(self, fn: Callable[[Any], Any]):
            super().__init__()
            self._fn = fn

        def onClick(self, view: Any) -> None:
            try:
                self._fn(view)
            except Exception as exc:
                log(f"Error in OnClickListener: {exc}\n{traceback.format_exc()}")

    class OnLongClickListener(_dynamic_proxy(_View.OnLongClickListener)):
        def __init__(self, fn: Callable[[Any], Any]):
            super().__init__()
            self._fn = fn

        def onLongClick(self, view: Any) -> bool:
            try:
                res = self._fn(view)
                return True if res is None else bool(res)
            except Exception as exc:
                log(f"Error in OnLongClickListener: {exc}\n{traceback.format_exc()}")
                return False
else:
    class R:
        def __init__(self, fn: Callable[[], Any]):
            self._fn = fn

        def run(self) -> None:
            self._fn()

    class OnClickListener:
        def __init__(self, fn: Callable[[Any], Any]):
            self._fn = fn

        def onClick(self, view: Any) -> None:
            self._fn(view)

    class OnLongClickListener:
        def __init__(self, fn: Callable[[Any], Any]):
            self._fn = fn

        def onLongClick(self, view: Any) -> bool:
            res = self._fn(view)
            return True if res is None else bool(res)


def run_on_ui_thread(func: Callable[[], Any], delay: int = 0) -> None:
    """Schedules `func` on Telegram's UI thread (optionally delayed by `delay` ms)."""
    delay_ms = int(delay or 0)
    if _AndroidUtilities is not None:
        runnable = R(func)
        if delay_ms > 0:
            _AndroidUtilities.runOnUIThread(runnable, delay_ms)
        else:
            _AndroidUtilities.runOnUIThread(runnable)
        return
    if delay_ms > 0:
        t = threading.Timer(delay_ms / 1000.0, func)
        t.daemon = True
        t.start()
    else:
        func()
