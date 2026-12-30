package org.tglite.plugins

import android.content.Context
import android.content.SharedPreferences
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import org.json.JSONArray
import org.json.JSONObject
import org.telegram.messenger.FileLog
import java.io.File
import java.util.concurrent.ConcurrentHashMap

/**
 * Lightweight, crash-isolated plugin lifecycle & settings manager.
 */
object PluginManager {
    private const val PREFS_REGISTRY = "tglite_plugins_registry"
    private const val KEY_REGISTRY_JSON = "plugins_json"
    private const val PREFS_SETTINGS_PREFIX = "tglite_plugin_cfg_"

    @JvmField
    val plugins: ConcurrentHashMap<String, PluginRecord> = ConcurrentHashMap()

    private lateinit var appContext: Context
    private lateinit var pluginsDir: File
    private lateinit var registryPrefs: SharedPreferences
    private val safeModeDisabled: Boolean = false

    fun init(context: Context) {
        appContext = context.applicationContext
        pluginsDir = File(appContext.filesDir, "tglite_plugins").apply { mkdirs() }
        registryPrefs = appContext.getSharedPreferences(PREFS_REGISTRY, Context.MODE_PRIVATE)
        loadRegistry()
    }

    fun getPluginsDir(): File = pluginsDir

    fun isPluginEnabled(pluginId: String): Boolean {
        val rec = plugins[pluginId] ?: return false
        return rec.enabled && rec.lastError == null
    }

    fun listPlugins(): List<PluginRecord> {
        return plugins.values.sortedBy { it.name.lowercase() }
    }

    private fun loaderModule(): PyObject {
        return Python.getInstance().getModule("tglite_loader")
    }

    private fun loadRegistry() {
        plugins.clear()
        val raw = registryPrefs.getString(KEY_REGISTRY_JSON, "[]") ?: "[]"
        try {
            val arr = JSONArray(raw)
            for (i in 0 until arr.length()) {
                val obj = arr.getJSONObject(i)
                val id = obj.getString("id")
                val rec = PluginRecord(
                    id = id,
                    name = obj.optString("name", id),
                    version = obj.optString("version", "1.0"),
                    author = obj.optString("author", ""),
                    description = obj.optString("description", ""),
                    installDir = obj.optString("install_dir", ""),
                    isElyx = obj.optBoolean("is_elyx", true),
                    enabled = obj.optBoolean("enabled", false),
                    lastError = null,
                )
                if (rec.installDir.isNotEmpty() && File(rec.installDir).exists()) {
                    plugins[id] = rec
                }
            }
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins: failed reading registry", t)
        }
    }

    private fun saveRegistry() {
        val arr = JSONArray()
        for (rec in plugins.values) {
            val obj = JSONObject()
                .put("id", rec.id)
                .put("name", rec.name)
                .put("version", rec.version)
                .put("author", rec.author)
                .put("description", rec.description)
                .put("install_dir", rec.installDir)
                .put("is_elyx", rec.isElyx)
                .put("enabled", rec.enabled)
            arr.put(obj)
        }
        registryPrefs.edit().putString(KEY_REGISTRY_JSON, arr.toString()).apply()
    }

    fun loadAllEnabled() {
        if (safeModeDisabled) return
        for (rec in listPlugins()) {
            if (rec.enabled) {
                startPluginInternal(rec)
            }
        }
    }

    fun inspectFile(filePath: String): JSONObject {
        val jsonStr = loaderModule().callAttr("inspect_archive", filePath).toString()
        return JSONObject(jsonStr)
    }

    fun installFromFile(filePath: String, autoEnable: Boolean = true): PluginRecord {
        val metaJson = loaderModule().callAttr("install_plugin", filePath, pluginsDir.absolutePath).toString()
        val meta = JSONObject(metaJson)
        val id = meta.getString("id")
        val rec = PluginRecord(
            id = id,
            name = meta.optString("name", id),
            version = meta.optString("version", "1.0"),
            author = meta.optString("author", ""),
            description = meta.optString("description", ""),
            installDir = meta.optString("install_dir", ""),
            isElyx = meta.optBoolean("is_elyx", true),
            enabled = autoEnable,
            lastError = null,
        )
        plugins[id] = rec
        saveRegistry()
        if (autoEnable) {
            startPluginInternal(rec)
        }
        return rec
    }

    fun setPluginEnabled(pluginId: String, enabled: Boolean): Boolean {
        val rec = plugins[pluginId] ?: return false
        rec.lastError = null
        if (enabled) {
            rec.enabled = true
            val ok = startPluginInternal(rec)
            saveRegistry()
            return ok
        } else {
            rec.enabled = false
            stopPluginInternal(rec)
            saveRegistry()
            return true
        }
    }

    fun uninstallPlugin(pluginId: String) {
        val rec = plugins.remove(pluginId) ?: return
        stopPluginInternal(rec)
        if (rec.installDir.isNotEmpty()) {
            runCatching { File(rec.installDir).deleteRecursively() }
        }
        appContext.getSharedPreferences(PREFS_SETTINGS_PREFIX + pluginId, Context.MODE_PRIVATE)
            .edit().clear().apply()
        saveRegistry()
    }

    private fun startPluginInternal(rec: PluginRecord): Boolean {
        return try {
            val res = loaderModule().callAttr("load_plugin", rec.id, rec.installDir, true)
            val dict = res.asMap()
            dict[PyObject.fromJava("name")]?.let { rec.name = it.toString() }
            dict[PyObject.fromJava("version")]?.let { rec.version = it.toString() }
            dict[PyObject.fromJava("author")]?.let { rec.author = it.toString() }
            dict[PyObject.fromJava("description")]?.let { rec.description = it.toString() }
            rec.lastError = null
            true
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins: failed loading ${rec.id}", t)
            rec.lastError = t.message ?: t.toString()
            rec.enabled = false
            MenuRegistry.unregisterPlugin(rec.id)
            false
        }
    }

    private fun stopPluginInternal(rec: PluginRecord) {
        try {
            loaderModule().callAttr("unload_plugin", rec.id)
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins: error unloading ${rec.id}", t)
        } finally {
            MenuRegistry.unregisterPlugin(rec.id)
        }
    }

    fun recordRuntimeError(pluginId: String, t: Throwable) {
        val rec = plugins[pluginId] ?: return
        // Store last error for diagnostics without killing the Telegram app.
        rec.lastError = rec.lastError ?: (t.message ?: t.toString())
    }

    // Settings persistence (JSON-encoded values in per-plugin SharedPreferences)
    private fun settingsPrefs(pluginId: String): SharedPreferences {
        return appContext.getSharedPreferences(PREFS_SETTINGS_PREFIX + pluginId, Context.MODE_PRIVATE)
    }

    fun getSettingJson(pluginId: String, key: String): String? {
        return settingsPrefs(pluginId).getString(key, null)
    }

    fun setSettingJson(pluginId: String, key: String, valueJson: String) {
        settingsPrefs(pluginId).edit().putString(key, valueJson).apply()
    }

    fun getAllSettingsJson(pluginId: String): String {
        val out = JSONObject()
        for ((k, v) in settingsPrefs(pluginId).all) {
            if (v is String) {
                runCatching { out.put(k, org.json.JSONTokener(v).nextValue()) }
            }
        }
        return out.toString()
    }

    fun clearSettings(pluginId: String) {
        settingsPrefs(pluginId).edit().clear().apply()
    }

    fun getSettingsSchema(pluginId: String): JSONArray {
        val raw = loaderModule().callAttr("get_settings_schema", pluginId).toString()
        return JSONArray(raw)
    }

    fun invokeSettingChange(pluginId: String, index: Int, valueJson: String) {
        loaderModule().callAttr("invoke_setting_change", pluginId, index, valueJson)
    }

    fun invokeTextClick(pluginId: String, index: Int, view: Any?) {
        loaderModule().callAttr("invoke_text_click", pluginId, index, view)
    }

    fun invokeMenuItem(fullItemId: String, contextMap: Map<String, Any?>) {
        loaderModule().callAttr("invoke_menu_item", fullItemId, contextMap)
    }
}
