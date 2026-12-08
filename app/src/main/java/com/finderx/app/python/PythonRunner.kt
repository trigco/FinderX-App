package com.finderx.app.python

import android.content.Context
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File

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
        val script = File(dir, "finderx.py")
        copyAssetIfChanged(appCtx, "finderx.py", script)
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
