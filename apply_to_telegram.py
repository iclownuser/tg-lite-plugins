#!/usr/bin/env python3
"""
Idempotently integrates tg-lite-plugins into a clean DrKLO/Telegram (13.5.0+) checkout.

Usage:
    python3 apply_to_telegram.py /path/to/Telegram [--extra-pip] [--arm64-only]
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent


def _copy_tree(src: Path, dst: Path) -> None:
    if not src.is_dir():
        raise FileNotFoundError(src)
    for item in src.rglob("*"):
        if item.is_dir():
            continue
        if "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        rel = item.relative_to(src)
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)


def _replace_once(path: Path, old: str, new: str, tag: str) -> None:
    text = path.read_text(encoding="utf-8")
    if tag in text:
        print(f"  [skip] {path.name} already has {tag}")
        return
    if old not in text:
        raise RuntimeError(f"Anchor not found in {path} for {tag}:\n{old[:200]}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"  [ok]   patched {path.name} ({tag})")


def patch_gradle_files(tg: Path, extra_pip: bool, arm64_only: bool, python_version: str) -> None:
    # 1. settings.gradle: add Aliucord Maven repo for Aliuhook (LSPlant Xposed API)
    settings_gradle = tg / "settings.gradle"
    text = settings_gradle.read_text(encoding="utf-8")
    if "maven.aliucord.com" not in text:
        text = text.replace(
            "dependencyResolutionManagement {\n    repositories {\n        google()\n        mavenCentral()",
            "dependencyResolutionManagement {\n    repositories {\n        google()\n        mavenCentral()\n        maven { url 'https://maven.aliucord.com/releases' } // TGLITE_ALIUHOOK",
            1,
        )
        if "maven.aliucord.com" not in text:
            raise RuntimeError("Could not inject Aliucord Maven repo into settings.gradle")
        settings_gradle.write_text(text, encoding="utf-8")
        print("  [ok]   patched settings.gradle (Aliucord Maven)")
    else:
        print("  [skip] settings.gradle already has Aliucord Maven")

    # 2. root build.gradle: add Chaquopy 17.2.0 Gradle plugin classpath
    root_bg = tg / "build.gradle"
    text = root_bg.read_text(encoding="utf-8")
    if "com.chaquo.python" not in text:
        old = 'classpath "org.jetbrains.kotlin:kotlin-gradle-plugin:2.2.10"'
        if old in text:
            text = text.replace(
                old,
                old + '\n        classpath "com.chaquo.python:gradle:17.2.0" // TGLITE_CHAQUOPY',
                1,
            )
        else:
            text = text.replace(
                "dependencies {\n",
                'dependencies {\n        classpath "com.chaquo.python:gradle:17.2.0" // TGLITE_CHAQUOPY\n',
                1,
            )
        root_bg.write_text(text, encoding="utf-8")
        print("  [ok]   patched build.gradle (Chaquopy 17.2.0)")
    else:
        print("  [skip] build.gradle already has Chaquopy")

    # 3. TMessagesProj/build.gradle: apply Chaquopy + Aliuhook + PyYAML + minSdk 24.
    #    NOTE: DrKLO/Telegram 13.5.0 uses AGP 9.5.2 which has built-in Kotlin enabled by default,
    #    so we must NOT apply 'kotlin-android' separately.
    proj_bg = tg / "TMessagesProj" / "build.gradle"
    text = proj_bg.read_text(encoding="utf-8")
    if "TGLITE_PLUGINS_BLOCK" not in text:
        text = text.replace(
            "apply plugin: 'com.android.library'",
            "apply plugin: 'com.android.library'\n"
            "apply plugin: 'com.chaquo.python' // TGLITE_CHAQUOPY",
            1,
        )
        text = re.sub(r"\bminSdk\s+23\b", "minSdk 24", text)
        text = text.replace("-DANDROID_PLATFORM=android-23", "-DANDROID_PLATFORM=android-24")

        pip_pkgs = ['"PyYAML"']
        if extra_pip:
            pip_pkgs.extend(['"requests"', '"packaging"'])
        pip_lines = "\n".join(f"            install {p}" for p in pip_pkgs)
        abi_block = 'abiFilters "arm64-v8a"' if arm64_only else 'abiFilters "armeabi-v7a", "arm64-v8a", "x86", "x86_64"'
        extra_block = f"""
// TGLITE_PLUGINS_BLOCK
repositories {{
    maven {{ url 'https://maven.aliucord.com/releases' }}
}}

android {{
    defaultConfig {{
        ndk {{
            {abi_block}
        }}
    }}
}}

chaquopy {{
    defaultConfig {{
        version = "{python_version}"
        pip {{
{pip_lines}
        }}
    }}
}}

dependencies {{
    implementation "com.aliucord:Aliuhook:1.1.4"
}}
"""
        text = text + "\n" + extra_block
        proj_bg.write_text(text, encoding="utf-8")
        print("  [ok]   patched TMessagesProj/build.gradle")
    else:
        print("  [skip] TMessagesProj/build.gradle already patched")

    # 4. TMessagesProj_AppStandalone/build.gradle & TMessagesProj_App/build.gradle: minSdk 24 + optional arm64-only
    for app_mod in ("TMessagesProj_AppStandalone", "TMessagesProj_App"):
        app_bg = tg / app_mod / "build.gradle"
        if not app_bg.is_file():
            continue
        app_txt = app_bg.read_text(encoding="utf-8")
        orig = app_txt
        app_txt = re.sub(r"\bminSdk\s+23\b", "minSdk 24", app_txt)
        app_txt = app_txt.replace("-DANDROID_PLATFORM=android-23", "-DANDROID_PLATFORM=android-24")
        if "maven.aliucord.com" not in app_txt:
            app_txt = app_txt.replace(
                "repositories {\n    mavenCentral()\n    google()",
                "repositories {\n    mavenCentral()\n    google()\n    maven { url 'https://maven.aliucord.com/releases' }",
                1,
            )
        if arm64_only:
            app_txt = app_txt.replace(
                'abiFilters "armeabi-v7a", "arm64-v8a", "x86", "x86_64"',
                'abiFilters "arm64-v8a"',
            )
        if app_txt != orig:
            app_bg.write_text(app_txt, encoding="utf-8")
            print(f"  [ok]   patched {app_mod}/build.gradle (minSdk 24{', arm64-only' if arm64_only else ''})")
        else:
            print(f"  [skip] {app_mod}/build.gradle already patched")

    # 5. Append ProGuard rules
    pg_file = tg / "TMessagesProj" / "proguard-rules.pro"
    pg_txt = pg_file.read_text(encoding="utf-8")
    if "org.tglite.plugins" not in pg_txt:
        rules = (KIT_ROOT / "android" / "proguard-plugins.pro").read_text(encoding="utf-8")
        pg_file.write_text(pg_txt.rstrip() + "\n\n" + rules + "\n", encoding="utf-8")
        print("  [ok]   appended proguard-plugins.pro to TMessagesProj/proguard-rules.pro")
    else:
        print("  [skip] proguard-rules.pro already contains tg-lite-plugins rules")


def patch_java_hooks(tg: Path) -> None:
    java_root = tg / "TMessagesProj" / "src" / "main" / "java"

    # 1. ApplicationLoader.java (inside instance onCreate(), NOT static postInitApplication())
    _replace_once(
        java_root / "org" / "telegram" / "messenger" / "ApplicationLoader.java",
        "        if (applicationContext == null) {\n"
        "            applicationContext = getApplicationContext();\n"
        "        }\n\n"
        "        NativeLoader.initNativeLibs(ApplicationLoader.applicationContext);",
        "        if (applicationContext == null) {\n"
        "            applicationContext = getApplicationContext();\n"
        "        }\n\n"
        "        NativeLoader.initNativeLibs(ApplicationLoader.applicationContext);\n"
        "        org.tglite.plugins.TgLitePluginHost.init(this); /* TGLITE_INIT */",
        "TGLITE_INIT",
    )

    # 2. SettingsActivity.java (add single clean Plugins row before SettingsHelp)
    _replace_once(
        java_root / "org" / "telegram" / "ui" / "SettingsActivity.java",
        "items.add(UItem.asHeader(getString(R.string.SettingsHelp)));",
        "items.add(SettingCell.Factory.of(901, IconBackgroundColors.PURPLE.top, IconBackgroundColors.PURPLE.bottom, R.drawable.settings_features, \"Plugins\")); /* TGLITE_SETTINGS_ROW */\n"
        "        items.add(UItem.asShadow(null));\n"
        "        items.add(UItem.asHeader(getString(R.string.SettingsHelp)));",
        "TGLITE_SETTINGS_ROW",
    )
    _replace_once(
        java_root / "org" / "telegram" / "ui" / "SettingsActivity.java",
        "case 17:",
        "case 901: /* TGLITE_SETTINGS_CLICK */\n"
        "                presentSettingFragment(new org.tglite.plugins.ui.PluginsActivity());\n"
        "                break;\n"
        "            case 17:",
        "TGLITE_SETTINGS_CLICK",
    )

    # 3. ChatActivity.java (inject MESSAGE_CONTEXT_MENU items + handle taps)
    _replace_once(
        java_root / "org" / "telegram" / "ui" / "ChatActivity.java",
        "private void processSelectedOption(int option) {\n"
        "        if (selectedObject == null || getParentActivity() == null) {\n"
        "            return;\n"
        "        }",
        "private void processSelectedOption(int option) {\n"
        "        if (selectedObject == null || getParentActivity() == null) {\n"
        "            return;\n"
        "        }\n"
        "        if (org.tglite.plugins.TgLitePluginHost.handleMenuOption(this, selectedObject, option)) { /* TGLITE_MENU_HANDLE */\n"
        "            return;\n"
        "        }",
        "TGLITE_MENU_HANDLE",
    )
    ca_path = java_root / "org" / "telegram" / "ui" / "ChatActivity.java"
    ca_txt = ca_path.read_text(encoding="utf-8")
    if "TGLITE_MENU_FILL" not in ca_txt:
        anchor = "    }\n\n    private boolean showWelcomeMessageRevertOption(MessageObject messageObject) {"
        replacement = (
            "        org.tglite.plugins.TgLitePluginHost.fillMessageMenu(this, message, icons, items, options); /* TGLITE_MENU_FILL */\n"
            "    }\n\n"
            "    private boolean showWelcomeMessageRevertOption(MessageObject messageObject) {"
        )
        if anchor not in ca_txt:
            raise RuntimeError("Could not locate closing brace of fillMessageMenu in ChatActivity.java")
        ca_path.write_text(ca_txt.replace(anchor, replacement, 1), encoding="utf-8")
        print("  [ok]   patched ChatActivity.java (TGLITE_MENU_FILL)")
    else:
        print("  [skip] ChatActivity.java already has TGLITE_MENU_FILL")

    # 4. AndroidUtilities.java (prompt install when tapping .elyx / .plugin files in chat)
    _replace_once(
        java_root / "org" / "telegram" / "messenger" / "AndroidUtilities.java",
        "    public static boolean openForView(File f, String fileName, String mimeType, final Activity activity, Theme.ResourcesProvider resourcesProvider, boolean restrict) {\n"
        "        if (f != null && f.exists()) {",
        "    public static boolean openForView(File f, String fileName, String mimeType, final Activity activity, Theme.ResourcesProvider resourcesProvider, boolean restrict) {\n"
        "        if (f != null && f.exists()) {\n"
        "            if (org.tglite.plugins.TgLitePluginHost.promptInstallFromFile(activity, f, fileName)) { return true; } /* TGLITE_OPEN_VIEW */",
        "TGLITE_OPEN_VIEW",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("telegram_dir", help="Path to clean DrKLO/Telegram checkout")
    parser.add_argument("--extra-pip", action="store_true", help="Bundle requests + packaging in addition to PyYAML")
    parser.add_argument("--arm64-only", action="store_true", help="Build only arm64-v8a ABI (faster & smaller APK)")
    parser.add_argument("--python-version", default="3.11", help="Embedded Chaquopy Python version (e.g. 3.11 or 3.12)")
    args = parser.parse_args()

    tg = Path(args.telegram_dir).resolve()
    if not (tg / "TMessagesProj" / "build.gradle").is_file():
        raise SystemExit(f"Not a valid DrKLO/Telegram checkout: {tg}")

    print(f"Applying tg-lite-plugins to {tg}...")
    _copy_tree(KIT_ROOT / "android" / "java", tg / "TMessagesProj" / "src" / "main" / "java")
    print("  [ok]   copied Kotlin/Java engine sources")
    _copy_tree(KIT_ROOT / "python", tg / "TMessagesProj" / "src" / "main" / "python")
    print("  [ok]   copied Python SDK + Elyx loader")

    patch_gradle_files(tg, extra_pip=args.extra_pip, arm64_only=args.arm64_only, python_version=args.python_version)
    patch_java_hooks(tg)
    print("\nDone! You can now build the APK with :TMessagesProj_AppStandalone:assembleAfatDebug or assembleAfatStandalone.")


if __name__ == "__main__":
    main()
