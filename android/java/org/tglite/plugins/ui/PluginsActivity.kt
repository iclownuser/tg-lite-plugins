package org.tglite.plugins.ui

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.view.View
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import org.telegram.messenger.AndroidUtilities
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
import org.telegram.ui.Components.BulletinFactory
import org.telegram.ui.Components.LayoutHelper
import org.tglite.plugins.PluginManager
import org.tglite.plugins.PluginRecord
import java.io.File
import java.io.FileOutputStream

/**
 * Clean native Telegram settings screen to install, enable/disable, configure,
 * inspect errors, and uninstall `.elyx` and `.plugin` plugins.
 */
class PluginsActivity : BaseFragment() {
    private var contentLayout: LinearLayout? = null

    override fun createView(context: Context): View {
        actionBar.setBackButtonImage(R.drawable.ic_ab_back)
        actionBar.setAllowOverlayTitle(true)
        actionBar.setTitle("Plugins")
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
        contentLayout = linear
        fragmentView = root

        rebuildList(context)
        return root
    }

    override fun onResume() {
        super.onResume()
        context?.let { rebuildList(it) }
    }

    private fun rebuildList(context: Context) {
        val list = contentLayout ?: return
        list.removeAllViews()

        val cardBg = Theme.getColor(Theme.key_windowBackgroundWhite)

        // Action section
        val installCell = TextCell(context).apply {
            setBackgroundColor(cardBg)
            setTextAndIcon("Install plugin (.elyx / .plugin)", R.drawable.msg_add, true)
            setOnClickListener { openFilePicker() }
        }
        list.addView(installCell, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))

        val info = TextInfoPrivacyCell(context).apply {
            setText("You can also tap any .elyx or .plugin file inside a Telegram chat to install it directly. Plugins run inside a crash guard so errors won't crash Telegram.")
        }
        list.addView(info, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))

        // Installed plugins section
        val header = HeaderCell(context).apply {
            setBackgroundColor(cardBg)
            setText("Installed Plugins")
        }
        list.addView(header, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))

        val installed = PluginManager.listPlugins()
        if (installed.isEmpty()) {
            val empty = TextCell(context).apply {
                setBackgroundColor(cardBg)
                setText("No plugins installed yet", false)
                isEnabled = false
            }
            list.addView(empty, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
        } else {
            installed.forEachIndexed { idx, rec ->
                val isLast = idx == installed.lastIndex
                val subtitle = buildString {
                    append("v${rec.version}")
                    if (rec.author.isNotEmpty()) append(" • ${rec.author}")
                    if (rec.hasError()) append(" • ERROR")
                }
                val cell = TextCheckCell(context).apply {
                    setBackgroundColor(cardBg)
                    setTextAndValueAndCheck(rec.name, subtitle, rec.isEnabled(), true, !isLast)
                    setOnClickListener {
                        presentFragment(PluginSettingsActivity(rec))
                    }
                    setOnLongClickListener {
                        showPluginActions(rec)
                        true
                    }
                }
                cell.getCheckBox().setOnClickListener {
                    val target = !rec.isEnabled()
                    val ok = PluginManager.setPluginEnabled(rec.id, target)
                    rebuildList(context)
                    if (!ok && rec.hasError()) {
                        BulletinFactory.of(this).createErrorBulletin("Error: ${rec.lastError}").show()
                    }
                }
                list.addView(cell, LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
            }
        }

        list.addView(ShadowSectionCell(context), LayoutHelper.createLinear(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT))
    }

    private fun showPluginActions(rec: PluginRecord) {
        val act = parentActivity ?: return
        val options = arrayListOf("Settings", if (rec.isEnabled()) "Disable" else "Enable")
        if (rec.hasError()) options.add("Show Error")
        options.add("Uninstall")

        AlertDialog.Builder(act)
            .setTitle("${rec.name} (v${rec.version})")
            .setItems(options.toTypedArray()) { _, which ->
                when (options[which]) {
                    "Settings" -> presentFragment(PluginSettingsActivity(rec))
                    "Enable" -> {
                        PluginManager.setPluginEnabled(rec.id, true)
                        context?.let { rebuildList(it) }
                    }
                    "Disable" -> {
                        PluginManager.setPluginEnabled(rec.id, false)
                        context?.let { rebuildList(it) }
                    }
                    "Show Error" -> {
                        AlertDialog.Builder(act)
                            .setTitle("Plugin Error")
                            .setMessage(rec.lastError ?: "Unknown error")
                            .setPositiveButton("OK", null)
                            .show()
                    }
                    "Uninstall" -> {
                        AlertDialog.Builder(act)
                            .setTitle("Uninstall Plugin")
                            .setMessage("Remove \"${rec.name}\" and all its settings?")
                            .setPositiveButton("Uninstall") { _, _ ->
                                PluginManager.uninstallPlugin(rec.id)
                                context?.let { rebuildList(it) }
                            }
                            .setNegativeButton("Cancel", null)
                            .show()
                    }
                }
            }
            .show()
    }

    private fun openFilePicker() {
        val act = parentActivity ?: return
        try {
            val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = "*/*"
            }
            startActivityForResult(intent, REQ_PICK_PLUGIN)
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins: openFilePicker failed", t)
            BulletinFactory.of(this).createErrorBulletin("Cannot open file picker").show()
        }
    }

    override fun onActivityResultFragment(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResultFragment(requestCode, resultCode, data)
        if (requestCode != REQ_PICK_PLUGIN || resultCode != Activity.RESULT_OK) return
        val uri = data?.data ?: return
        val act = parentActivity ?: return
        try {
            val tempFile = File(act.cacheDir, "picked_plugin_${System.currentTimeMillis()}.elyx")
            act.contentResolver.openInputStream(uri)?.use { input ->
                FileOutputStream(tempFile).use { output -> input.copyTo(output) }
            } ?: return
            val rec = PluginManager.installFromFile(tempFile.absolutePath, autoEnable = true)
            tempFile.delete()
            AndroidUtilities.runOnUIThread {
                rebuildList(act)
                if (rec.hasError()) {
                    AlertDialog.Builder(act)
                        .setTitle("Plugin Error (${rec.name})")
                        .setMessage(rec.lastError ?: "Unknown error")
                        .setPositiveButton("OK", null)
                        .show()
                } else {
                    BulletinFactory.of(this).createSuccessBulletin("Installed ${rec.name}").show()
                }
            }
        } catch (t: Throwable) {
            FileLog.e("TgLitePlugins: install from picker failed", t)
            AlertDialog.Builder(act)
                .setTitle("Install Failed")
                .setMessage(t.stackTraceToString().take(2000))
                .setPositiveButton("OK", null)
                .show()
        }
    }

    companion object {
        private const val REQ_PICK_PLUGIN = 94101
    }
}
