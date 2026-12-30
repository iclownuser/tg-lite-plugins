"""Bulletin helper wrapping Telegram's BulletinFactory safely."""
from __future__ import annotations

from typing import Any, Callable, Optional

from android_utils import log, run_on_ui_thread
from client_utils import get_last_fragment

try:
    from org.telegram.messenger import ApplicationLoader as _ApplicationLoader, R as _TgR
    from org.telegram.ui.Components import BulletinFactory as _BulletinFactory
    from android.widget import Toast as _Toast
except Exception:
    _ApplicationLoader = None
    _TgR = None
    _BulletinFactory = None
    _Toast = None


class BulletinHelper:
    DURATION_SHORT = 1500
    DURATION_LONG = 2750
    DURATION_PROLONG = 5000

    @classmethod
    def _factory(cls, fragment: Optional[Any] = None) -> Optional[Any]:
        if _BulletinFactory is None:
            return None
        try:
            target = fragment if fragment is not None else get_last_fragment()
            if target is not None:
                return _BulletinFactory.of(target)
            return _BulletinFactory.global_()
        except Exception:
            return None

    @classmethod
    def _toast(cls, message: str, long_duration: bool = False) -> None:
        if _Toast is not None and _ApplicationLoader is not None:
            try:
                ctx = _ApplicationLoader.applicationContext
                _Toast.makeText(ctx, str(message), 1 if long_duration else 0).show()
                return
            except Exception:
                pass
        log(f"Bulletin: {message}")

    @classmethod
    def show_info(cls, message: str, fragment: Optional[Any] = None) -> None:
        def _do() -> None:
            bf = cls._factory(fragment)
            if bf is not None and _TgR is not None:
                try:
                    bf.createSimpleBulletin(_TgR.raw.info, str(message)).show()
                    return
                except Exception:
                    pass
            cls._toast(message)
        run_on_ui_thread(_do)

    @classmethod
    def show_success(cls, message: str, fragment: Optional[Any] = None) -> None:
        def _do() -> None:
            bf = cls._factory(fragment)
            if bf is not None and _TgR is not None:
                try:
                    bf.createSuccessBulletin(str(message)).show()
                    return
                except Exception:
                    pass
            cls._toast(message)
        run_on_ui_thread(_do)

    @classmethod
    def show_error(cls, message: str, fragment: Optional[Any] = None) -> None:
        def _do() -> None:
            bf = cls._factory(fragment)
            if bf is not None and _TgR is not None:
                try:
                    bf.createErrorBulletin(str(message)).show()
                    return
                except Exception:
                    pass
            cls._toast(message, long_duration=True)
        run_on_ui_thread(_do)

    @classmethod
    def show_with_button(
        cls,
        message: str,
        button_text: str,
        on_click: Callable[[], Any],
        icon_res_id: Optional[int] = None,
        fragment: Optional[Any] = None,
    ) -> None:
        def _do() -> None:
            bf = cls._factory(fragment)
            if bf is not None and _TgR is not None:
                try:
                    from android_utils import R as _Runnable
                    icon = icon_res_id if icon_res_id is not None else _TgR.raw.info
                    bf.createSimpleBulletin(icon, str(message), str(button_text), _Runnable(on_click)).show()
                    return
                except Exception:
                    pass
            cls._toast(message)
        run_on_ui_thread(_do)

    # Aliases used by older plugins / fallbacks
    info = show_info
    success = show_success
    error = show_error
