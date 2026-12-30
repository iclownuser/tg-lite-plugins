"""Public Elyx facade compatible with exteraGram structured `.elyx` plugins."""
from __future__ import annotations

import importlib
import json
import os
import sys
import threading
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, Optional

try:
    import yaml
except Exception:
    yaml = None

from android_utils import log

try:
    from android.view import View as _View
    from java import dynamic_proxy as _dynamic_proxy, jclass as _jclass
    from java.lang import Runnable as _JRunnable
    _Utilities = _jclass("org.telegram.messenger.Utilities")
    _LocaleController = _jclass("org.telegram.messenger.LocaleController")
    _HostBridge = _jclass("org.tglite.plugins.TgLitePluginHost")
except Exception:
    _View = None
    _dynamic_proxy = None
    _jclass = None
    _JRunnable = None
    _Utilities = None
    _LocaleController = None
    _HostBridge = None


class AssetNotFoundException(FileNotFoundError):
    pass


class AssetsDirNotFoundException(FileNotFoundError):
    pass


class LazyDict(dict):
    def __getattr__(self, key: str) -> Any:
        try:
            return self[key]
        except KeyError:
            raise KeyError(key)

    def __setattr__(self, key: str, value: Any) -> None:
        self[key] = value


class Asset:
    def __init__(self, dir_path: str, filename: str, name: Optional[str] = None):
        self.dir_path = str(dir_path)
        self.filename = str(filename)
        self.name = name or os.path.basename(filename)
        self.path = Path(self.dir_path) / self.filename
        self.path_str = str(self.path)

    @classmethod
    def from_path(cls, path: str) -> "Asset":
        p = Path(path)
        return cls(str(p.parent), p.name, p.name)

    def exists(self) -> bool:
        return self.path.is_file()

    def content_bytes(self) -> bytes:
        if not self.path.is_file():
            raise AssetNotFoundException(f"Asset not found: {self.path}")
        return self.path.read_bytes()

    def content_string(self, encoding: str = "utf-8") -> str:
        return self.content_bytes().decode(encoding)

    def content_json(self) -> Any:
        return json.loads(self.content_string())

    def content_yaml(self) -> Any:
        if yaml is None:
            raise RuntimeError("PyYAML is not installed")
        return yaml.safe_load(self.content_string())

    def content(self) -> Any:
        ext = self.path.suffix.lower()
        if ext == ".json":
            return self.content_json()
        if ext in (".yml", ".yaml"):
            return self.content_yaml()
        if ext in (".txt", ".md", ".svg", ".xml", ".css", ".js", ".py"):
            return self.content_string()
        return self.content_bytes()

    def to_drawable(self) -> Any:
        if _jclass is None:
            return None
        Drawable = _jclass("android.graphics.drawable.Drawable")
        return Drawable.createFromPath(self.path_str)

    def to_bitmap_drawable(self, width: int = 32, height: int = 32) -> Any:
        if _jclass is None:
            return None
        Bitmap = _jclass("android.graphics.Bitmap")
        BitmapFactory = _jclass("android.graphics.BitmapFactory")
        BitmapDrawable = _jclass("android.graphics.drawable.BitmapDrawable")
        AppLoader = _jclass("org.telegram.messenger.ApplicationLoader")
        bmp = BitmapFactory.decodeFile(self.path_str)
        if bmp is None:
            return None
        if width and height:
            bmp = Bitmap.createScaledBitmap(bmp, int(width), int(height), True)
        return BitmapDrawable(AppLoader.applicationContext.getResources(), bmp)

    def __repr__(self) -> str:
        return f"Asset({self.path_str!r})"


class Assets:
    def __init__(self, dir_path: str):
        self.dir_path = str(dir_path)
        self._root = Path(self.dir_path)
        if not self._root.is_dir():
            raise AssetsDirNotFoundException(f"Assets dir not found: {self.dir_path}")

    def _resolve(self, key: str) -> Any:
        rel = str(key).lstrip("/\\")
        target = (self._root / rel).resolve()
        if not str(target).startswith(str(self._root.resolve())):
            raise AssetNotFoundException(f"Path traversal blocked: {key}")
        if target.is_dir():
            return Assets(str(target))
        if target.is_file():
            return Asset(self.dir_path, rel, target.name)
        raise AssetNotFoundException(f"Asset not found: {key}")

    def get(self, key: str, default: Any = None) -> Any:
        try:
            return self._resolve(key)
        except AssetNotFoundException:
            return default

    def __getitem__(self, key: str) -> Any:
        return self._resolve(key)

    def __getattr__(self, key: str) -> Any:
        if key.startswith("_"):
            raise AttributeError(key)
        return self._resolve(key)

    def __contains__(self, key: object) -> bool:
        if not isinstance(key, str):
            return False
        return (self._root / key.lstrip("/\\")).exists()

    def __iter__(self) -> Iterator[str]:
        for p in sorted(self._root.iterdir()):
            yield p.name

    def __len__(self) -> int:
        return sum(1 for _ in self._root.iterdir())


def _detect_locale() -> str:
    if _LocaleController is not None:
        try:
            info = _LocaleController.getInstance().getCurrentLocaleInfo()
            if info is not None and info.shortName:
                return str(info.shortName).split("-")[0].split("_")[0].lower()
        except Exception:
            pass
    return "en"


class Strings:
    def __init__(self, all_strings: Dict[str, Dict[str, Any]], locale_provider: Optional[Callable[[], str]] = None):
        self._catalog: Dict[str, Dict[str, Any]] = {
            str(k).split("-")[0].split("_")[0].lower(): dict(v)
            for k, v in (all_strings or {}).items()
            if isinstance(v, dict)
        }
        self._locale_provider = locale_provider or _detect_locale

    def _active_locale(self) -> str:
        try:
            loc = str(self._locale_provider() or "en").split("-")[0].split("_")[0].lower()
            return loc or "en"
        except Exception:
            return "en"

    def _raw_lookup(self, key: str, locale: Optional[str] = None) -> Any:
        loc = (locale or self._active_locale()).split("-")[0].split("_")[0].lower()
        if loc in self._catalog and key in self._catalog[loc]:
            return self._catalog[loc][key]
        if "en" in self._catalog and key in self._catalog["en"]:
            return self._catalog["en"][key]
        for table in self._catalog.values():
            if key in table:
                return table[key]
        return None

    def _format(self, value: Any, args: tuple, kwargs: dict) -> str:
        if value is None:
            return ""
        text = str(value)
        if not args and not kwargs:
            return text
        try:
            return text.format(*args, **kwargs)
        except Exception:
            try:
                return text % (args[0] if len(args) == 1 else args)
            except Exception:
                return text

    def get(self, key: str, default: Any = None, *args: Any, **kwargs: Any) -> str:
        val = self._raw_lookup(key)
        if val is None:
            return key if default is None else str(default)
        return self._format(val, args, kwargs)

    def get_with_locale(self, key: str, locale: str = "en", *args: Any, **kwargs: Any) -> str:
        val = self._raw_lookup(key, locale=locale)
        if val is None:
            return key
        return self._format(val, args, kwargs)

    def pluralize(self, count: int, key: str, locale: Optional[str] = None) -> str:
        forms = self._raw_lookup(key, locale=locale)
        if not isinstance(forms, dict):
            return self.get(key, None, count)
        n = abs(int(count))
        if n == 0 and "zero" in forms:
            tpl = forms["zero"]
        elif n == 1 and "one" in forms:
            tpl = forms["one"]
        elif 2 <= n % 10 <= 4 and not (12 <= n % 100 <= 14) and "few" in forms:
            tpl = forms["few"]
        elif "many" in forms:
            tpl = forms["many"]
        else:
            tpl = forms.get("other", key)
        return self._format(tpl, (count,), {"count": count})

    def __call__(self, key: str, *args: Any, **kwargs: Any) -> str:
        val = self._raw_lookup(key)
        if val is None:
            return key
        return self._format(val, args, kwargs)


class SettingsController:
    def __init__(self, plugin_id: str):
        self.plugin_id = str(plugin_id)
        self._mem: Dict[str, Any] = {}

    def get_settings(self) -> Dict[str, Any]:
        if _HostBridge is not None:
            try:
                raw = _HostBridge.getAllSettingsJson(self.plugin_id)
                return json.loads(str(raw)) if raw else {}
            except Exception:
                return {}
        return dict(self._mem)

    def get_setting(self, key: str, default: Any = None) -> Any:
        if _HostBridge is not None:
            try:
                raw = _HostBridge.getSettingJson(self.plugin_id, str(key))
                return default if raw is None else json.loads(str(raw))
            except Exception:
                return default
        return self._mem.get(str(key), default)

    def set_setting(self, key: str, value: Any, reload_settings: bool = False) -> None:
        if _HostBridge is not None:
            try:
                _HostBridge.setSettingJson(
                    self.plugin_id,
                    str(key),
                    json.dumps(value, ensure_ascii=False),
                    bool(reload_settings),
                )
                return
            except Exception:
                pass
        self._mem[str(key)] = value

    def clear_settings(self) -> None:
        if _HostBridge is not None:
            try:
                _HostBridge.clearSettings(self.plugin_id)
                return
            except Exception:
                pass
        self._mem.clear()

    get = get_setting
    set = set_setting

    def __getitem__(self, key: str) -> Any:
        return self.get_setting(key)

    def __setitem__(self, key: str, value: Any) -> None:
        self.set_setting(key, value)

    def __call__(self, key: str, default: Any = None) -> Any:
        return self.get_setting(key, default)


# Java callback proxies & generators
def _wrap_cb(fn: Callable[..., Any], extra_args: tuple, returns: bool = False, default: Any = None) -> Callable[..., Any]:
    def _inner(*java_args: Any) -> Any:
        try:
            res = fn(*java_args, *extra_args)
            return res if returns else None
        except Exception as exc:
            log(f"Elyx proxy error: {exc}\n{traceback.format_exc()}")
            return default if returns else None
    return _inner


if _dynamic_proxy is not None and _JRunnable is not None and _View is not None:
    class Runnable(_dynamic_proxy(_JRunnable)):
        def __init__(self, fn: Callable[..., Any], *extra_args: Any):
            super().__init__()
            self._cb = _wrap_cb(fn, extra_args, returns=False)

        def run(self) -> None:
            self._cb()

    class OnClickListener(_dynamic_proxy(_View.OnClickListener)):
        def __init__(self, fn: Callable[..., Any], *extra_args: Any):
            super().__init__()
            self._cb = _wrap_cb(fn, extra_args, returns=False)

        def onClick(self, view: Any) -> None:
            self._cb(view)
else:
    class Runnable:
        def __init__(self, fn: Callable[..., Any], *extra_args: Any):
            self._cb = _wrap_cb(fn, extra_args, returns=False)

        def run(self) -> None:
            self._cb()

    class OnClickListener:
        def __init__(self, fn: Callable[..., Any], *extra_args: Any):
            self._cb = _wrap_cb(fn, extra_args, returns=False)

        def onClick(self, view: Any) -> None:
            self._cb(view)


_PROXY_CACHE: Dict[Any, type] = {}


def gen(java_class: Any, method_name: str, return_value: bool = False, default_value: Any = None) -> type:
    key = (java_class, method_name, bool(return_value), default_value)
    if key in _PROXY_CACHE:
        return _PROXY_CACHE[key]
    if _dynamic_proxy is not None:
        class _Generated(_dynamic_proxy(java_class)):
            def __init__(self, fn: Callable[..., Any], *extra_args: Any):
                super().__init__()
                self._cb = _wrap_cb(fn, extra_args, returns=return_value, default=default_value)
        setattr(_Generated, method_name, lambda self, *a: self._cb(*a))
    else:
        class _Generated:
            def __init__(self, fn: Callable[..., Any], *extra_args: Any):
                self._cb = _wrap_cb(fn, extra_args, returns=return_value, default=default_value)
        setattr(_Generated, method_name, lambda self, *a: self._cb(*a))
    _PROXY_CACHE[key] = _Generated
    return _Generated


def gen2(java_class: Any, return_value: bool = False, **methods: Callable[..., Any]) -> type:
    if _dynamic_proxy is not None:
        class _Generated2(_dynamic_proxy(java_class)):
            def __init__(self):
                super().__init__()
    else:
        class _Generated2:
            pass
    for name, fn in methods.items():
        setattr(_Generated2, name, lambda self, *a, _f=fn: _wrap_cb(_f, (), returns=return_value)(*a))
    return _Generated2


if _Utilities is not None:
    Callback = gen(_Utilities.Callback, "run", False)
    Callback2 = gen(_Utilities.Callback2, "run", False)
    Callback3 = gen(_Utilities.Callback3, "run", False)
    CallbackReturn = gen(_Utilities.CallbackReturn, "run", True)
else:
    Callback = Callback2 = Callback3 = CallbackReturn = Runnable


def mvel_execute(script: str, data: Dict[str, Any], to_type: Any = None, java_instance: Any = None) -> Any:
    raise NotImplementedError("MVEL expressions are not bundled in tg-lite-plugins")


# Per-plugin environment registry (resolved by caller file path OR active thread stack)
_ENV_BY_ID: Dict[str, Dict[str, Any]] = {}
_ENV_BY_ROOT: Dict[str, Dict[str, Any]] = {}
_TLS = threading.local()


def _stack() -> list:
    st = getattr(_TLS, "stack", None)
    if st is None:
        st = []
        _TLS.stack = st
    return st


def register_environment(plugin_id: str, root_dir: str, env: Dict[str, Any]) -> None:
    norm_root = os.path.normpath(os.path.abspath(root_dir))
    _ENV_BY_ID[str(plugin_id)] = env
    _ENV_BY_ROOT[norm_root] = env


def unregister_environment(plugin_id: str, root_dir: Optional[str] = None) -> None:
    _ENV_BY_ID.pop(str(plugin_id), None)
    if root_dir:
        _ENV_BY_ROOT.pop(os.path.normpath(os.path.abspath(root_dir)), None)


def push_active(plugin_id: str) -> None:
    _stack().append(str(plugin_id))


def pop_active() -> None:
    st = _stack()
    if st:
        st.pop()


def _env_for_caller() -> Optional[Dict[str, Any]]:
    # 1. Inspect caller frames to match plugin root dir (handles deferred/threaded imports!)
    try:
        frame = sys._getframe(2)
        for _ in range(12):
            if frame is None:
                break
            fname = frame.f_code.co_filename
            if fname and not fname.startswith("<"):
                norm = os.path.normpath(os.path.abspath(fname))
                for root, env in _ENV_BY_ROOT.items():
                    if norm == root or norm.startswith(root + os.sep):
                        return env
            frame = frame.f_back
    except Exception:
        pass
    # 2. Fallback to active thread-local plugin stack
    st = _stack()
    if st and st[-1] in _ENV_BY_ID:
        return _ENV_BY_ID[st[-1]]
    # 3. Single-plugin convenience fallback
    if len(_ENV_BY_ID) == 1:
        return next(iter(_ENV_BY_ID.values()))
    return None


def get_environment() -> Dict[str, Any]:
    env = _env_for_caller()
    if env is None:
        raise RuntimeError("No active Elyx plugin environment found for caller")
    return env


def import_module(name: str, package: Optional[str] = None) -> Any:
    return importlib.import_module(name, package=package)


_DYNAMIC_KEYS = {"settings", "metainfo", "refmap", "assets", "strings"}


def __getattr__(name: str) -> Any:
    if name in _DYNAMIC_KEYS:
        env = _env_for_caller()
        if env is None:
            raise RuntimeError(f"elyx.{name} accessed outside an Elyx plugin context")
        if name not in env:
            raise ImportError(f"elyx.{name} is not available for this plugin")
        return env[name]
    raise AttributeError(f"module 'elyx' has no attribute {name!r}")


__all__ = (
    "Asset",
    "AssetNotFoundException",
    "Assets",
    "AssetsDirNotFoundException",
    "Callback",
    "Callback2",
    "Callback3",
    "CallbackReturn",
    "LazyDict",
    "OnClickListener",
    "Runnable",
    "SettingsController",
    "Strings",
    "gen",
    "gen2",
    "get_environment",
    "import_module",
    "mvel_execute",
)
