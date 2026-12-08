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

    val running = MutableStateFlow(false)

    @Volatile
    var columns: Int = 80

    // Same expiry as the protected Termux build the users already run.
    private val EXPIRY: java.time.LocalDate = java.time.LocalDate.of(2026, 12, 31)

    fun start(context: Context) {
        if (running.value) return
        if (java.time.LocalDate.now().isAfter(EXPIRY)) {
            console.append("\nFinderX-এর মেয়াদ শেষ (31 Dec 2026)। নতুন version লাগবে।\n")
            return
        }
        val intent = Intent(context, ScanService::class.java)
        ContextCompat.startForegroundService(context, intent)
    }

    fun stop() {
        bridge.sendEof()
    }
}
