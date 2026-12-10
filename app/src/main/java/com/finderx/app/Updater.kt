package com.finderx.app

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject

/** In-app updater: each CI build publishes a GitHub Release holding both
 *  APKs plus latest.json. The app compares versionCode, downloads the
 *  APK for its ABI and hands it to the system installer. Because every
 *  build is signed with the same keystore, updates install in place. */
object Updater {
    data class Info(
        val code: Int,
        val name: String,
        val arm64: String,
        val arm32: String,
        val notes: String,
    )

    private const val JSON_URL =
        "https://github.com/trigco/FinderX-App/releases/latest/download/latest.json"
    private const val DL_BASE =
        "https://github.com/trigco/FinderX-App/releases/latest/download/"
    // Human release notes live in the repo as a plain file, so every
    // build can say what it changes without touching the workflow -
    // latest.json's own notes field is a fixed generic string.
    private const val NOTES_URL =
        "https://raw.githubusercontent.com/trigco/FinderX-App/main/release-notes.txt"

    fun currentCode(ctx: Context): Int = try {
        val pi = ctx.packageManager.getPackageInfo(ctx.packageName, 0)
        if (Build.VERSION.SDK_INT >= 28) {
            pi.longVersionCode.toInt()
        } else {
            @Suppress("DEPRECATION")
            pi.versionCode
        }
    } catch (e: Exception) {
        0
    }

    suspend fun check(ctx: Context): Info? = withContext(Dispatchers.IO) {
        val conn = URL(JSON_URL).openConnection() as HttpURLConnection
        conn.connectTimeout = 15000
        conn.readTimeout = 15000
        val text = conn.inputStream.bufferedReader().use { it.readText() }
        val j = JSONObject(text)
        val code = j.optInt("versionCode")
        if (code > currentCode(ctx)) {
            var notes = j.optString("notes")
            try {
                val nc = URL(NOTES_URL).openConnection() as HttpURLConnection
                nc.connectTimeout = 8000
                nc.readTimeout = 8000
                val fetched = nc.inputStream.bufferedReader().use { it.readText() }.trim()
                if (fetched.isNotBlank()) notes = fetched
            } catch (e: Exception) {
                // keep latest.json's notes when the file cannot be read
            }
            Info(
                code = code,
                name = j.optString("versionName"),
                arm64 = j.optString("arm64"),
                arm32 = j.optString("arm32"),
                notes = notes,
            )
        } else {
            null
        }
    }

    fun apkFileName(info: Info): String {
        val abi = Build.SUPPORTED_ABIS.firstOrNull() ?: ""
        return if (abi.contains("arm64")) info.arm64 else info.arm32
    }

    suspend fun download(ctx: Context, info: Info, onProgress: (Int) -> Unit): File =
        withContext(Dispatchers.IO) {
            val dir = File(ctx.filesDir, "finderx/updates").apply { mkdirs() }
            val out = File(dir, apkFileName(info))
            // Reuse a completed download of this exact build: a failed
            // or cancelled install must not cost another full download.
            // The cached file counts only if it parses as an APK whose
            // versionCode is the build we want.
            if (out.exists() && out.length() > 0) {
                val parsed = try {
                    @Suppress("DEPRECATION")
                    ctx.packageManager.getPackageArchiveInfo(out.absolutePath, 0)
                } catch (e: Exception) {
                    null
                }
                val pcode = parsed?.let {
                    if (Build.VERSION.SDK_INT >= 28) it.longVersionCode.toInt()
                    else {
                        @Suppress("DEPRECATION")
                        it.versionCode
                    }
                }
                if (pcode == info.code) {
                    onProgress(100)
                    return@withContext out
                }
                out.delete()
            }
            // Resume an interrupted download instead of restarting it:
            // bytes already on disk are kept in a .part file and the
            // request continues with a Range header when the server
            // honours it (GitHub's release storage does).
            val part = File(dir, apkFileName(info) + ".part")
            var have = if (part.exists()) part.length() else 0L
            val conn = URL(DL_BASE + apkFileName(info)).openConnection() as HttpURLConnection
            conn.connectTimeout = 20000
            conn.readTimeout = 60000
            if (have > 0) conn.setRequestProperty("Range", "bytes=$have-")
            conn.connect()
            if (have > 0 && conn.responseCode != 206) {
                // Server ignored the range: start over cleanly.
                have = 0
                part.delete()
            }
            val total = if (have > 0) have + conn.contentLength else conn.contentLength.toLong()
            conn.inputStream.use { input ->
                java.io.FileOutputStream(part, have > 0).use { output ->
                    val buf = ByteArray(64 * 1024)
                    var read = have
                    var n: Int
                    while (input.read(buf).also { n = it } >= 0) {
                        output.write(buf, 0, n)
                        read += n
                        if (total > 0) onProgress((read * 100 / total).toInt())
                    }
                }
            }
            if (out.exists()) out.delete()
            part.renameTo(out)
            // Keep the updates folder lean: only this build stays.
            dir.listFiles()?.forEach { f ->
                if (f != out && f != part) f.delete()
            }
            out
        }

    // ---------------------------------------------------------------
    // Installer choice (Settings): "custom" drives the install through
    // a PackageInstaller session inside the app (own progress, results
    // and failure reasons come back to us); "system" hands the APK to
    // the phone's installer UI like before. Custom is the default.
    // ---------------------------------------------------------------
    fun installerMode(ctx: Context): String =
        ctx.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE)
            .getString("installer_mode", "custom") ?: "custom"

    fun setInstallerMode(ctx: Context, mode: String) {
        ctx.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE)
            .edit().putString("installer_mode", mode).apply()
    }

    /** Installs the downloaded APK with the chosen installer. Returns
     *  false when the user first has to allow "install unknown apps"
     *  for FinderX (settings opened). */
    fun install(ctx: Context, file: File, buildLabel: String = ""): Boolean {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
            !ctx.packageManager.canRequestPackageInstalls()
        ) {
            val intent = Intent(
                Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + ctx.packageName),
            )
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            ctx.startActivity(intent)
            return false
        }
        if (installerMode(ctx) == "system") return installLegacy(ctx, file)
        return try {
            installSession(ctx, file, buildLabel)
        } catch (e: Exception) {
            // Custom mode stays in our world: if the session cannot
            // even start, record the reason for the Settings card
            // instead of silently throwing the user into the system
            // "Open with" chooser like the legacy path does.
            try {
                ctx.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE)
                    .edit()
                    .putString(
                        "install_result",
                        "FAIL|Custom installer could not start: " +
                            (e.message ?: e.javaClass.simpleName),
                    )
                    .putLong("install_result_ts", System.currentTimeMillis())
                    .apply()
            } catch (ignored: Exception) {
            }
            true
        }
    }

    private fun installSession(ctx: Context, file: File, buildLabel: String): Boolean {
        val installer = ctx.packageManager.packageInstaller
        val params = android.content.pm.PackageInstaller.SessionParams(
            android.content.pm.PackageInstaller.SessionParams.MODE_FULL_INSTALL,
        )
        params.setAppPackageName(ctx.packageName)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            // Self-update: lets Android skip the extra confirmation on
            // versions that allow it; older versions still confirm.
            params.setRequireUserAction(
                android.content.pm.PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED,
            )
        }
        val sessionId = installer.createSession(params)
        val session = installer.openSession(sessionId)
        try {
            session.openWrite("finderx.apk", 0, file.length()).use { out ->
                file.inputStream().use { it.copyTo(out) }
                session.fsync(out)
            }
            val intent = Intent(ctx, InstallReceiver::class.java).apply {
                action = "com.finderx.app.INSTALL_STATUS"
                putExtra("build_label", buildLabel)
            }
            val flags = android.app.PendingIntent.FLAG_UPDATE_CURRENT or
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    android.app.PendingIntent.FLAG_MUTABLE
                } else {
                    0
                }
            val pending = android.app.PendingIntent.getBroadcast(ctx, sessionId, intent, flags)
            session.commit(pending.intentSender)
        } finally {
            session.close()
        }
        return true
    }

    private fun installLegacy(ctx: Context, file: File): Boolean {
        val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".files", file)
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        ctx.startActivity(intent)
        return true
    }
}
