"""BasePlugin, MethodHook, MenuItemData, MenuItemType compatible with exteraGram SDK."""
from __future__ import annotations

import logging
import threading
import traceback
import uuid
from abc import ABC
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from android_utils import log

try:
    from java import jclass as _jclass
    _HostBridge = _jclass("org.tglite.plugins.TgLitePluginHost")
except Exception:
    _jclass = None
    _HostBridge = None


class HookStrategy(Enum):
    DEFAULT = "DEFAULT"
    CANCEL = "CANCEL"
    MODIFY = "MODIFY"
    MODIFY_FINAL = "MODIFY_FINAL"


@dataclass
class HookResult:
    strategy: HookStrategy = HookStrategy.DEFAULT
    request: Any = None
    response: Any = None
    update: Any = None
    updates: Any = None
    params: Any = None


class AppEvent(Enum):
    START = "START"
    STOP = "STOP"
    PAUSE = "PAUSE"
    RESUME = "RESUME"


class MenuItemType(Enum):
    MESSAGE_CONTEXT_MENU = "MESSAGE_CONTEXT_MENU"
    DRAWER_MENU = "DRAWER_MENU"
    MAIN_MENU = "MAIN_MENU"
    CHAT_ACTION_MENU = "CHAT_ACTION_MENU"
    PROFILE_ACTION_MENU = "PROFILE_ACTION_MENU"


@dataclass
class MenuItemData:
    menu_type: MenuItemType
    text: str
    on_click: Callable[[Dict[str, Any]], Any]
    item_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    icon: Optional[str] = None
    subtext: Optional[str] = None
    condition: Optional[str] = None
    priority: int = 0


class PluginError(Exception):
    def __init__(self, message: str, plugin_id: Optional[str] = None):
        super().__init__(message)
        self.plugin_id = plugin_id


class XposedHook(ABC):
    pass


class MethodHook(XposedHook):
    def before_hooked_method(self, param: Any) -> None:
        pass

    def after_hooked_method(self, param: Any) -> None:
        pass


class MethodReplacement(XposedHook):
    def replace_hooked_method(self, param: Any) -> Any:
        return None


class _PluginLogger:
    def __init__(self, plugin_id: str):
        self._id = plugin_id or "plugin"
        self._py = logging.getLogger(f"tglite.{self._id}")

    def debug(self, msg: Any, *args: Any) -> None:
        log(f"[{self._id}][D] {msg % args if args else msg}")

    def info(self, msg: Any, *args: Any) -> None:
        log(f"[{self._id}][I] {msg % args if args else msg}")

    def warning(self, msg: Any, *args: Any) -> None:
        log(f"[{self._id}][W] {msg % args if args else msg}")

    def error(self, msg: Any, *args: Any) -> None:
        log(f"[{self._id}][E] {msg % args if args else msg}")

    def exception(self, msg: Any, *args: Any) -> None:
        log(f"[{self._id}][EXC] {msg % args if args else msg}\n{traceback.format_exc()}")


class _SettingsStoreFallback:
    """In-memory settings store used during desktop tests or if Java host is absent."""
    def __init__(self) -> None:
        self._data: Dict[str, Any] = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value

    def get_all(self) -> Dict[str, Any]:
        return dict(self._data)

    def clear(self) -> None:
        self._data.clear()


_SETTINGS_FALLBACKS: Dict[str, _SettingsStoreFallback] = {}
_MENU_ITEMS_REGISTRY: Dict[str, MenuItemData] = {}


class BasePlugin:
    _subclass_registry: List[type] = []

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if cls not in BasePlugin._subclass_registry:
            BasePlugin._subclass_registry.append(cls)

    @classmethod
    def _findPluginClass(cls, module: Any) -> Optional[type]:
        for name in dir(module):
            obj = getattr(module, name, None)
            if isinstance(obj, type) and issubclass(obj, BasePlugin) and obj is not BasePlugin:
                if obj.__module__ == module.__name__:
                    return obj
        for name in dir(module):
            obj = getattr(module, name, None)
            if isinstance(obj, type) and issubclass(obj, BasePlugin) and obj is not BasePlugin:
                return obj
        return None

    def __init__(self) -> None:
        if not hasattr(self, "id") or not self.id:
            self.id = getattr(self.__class__, "__plugin_id__", self.__class__.__name__.lower())
        if not hasattr(self, "name") or not self.name:
            self.name = getattr(self.__class__, "__plugin_name__", self.__class__.__name__)
        if not hasattr(self, "version") or not self.version:
            self.version = getattr(self.__class__, "__plugin_version__", "1.0")
        self._stop_event = threading.Event()
        self._cleanups: List[Callable[[], Any]] = []
        self._installed_hooks: List[Any] = []
        self._registered_menu_ids: List[str] = []
        self._logger = _PluginLogger(self.id)

    @property
    def stop_event(self) -> threading.Event:
        return self._stop_event

    @property
    def logger(self) -> _PluginLogger:
        return self._logger

    @logger.setter
    def logger(self, value: Any) -> None:
        self._logger = value

    def log(self, message: Any) -> None:
        self._logger.info(message)

    def register_cleanup(self, cleanup: Callable[[], Any]) -> None:
        if callable(cleanup):
            self._cleanups.append(cleanup)

    # Lifecycle methods overridden by plugins
    def on_plugin_load(self) -> None:
        pass

    def on_plugin_unload(self) -> None:
        pass

    def _invoke_plugin_unload(self) -> None:
        self._stop_event.set()
        try:
            self.on_plugin_unload()
        except Exception as exc:
            self._logger.exception(f"on_plugin_unload failed: {exc}")
        for mid in list(self._registered_menu_ids):
            self.remove_menu_item(mid)
        for handle in list(self._installed_hooks):
            self.unhook_method(handle)
        self._installed_hooks.clear()
        for fn in reversed(self._cleanups):
            try:
                fn()
            except Exception as exc:
                self._logger.exception(f"cleanup failed: {exc}")
        self._cleanups.clear()

    def create_settings(self) -> List[Any]:
        return []

    def on_app_event(self, event_type: AppEvent) -> None:
        pass

    # Settings backed by SharedPreferences on Android (via TgLitePluginHost) or in-memory fallback
    def _fallback_store(self) -> _SettingsStoreFallback:
        return _SETTINGS_FALLBACKS.setdefault(str(self.id), _SettingsStoreFallback())

    def get_setting(self, key: str, default: Any = None) -> Any:
        if _HostBridge is not None:
            try:
                import json
                raw = _HostBridge.getSettingJson(str(self.id), str(key))
                if raw is None:
                    return default
                return json.loads(str(raw))
            except Exception as exc:
                self._logger.error(f"get_setting({key}) error: {exc}")
                return default
        return self._fallback_store().get(str(key), default)

    def set_setting(self, key: str, value: Any, reload_settings: bool = False) -> None:
        if _HostBridge is not None:
            try:
                import json
                payload = json.dumps(value, ensure_ascii=False)
                _HostBridge.setSettingJson(str(self.id), str(key), payload, bool(reload_settings))
                return
            except Exception as exc:
                self._logger.error(f"set_setting({key}) error: {exc}")
        self._fallback_store().set(str(key), value)

    def export_settings(self) -> Dict[str, Any]:
        if _HostBridge is not None:
            try:
                import json
                raw = _HostBridge.getAllSettingsJson(str(self.id))
                return json.loads(str(raw)) if raw else {}
            except Exception:
                return {}
        return self._fallback_store().get_all()

    def import_settings(self, settings: Dict[str, Any], reload_settings: bool = True) -> None:
        if not isinstance(settings, dict):
            return
        for k, v in settings.items():
            self.set_setting(str(k), v, reload_settings=False)
        if reload_settings and _HostBridge is not None:
            try:
                _HostBridge.reloadPluginSettings(str(self.id))
            except Exception:
                pass

    # Hook methods backed by Aliuhook/LSPlant via TgLitePluginHost
    def hook_method(self, method: Any, handler: XposedHook, priority: int = 50) -> Any:
        if method is None or handler is None:
            return None
        if _HostBridge is None:
            handle = ("stub_hook", str(self.id), repr(method), handler)
            self._installed_hooks.append(handle)
            return handle
        try:
            unhook = _HostBridge.hookMethod(str(self.id), method, handler, int(priority))
            if unhook is not None:
                self._installed_hooks.append(unhook)
            return unhook
        except Exception as exc:
            self._logger.exception(f"hook_method failed for {method}: {exc}")
            return None

    def hook_all_methods(self, clazz: Any, method_name: str, handler: XposedHook, priority: int = 50) -> List[Any]:
        if clazz is None or not method_name or handler is None:
            return []
        if _HostBridge is None:
            handle = ("stub_hook_all", str(self.id), str(clazz), method_name, handler)
            self._installed_hooks.append(handle)
            return [handle]
        try:
            result = _HostBridge.hookAllMethods(str(self.id), clazz, str(method_name), handler, int(priority))
            handles = list(result) if result is not None else []
            self._installed_hooks.extend(handles)
            return handles
        except Exception as exc:
            self._logger.exception(f"hook_all_methods failed for {clazz}.{method_name}: {exc}")
            return []

    def hook_all_constructors(self, clazz: Any, handler: XposedHook, priority: int = 50) -> List[Any]:
        if clazz is None or handler is None:
            return []
        if _HostBridge is None:
            handle = ("stub_hook_ctor", str(self.id), str(clazz), handler)
            self._installed_hooks.append(handle)
            return [handle]
        try:
            result = _HostBridge.hookAllConstructors(str(self.id), clazz, handler, int(priority))
            handles = list(result) if result is not None else []
            self._installed_hooks.extend(handles)
            return handles
        except Exception as exc:
            self._logger.exception(f"hook_all_constructors failed for {clazz}: {exc}")
            return []

    def unhook_method(self, unhook: Any) -> None:
        if unhook is None:
            return
        if isinstance(unhook, (list, tuple, set)):
            for item in list(unhook):
                self.unhook_method(item)
            return
        if _HostBridge is None:
            if unhook in self._installed_hooks:
                self._installed_hooks.remove(unhook)
            return
        try:
            _HostBridge.unhookMethod(unhook)
        except Exception as exc:
            self._logger.error(f"unhook_method failed: {exc}")
        finally:
            try:
                self._installed_hooks.remove(unhook)
            except ValueError:
                pass

    # Menu items
    def add_menu_item(self, menu_item_data: MenuItemData) -> Optional[str]:
        if menu_item_data is None:
            return None
        item_id = menu_item_data.item_id or uuid.uuid4().hex[:12]
        full_id = f"{self.id}:{item_id}"
        _MENU_ITEMS_REGISTRY[full_id] = menu_item_data
        self._registered_menu_ids.append(full_id)
        if _HostBridge is not None:
            try:
                _HostBridge.registerMenuItem(
                    str(self.id),
                    full_id,
                    menu_item_data.menu_type.value,
                    str(menu_item_data.text or ""),
                    str(menu_item_data.icon or ""),
                    str(menu_item_data.subtext or ""),
                    int(menu_item_data.priority or 0),
                )
            except Exception as exc:
                self._logger.error(f"registerMenuItem failed: {exc}")
        return full_id

    def remove_menu_item(self, item_id: str) -> bool:
        if not item_id:
            return False
        existed = _MENU_ITEMS_REGISTRY.pop(item_id, None) is not None
        if item_id in self._registered_menu_ids:
            self._registered_menu_ids.remove(item_id)
        if _HostBridge is not None:
            try:
                _HostBridge.unregisterMenuItem(str(item_id))
            except Exception:
                pass
        return existed
