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
            Info(
                code = code,
                name = j.optString("versionName"),
                arm64 = j.optString("arm64"),
                arm32 = j.optString("arm32"),
                notes = j.optString("notes"),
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
            val conn = URL(DL_BASE + apkFileName(info)).openConnection() as HttpURLConnection
            conn.connectTimeout = 20000
            conn.readTimeout = 60000
            conn.connect()
            val total = conn.contentLength
            conn.inputStream.use { input ->
                out.outputStream().use { output ->
                    val buf = ByteArray(64 * 1024)
                    var read = 0L
                    var n: Int
                    while (input.read(buf).also { n = it } >= 0) {
                        output.write(buf, 0, n)
                        read += n
                        if (total > 0) onProgress((read * 100 / total).toInt())
                    }
                }
            }
            out
        }

    /** Opens the system installer. Returns false when the user first has
     *  to allow "install unknown apps" for FinderX (settings opened). */
    fun install(ctx: Context, file: File): Boolean {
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
        val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".files", file)
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        ctx.startActivity(intent)
        return true
    }
}
