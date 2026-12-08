package com.finderx.app.python

import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat
import com.finderx.app.console.AnsiConsole
import com.finderx.app.service.ScanService
import kotlinx.coroutines.flow.MutableStateFlow

/**
 * Shared session state between the UI and ScanService. The console and its
 * bridge live here so the session survives Activity recreation while the
 * foreground service keeps Python running.
 */
object FinderSession {

    val console = AnsiConsole()
    val bridge = ConsoleBridge(console)

    init {
        // Console publishes land on the main thread (see AnsiConsole.poster).
        val handler = android.os.Handler(android.os.Looper.getMainLooper())
        console.poster = { r -> handler.post(r) }
    }

    val running = MutableStateFlow(false)

    @Volatile
    var columns: Int = 80

    // Same expiry as the protected Termux build the users already run.
    private val EXPIRY: java.time.LocalDate = java.time.LocalDate.of(2026, 12, 31)

    fun start(context: Context) {
        if (running.value) return
        if (java.time.LocalDate.now().isAfter(EXPIRY)) {
            console.append("\nFinderX has expired (31 Dec 2026). A new version is required.\n")
            return
        }
        val intent = Intent(context, ScanService::class.java)
        ContextCompat.startForegroundService(context, intent)
    }

    fun stop() {
        bridge.sendEof()
    }

    /** Route requested by a launcher shortcut or a share intent ("scan",
     *  "dnstest", "console"). Consumed once by the UI. */
    @Volatile
    var pendingRoute: String? = null

    /** Text shared into FinderX (e.g. an IP picked in another app);
     *  the Scanner adopts it as its targets. Consumed once. */
    @Volatile
    var pendingText: String? = null

    /** Keep the process alive + show progress while a native scan runs. */
    fun startNativeScanWatch(context: Context) {
        val intent = Intent(context, com.finderx.app.service.NativeScanService::class.java)
        ContextCompat.startForegroundService(context, intent)
    }
}
