"""Archive installer, loader, and runtime dispatcher for .elyx and .plugin files."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import sys
import traceback
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

try:
    import yaml
except Exception:
    yaml = None

import elyx
from android_utils import log
from base_plugin import BasePlugin, _MENU_ITEMS_REGISTRY

# plugin_id -> {"instance": BasePlugin, "root": str, "meta": dict, "settings_items": list}
_LOADED: Dict[str, Dict[str, Any]] = {}


def _safe_plugin_id(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(raw or "").strip()).strip("._")
    return cleaned or "plugin"


def _parse_yaml_or_json(path: Path) -> Dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
    elif yaml is not None:
        data = yaml.safe_load(text)
    else:
        data = _mini_yaml_kv(text)
    return data if isinstance(data, dict) else {}


def _mini_yaml_kv(text: str) -> Dict[str, str]:
    """Minimal fallback parser for flat key: value YAML (when PyYAML isn't available)."""
    out: Dict[str, str] = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or ":" not in s:
            continue
        k, v = s.split(":", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    root_resolved = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            target = (dest_dir / info.filename).resolve()
            if not str(target).startswith(str(root_resolved) + os.sep):
                raise ValueError(f"Blocked unsafe zip entry: {info.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)


def _load_strings_catalog(strings_dir: Path) -> Dict[str, Dict[str, Any]]:
    catalog: Dict[str, Dict[str, Any]] = {}
    if not strings_dir.is_dir():
        return catalog
    for f in sorted(strings_dir.iterdir()):
        if not f.is_file() or f.suffix.lower() not in (".yml", ".yaml", ".json"):
            continue
        stem = f.stem.lower()
        if stem.startswith("strings_"):
            loc = stem[len("strings_"):]
        else:
            loc = stem
        loc = loc.split("-")[0].split("_")[0]
        try:
            catalog[loc] = _parse_yaml_or_json(f)
        except Exception as exc:
            log(f"Failed parsing strings file {f.name}: {exc}")
    return catalog


def _read_single_py_metadata(path: Path) -> Dict[str, Any]:
    src = path.read_text(encoding="utf-8", errors="replace")
    meta: Dict[str, Any] = {"id": path.stem, "name": path.stem, "version": "1.0", "author": "", "description": ""}
    for key in ("id", "name", "version", "author", "description", "min_version"):
        m = re.search(rf'^__{key}__\s*=\s*["\']([^"\']*)["\']', src, flags=re.MULTILINE)
        if m:
            meta[key] = m.group(1)
    return meta


def inspect_archive(file_path: str) -> str:
    """Returns JSON metadata string for `.elyx` or `.plugin`/`.py` file without executing code."""
    p = Path(file_path)
    if not p.is_file():
        raise FileNotFoundError(file_path)
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p, "r") as zf:
            names = set(zf.namelist())
            refmap: Dict[str, Any] = {}
            for rm in ("refmap.yml", "refmap.yaml", "refmap.json"):
                if rm in names:
                    raw = zf.read(rm).decode("utf-8", errors="replace")
                    refmap = json.loads(raw) if rm.endswith(".json") else (yaml.safe_load(raw) if yaml else _mini_yaml_kv(raw))
                    break
            meta_name = str(refmap.get("metainfo") or "metainfo.yml")
            if meta_name not in names:
                for cand in ("metainfo.yml", "metainfo.yaml", "metainfo.json"):
                    if cand in names:
                        meta_name = cand
                        break
            meta: Dict[str, Any] = {}
            if meta_name in names:
                raw_meta = zf.read(meta_name).decode("utf-8", errors="replace")
                meta = json.loads(raw_meta) if meta_name.endswith(".json") else (yaml.safe_load(raw_meta) if yaml else _mini_yaml_kv(raw_meta))
            meta.setdefault("id", _safe_plugin_id(p.stem))
            meta.setdefault("name", meta["id"])
            meta.setdefault("version", "1.0")
            meta["is_elyx"] = True
            return json.dumps(meta, ensure_ascii=False)
    meta = _read_single_py_metadata(p)
    meta["is_elyx"] = False
    return json.dumps(meta, ensure_ascii=False)


def install_plugin(file_path: str, plugins_root: str) -> str:
    """Extracts/copies a plugin file into `plugins_root/<plugin_id>` and returns JSON metadata."""
    src = Path(file_path)
    root = Path(plugins_root)
    root.mkdir(parents=True, exist_ok=True)
    meta = json.loads(inspect_archive(file_path))
    plugin_id = _safe_plugin_id(meta.get("id") or src.stem)
    dest = root / plugin_id

    if plugin_id in _LOADED:
        unload_plugin(plugin_id)

    if meta.get("is_elyx"):
        _safe_extract_zip(src, dest)
    else:
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest / "main.py")

    meta["id"] = plugin_id
    meta["install_dir"] = str(dest)
    (dest / ".tglite_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return json.dumps(meta, ensure_ascii=False)


def _resolve_elyx_paths(install_dir: Path, meta: Dict[str, Any]) -> Dict[str, Any]:
    refmap: Dict[str, Any] = {}
    for rm in ("refmap.yml", "refmap.yaml", "refmap.json"):
        p = install_dir / rm
        if p.is_file():
            refmap = _parse_yaml_or_json(p)
            break

    meta_file = install_dir / str(refmap.get("metainfo") or "metainfo.yml")
    loaded_meta = dict(meta)
    if meta_file.is_file():
        loaded_meta.update(_parse_yaml_or_json(meta_file))

    main_rel = str(refmap.get("main") or "main.py")
    main_file = install_dir / main_rel
    if not main_file.is_file():
        for cand in (install_dir / "__init__.py", install_dir / "main.py"):
            if cand.is_file():
                main_file = cand
                break

    assets_rel = str(refmap.get("assets") or "assets")
    assets_dir = install_dir / assets_rel
    strings_rel = str(refmap.get("strings") or "strings")
    strings_dir = install_dir / strings_rel

    return {
        "refmap": refmap,
        "metainfo": loaded_meta,
        "main_file": main_file,
        "assets_dir": assets_dir if assets_dir.is_dir() else None,
        "strings_dir": strings_dir if strings_dir.is_dir() else None,
    }


def _import_plugin_main(plugin_id: str, install_dir: Path, main_file: Path) -> Any:
    dir_str = str(install_dir.resolve())
    if dir_str not in sys.path:
        sys.path.insert(0, dir_str)

    rel = main_file.resolve().relative_to(install_dir.resolve())
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    mod_name = ".".join(parts) if parts else f"tglite_plugin_{plugin_id}"

    # Clear stale modules loaded from this plugin directory on reload
    for k, mod in list(sys.modules.items()):
        mfile = getattr(mod, "__file__", None)
        if mfile and os.path.normpath(os.path.abspath(mfile)).startswith(dir_str + os.sep):
            sys.modules.pop(k, None)

    spec = importlib.util.spec_from_file_location(mod_name, str(main_file))
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not create module spec for {main_file}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    spec.loader.exec_module(module)
    return module


def load_plugin(plugin_id: str, install_dir_str: str, invoke_on_load: bool = True, locale_provider: Optional[Callable[[], str]] = None) -> Dict[str, Any]:
    """Loads a plugin from `install_dir_str`, binds Elyx env, instantiates BasePlugin, and calls on_plugin_load()."""
    install_dir = Path(install_dir_str)
    meta_cache = install_dir / ".tglite_meta.json"
    meta = json.loads(meta_cache.read_text(encoding="utf-8")) if meta_cache.is_file() else {"id": plugin_id, "name": plugin_id}

    info = _resolve_elyx_paths(install_dir, meta)
    env: Dict[str, Any] = {
        "settings": elyx.SettingsController(plugin_id),
        "metainfo": info["metainfo"],
        "refmap": info["refmap"],
    }
    if info["assets_dir"] is not None:
        env["assets"] = elyx.Assets(str(info["assets_dir"]))
    if info["strings_dir"] is not None:
        catalog = _load_strings_catalog(info["strings_dir"])
        if catalog:
            env["strings"] = elyx.Strings(catalog, locale_provider=locale_provider)

    elyx.register_environment(plugin_id, str(install_dir), env)
    elyx.push_active(plugin_id)
    try:
        module = _import_plugin_main(plugin_id, install_dir, info["main_file"])
        cls = BasePlugin._findPluginClass(module)
        if cls is None:
            raise RuntimeError(f"No BasePlugin subclass found in {info['main_file']}")

        instance = cls()
        instance.id = str(info["metainfo"].get("id") or plugin_id)
        if hasattr(instance, "_logger") and hasattr(instance._logger, "_id"):
            instance._logger._id = instance.id
        instance.name = str(info["metainfo"].get("name") or plugin_id)
        instance.version = str(info["metainfo"].get("version") or "1.0")
        instance.description = str(info["metainfo"].get("description") or "")
        instance.author = str(info["metainfo"].get("author") or "")
        if "strings" in env and instance.description.startswith("{") and instance.description.endswith("}"):
            desc_key = instance.description[1:-1]
            instance.description = env["strings"](desc_key)

        if invoke_on_load:
            instance.on_plugin_load()

        _LOADED[plugin_id] = {
            "instance": instance,
            "root": str(install_dir),
            "meta": info["metainfo"],
            "env": env,
            "settings_items": [],
        }
        return {
            "id": instance.id,
            "name": instance.name,
            "version": instance.version,
            "author": instance.author,
            "description": instance.description,
        }
    except Exception:
        elyx.unregister_environment(plugin_id, str(install_dir))
        raise
    finally:
        elyx.pop_active()


def unload_plugin(plugin_id: str) -> None:
    entry = _LOADED.pop(str(plugin_id), None)
    if entry is None:
        return
    elyx.push_active(plugin_id)
    try:
        entry["instance"]._invoke_plugin_unload()
    finally:
        elyx.pop_active()
        elyx.unregister_environment(plugin_id, entry.get("root"))


def get_settings_schema(plugin_id: str) -> str:
    """Calls `create_settings()` on a loaded plugin and serializes items for native Android UI."""
    entry = _LOADED.get(str(plugin_id))
    if entry is None:
        return "[]"
    elyx.push_active(plugin_id)
    try:
        raw_items = entry["instance"].create_settings() or []
        entry["settings_items"] = list(raw_items)
        out: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw_items):
            d: Dict[str, Any] = {
                "index": idx,
                "type": getattr(item, "type", "text"),
                "key": getattr(item, "key", None),
                "text": str(getattr(item, "text", None) or getattr(item, "hint", None) or ""),
                "subtext": getattr(item, "subtext", None),
                "hint": getattr(item, "hint", None),
                "default": getattr(item, "default", None),
                "items": list(getattr(item, "items", []) or []),
                "accent": bool(getattr(item, "accent", False)),
                "red": bool(getattr(item, "red", False)),
                "has_click": callable(getattr(item, "on_click", None)),
                "has_sub_fragment": callable(getattr(item, "create_sub_fragment", None)),
                "multiline": bool(getattr(item, "multiline", False)),
                "max_length": getattr(item, "max_length", None),
            }
            out.append(d)
        return json.dumps(out, ensure_ascii=False)
    finally:
        elyx.pop_active()


def invoke_setting_change(plugin_id: str, index: int, value_json: str) -> None:
    entry = _LOADED.get(str(plugin_id))
    if entry is None:
        return
    items = entry.get("settings_items") or []
    if not (0 <= index < len(items)):
        return
    item = items[index]
    value = json.loads(value_json)
    key = getattr(item, "key", None)
    elyx.push_active(plugin_id)
    try:
        if key is not None:
            entry["instance"].set_setting(str(key), value)
        cb = getattr(item, "on_change", None)
        if callable(cb):
            cb(value)
    except Exception as exc:
        log(f"Setting change error ({plugin_id}[{index}]): {exc}\n{traceback.format_exc()}")
    finally:
        elyx.pop_active()


def invoke_text_click(plugin_id: str, index: int, view: Any = None) -> None:
    entry = _LOADED.get(str(plugin_id))
    if entry is None:
        return
    items = entry.get("settings_items") or []
    if not (0 <= index < len(items)):
        return
    cb = getattr(items[index], "on_click", None)
    if callable(cb):
        elyx.push_active(plugin_id)
        try:
            cb(view)
        except Exception as exc:
            log(f"Text click error ({plugin_id}[{index}]): {exc}\n{traceback.format_exc()}")
        finally:
            elyx.pop_active()


def invoke_menu_item(full_item_id: str, context_map: Dict[str, Any]) -> None:
    data = _MENU_ITEMS_REGISTRY.get(str(full_item_id))
    if data is None or not callable(data.on_click):
        return
    plugin_id = str(full_item_id).split(":", 1)[0]
    elyx.push_active(plugin_id)
    try:
        data.on_click(context_map)
    except Exception as exc:
        log(f"Menu click error ({full_item_id}): {exc}\n{traceback.format_exc()}")
    finally:
        elyx.pop_active()
