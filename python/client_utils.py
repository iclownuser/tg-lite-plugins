"""Telegram client access helpers compatible with exteraGram plugins."""
from __future__ import annotations

import threading
from typing import Any, Callable, Optional

from android_utils import log

try:
    from java import jclass as _jclass
except Exception:
    _jclass = None


def _cls(name: str) -> Optional[Any]:
    if _jclass is None:
        return None
    try:
        return _jclass(name)
    except Exception:
        return None


def get_last_fragment() -> Optional[Any]:
    launch = _cls("org.telegram.ui.LaunchActivity")
    if launch is None:
        return None
    try:
        frag = launch.getSafeLastFragment()
        if frag is not None:
            return frag
    except Exception:
        pass
    try:
        return launch.getLastFragment()
    except Exception:
        return None


def get_user_config(account: Optional[int] = None) -> Optional[Any]:
    uc = _cls("org.telegram.messenger.UserConfig")
    if uc is None:
        return None
    acc = uc.selectedAccount if account is None else int(account)
    return uc.getInstance(acc)


def get_account_instance(account: Optional[int] = None) -> Optional[Any]:
    ai = _cls("org.telegram.messenger.AccountInstance")
    uc = _cls("org.telegram.messenger.UserConfig")
    if ai is None or uc is None:
        return None
    acc = uc.selectedAccount if account is None else int(account)
    return ai.getInstance(acc)


def get_messages_controller(account: Optional[int] = None) -> Optional[Any]:
    mc = _cls("org.telegram.messenger.MessagesController")
    uc = _cls("org.telegram.messenger.UserConfig")
    if mc is None or uc is None:
        return None
    acc = uc.selectedAccount if account is None else int(account)
    return mc.getInstance(acc)


def get_connections_manager(account: Optional[int] = None) -> Optional[Any]:
    cm = _cls("org.telegram.tgnet.ConnectionsManager")
    uc = _cls("org.telegram.messenger.UserConfig")
    if cm is None or uc is None:
        return None
    acc = uc.selectedAccount if account is None else int(account)
    return cm.getInstance(acc)


def get_media_controller() -> Optional[Any]:
    mc = _cls("org.telegram.messenger.MediaController")
    if mc is None:
        return None
    return mc.getInstance()


def get_file_loader(account: Optional[int] = None) -> Optional[Any]:
    fl = _cls("org.telegram.messenger.FileLoader")
    uc = _cls("org.telegram.messenger.UserConfig")
    if fl is None or uc is None:
        return None
    acc = uc.selectedAccount if account is None else int(account)
    return fl.getInstance(acc)


def get_notification_center(account: Optional[int] = None) -> Optional[Any]:
    nc = _cls("org.telegram.messenger.NotificationCenter")
    uc = _cls("org.telegram.messenger.UserConfig")
    if nc is None or uc is None:
        return None
    acc = uc.selectedAccount if account is None else int(account)
    return nc.getInstance(acc)


def run_on_queue(fn: Callable[[], Any], delay: int = 0) -> None:
    def _runner() -> None:
        try:
            fn()
        except Exception as exc:
            log(f"Error in run_on_queue: {exc}")

    if delay and delay > 0:
        t = threading.Timer(delay / 1000.0, _runner)
    else:
        t = threading.Thread(target=_runner)
    t.daemon = True
    t.start()
