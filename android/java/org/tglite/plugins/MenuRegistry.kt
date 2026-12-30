package org.tglite.plugins

import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicInteger

/**
 * Tracks plugin-registered menu items (currently MESSAGE_CONTEXT_MENU) and assigns
 * collision-free option IDs above Telegram's built-in OPTION_* constants.
 */
object MenuRegistry {
    const val OPTION_ID_BASE = 90000

    data class Entry(
        val pluginId: String,
        val fullItemId: String,
        val menuType: String,
        val text: String,
        val icon: String,
        val subtext: String,
        val priority: Int,
        val optionId: Int,
    )

    private val nextOptionId = AtomicInteger(OPTION_ID_BASE)
    private val byFullId = ConcurrentHashMap<String, Entry>()
    private val byOptionId = ConcurrentHashMap<Int, Entry>()

    fun register(
        pluginId: String,
        fullItemId: String,
        menuType: String,
        text: String,
        icon: String,
        subtext: String,
        priority: Int,
    ) {
        val existing = byFullId[fullItemId]
        val optionId = existing?.optionId ?: nextOptionId.getAndIncrement()
        val entry = Entry(pluginId, fullItemId, menuType, text, icon, subtext, priority, optionId)
        byFullId[fullItemId] = entry
        byOptionId[optionId] = entry
    }

    fun unregister(fullItemId: String) {
        val removed = byFullId.remove(fullItemId)
        if (removed != null) {
            byOptionId.remove(removed.optionId)
        }
    }

    fun unregisterPlugin(pluginId: String) {
        val toRemove = byFullId.values.filter { it.pluginId == pluginId }.map { it.fullItemId }
        toRemove.forEach { unregister(it) }
    }

    fun itemsFor(menuType: String): List<Entry> {
        return byFullId.values
            .filter { it.menuType == menuType && PluginManager.isPluginEnabled(it.pluginId) }
            .sortedByDescending { it.priority }
    }

    fun findByOptionId(optionId: Int): Entry? = byOptionId[optionId]
}
