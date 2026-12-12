package com.finderx.app.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.os.Build
import android.os.IBinder
import com.finderx.app.MainActivity
import com.finderx.app.R
import com.finderx.app.net.NetworkBridge
import com.finderx.app.python.NativeApi
import org.json.JSONObject
import java.io.File
import kotlin.concurrent.thread

/**
 * Foreground companion for native scans: keeps the process in the
 * foreground class while a scan runs (so Android doesn't kill it the way
 * Termux gets killed), refreshes the network-bridge JSON, mirrors scan
 * progress into the notification, and posts a "finished" alert.
 */
class NativeScanService : Service() {

    @Volatile
    private var watcher: Thread? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        ensureChannels()
        startForeground(NOTIF_ID, buildProgress("Scan starting…"))
        if (watcher == null) {
            watcher = thread(name = "FinderX-NativeWatch", isDaemon = true) { watchLoop() }
        }
        return START_STICKY
    }

    private fun watchLoop() {
        val bridgeFile = File(filesDir, "finderx/network_bridge.json")
        var sawRunning = false
        var idleTicks = 0
        try {
            while (!Thread.currentThread().isInterrupted) {
                try {
                    NetworkBridge.writeJson(applicationContext, bridgeFile)
                } catch (e: Exception) {
                    // transient; next tick retries
                }
                var running = false
                var text = ""
                try {
                    val raw = NativeApi.call(applicationContext, "scan_poll", 1) // light: counts only
                    val p = JSONObject(raw)
                    running = p.optBoolean("running", false)
                    if (running) {
                        val done = p.optInt("done")
                        val total = p.optInt("total")
                        val hits = p.optInt("hits_count")
                        val pct = if (total > 0) (done * 100 / total) else 0
                        text = "Scanning · $pct% · $done/$total checks · $hits hits"
                    } else if (sawRunning) {
                        val hits = p.optInt("hits_count")
                        val total = p.optInt("total")
                        postFinished("Scan finished — $hits hits / $total checks")
                    }
                } catch (e: Exception) {
                    // Python may be mid-start; treat as still starting
                    running = sawRunning
                }
                if (running) {
                    sawRunning = true
                    idleTicks = 0
                    val nm = getSystemService(NotificationManager::class.java)
                    nm?.notify(NOTIF_ID, buildProgress(text.ifBlank { "Scanning…" }))
                } else {
                    idleTicks++
                    // No scan seen for ~15s (or a finish was just posted):
                    // the watcher's job is done.
                    if (sawRunning || idleTicks >= 5) break
                }
                try {
                    Thread.sleep(3_000)
                } catch (e: InterruptedException) {
                    break
                }
            }
        } finally {
            watcher = null
            stopSelf()
        }
    }

    override fun onDestroy() {
        watcher?.interrupt()
        watcher = null
        super.onDestroy()
    }

    private fun openIntent(): PendingIntent = PendingIntent.getActivity(
        this, 0,
        Intent(this, MainActivity::class.java),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    private fun builder(channel: String): Notification.Builder =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, channel)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }

    private fun buildProgress(text: String): Notification =
        builder(CHANNEL_PROGRESS)
            .setContentTitle("FinderX scan")
            .setContentText(text)
            .setSmallIcon(R.drawable.ic_launcher_foreground)
            .setContentIntent(openIntent())
            .setOngoing(true)
            .build()

    private fun postFinished(text: String) {
        val n = builder(CHANNEL_ALERTS)
            .setContentTitle("FinderX")
            .setContentText(text)
            .setSmallIcon(R.drawable.ic_launcher_foreground)
            .setContentIntent(openIntent())
            .setAutoCancel(true)
            .build()
        getSystemService(NotificationManager::class.java)?.notify(FINISH_ID, n)
    }

    private fun ensureChannels() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = getSystemService(NotificationManager::class.java) ?: return
        nm.createNotificationChannel(
            NotificationChannel(CHANNEL_PROGRESS, "Scan progress", NotificationManager.IMPORTANCE_LOW)
        )
        nm.createNotificationChannel(
            NotificationChannel(CHANNEL_ALERTS, "Scan results", NotificationManager.IMPORTANCE_DEFAULT)
        )
    }

    companion object {
        private const val NOTIF_ID = 41
        private const val FINISH_ID = 42
        private const val CHANNEL_PROGRESS = "finderx_scan_progress"
        private const val CHANNEL_ALERTS = "finderx_scan_alerts"
    }
}
