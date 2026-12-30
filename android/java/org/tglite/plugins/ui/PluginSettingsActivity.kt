package org.tglite.plugins.ui

import android.content.Context
import android.text.InputType
import android.view.View
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import org.json.JSONArray
import org.json.JSONObject
import org.telegram.messenger.FileLog
import org.telegram.messenger.R
import org.telegram.ui.ActionBar.ActionBar
import org.telegram.ui.ActionBar.AlertDialog
import org.telegram.ui.ActionBar.BaseFragment
import org.telegram.ui.ActionBar.Theme
import org.telegram.ui.Cells.HeaderCell
import org.telegram.ui.Cells.ShadowSectionCell
import org.telegram.ui.Cells.TextCell
import org.telegram.ui.Cells.TextCheckCell
import org.telegram.ui.Cells.TextInfoPrivacyCell
import org.telegram.ui.Cells.TextSettingsCell
import org.telegram.ui.Components.LayoutHelper
import org.tglite.plugins.PluginManager
import org.tglite.plugins.PluginRecord
import org.tglite.plugins.TgLitePluginHost

/**
 * Renders any plugin's `create_settings()` items (Header, Switch, Selector, Divider,
 * Text, Input, EditText) using native Telegram cells.
 */
open class PluginSettingsActivity(private val plugin: PluginRecord) : BaseFragment() {
    private var listLayout: LinearLayout? = null
    private val refreshListener: (String) -> Unit = { pid ->
        if (pid == plugin.id) {
            context?.let { rebuild(it) }
        }
    }

    override fun createView(context: Context): View {
        actionBar.setBackButtonImage(R.drawable.ic_ab_back)
        actionBar.setAllowOverlayTitle(true)
        actionBar.setTitle(plugin.name)
        actionBar.setSubtitle("v${plugin.version}")
        actionBar.setActionBarMenuOnItemClick(object : ActionBar.ActionBarMenuOnItemClick() {
            override fun onItemClick(id: Int) {
                if (id == -1) {
                    finishFragment()
                }
            }
        })

        val root = FrameLayout(context).apply {
            setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundGray))
        }
        val scroll = ScrollView(context)
        val linear = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
        }
        scroll.addView(linear, LayoutHelper.createScroll(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT, 0))
        root.addView(scroll, LayoutHelper.createFrame(LayoutHelper.MATCH_PARENT, LayoutHelper.MATCH_PARENT.toFloat()))
        listLayout = linear
        fragmentView = root

        TgLitePluginHost.addSettingsRefreshListener(refreshListener)
        rebuild(context)
        return root
    }

    override fun onFragmentDestroy() {
        TgLitePluginHost.removeSettingsRefreshListener(refreshListener)
        super.onFragmentDestroy()
    }

    private fun readSetting(key: String?, fallback: Any?): Any? {
        if (key.isNullOrEmpty()) return fallback
        val raw = PluginManager.getSettingJson(plugin.id, key) ?: return fallback
        return runCatching { org.json.JSONTokener(raw).nextValue() }.getOrDefault(fallback)
    }

    private fun rebuild(context: Context) {
        val list = listLayout ?: return
        list.removeAllViews()
        val cardBg = Theme.getColor(Theme.key_windowBackgroundWhite)

        if (plugin.hasError()) {
            val errInfo = TextInfoPrivacyCell(context).apply {
                setText("Last error: ${plugin.lastError}")
            }
            list.addView(errInfo, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
        }

        if (!plugin.isEnabled()) {
            val enableCell = TextCheckCell(context).apply {
                setBackgroundColor(cardBg)
                setTextAndCheck("Enable ${plugin.name}", false, false)
                setOnClickListener {
                    PluginManager.setPluginEnabled(plugin.id, true)
                    rebuild(context)
                }
            }
            list.addView(enableCell, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
            list.addView(ShadowSectionCell(context), LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
            return
        }

        val schema = try {
            PluginManager.getSettingsSchema(plugin.id)
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins: create_settings failed for ${plugin.id}", t)
            JSONArray()
        }

        for (i in 0 until schema.length()) {
            val item = schema.getJSONObject(i)
            val idx = item.getInt("index")
            val type = item.optString("type", "text")
            val key = if (item.isNull("key")) null else item.optString("key")
            val text = item.optString("text", "")
            val subtext = if (item.isNull("subtext")) null else item.optString("subtext")

            when (type) {
                "header" -> {
                    val cell = HeaderCell(context).apply {
                        setBackgroundColor(cardBg)
                        setText(text)
                    }
                    list.addView(cell, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
                }
                "divider" -> {
                    if (text.isNotEmpty()) {
                        val cell = TextInfoPrivacyCell(context).apply { setText(text) }
                        list.addView(cell, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
                    } else {
                        list.addView(ShadowSectionCell(context), LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
                    }
                }
                "switch" -> {
                    val defVal = item.optBoolean("default", false)
                    val curVal = (readSetting(key, defVal) as? Boolean) ?: defVal
                    val cell = TextCheckCell(context).apply {
                        setBackgroundColor(cardBg)
                        if (!subtext.isNullOrEmpty()) {
                            setTextAndValueAndCheck(text, subtext, curVal, true, true)
                        } else {
                            setTextAndCheck(text, curVal, true)
                        }
                        setOnClickListener {
                            val next = !isChecked
                            setChecked(next)
                            PluginManager.invokeSettingChange(plugin.id, idx, next.toString())
                        }
                    }
                    list.addView(cell, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
                }
                "selector" -> {
                    val choicesArr = item.optJSONArray("items") ?: JSONArray()
                    val choices = Array(choicesArr.length()) { choicesArr.optString(it) }
                    val defIdx = item.optInt("default", 0)
                    val curIdx = ((readSetting(key, defIdx) as? Number)?.toInt() ?: defIdx)
                        .coerceIn(0, (choices.size - 1).coerceAtLeast(0))
                    val curLabel = choices.getOrNull(curIdx) ?: ""
                    val cell = TextSettingsCell(context).apply {
                        setBackgroundColor(cardBg)
                        setTextAndValue(text, curLabel, true)
                        setOnClickListener {
                            val act = parentActivity ?: return@setOnClickListener
                            AlertDialog.Builder(act)
                                .setTitle(text)
                                .setItems(choices) { _, selected ->
                                    setTextAndValue(text, choices[selected], true)
                                    PluginManager.invokeSettingChange(plugin.id, idx, selected.toString())
                                }
                                .show()
                        }
                    }
                    list.addView(cell, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
                }
                "input", "edit_text" -> {
                    val defStr = item.optString("default", "")
                    val curStr = readSetting(key, defStr)?.toString() ?: defStr
                    val cell = TextSettingsCell(context).apply {
                        setBackgroundColor(cardBg)
                        setTextAndValue(text, curStr, true)
                        setOnClickListener {
                            val act = parentActivity ?: return@setOnClickListener
                            val input = EditText(act).apply {
                                setText(curStr)
                                if (item.optBoolean("multiline", false)) {
                                    inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE
                                }
                            }
                            AlertDialog.Builder(act)
                                .setTitle(text)
                                .setView(input)
                                .setPositiveButton("Save") { _, _ ->
                                    val value = input.text.toString()
                                    setTextAndValue(text, value, true)
                                    PluginManager.invokeSettingChange(plugin.id, idx, JSONObject.quote(value))
                                }
                                .setNegativeButton("Cancel", null)
                                .show()
                        }
                    }
                    list.addView(cell, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
                }
                else -> {
                    val cell = TextCell(context).apply {
                        setBackgroundColor(cardBg)
                        setText(text, true)
                        if (item.optBoolean("red", false)) {
                            setColors(Theme.key_text_RedRegular, Theme.key_text_RedRegular)
                        } else if (item.optBoolean("accent", false)) {
                            setColors(Theme.key_windowBackgroundWhiteBlueText4, Theme.key_windowBackgroundWhiteBlueText4)
                        }
                        if (item.optBoolean("has_click", false)) {
                            setOnClickListener { v ->
                                PluginManager.invokeTextClick(plugin.id, idx, v)
                            }
                        }
                    }
                    list.addView(cell, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
                }
            }
        }

        list.addView(ShadowSectionCell(context), LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
    }
}
