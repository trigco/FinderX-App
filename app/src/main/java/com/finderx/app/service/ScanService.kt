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
import com.finderx.app.python.FinderSession
import com.finderx.app.python.PythonRunner
import java.io.File
import kotlin.concurrent.thread

/**
 * Foreground service that hosts the FinderX Python session and keeps the
 * network-bridge JSON fresh. This is what stops Android from killing long
 * scans the way Termux gets killed: the service + its persistent
 * notification keep the process in the foreground class.
 */
class ScanService : Service() {

    @Volatile
    private var bridgeThread: Thread? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (FinderSession.running.value) return START_STICKY
        startForeground(NOTIF_ID, buildNotification())
        FinderSession.running.value = true
        FinderSession.bridge.onSessionEnded = {
            FinderSession.running.value = false
            stopSelf()
        }

        // Keep the ConnectivityManager bridge JSON fresh (engine accepts <=45s).
        val bridgeFile = File(filesDir, "finderx/network_bridge.json")
        bridgeThread = thread(name = "FinderX-NetBridge", isDaemon = true) {
            while (!Thread.currentThread().isInterrupted) {
                try {
                    NetworkBridge.writeJson(applicationContext, bridgeFile)
                } catch (e: Exception) {
                    // network state may be transient; next tick retries
                }
                try {
                    Thread.sleep(15_000)
                } catch (e: InterruptedException) {
                    break
                }
            }
        }

        thread(name = "FinderX-Python") {
            PythonRunner.run(applicationContext, FinderSession.bridge, FinderSession.columns)
        }
        return START_STICKY
    }

    override fun onDestroy() {
        bridgeThread?.interrupt()
        FinderSession.running.value = false
        super.onDestroy()
    }

    private fun buildNotification(): Notification {
        val channelId = "finderx_session"
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                channelId,
                "FinderX session",
                NotificationManager.IMPORTANCE_LOW,
            )
            (getSystemService(NotificationManager::class.java))
                .createNotificationChannel(channel)
        }
        val openIntent = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, channelId)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setContentTitle("FinderX is running")
            .setContentText("Progress is in the Console — scans keep running in the background")
            .setSmallIcon(R.drawable.ic_launcher_foreground)
            .setContentIntent(openIntent)
            .setOngoing(true)
            .build()
    }

    companion object {
        private const val NOTIF_ID = 39
    }
}
