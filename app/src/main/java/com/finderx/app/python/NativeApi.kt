package com.finderx.app.python

import android.content.Context
import com.chaquo.python.Python

/**
 * Thin bridge to native_api.py, which loads the FinderX engine as a module
 * and calls its internals directly (no terminal involved). All calls BLOCK —
 * always invoke from a background dispatcher. Every call returns a JSON
 * string; failures arrive as {"ok": false, "error": ...}, never as crashes.
 */
object NativeApi {

    @Volatile
    private var initialized = false

    fun init(context: Context): String {
        PythonRunner.ensurePython(context)
        val engine = PythonRunner.engineFile(context)
        val out = Python.getInstance().getModule("native_api")
            .callAttr("init", engine.absolutePath, SigningInfo.certSha256(context)).toString()
        initialized = true
        return out
    }

    fun call(context: Context, fn: String, vararg args: Any): String {
        if (!initialized) init(context)
        return try {
            Python.getInstance().getModule("native_api").callAttr(fn, *args).toString()
        } catch (e: Exception) {
            "{\"ok\":false,\"error\":\"bridge: ${e.message?.replace("\"", "'")}\"}"
        }
    }
}
