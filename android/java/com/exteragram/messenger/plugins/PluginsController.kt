package com.exteragram.messenger.plugins

import org.tglite.plugins.PluginManager
import org.tglite.plugins.PluginRecord
import java.util.concurrent.ConcurrentHashMap

/**
 * Clean-room compatibility shim exposing `PluginsController.getInstance().plugins`
 * for plugins (such as Music+) that open their own settings screen programmatically.
 */
class PluginsController private constructor() {
    @JvmField
    val plugins: ConcurrentHashMap<String, PluginRecord> = PluginManager.plugins

    companion object {
        private val INSTANCE = PluginsController()

        @JvmStatic
        fun getInstance(): PluginsController = INSTANCE
    }
}
