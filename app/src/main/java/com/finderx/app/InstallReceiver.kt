package com.finderx.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.os.Build

/**
 * Receives PackageInstaller session results for the custom installer.
 * The system confirmation (when Android wants one) is launched from
 * here; success/failure becomes a notification AND a saved result the
 * app shows on next launch - the old system-installer path failed
 * silently, this one always says what happened.
 */
class InstallReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, -1)
        val label = intent.getStringExtra("build_label") ?: ""
        when (status) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION")
                val confirm = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)
                if (confirm != null) {
                    confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    try {
                        context.startActivity(confirm)
                    } catch (e: Exception) {
                        // confirmation could not open; the user can retry
                    }
                }
            }
            PackageInstaller.STATUS_SUCCESS -> {
                saveResult(context, true, "FinderX $label installed.")
                notify(context, "FinderX updated", "FinderX $label installed successfully.")
            }
            else -> {
                val msg = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)
                    ?: "Install failed (status $status)"
                saveResult(context, false, msg)
                notify(context, "Update did not install", msg)
            }
        }
    }

    private fun saveResult(context: Context, ok: Boolean, message: String) {
        context.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE)
            .edit()
            .putString("install_result", (if (ok) "OK" else "FAIL") + "|" + message)
            .putLong("install_result_ts", System.currentTimeMillis())
            .apply()
    }

    private fun notify(context: Context, title: String, text: String) {
        try {
            val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                nm.createNotificationChannel(
                    NotificationChannel("updates", "Updates", NotificationManager.IMPORTANCE_DEFAULT)
                )
            }
            val n = Notification.Builder(context, "updates")
                .setSmallIcon(R.drawable.ic_download)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(Notification.BigTextStyle().bigText(text))
                .setAutoCancel(true)
                .build()
            nm.notify(7001, n)
        } catch (e: Exception) {
            // notifications are best-effort; the saved result still shows
        }
    }
}
