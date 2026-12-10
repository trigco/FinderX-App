package com.finderx.app.console

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle

/** One console cell: a character plus its SGR attributes. */
private data class Cell(
    val ch: Char = ' ',
    val fg: Int = -1,          // -1 = default, 0..255 palette index
    val bg: Int = -1,
    val bold: Boolean = false,
)

/**
 * Minimal ANSI/VT grid that understands what FinderX emits: printable text,
 * CR/LF, cursor movement (A/B/C/D/G/H), erase in line/display (K/J), SGR
 * colors (basic + bright + 256-color) and cursor hide/show. Rows are kept
 * as a scrollback buffer; the live board's cursor-up redraws land back on
 * the rows it printed, exactly like a real terminal.
 */
class AnsiConsole(private val maxRows: Int = 3000) {

    private val rows = mutableStateListOf<MutableList<Cell>>()
    val lines = mutableStateListOf<AnnotatedString>()

    var revision: Long by mutableStateOf(0L)
        private set

    private var cursorRow = 0
    private var cursorCol = 0
    private var curFg = -1
    private var curBg = -1
    private var curBold = false

    // escape-sequence parser state
    private var state = 0 // 0=ground, 1=esc, 2=csi, 3=osc
    private val params = StringBuilder()

    // Incremental rendering: publish() only re-renders rows dirtied since
    // the last publish. A scan writes constantly; re-rendering all 3,000
    // scrollback rows on every write janked and killed the app on
    // low-memory phones.
    private var dirtyFrom = Int.MAX_VALUE
    private var fullRepublish = true

    private fun markDirty(row: Int) {
        if (row < dirtyFrom) dirtyFrom = row
    }

    // Publishes are posted (main thread) and coalesced: the Python writer
    // thread only touches the cell grid; the Compose snapshot list is only
    // ever mutated where Compose reads it. FinderSession sets the poster.
    @Volatile
    var poster: (() -> Unit) -> Unit = { it() }
    private val publishQueued = java.util.concurrent.atomic.AtomicBoolean(false)

    private fun requestPublish() {
        if (publishQueued.compareAndSet(false, true)) {
            poster {
                publishQueued.set(false)
                synchronized(this) { publish() }
            }
        }
    }

    @Synchronized
    fun append(text: String) {
        for (ch in text) feed(ch)
        requestPublish()
    }

    @Synchronized
    fun clear() {
        rows.clear()
        lines.clear()
        cursorRow = 0
        cursorCol = 0
        dirtyFrom = Int.MAX_VALUE
        fullRepublish = true
        revision++
    }

    private fun feed(ch: Char) {
        when (state) {
            1 -> { // ESC seen
                // A second ESC restarts the escape (real-terminal rule).
                // FinderX's gradient helper emits ESC ESC [ when a string
                // it colors contains an escape of its own; treating the
                // second ESC as a two-char sequence leaked "[38;5;51m"
                // as literal text all over the banner and menus.
                if (ch == '\u001B') return
                state = when (ch) {
                    '[' -> { params.clear(); 2 }
                    ']' -> 3
                    '(', ')', '%', '#', 'P', 'X', '^', '_' -> 4 // consume one more char
                    else -> 0 // two-char sequence (e.g. ESC c, ESC 7) — ignored
                }
                return
            }
            2 -> { // CSI
                if (ch == '\u001B') { state = 1; return } // aborted by new escape
                if (ch in '@'..'~') {
                    handleCsi(params.toString(), ch)
                    state = 0
                } else {
                    params.append(ch)
                }
                return
            }
            3 -> { // OSC — ends on BEL or ESC \
                if (ch == '\u001B') { state = 1; return }
                if (ch == '\u0007') state = 0
                return
            }
            4 -> { state = 0; return }
        }
        when (ch) {
            '\u001B' -> state = 1
            '\r' -> cursorCol = 0
            '\n' -> { cursorRow++; cursorCol = 0; ensureRow(cursorRow) }
            '\u0008' -> if (cursorCol > 0) cursorCol--
            '\t' -> cursorCol = (cursorCol / 8 + 1) * 8
            '\u0007' -> Unit
            else -> {
                if (ch >= ' ') putChar(ch)
            }
        }
    }

    private fun ensureRow(r: Int) {
        while (rows.size <= r) {
            rows.add(mutableListOf())
            markDirty(rows.size - 1)
        }
        while (rows.size > maxRows) {
            rows.removeAt(0)
            cursorRow--
            fullRepublish = true // every index shifted
        }
    }

    private fun putChar(ch: Char) {
        ensureRow(cursorRow)
        val row = rows[cursorRow]
        while (row.size <= cursorCol) row.add(Cell())
        row[cursorCol] = Cell(ch, curFg, curBg, curBold)
        cursorCol++
        markDirty(cursorRow)
    }

    private fun handleCsi(paramStr: String, final: Char) {
        val private = paramStr.startsWith("?")
        val nums = paramStr.trimStart('?', '>', '!')
            .split(';')
            .map { it.toIntOrNull() ?: 0 }
        fun p(i: Int, default: Int): Int {
            val v = nums.getOrNull(i) ?: return default
            return if (v == 0) default else v
        }
        when (final) {
            'A' -> cursorRow = maxOf(0, cursorRow - p(0, 1))
            'B' -> { cursorRow += p(0, 1); ensureRow(cursorRow) }
            'C' -> cursorCol += p(0, 1)
            'D' -> cursorCol = maxOf(0, cursorCol - p(0, 1))
            'G', '`' -> cursorCol = maxOf(0, p(0, 1) - 1)
            'H', 'f' -> {
                cursorRow = maxOf(0, p(0, 1) - 1)
                cursorCol = maxOf(0, p(1, 1) - 1)
                ensureRow(cursorRow)
            }
            'd' -> { cursorRow = maxOf(0, p(0, 1) - 1); ensureRow(cursorRow) }
            'K' -> eraseInLine(nums.getOrNull(0) ?: 0)
            'J' -> eraseInDisplay(nums.getOrNull(0) ?: 0)
            'm' -> applySgr(if (paramStr.isEmpty()) listOf(0) else nums)
            's' -> Unit
            'u' -> Unit
            'h', 'l' -> Unit // cursor visibility etc. — not needed for rendering
            else -> if (private) Unit else Unit
        }
    }

    private fun eraseInLine(mode: Int) {
        if (cursorRow !in rows.indices) return
        markDirty(cursorRow)
        val row = rows[cursorRow]
        when (mode) {
            0 -> for (i in cursorCol until row.size) row[i] = Cell()
            1 -> for (i in 0..minOf(cursorCol, row.size - 1)) row[i] = Cell()
            2 -> for (i in row.indices) row[i] = Cell()
        }
    }

    private fun eraseInDisplay(mode: Int) {
        when (mode) {
            2, 3 -> {
                rows.clear()
                cursorRow = 0
                cursorCol = 0
                fullRepublish = true
                ensureRow(0)
            }
            0 -> {
                eraseInLine(0)
                for (r in cursorRow + 1 until rows.size) {
                    val row = rows[r]
                    for (i in row.indices) row[i] = Cell()
                    markDirty(r)
                }
            }
        }
    }

    private fun applySgr(nums: List<Int>) {
        var i = 0
        if (nums.isEmpty()) {
            curFg = -1; curBg = -1; curBold = false
            return
        }
        while (i < nums.size) {
            when (val n = nums[i]) {
                0 -> { curFg = -1; curBg = -1; curBold = false }
                1 -> curBold = true
                22 -> curBold = false
                39 -> curFg = -1
                49 -> curBg = -1
                in 30..37 -> curFg = n - 30
                in 40..47 -> curBg = n - 40
                in 90..97 -> curFg = n - 90 + 8
                in 100..107 -> curBg = n - 100 + 8
                38, 48 -> {
                    val isFg = n == 38
                    val mode = nums.getOrNull(i + 1) ?: 0
                    if (mode == 5 && nums.getOrNull(i + 2) != null) {
                        if (isFg) curFg = nums[i + 2] else curBg = nums[i + 2]
                        i += 2
                    } else if (mode == 2 && nums.getOrNull(i + 4) != null) {
                        val r = nums[i + 2]; val g = nums[i + 3]; val b = nums[i + 4]
                        val idx = rgbTo256(r, g, b)
                        if (isFg) curFg = idx else curBg = idx
                        i += 4
                    }
                }
            }
            i++
        }
    }

    private fun rgbTo256(r: Int, g: Int, b: Int): Int {
        fun q(v: Int) = when {
            v < 48 -> 0
            v < 115 -> 1
            else -> (v - 35) / 40
        }
        return 16 + 36 * q(r) + 6 * q(g) + q(b)
    }

    private fun publish() {
        if (fullRepublish) {
            lines.clear()
            for (row in rows) lines.add(renderRow(row))
            fullRepublish = false
            dirtyFrom = Int.MAX_VALUE
            revision++
            return
        }
        if (dirtyFrom == Int.MAX_VALUE) return
        val from = maxOf(0, dirtyFrom)
        for (i in from..rows.lastIndex) {
            val rendered = renderRow(rows[i])
            if (i < lines.size) lines[i] = rendered else lines.add(rendered)
        }
        while (lines.size > rows.size) lines.removeAt(lines.size - 1)
        dirtyFrom = Int.MAX_VALUE
        revision++
    }

    private fun renderRow(row: List<Cell>): AnnotatedString {
        var end = row.size
        while (end > 0 && row[end - 1].ch == ' ' && row[end - 1].fg == -1 && row[end - 1].bg == -1) end--
        if (end == 0) return AnnotatedString("")
        return buildAnnotatedString {
            var i = 0
            while (i < end) {
                val cell = row[i]
                var j = i + 1
                while (j < end && row[j].fg == cell.fg && row[j].bg == cell.bg && row[j].bold == cell.bold) j++
                val text = buildString { for (k in i until j) append(row[k].ch) }
                withStyle(
                    SpanStyle(
                        color = palette(cell.fg, foreground = true),
                        background = palette(cell.bg, foreground = false),
                        fontWeight = if (cell.bold) FontWeight.Bold else FontWeight.Normal,
                    )
                ) { append(text) }
                i = j
            }
        }
    }

    private fun palette(index: Int, foreground: Boolean): Color {
        if (index < 0) return if (foreground) Color(0xFFE6E6E6) else Color.Transparent
        return xtermColor(index)
    }

    companion object {
        private val BASE16 = listOf(
            0xFF3A3F4B, 0xFFE5534B, 0xFF3FB950, 0xFFD29922,
            0xFF539BF5, 0xFFBC8CFF, 0xFF39C5CF, 0xFFCDD9E5,
            0xFF636E7B, 0xFFF47067, 0xFF57AB5A, 0xFFE3B341,
            0xFF6CB6FF, 0xFFD2A8FF, 0xFF56D4DD, 0xFFFFFFFF,
        ).map { Color(it) }

        private val LEVELS = intArrayOf(0, 95, 135, 175, 215, 255)

        fun xtermColor(index: Int): Color = when {
            index < 16 -> BASE16[index]
            index < 232 -> {
                val n = index - 16
                Color(LEVELS[n / 36], LEVELS[(n / 6) % 6], LEVELS[n % 6])
            }
            else -> {
                // The engine's dim greys (232-245) are near-invisible on
                // the app's tinted console card; lift the ramp floor so
                // muted text stays muted but readable.
                val v = 30 + (index - 232) * 9
                Color(v, v, v)
            }
        }
    }
}
