# tg-lite-plugins

Minimal, crash-isolated Python & `.elyx` plugin engine for a clean **`DrKLO/Telegram` (13.5.0+)** fork — **without** exteraGram's extra UI/theme/feature bloat.

## What's Inside
- `python/` — Clean-room Chaquopy SDK compatible with exteraGram `.elyx` and `.plugin` files:
  - `base_plugin.py` (`BasePlugin`, `MethodHook`, `MethodReplacement`, `MenuItemData`, `MenuItemType`)
  - `hook_utils.py`, `client_utils.py`, `android_utils.py`
  - `ui/settings.py`, `ui/bulletin.py`
  - `elyx/__init__.py` (full public facade: `metainfo`, `refmap`, `assets`, `strings`, `settings`, Java callback proxies, dynamic per-plugin resolution)
  - `tglite_loader.py` (safe archive inspector, installer, loader, unloader, UI schema serializer)
- `android/` — Lightweight Kotlin host engine (`org.tglite.plugins.*`) backed by **Aliuhook `1.1.4`** (LSPlant, no root) + **Chaquopy `17.2.0`** + crash isolation + compatibility shims (`com.exteragram.messenger.plugins.PluginsController` & `PluginSettingsActivity`) + R8/ProGuard keep rules.
- `apply_to_telegram.py` — Idempotent patcher targeting **`DrKLO/Telegram` 13.5.0+** (4 tiny surgical Java hooks + Gradle/ProGuard updates).
- `.github/workflows/build-apk.yml` — Ready-to-run GitHub Actions APK build workflow.
- `tests/test_musicplus_compat.py` — Verified locally against the real **`MusicPlus-2.0.1`** `.elyx` archive (89 Python files, 75 settings items, Persian `strings_fa.yml`, assets).

## Usage
```bash
git clone --depth=1 --recursive --shallow-submodules https://github.com/DrKLO/Telegram.git Telegram
python3 apply_to_telegram.py Telegram
# Build in Telegram/ via Gradle or push this folder to GitHub and trigger build-apk.yml
```
