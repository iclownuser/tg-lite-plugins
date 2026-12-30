package org.tglite.plugins

import android.app.Activity
import android.content.Context
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import de.robv.android.xposed.XC_MethodHook
import de.robv.android.xposed.XposedBridge
import org.telegram.messenger.AndroidUtilities
import org.telegram.messenger.FileLog
import org.telegram.messenger.MessageObject
import org.telegram.messenger.R
import org.telegram.ui.ActionBar.AlertDialog
import org.telegram.ui.ActionBar.BaseFragment
import org.telegram.ui.Components.BulletinFactory
import org.tglite.plugins.ui.PluginSettingsActivity
import java.io.File
import java.lang.reflect.Member
import java.util.concurrent.CopyOnWriteArrayList

/**
 * Single entry point wired into DrKLO/Telegram (ApplicationLoader, ChatActivity,
 * SettingsActivity, AndroidUtilities) and called from Python via Chaquopy.
 */
object TgLitePluginHost {
    @Volatile
    private var initialized = false

    private val settingsRefreshListeners = CopyOnWriteArrayList<(String) -> Unit>()

    @JvmStatic
    fun init(context: Context) {
        if (initialized) return
        synchronized(this) {
            if (initialized) return
            initialized = true
            try {
                // Disable hidden API & profile saver early before background threads spawn (prevents ART race).
                runCatching { XposedBridge.disableHiddenApiRestrictions() }
                runCatching { XposedBridge.disableProfileSaver() }

                if (!Python.isStarted()) {
                    Python.start(AndroidPlatform(context.applicationContext))
                }
                PluginManager.init(context.applicationContext)
                // Load enabled plugins after app init finishes on UI thread so Telegram singletons exist.
                AndroidUtilities.runOnUIThread({
                    runCatching { PluginManager.loadAllEnabled() }
                        .onFailure { FileLog.e("TgLitePlugins: loadAllEnabled failed", it) }
                }, 400L)
            } catch (t: Throwable) {
                FileLog.e("TgLitePlugins: initialization failed", t)
            }
        }
    }

    // ---- Bridges called by Python SDK ----

    @JvmStatic
    fun hookMethod(pluginId: String, method: Member, pyHandler: PyObject, priority: Int): XC_MethodHook.Unhook? {
        return try {
            val cb = PyMethodHook(pluginId, pyHandler, priority)
            XposedBridge.hookMethod(method, cb)
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins [$pluginId]: hookMethod failed on $method", t)
            null
        }
    }

    @JvmStatic
    fun hookAllMethods(
        pluginId: String,
        clazz: Class<*>,
        methodName: String,
        pyHandler: PyObject,
        priority: Int,
    ): List<XC_MethodHook.Unhook> {
        return try {
            val cb = PyMethodHook(pluginId, pyHandler, priority)
            XposedBridge.hookAllMethods(clazz, methodName, cb).toList()
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins [$pluginId]: hookAllMethods failed on ${clazz.name}.$methodName", t)
            emptyList()
        }
    }

    @JvmStatic
    fun hookAllConstructors(
        pluginId: String,
        clazz: Class<*>,
        pyHandler: PyObject,
        priority: Int,
    ): List<XC_MethodHook.Unhook> {
        return try {
            val cb = PyMethodHook(pluginId, pyHandler, priority)
            XposedBridge.hookAllConstructors(clazz, cb).toList()
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins [$pluginId]: hookAllConstructors failed on ${clazz.name}", t)
            emptyList()
        }
    }

    @JvmStatic
    fun unhookMethod(unhook: Any?) {
        if (unhook is XC_MethodHook.Unhook) {
            runCatching { unhook.unhook() }
        }
    }

    @JvmStatic
    fun getSettingJson(pluginId: String, key: String): String? = PluginManager.getSettingJson(pluginId, key)

    @JvmStatic
    fun setSettingJson(pluginId: String, key: String, valueJson: String, reloadSettings: Boolean) {
        PluginManager.setSettingJson(pluginId, key, valueJson)
        if (reloadSettings) {
            reloadPluginSettings(pluginId)
        }
    }

    @JvmStatic
    fun getAllSettingsJson(pluginId: String): String = PluginManager.getAllSettingsJson(pluginId)

    @JvmStatic
    fun clearSettings(pluginId: String) = PluginManager.clearSettings(pluginId)

    @JvmStatic
    fun reloadPluginSettings(pluginId: String) {
        AndroidUtilities.runOnUIThread {
            settingsRefreshListeners.forEach { it.invoke(pluginId) }
        }
    }

    fun addSettingsRefreshListener(listener: (String) -> Unit) {
        settingsRefreshListeners.add(listener)
    }

    fun removeSettingsRefreshListener(listener: (String) -> Unit) {
        settingsRefreshListeners.remove(listener)
    }

    @JvmStatic
    fun registerMenuItem(
        pluginId: String,
        fullItemId: String,
        menuType: String,
        text: String,
        icon: String,
        subtext: String,
        priority: Int,
    ) {
        MenuRegistry.register(pluginId, fullItemId, menuType, text, icon, subtext, priority)
    }

    @JvmStatic
    fun unregisterMenuItem(fullItemId: String) {
        MenuRegistry.unregister(fullItemId)
    }

    // ---- Hooks called from minimal DrKLO/Telegram patches ----

    @JvmStatic
    fun fillMessageMenu(
        fragment: BaseFragment,
        message: MessageObject?,
        icons: ArrayList<Int>,
        items: ArrayList<CharSequence>,
        options: ArrayList<Int>,
    ) {
        if (message == null) return
        val entries = MenuRegistry.itemsFor("MESSAGE_CONTEXT_MENU")
        for (entry in entries) {
            icons.add(R.drawable.msg_settings)
            items.add(entry.text)
            options.add(entry.optionId)
        }
    }

    @JvmStatic
    fun handleMenuOption(fragment: BaseFragment, message: MessageObject?, optionId: Int): Boolean {
        if (optionId < MenuRegistry.OPTION_ID_BASE) return false
        val entry = MenuRegistry.findByOptionId(optionId) ?: return false
        val ctx = hashMapOf<String, Any?>(
            "fragment" to fragment,
            "message" to message,
            "account" to fragment.currentAccount,
        )
        runCatching { PluginManager.invokeMenuItem(entry.fullItemId, ctx) }
            .onFailure { FileLog.e("TgLitePlugins: handleMenuOption failed", it) }
        return true
    }

    @JvmStatic
    fun promptInstallFromFile(activity: Activity?, file: File?, fileName: String?): Boolean {
        if (activity == null || file == null || !file.exists()) return false
        val lower = (fileName ?: file.name).lowercase()
        if (!lower.endsWith(".elyx") && !lower.endsWith(".plugin")) return false

        val meta = runCatching { PluginManager.inspectFile(file.absolutePath) }.getOrNull()
            ?: return false
        val name = meta.optString("name", file.name)
        val version = meta.optString("version", "1.0")
        val author = meta.optString("author", "")
        val msg = buildString {
            append("Install plugin \"$name\" (v$version)?")
            if (author.isNotEmpty()) append("\nAuthor: $author")
            append("\n\nOnly install plugins from sources you trust.")
        }

        AndroidUtilities.runOnUIThread {
            AlertDialog.Builder(activity)
                .setTitle("Install Plugin")
                .setMessage(msg)
                .setPositiveButton("Install") { _: AlertDialog, _: Int ->
                    try {
                        val rec = PluginManager.installFromFile(file.absolutePath, autoEnable = true)
                        val frag = org.telegram.ui.LaunchActivity.getSafeLastFragment()
                        if (frag != null) {
                            if (rec.hasError()) {
                                BulletinFactory.of(frag).createErrorBulletin("Loaded with error: ${rec.lastError}").show()
                            } else {
                                BulletinFactory.of(frag).createSuccessBulletin("Installed ${rec.name}").show()
                                frag.presentFragment(PluginSettingsActivity(rec))
                            }
                        }
                    } catch (t: Throwable) {
                        FileLog.e("TgLitePlugins: install failed", t)
                        val frag = org.telegram.ui.LaunchActivity.getSafeLastFragment()
                        if (frag != null) {
                            BulletinFactory.of(frag).createErrorBulletin("Install failed: ${t.message}").show()
                        }
                    }
                }
                .setNegativeButton("Cancel", null)
                .show()
        }
        return true
    }
}
