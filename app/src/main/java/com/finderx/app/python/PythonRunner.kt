package com.finderx.app.python

import android.content.Context
import android.content.pm.PackageManager
import android.content.pm.Signature
import android.os.Build
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import java.security.MessageDigest

/** The release signing certificate this build expects. The engine package
 * is encrypted against this certificate: a decompiled copy re-signed with
 * any other key fails the engine's integrity check and cannot run. */
object SigningInfo {
    const val EXPECTED_SHA256 =
        "8bfd15bd8e95b51980f4980ae0f6a4300825cfcbd732557e739c331102e9ac58"

    fun certSha256(context: Context): String {
        return try {
            val pm = context.packageManager
            val pkg = context.packageName
            val sigs: Array<Signature> = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                val info = pm.getPackageInfo(pkg, PackageManager.GET_SIGNING_CERTIFICATES)
                info.signingInfo?.apkContentsSigners ?: emptyArray()
            } else {
                @Suppress("DEPRECATION")
                pm.getPackageInfo(pkg, PackageManager.GET_SIGNATURES).signatures ?: emptyArray()
            }
            val first = sigs.firstOrNull() ?: return ""
            MessageDigest.getInstance("SHA-256").digest(first.toByteArray())
                .joinToString("") { "%02x".format(it) }
        } catch (e: Exception) {
            ""
        }
    }

    fun isOfficial(context: Context): Boolean =
        certSha256(context).equals(EXPECTED_SHA256, ignoreCase = true)
}

/** Starts Chaquopy (once) and runs the untouched FinderX engine. */
object PythonRunner {

    /** Ensures Chaquopy is started; safe to call from any thread. */
    fun ensurePython(context: Context) {
        if (!Python.isStarted()) {
            Python.start(AndroidPlatform(context.applicationContext))
        }
    }

    /** Copies the bundled engine asset into internal storage; returns its file. */
    fun engineFile(context: Context): File {
        val appCtx = context.applicationContext
        val dir = File(appCtx.filesDir, "finderx")
        dir.mkdirs()
        val script = File(dir, "finderx.py.enc")
        copyAssetIfChanged(appCtx, "finderx.py.enc", script)
        return script
    }

    fun run(context: Context, bridge: ConsoleBridge, columns: Int) {
        val appCtx = context.applicationContext
        ensurePython(appCtx)
        val dir = File(appCtx.filesDir, "finderx")
        val script = engineFile(appCtx)
        val bridgeFile = File(dir, "network_bridge.json")
        val py = Python.getInstance()
        py.getModule("launcher").callAttr(
            "start",
            bridge,
            script.absolutePath,
            bridgeFile.absolutePath,
            columns,
            SigningInfo.certSha256(appCtx),
        )
    }

    fun setColumns(columns: Int) {
        if (!Python.isStarted()) return
        try {
            Python.getInstance().getModule("launcher").callAttr("set_columns", columns)
        } catch (e: Exception) {
            // session not running yet — start() will set it
        }
    }

    private fun copyAssetIfChanged(context: Context, name: String, dest: File) {
        val assetBytes = context.assets.open(name).use { it.readBytes() }
        if (dest.isFile && dest.length() == assetBytes.size.toLong()) {
            val existing = dest.readBytes()
            if (existing.contentHashCode() == assetBytes.contentHashCode()) return
        }
        val tmp = File(dest.parentFile, dest.name + ".tmp")
        tmp.writeBytes(assetBytes)
        tmp.renameTo(dest)
    }
}
