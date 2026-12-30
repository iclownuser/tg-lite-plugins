package com.exteragram.messenger.plugins.ui

import org.tglite.plugins.PluginManager
import org.tglite.plugins.PluginRecord

/**
 * Clean-room compatibility shim forwarding `PluginSettingsActivity(plugin)` to
 * `org.tglite.plugins.ui.PluginSettingsActivity`.
 */
class PluginSettingsActivity(plugin: Any) :
    org.tglite.plugins.ui.PluginSettingsActivity(resolveRecord(plugin)) {
    companion object {
        private fun resolveRecord(plugin: Any): PluginRecord {
            if (plugin is PluginRecord) return plugin
            val id = plugin.toString()
            return PluginManager.plugins[id] ?: PluginRecord(id = id, name = id)
        }
    }
}
