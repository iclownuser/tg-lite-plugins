# tg-lite-plugins R8 / ProGuard keep rules
# Prevents R8 fullMode from stripping or renaming classes, fields, or methods
# accessed dynamically via Chaquopy reflection or ART method hooks.

-keep class org.tglite.plugins.** { *; }
-keep class com.exteragram.messenger.plugins.** { *; }
-keep class com.chaquo.** { *; }
-keep class de.robv.android.xposed.** { *; }
-keep class org.lsposed.lsplant.** { *; }
-keep class com.aliucord.** { *; }

# Keep Python-callable Java members on core Telegram classes used by .elyx plugins (e.g. Music+)
-keep class org.telegram.messenger.MediaController { *; }
-keep class org.telegram.messenger.MessagesController { *; }
-keep class org.telegram.messenger.MessagesController$SavedMusicList { *; }
-keep class org.telegram.messenger.UserConfig { *; }
-keep class org.telegram.messenger.ApplicationLoader { *; }
-keep class org.telegram.messenger.SharedConfig { *; }
-keep class org.telegram.messenger.FileLoader { *; }
-keep class org.telegram.messenger.MessageObject { *; }
-keep class org.telegram.messenger.AndroidUtilities { *; }
-keep class org.telegram.messenger.ImageLocation { *; }
-keep class org.telegram.messenger.ImageReceiver { *; }
-keep class org.telegram.messenger.ImageReceiver$ImageReceiverDelegate { *; }
-keep class org.telegram.messenger.ChatObject { *; }
-keep class org.telegram.messenger.UserObject { *; }
-keep class org.telegram.messenger.NotificationCenter { *; }
-keep class org.telegram.messenger.NotificationCenter$NotificationCenterDelegate { *; }
-keep class org.telegram.messenger.SendMessagesHelper { *; }
-keep class org.telegram.messenger.AccountInstance { *; }
-keep class org.telegram.messenger.LiteMode { *; }
-keep class org.telegram.messenger.LocaleController { *; }
-keep class org.telegram.messenger.Utilities { *; }
-keep class org.telegram.messenger.Utilities$* { *; }
-keep class org.telegram.messenger.audioinfo.AudioInfo { *; }
-keep class org.telegram.messenger.R$raw { *; }
-keep class org.telegram.tgnet.** { *; }

-keep class org.telegram.ui.LaunchActivity { *; }
-keep class org.telegram.ui.ChatActivity { *; }
-keep class org.telegram.ui.DialogsActivity { *; }
-keep class org.telegram.ui.ProfileActivity { *; }
-keep class org.telegram.ui.ActionBar.AlertDialog$* { *; }
-keep class org.telegram.ui.ActionBar.ActionBarMenuItem { *; }
-keep class org.telegram.ui.ActionBar.BaseFragment { *; }
-keep class org.telegram.ui.ActionBar.BottomSheet { *; }
-keep class org.telegram.ui.ActionBar.Theme { *; }
-keep class org.telegram.ui.Cells.ChatMessageCell { *; }
-keep class org.telegram.ui.Components.AudioPlayerAlert { *; }
-keep class org.telegram.ui.Components.AvatarDrawable { *; }
-keep class org.telegram.ui.Components.BackupImageView { *; }
-keep class org.telegram.ui.Components.Bulletin { *; }
-keep class org.telegram.ui.Components.BulletinFactory { *; }
-keep class org.telegram.ui.Components.PlayPauseDrawable { *; }
-keep class org.telegram.ui.Components.RLottieImageView { *; }
-keep class org.telegram.ui.Components.ShareAlert { *; }
