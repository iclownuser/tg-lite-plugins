package org.tglite.plugins

/**
 * Plugin metadata & runtime state exposed to both Kotlin UI and Python plugins
 * (including `com.exteragram.messenger.plugins.PluginsController` compatibility).
 */
class PluginRecord(
    @JvmField val id: String,
    @JvmField var name: String,
    @JvmField var version: String = "1.0",
    @JvmField var author: String = "",
    @JvmField var description: String = "",
    @JvmField var installDir: String = "",
    @JvmField var isElyx: Boolean = true,
    @Volatile @JvmField var enabled: Boolean = false,
    @Volatile @JvmField var lastError: String? = null,
) {
    fun getId(): String = id
    fun getName(): String = name
    fun getVersion(): String = version
    fun getAuthor(): String = author
    fun getDescription(): String = description
    fun isEnabled(): Boolean = enabled && lastError == null
    fun hasError(): Boolean = lastError != null
    fun getError(): Throwable? = lastError?.let { RuntimeException(it) }
}
