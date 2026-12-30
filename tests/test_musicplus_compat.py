"""Local compatibility verification against the real MusicPlus-2.0.1 .elyx archive."""
from __future__ import annotations

import json
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

ELYX_PATH = "/home/antigravity/upload/b0a0b3a9-e468-4aa7-86ba-917bc9790114/MusicPlus-2.0.1_(1)-4e5nc4.elyx"


class _DummyJavaObj:
    def __init__(self, name="JavaObj"):
        self._name = name

    def __call__(self, *args, **kwargs):
        return _DummyJavaObj(f"{self._name}()")

    def __getattr__(self, item):
        return _DummyJavaObj(f"{self._name}.{item}")

    def __str__(self):
        return self._name


def _install_java_stubs() -> None:
    """Stubs `java` and `org.telegram.tgnet` so MusicPlus can be imported & instantiated on desktop Python."""
    java_mod = types.ModuleType("java")
    def _stub_jclass(name):
        if name.startswith("org.tglite.plugins."):
            raise RuntimeError(f"Host bridge unavailable on desktop: {name}")
        return _DummyJavaObj(f"jclass({name})")
    java_mod.jclass = _stub_jclass
    java_mod.jarray = lambda t: (lambda items: list(items))
    java_mod.jbyte = int
    java_mod.jfloat = float
    java_mod.jint = int
    java_mod.dynamic_proxy = lambda iface: type("DynamicProxyStub", (), {})
    sys.modules["java"] = java_mod

    jlang = types.ModuleType("java.lang")
    jlang.Boolean = bool
    jlang.Integer = int
    sys.modules["java.lang"] = jlang

    jutil = types.ModuleType("java.util")
    jutil.ArrayList = list
    sys.modules["java.util"] = jutil

    tg = types.ModuleType("org")
    tg_t = types.ModuleType("org.telegram")
    tgnet = types.ModuleType("org.telegram.tgnet")
    tgnet.TLRPC = _DummyJavaObj("TLRPC")
    tgnet.tl = _DummyJavaObj("tl")
    sys.modules["org"] = tg
    sys.modules["org.telegram"] = tg_t
    sys.modules["org.telegram.tgnet"] = tgnet

    ex = types.ModuleType("com.exteragram.messenger.plugins")
    ex.PluginsController = _DummyJavaObj("PluginsController")
    ex_ui = types.ModuleType("com.exteragram.messenger.plugins.ui")
    ex_ui.PluginSettingsActivity = _DummyJavaObj("PluginSettingsActivity")
    sys.modules["com"] = types.ModuleType("com")
    sys.modules["com.exteragram"] = types.ModuleType("com.exteragram")
    sys.modules["com.exteragram.messenger"] = types.ModuleType("com.exteragram.messenger")
    sys.modules["com.exteragram.messenger.plugins"] = ex
    sys.modules["com.exteragram.messenger.plugins.ui"] = ex_ui


def main() -> None:
    _install_java_stubs()
    import elyx
    import tglite_loader as loader

    # 1. Inspect archive without executing code
    meta = json.loads(loader.inspect_archive(ELYX_PATH))
    print("INSPECT:", meta)
    assert meta["id"] == "aj_music_plus"
    assert meta["name"] == "Music +"
    assert meta["version"] == "2.0.1"
    assert meta["is_elyx"] is True

    with tempfile.TemporaryDirectory() as tmp:
        # 2. Extract/install into temp dir
        installed = json.loads(loader.install_plugin(ELYX_PATH, tmp))
        install_dir = installed["install_dir"]
        print("INSTALLED:", install_dir)

        # 3. Load with Persian locale provider (invoke_on_load=False first for pure SDK check)
        loaded = loader.load_plugin(
            installed["id"],
            install_dir,
            invoke_on_load=False,
            locale_provider=lambda: "fa",
        )
        print("LOADED:", loaded)
        assert loaded["id"] == "aj_music_plus"
        assert loaded["name"] == "Music +"

        entry = loader._LOADED["aj_music_plus"]
        env = entry["env"]

        # 4. Verify Elyx Assets
        icon_bytes = env["assets"]["brand_icon.png"].content_bytes()
        font_path = env["assets"]["vazirmatn.ttf"].path_str
        assert len(icon_bytes) > 1000 and Path(font_path).is_file()
        print(f"ASSETS OK: brand_icon={len(icon_bytes)}B, vazirmatn={Path(font_path).name}")

        # 5. Verify Elyx Strings (Persian + formatting)
        fa_str = env["strings"]("n_of_screen", 30)
        fa_author = env["strings"]("author_n", "@AJ_Plugins")
        en_str = env["strings"].get_with_locale("n_of_screen", "en", 30)
        print(f"STRINGS OK: fa={fa_str!r} | fa_author={fa_author!r} | en={en_str!r}")
        assert "30" in fa_str and "@AJ_Plugins" in fa_author

        # 6. Verify create_settings() serializes cleanly for native Android UI
        schema_json = loader.get_settings_schema("aj_music_plus")
        schema = json.loads(schema_json)
        types_seen = {}
        for item in schema:
            types_seen[item["type"]] = types_seen.get(item["type"], 0) + 1
        print(f"SETTINGS OK: {len(schema)} items -> {types_seen}")
        assert len(schema) > 10

        # 7. Verify setting persistence + on_change callback
        instance = entry["instance"]
        instance.set_setting("holiday_effects", False)
        assert instance.get_setting("holiday_effects", True) is False
        print("SETTINGS STORE OK")

        # 8. Verify unload cleans up cleanly
        loader.unload_plugin("aj_music_plus")
        assert "aj_music_plus" not in loader._LOADED
        print("UNLOAD OK")

    print("\nALL MUSICPLUS COMPATIBILITY CHECKS PASSED!")


if __name__ == "__main__":
    main()
