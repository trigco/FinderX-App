package com.finderx.app.python

import com.finderx.app.console.AnsiConsole
import java.util.concurrent.LinkedBlockingQueue

/**
 * The object Python talks to (see launcher.py). stdout writes land here and
 * are fed into the ANSI console; input() blocks on the queue until the user
 * sends a line from the UI.
 */
class ConsoleBridge(val console: AnsiConsole) {

    private val inputQueue = LinkedBlockingQueue<String>()

    @Volatile
    var onSessionEnded: (() -> Unit)? = null

    /** Called from the Python thread. */
    fun write(text: String) {
        console.append(text)
    }

    /** Called from the Python thread; blocks until the UI sends a line.
     *  Returns null on stop/EOF, which Python sees as an empty read. */
    fun readLine(): String? {
        return try {
            val line = inputQueue.take()
            if (line == POISON) null else line
        } catch (e: InterruptedException) {
            null
        }
    }

    fun sendInput(line: String) {
        inputQueue.offer(line + "\n")
    }

    /** Unblocks a waiting readLine() with EOF. */
    fun sendEof() {
        inputQueue.offer(POISON)
    }

    fun sessionEnded() {
        onSessionEnded?.invoke()
    }

    companion object {
        // A marker line the user can never type: readLine() maps it to EOF.
        private const val POISON = "\u0000FINDERX_EOF\u0000"
    }
}
