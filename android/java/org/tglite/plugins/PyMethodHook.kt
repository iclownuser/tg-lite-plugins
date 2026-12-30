package org.tglite.plugins

import com.chaquo.python.PyObject
import de.robv.android.xposed.XC_MethodHook
import org.telegram.messenger.FileLog

/**
 * Crash-isolated Xposed hook adapter forwarding ART method callbacks to Python MethodHook
 * or MethodReplacement objects. Any exception inside Python is caught and logged so the
 * Telegram client never crashes from a buggy plugin.
 */
class PyMethodHook(
    private val pluginId: String,
    private val pyHandler: PyObject,
    priority: Int = PRIORITY_DEFAULT,
) : XC_MethodHook(priority) {

    private val hasBefore: Boolean = pyHandler.containsKey("before_hooked_method") || hasAttr(pyHandler, "before_hooked_method")
    private val hasAfter: Boolean = pyHandler.containsKey("after_hooked_method") || hasAttr(pyHandler, "after_hooked_method")
    private val hasReplace: Boolean = pyHandler.containsKey("replace_hooked_method") || hasAttr(pyHandler, "replace_hooked_method")

    @Volatile
    private var active: Boolean = true

    fun disable() {
        active = false
    }

    override fun beforeHookedMethod(param: MethodHookParam) {
        if (!active || !PluginManager.isPluginEnabled(pluginId)) return
        if (hasReplace) {
            try {
                val replaced = pyHandler.callAttr("replace_hooked_method", param)
                param.setResult(replaced?.toJava(Any::class.java))
            } catch (t: Throwable) {
                FileLog.e("TgLitePlugins [$pluginId] replace_hooked_method error on ${param.method}", t)
                PluginManager.recordRuntimeError(pluginId, t)
            }
            return
        }
        if (!hasBefore) return
        try {
            pyHandler.callAttr("before_hooked_method", param)
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins [$pluginId] before_hooked_method error on ${param.method}", t)
            PluginManager.recordRuntimeError(pluginId, t)
        }
    }

    override fun afterHookedMethod(param: MethodHookParam) {
        if (!active || hasReplace || !hasAfter || !PluginManager.isPluginEnabled(pluginId)) return
        try {
            pyHandler.callAttr("after_hooked_method", param)
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins [$pluginId] after_hooked_method error on ${param.method}", t)
            PluginManager.recordRuntimeError(pluginId, t)
        }
    }

    companion object {
        private fun hasAttr(obj: PyObject, name: String): Boolean {
            return try {
                obj.get(name) != null
            } catch (_: Throwable) {
                false
            }
        }
    }
}
