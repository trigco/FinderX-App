package com.finderx.app

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.FileProvider
import java.io.File
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.finderx.app.python.NativeApi
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

private val NxGreen = Color(0xFF22C55E)
private val NxSurface = Color(0xFF121218)
private val NxSurfaceHi = Color(0xFF1B1B23)
private val NxBorder = Color(0xFF26262F)
private val NxGreenSoft = Color(0xFF14301D)
private val NxAmber = Color(0xFFF5A623)
private val NxBlue = Color(0xFF58A6FF)
private val NxMuted = Color(0xFF9BA3AF)
private val NxRed = Color(0xFFF47067)

// ------------------------------------------------------------------ tools

data class ToolDef(val id: String, val title: String, val sub: String, val native: Boolean, val icon: Int)

val ALL_TOOLS = listOf(
    ToolDef("scan", "Network Scanner", "IP · CIDR · range · wildcard · domain", true, R.drawable.ic_tool_scan),
    ToolDef("import", "Import & Scan File", "TXT / JSON / CSV / XLSX targets", true, R.drawable.ic_tool_import),
    ToolDef("scan", "Wildcard Range Scan", "e.g. 104.42.1xx.2xx", true, R.drawable.ic_tool_wildcard),
    ToolDef("providercidr", "Provider CIDR Ranges", "Scan a provider's official ranges", true, R.drawable.ic_tool_provider),
    ToolDef("response", "Response Analyzer Pro", "One-shot HTTP/HTTPS check", true, R.drawable.ic_tool_response),
    ToolDef("cdn", "CDN / Content Delivery", "Find the CDN behind a site", true, R.drawable.ic_tool_cdn),
    ToolDef("reverse", "Reverse IP / Domain Lookup", "Co-hosted domains on an IP", true, R.drawable.ic_tool_reverse),
    ToolDef("ports", "Port Scanner", "TCP / UDP port checks", true, R.drawable.ic_tool_ports),
    ToolDef("dnslookup", "DNS Lookup Pro", "All record types + DNSSEC", true, R.drawable.ic_tool_dns),
    ToolDef("whois", "WHOIS Pro", "RDAP · ASN · geo · PTR", true, R.drawable.ic_tool_whois),
    ToolDef("subdomains", "Subdomain Finder", "Passive sources + brute force", true, R.drawable.ic_tool_subdomains),
    ToolDef("dosu", "Dosu — Deep Keyword Finder", "Hosts matching a keyword", true, R.drawable.ic_tool_dosu),
    ToolDef("sync", "Sync Provider CIDRs", "Refresh built-in provider ranges", true, R.drawable.ic_tool_sync),
    ToolDef("providers", "Provider CIDR Database", "External provider intelligence", true, R.drawable.ic_tool_provider),
    ToolDef("history", "Scan History", "Everything you ran, newest first", true, R.drawable.ic_tool_history),
    ToolDef("appsettings", "Settings", "App + engine settings", true, R.drawable.ic_nav_settings),
    ToolDef("dnstest", "DNS Resolver Pro", "UDP / DoH / DoT resolver tests", true, R.drawable.ic_tool_dnstest),
    ToolDef("saved", "Saved Scans", "Resume checkpoints", true, R.drawable.ic_tool_saved),
    ToolDef("rules", "Custom CDN / Provider Rules", "Your own detection rules", true, R.drawable.ic_tool_rules),
    ToolDef("providers", "External Provider DB", "Lookup + provider list", true, R.drawable.ic_tool_provider),
)

/** Leading tool icon in a tonal tile — the visual anchor of every row. */
@Composable
fun ToolIcon(icon: Int, size: Int = 42) {
    Box(
        Modifier
            .size(size.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(NxSurfaceHi),
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            painterResource(icon),
            contentDescription = null,
            tint = NxGreen,
            modifier = Modifier.size((size * 0.55f).dp),
        )
    }
}

@Composable
fun ToolsScreen(onOpen: (ToolDef) -> Unit) {
    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            Text("Tools", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Text(
                "Native screens call the same FinderX engine directly — no terminal.",
                color = NxMuted, fontSize = 13.sp,
            )
            Spacer(Modifier.height(4.dp))
        }
        items(ALL_TOOLS) { tool ->
            Card(
                colors = CardDefaults.cardColors(containerColor = NxSurface),
                shape = RoundedCornerShape(18.dp),
                border = BorderStroke(1.dp, NxBorder),
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onOpen(tool) },
            ) {
                Row(
                    Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 14.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    ToolIcon(tool.icon)
                    Column(Modifier.weight(1f)) {
                        Text(tool.title, fontWeight = FontWeight.Medium)
                        Text(tool.sub, color = NxMuted, fontSize = 12.sp)
                    }
                    Box(
                        Modifier
                            .clip(RoundedCornerShape(50))
                            .background(if (tool.native) NxGreenSoft else NxSurfaceHi)
                            .padding(horizontal = 8.dp, vertical = 3.dp)
                    ) {
                        Text(
                            if (tool.native) "NATIVE" else "CONSOLE",
                            color = if (tool.native) NxGreen else NxMuted,
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Bold,
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun NativeToolScreen(
    tool: ToolDef,
    onBack: () -> Unit,
    onOpenConsole: () -> Unit,
    onOpenTool: (ToolDef) -> Unit = {},
) {
    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            TextButton(onClick = onBack) { Text("‹ Tools", color = NxGreen) }
            ToolIcon(tool.icon, size = 34)
            Text(tool.title, fontWeight = FontWeight.Bold, fontSize = 17.sp)
        }
        val openScanner = { onOpenTool(ALL_TOOLS.first { it.id == "scan" }) }
        when (tool.id) {
            "scan" -> ScanNative()
            "import" -> ImportNative(onStarted = openScanner)
            "providercidr" -> ProviderCidrNative(onStarted = openScanner)
            "cdn" -> CdnNative()
            "reverse" -> ReverseNative()
            "ports" -> PortScanNative()
            "subdomains" -> HostListNative(
                title = "Subdomain Finder", hint = "Domain, e.g. example.com",
                button = "Find subdomains", apiFn = "subdomains", resultKey = "hosts",
            )
            "dosu" -> HostListNative(
                title = "Dosu — Deep Keyword Finder", hint = "Keyword, e.g. robi",
                button = "Search", apiFn = "dosu", resultKey = "hosts",
            )
            "dnstest" -> DnsTestNative()
            "dnslookup" -> DnsLookupNative()
            "whois" -> WhoisNative()
            "response" -> ResponseNative()
            "providers" -> ProvidersNative()
            "history" -> HistoryNative()
            "saved" -> SavedNative(onResume = openScanner)
            "rules" -> RulesNative()
            "appsettings" -> EngineSettingsNative()
            "sync" -> SyncNative()
            else -> PlaceholderNative(onOpenConsole)
        }
    }
}

@Composable
private fun PlaceholderNative(onOpenConsole: () -> Unit) {
    Column(
        Modifier
            .fillMaxSize()
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            "This tool's native screen lands in the next build round. The full tool works in the Console today — nothing is missing.",
            color = NxMuted, fontSize = 14.sp,
        )
        Spacer(Modifier.height(16.dp))
        Button(
            onClick = onOpenConsole,
            colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
            shape = RoundedCornerShape(14.dp),
        ) { Text("Open in Console", fontWeight = FontWeight.Bold) }
    }
}

// ------------------------------------------------------------------ shared

@Composable
private fun FxCard(content: @Composable ColumnScope.() -> Unit) {
    Card(
        colors = CardDefaults.cardColors(containerColor = NxSurface),
        shape = RoundedCornerShape(20.dp),
        border = BorderStroke(1.dp, NxBorder),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            content()
        }
    }
}

/** HTTP status / state as a small colored pill. */
@Composable
fun CodeChip(code: String) {
    val n = code.toIntOrNull()
    val (bg, fg) = when {
        n != null && n in 200..299 -> NxGreenSoft to NxGreen
        n != null && n in 300..399 -> Color(0xFF3A2C10) to NxAmber
        n != null && n >= 400 -> Color(0xFF3A1712) to NxRed
        code.contains("DNS") || code.contains("PTR") -> Color(0xFF12283D) to NxBlue
        else -> NxSurfaceHi to Color(0xFFE6E6E6)
    }
    Box(
        Modifier
            .clip(RoundedCornerShape(50))
            .background(bg)
            .padding(horizontal = 10.dp, vertical = 4.dp)
    ) {
        Text(code, color = fg, fontWeight = FontWeight.Bold, fontSize = 12.sp)
    }
}

@Composable
private fun Kv(label: String, value: String, copyable: Boolean = false) {
    val clipboard = LocalClipboardManager.current
    val ctx = LocalContext.current
    Row(Modifier.fillMaxWidth()) {
        Text(label, color = NxMuted, fontSize = 13.sp, modifier = Modifier.weight(0.35f))
        Text(
            value,
            fontSize = 13.sp,
            fontFamily = FontFamily.Monospace,
            modifier = Modifier
                .weight(0.65f)
                .then(
                    if (copyable) Modifier.clickable {
                        clipboard.setText(AnnotatedString(value))
                        toastCopied(ctx)
                    } else Modifier
                ),
        )
    }
}

@Composable
private fun ErrorCard(error: String?) {
    if (error != null) {
        Card(
            colors = CardDefaults.cardColors(containerColor = Color(0xFF2A1215)),
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(error, color = NxRed, fontSize = 13.sp, modifier = Modifier.padding(12.dp))
        }
    }
}

@Composable
private fun BusyRow(busy: Boolean, label: String = "Working", onCancel: (() -> Unit)? = null) {
    if (busy) {
        var seconds by remember { mutableStateOf(0) }
        LaunchedEffect(busy) {
            seconds = 0
            while (true) {
                delay(1000)
                seconds++
            }
        }
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            LinearProgressIndicator(
                color = NxGreen,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(3.dp),
            )
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("$label… ${seconds}s", color = NxMuted, fontSize = 12.sp, modifier = Modifier.weight(1f))
                if (onCancel != null) {
                    TextButton(onClick = onCancel) { Text("Cancel", color = NxRed, fontSize = 12.sp) }
                }
            }
        }
    }
}

/** Writes a text file into the app's export folder and opens the share sheet. */
private fun shareTextFile(ctx: Context, name: String, text: String) {
    try {
        val dir = File(ctx.filesDir, "finderx/exports").apply { mkdirs() }
        val file = File(dir, name)
        file.writeText(text)
        val uri = androidx.core.content.FileProvider.getUriForFile(
            ctx, ctx.packageName + ".files", file)
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_STREAM, uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        ctx.startActivity(
            Intent.createChooser(intent, name).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (e: Exception) {
        android.widget.Toast.makeText(ctx, "Export failed: ${e.message}",
            android.widget.Toast.LENGTH_SHORT).show()
    }
}

private fun toastCopied(ctx: Context) {
    android.widget.Toast.makeText(ctx, "Copied", android.widget.Toast.LENGTH_SHORT).show()
}

/** Runs a blocking NativeApi call off the UI thread; result or error comes back as state. */
private class ApiRunner(
    private val call: (String, Array<out Any>) -> String,
) {
    fun run(fn: String, vararg args: Any): JSONObject =
        runCatching { JSONObject(call(fn, args)) }
            .getOrElse { JSONObject().put("ok", false).put("error", it.message ?: "bridge error") }
}

@Composable
private fun rememberApi(): (suspend (String, Array<out Any>) -> JSONObject) {
    val ctx = LocalContext.current.applicationContext
    return remember {
        { fn, args ->
            withContext(Dispatchers.IO) {
                ApiRunner { f, a -> NativeApi.call(ctx, f, *a) }.run(fn, *args)
            }
        }
    }
}

// ------------------------------------------------------------------ scanner

private val PROTOCOLS = listOf("http", "https", "ws", "wss", "udp", "ping", "dns", "doh", "dot")

@Composable
private fun ScanNative() {
    val api = rememberApi()
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    var targets by remember {
        mutableStateOf(
            com.finderx.app.python.FinderSession.pendingText.also {
                com.finderx.app.python.FinderSession.pendingText = null
            } ?: ""
        )
    }
    var selected by remember { mutableStateOf(setOf("http", "https")) }
    var threads by remember { mutableStateOf(50f) }
    var running by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var done by remember { mutableStateOf(0) }
    var total by remember { mutableStateOf(0) }
    var hitsCount by remember { mutableStateOf(0) }
    var errors by remember { mutableStateOf(0) }
    var elapsed by remember { mutableStateOf(0.0) }
    var hits by remember { mutableStateOf<List<JSONObject>>(emptyList()) }

    LaunchedEffect(running) {
        if (!running) return@LaunchedEffect
        while (true) {
            val p = api("scan_poll", emptyArray())
            done = p.optInt("done"); total = p.optInt("total")
            hitsCount = p.optInt("hits_count"); errors = p.optInt("errors")
            elapsed = p.optDouble("elapsed", 0.0)
            val arr = p.optJSONArray("hits")
            if (arr != null) hits = (0 until arr.length()).map { arr.getJSONObject(it) }.reversed()
            if (!p.optBoolean("running")) {
                running = false
                break
            }
            delay(700)
        }
    }
    LaunchedEffect(Unit) {
        val p = api("scan_poll", emptyArray())
        if (p.optBoolean("running")) {
            total = p.optInt("total")
            running = true
        }
    }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                OutlinedTextField(
                    value = targets,
                    onValueChange = { targets = it },
                    label = { Text("Targets") },
                    placeholder = { Text("IP, CIDR, range, wildcard, domain — one per line", fontSize = 12.sp) },
                    minLines = 3,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    TextButton(onClick = {
                        clipboard.getText()?.text?.takeIf { it.isNotBlank() }?.let { pasted ->
                            targets = if (targets.isBlank()) pasted else targets.trimEnd() + "\n" + pasted
                        }
                    }) { Text("Paste", fontSize = 12.sp) }
                    TextButton(onClick = { targets = "" }) { Text("Clear", fontSize = 12.sp) }
                }
                Text("Protocols", color = NxMuted, fontSize = 12.sp)
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    PROTOCOLS.take(5).forEach { p ->
                        FilterChip(
                            selected = p in selected,
                            onClick = { selected = if (p in selected) selected - p else selected + p },
                            label = { Text(p.uppercase(), fontSize = 12.sp) },
                        )
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    PROTOCOLS.drop(5).forEach { p ->
                        FilterChip(
                            selected = p in selected,
                            onClick = { selected = if (p in selected) selected - p else selected + p },
                            label = { Text(p.uppercase(), fontSize = 12.sp) },
                        )
                    }
                }
                Text("Threads — ${threads.toInt()}", color = NxMuted, fontSize = 12.sp)
                Slider(value = threads, onValueChange = { threads = it }, valueRange = 10f..200f)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            error = null
                            scope.launch {
                                val params = JSONObject()
                                    .put("targets", targets)
                                    .put("protocols", JSONArray(selected.toList()))
                                    .put("threads", threads.toInt())
                                val res = api("scan_start", arrayOf(params.toString()))
                                if (res.optBoolean("ok")) {
                                    total = res.optInt("total")
                                    done = 0; hitsCount = 0; errors = 0; hits = emptyList()
                                    running = true
                                    com.finderx.app.python.FinderSession.startNativeScanWatch(ctx)
                                } else {
                                    error = res.optString("error", "could not start")
                                }
                            }
                        },
                        enabled = !running && targets.isNotBlank() && selected.isNotEmpty(),
                        colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                        shape = RoundedCornerShape(12.dp),
                    ) { Text("Start scan", fontWeight = FontWeight.Bold) }
                    if (running) {
                        OutlinedButton(onClick = { scope.launch { api("scan_stop", emptyArray()) } }) {
                            Text("Stop")
                        }
                    }
                    if (hits.isNotEmpty()) {
                        OutlinedButton(onClick = {
                            val text = hits.joinToString("\n") { h ->
                                "%s %s %s %s".format(
                                    h.optString("host"), h.optString("scheme"),
                                    h.optString("code"),
                                    h.optString("provider").ifBlank { h.optString("cdn") },
                                )
                            }
                            val intent = Intent(Intent.ACTION_SEND).apply {
                                type = "text/plain"
                                putExtra(Intent.EXTRA_TEXT, text)
                            }
                            ctx.startActivity(Intent.createChooser(intent, "Scan results").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                        }) { Text("Share hits") }
                    }
                }
                if (hits.isNotEmpty()) {
                    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        TextButton(onClick = {
                            val text = hits.joinToString("\n") { h ->
                                "%s://%s:%s %s %s".format(
                                    h.optString("scheme"), h.optString("host"), h.optString("port"),
                                    h.optString("code"),
                                    h.optString("provider").ifBlank { h.optString("cdn") },
                                )
                            }
                            clipboard.setText(AnnotatedString(text))
                            toastCopied(ctx)
                        }) { Text("Copy all", fontSize = 12.sp) }
                        listOf("txt", "json", "csv").forEach { fmt ->
                            TextButton(onClick = {
                                scope.launch {
                                    val res = api("scan_export", arrayOf(fmt))
                                    if (res.optBoolean("ok")) {
                                        val files = res.optJSONArray("files")
                                        val path = files?.optString(0).orEmpty()
                                        if (path.isNotBlank()) shareFile(ctx, path)
                                    } else {
                                        error = res.optString("error", "export failed")
                                    }
                                }
                            }) { Text("Export .${fmt}", fontSize = 12.sp) }
                        }
                    }
                    Text("Tap a result to copy it. Exports are written by the engine into the results folder and can also be shared from Settings → Data.",
                        color = NxMuted, fontSize = 11.sp)
                }
                ErrorCard(error)
                if (total > 0) {
                    val animatedProgress by animateFloatAsState(
                        targetValue = if (total > 0) done.toFloat() / total else 0f,
                        animationSpec = tween(450),
                        label = "scanProgress",
                    )
                    LinearProgressIndicator(
                        progress = { animatedProgress },
                        color = NxGreen,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Text(
                        "$done / $total checks · $hitsCount hits · $errors errors · ${elapsed}s",
                        color = NxMuted, fontSize = 12.sp,
                    )
                    if (running && done == 0) {
                        Text(
                            "Working — silent hosts only answer after a full timeout, so first results can take a while on dead ranges.",
                            color = NxMuted, fontSize = 11.sp,
                        )
                    }
                }
            }
        }
        items(hits) { h ->
            Card(
                colors = CardDefaults.cardColors(containerColor = NxSurface),
                shape = RoundedCornerShape(16.dp),
                border = BorderStroke(1.dp, NxBorder),
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable {
                        clipboard.setText(
                            AnnotatedString(
                                "%s://%s:%s".format(
                                    h.optString("scheme"), h.optString("host"), h.optString("port"),
                                )
                            )
                        )
                        toastCopied(ctx)
                    },
            ) {
                Column(Modifier.padding(horizontal = 14.dp, vertical = 10.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            h.optString("host"),
                            fontWeight = FontWeight.Bold,
                            fontFamily = FontFamily.Monospace,
                            fontSize = 14.sp,
                            modifier = Modifier.weight(1f),
                        )
                        CodeChip(h.optString("code").ifBlank { h.optString("state") })
                    }
                    val bits = listOf(
                        h.optString("scheme").uppercase(),
                        h.optString("ip"),
                        h.optString("provider").ifBlank { h.optString("ip_provider") },
                        h.optString("cdn"),
                        h.optString("server"),
                        h.opt("elapsed_ms")?.takeIf { it != JSONObject.NULL }?.let { "$it ms" } ?: "",
                    ).filter { it.isNotBlank() }
                    Text(bits.joinToString(" · "), color = NxMuted, fontSize = 12.sp)
                }
            }
        }
    }
}

// ------------------------------------------------------------------ DNS test

@Composable
private fun DnsTestNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    var name by remember { mutableStateOf("example.com") }
    var qtype by remember { mutableStateOf("A") }
    var transport by remember { mutableStateOf("UDP") }
    var resolverIp by remember { mutableStateOf("") }
    var dohUrl by remember { mutableStateOf("") }
    var dotHost by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var result by remember { mutableStateOf<JSONObject?>(null) }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                OutlinedTextField(
                    value = name, onValueChange = { name = it },
                    label = { Text("Domain or IP") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf("A", "AAAA", "CNAME", "MX", "NS", "TXT", "PTR").forEach { q ->
                        FilterChip(selected = qtype == q, onClick = { qtype = q }, label = { Text(q, fontSize = 12.sp) })
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf("UDP", "DoH", "DoT").forEach { t ->
                        FilterChip(selected = transport == t, onClick = { transport = t }, label = { Text(t, fontSize = 12.sp) })
                    }
                }
                when (transport) {
                    "UDP" -> OutlinedTextField(
                        value = resolverIp, onValueChange = { resolverIp = it },
                        label = { Text("Resolver IP (blank = connected DNS)") }, singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    "DoH" -> OutlinedTextField(
                        value = dohUrl, onValueChange = { dohUrl = it },
                        label = { Text("DoH URL (blank = default)") }, singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    "DoT" -> OutlinedTextField(
                        value = dotHost, onValueChange = { dotHost = it },
                        label = { Text("DoT host (blank = default)") }, singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
                Button(
                    onClick = {
                        busy = true; error = null; result = null
                        scope.launch {
                            val res = api(
                                "dns_test",
                                arrayOf(name, qtype, transport.lowercase(), resolverIp, dohUrl, "", dotHost),
                            )
                            busy = false
                            if (res.optBoolean("ok")) result = res
                            else error = res.optString("error", "query failed")
                        }
                    },
                    enabled = !busy && name.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Run test", fontWeight = FontWeight.Bold) }
                BusyRow(busy)
                ErrorCard(error)
            }
        }
        result?.let { res ->
            item {
                FxCard {
                    Kv("Status", res.optString("status"))
                    Kv("Resolver", res.optString("resolver"))
                    Kv("Time", "%.0f ms".format(res.optDouble("ms", 0.0)))
                    val values = res.optJSONArray("values")
                    if (values != null && values.length() > 0) {
                        Text("Answers", color = NxMuted, fontSize = 12.sp)
                        for (i in 0 until values.length()) {
                            Text(
                                values.optString(i),
                                fontFamily = FontFamily.Monospace, fontSize = 13.sp,
                            )
                        }
                    } else {
                        Text("No answer records", color = NxMuted, fontSize = 13.sp)
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ DNS lookup

@Composable
private fun DnsLookupNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    var domain by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var records by remember { mutableStateOf<List<Pair<String, List<String>>>>(emptyList()) }
    var extra by remember { mutableStateOf<JSONObject?>(null) }

    Column(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        FxCard {
            OutlinedTextField(
                value = domain, onValueChange = { domain = it },
                label = { Text("Domain") }, singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            Button(
                onClick = {
                    busy = true; error = null; records = emptyList(); extra = null
                    scope.launch {
                        val res = api("dns_lookup", arrayOf(domain.trim()))
                        busy = false
                        if (res.optBoolean("ok")) {
                            val rec = res.optJSONObject("records")
                            val list = mutableListOf<Pair<String, List<String>>>()
                            if (rec != null) {
                                val keys = rec.keys()
                                while (keys.hasNext()) {
                                    val k = keys.next()
                                    val vals = rec.optJSONObject(k)?.optJSONArray("values")
                                    val vs = if (vals != null) (0 until vals.length()).map { vals.optString(it) } else emptyList()
                                    if (vs.isNotEmpty()) list.add(k to vs)
                                }
                            }
                            records = list
                            extra = res.optJSONObject("extra")
                            if (list.isEmpty()) error = "No records found"
                        } else {
                            error = res.optString("error", "lookup failed")
                        }
                    }
                },
                enabled = !busy && domain.isNotBlank(),
                colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                shape = RoundedCornerShape(12.dp),
            ) { Text("Look up", fontWeight = FontWeight.Bold) }
            BusyRow(busy, "Querying 18 record types…")
            ErrorCard(error)
        }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.weight(1f)) {
            items(records) { (type, values) ->
                FxCard {
                    Text(type, color = NxGreen, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    values.forEach { v -> Text(v, fontFamily = FontFamily.Monospace, fontSize = 13.sp) }
                }
            }
            extra?.let { ex ->
                item {
                    FxCard {
                        val chain = ex.optJSONArray("cname_chain")
                        if (chain != null && chain.length() > 0) {
                            Kv("CNAME chain", (0 until chain.length()).joinToString(" → ") { chain.optString(it) })
                        }
                        val dnssec = ex.optJSONObject("dnssec")
                        if (dnssec != null) Kv("DNSSEC", dnssec.optString("state"))
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ WHOIS

@Composable
private fun WhoisNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    var query by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var rows by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
    var raw by remember { mutableStateOf("") }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                OutlinedTextField(
                    value = query, onValueChange = { query = it },
                    label = { Text("Domain or IP") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Button(
                    onClick = {
                        busy = true; error = null; rows = emptyList(); raw = ""
                        scope.launch {
                            val res = api("whois", arrayOf(query.trim()))
                            busy = false
                            if (res.optBoolean("ok")) {
                                val out = mutableListOf<Pair<String, String>>()
                                val rdap = res.optJSONObject("rdap")
                                if (rdap != null) {
                                    for (k in listOf("name", "handle", "type", "country", "status", "range", "port43")) {
                                        val v = rdap.optString(k)
                                        if (v.isNotBlank()) out.add(k.replaceFirstChar { it.uppercaseChar() } to v)
                                    }
                                    val events = rdap.optJSONObject("events")
                                    if (events != null) {
                                        val ek = events.keys()
                                        while (ek.hasNext()) {
                                            val k = ek.next()
                                            out.add(k to events.optString(k))
                                        }
                                    }
                                }
                                res.optString("ptr").takeIf { it.isNotBlank() }?.let { out.add("PTR" to it) }
                                res.opt("asn")?.toString()?.takeIf { it.isNotBlank() && it != "null" && it != "{}" }
                                    ?.let { out.add("ASN" to it.trim('{', '}').take(300)) }
                                res.opt("geo")?.toString()?.takeIf { it.isNotBlank() && it != "null" && it != "{}" }
                                    ?.let { out.add("Geo" to it.trim('{', '}').take(300)) }
                                rows = out
                                raw = res.optString("raw")
                                if (out.isEmpty() && raw.isBlank()) error = res.optString("rdap_error", "No data")
                            } else {
                                error = res.optString("error", "whois failed")
                            }
                        }
                    },
                    enabled = !busy && query.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Look up", fontWeight = FontWeight.Bold) }
                BusyRow(busy)
                ErrorCard(error)
            }
        }
        if (rows.isNotEmpty()) {
            item {
                FxCard {
                    rows.forEach { (k, v) -> Kv(k, v, copyable = true) }
                }
            }
        }
        if (raw.isNotBlank()) {
            item {
                FxCard {
                    Text("Raw WHOIS", color = NxMuted, fontSize = 12.sp)
                    Text(raw, fontFamily = FontFamily.Monospace, fontSize = 11.sp)
                }
            }
        }
    }
}

// ------------------------------------------------------------------ response

@Composable
private fun ResponseNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    val ctx = LocalContext.current
    var host by remember { mutableStateOf("") }
    var scheme by remember { mutableStateOf("https") }
    var port by remember { mutableStateOf("") }
    var proxy by remember { mutableStateOf("") }
    var method by remember { mutableStateOf("GET") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var result by remember { mutableStateOf<JSONObject?>(null) }
    var job by remember { mutableStateOf<kotlinx.coroutines.Job?>(null) }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                OutlinedTextField(
                    value = host, onValueChange = { host = it },
                    label = { Text("Host or URL") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf("https", "http").forEach { s ->
                        FilterChip(selected = scheme == s, onClick = { scheme = s }, label = { Text(s.uppercase(), fontSize = 12.sp) })
                    }
                    OutlinedTextField(
                        value = port, onValueChange = { port = it.filter { c -> c.isDigit() } },
                        label = { Text("Port") }, singleLine = true,
                        modifier = Modifier.width(120.dp),
                    )
                }
                Text("Method", color = NxMuted, fontSize = 12.sp)
                FlowChips(
                    listOf("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"),
                    setOf(method),
                ) { picked -> method = picked.first() }
                OutlinedTextField(
                    value = proxy, onValueChange = { proxy = it },
                    label = { Text("Proxy (optional) — any format: 1.2.3.4:8080 or socks5://…") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Button(
                    onClick = {
                        busy = true; error = null; result = null
                        job = scope.launch {
                            val clean = host.trim().substringAfter("://").substringBefore("/")
                            val res = api(
                                "response_check",
                                arrayOf(clean, scheme, port.toIntOrNull() ?: 0, proxy.trim(), method),
                            )
                            busy = false
                            if (res.optBoolean("ok")) result = res
                            else error = res.optString("error", "check failed")
                        }
                    },
                    enabled = !busy && host.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(14.dp),
                ) { Text("Check", fontWeight = FontWeight.Bold) }
                BusyRow(busy, "Checking", onCancel = {
                    job?.cancel(); busy = false
                })
                ErrorCard(error)
            }
        }
        result?.let { res ->
            item {
                FxCard {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        CodeChip(res.optString("code").ifBlank { "—" })
                        Column(Modifier.weight(1f)) {
                            Text(
                                "${res.optString("method")} ${res.optString("scheme")}://${res.optString("host")}",
                                fontWeight = FontWeight.Bold, fontSize = 13.sp,
                            )
                            Text(
                                listOf(
                                    "%.0f ms".format(res.optDouble("elapsed_ms", 0.0)),
                                    res.optString("error"),
                                ).filter { it.isNotBlank() }.joinToString(" · "),
                                color = NxMuted, fontSize = 12.sp,
                            )
                        }
                    }
                    Kv("IP", res.optString("ip"), copyable = true)
                    Kv("Server", res.optString("server").ifBlank { "Not Disclosed" })
                    if (res.optString("location").isNotBlank()) Kv("Redirect →", res.optString("location"), copyable = true)
                    if (res.optString("provider").isNotBlank()) Kv("Provider", res.optString("provider"))
                    if (res.optString("asn_holder").isNotBlank()) {
                        Kv("ASN", "${res.optString("asn")} · ${res.optString("asn_holder")}")
                    }
                }
            }
            item {
                FxCard {
                    Text("Connection & TLS", fontWeight = FontWeight.Bold, color = NxGreen)
                    val connState = res.optString("connection")
                    Kv(
                        "Connection",
                        if (connState == "close") "Close — server ends the connection after this response"
                        else "Keep-Alive — connection can be reused",
                    )
                    if (res.optString("scheme") == "https") {
                        Kv(
                            "TLS handshake",
                            if (res.optBoolean("tls_handshake")) "Done" else "Not completed",
                        )
                    } else {
                        Kv("TLS handshake", "— (plain HTTP, no TLS)")
                    }
                    val timings = listOf(
                        "DNS" to res.optDouble("dns_ms", 0.0),
                        "TCP connect" to res.optDouble("connect_ms", 0.0),
                        "TLS setup" to res.optDouble("tls_ms", 0.0),
                        "TTFB" to res.optDouble("ttfb_ms", 0.0),
                        "Download" to res.optDouble("download_ms", 0.0),
                    ).filter { it.second > 0 }
                    timings.forEach { (label, ms) -> Kv(label, "%.0f ms".format(ms)) }
                    val tls = res.optJSONObject("tls")
                    if (tls != null) {
                        Kv("SNI", tls.optString("sni"), copyable = true)
                        Kv("Protocol", tls.optString("version").ifBlank { "—" })
                        Kv("Cipher", tls.optString("cipher").ifBlank { "—" })
                        Kv("Subject", tls.optString("subject").ifBlank { "—" })
                        Kv("Issuer", tls.optString("issuer").ifBlank { "—" })
                        val sans = tls.optJSONArray("sans")
                        if (sans != null && sans.length() > 0) {
                            Kv("SAN count", sans.length().toString())
                            Text(
                                (0 until minOf(sans.length(), 6)).joinToString(", ") { sans.optString(it) },
                                color = NxMuted, fontSize = 11.sp,
                            )
                        }
                    }
                }
            }
            if (res.optString("cdn").isNotBlank() || res.optJSONArray("security_headers")?.length()?.let { it > 0 } == true) {
                item {
                    FxCard {
                        Text("Fingerprint", fontWeight = FontWeight.Bold, color = NxGreen)
                        if (res.optString("cdn").isNotBlank()) {
                            Kv("CDN", "${res.optString("cdn")} (score ${res.optInt("cdn_score")})")
                        }
                        if (res.optString("origin").isNotBlank()) Kv("Origin", res.optString("origin"))
                        val sec = res.optJSONArray("security_headers")
                        if (sec != null && sec.length() > 0) {
                            Kv(
                                "Security headers",
                                (0 until sec.length()).joinToString(", ") { sec.optString(it) },
                            )
                        }
                    }
                }
            }
            val headers = res.optJSONObject("headers")
            if (headers != null && headers.length() > 0) {
                item {
                    FxCard {
                        Text("Headers — tap a value to copy", fontWeight = FontWeight.Bold, color = NxGreen)
                        val keys = headers.keys()
                        while (keys.hasNext()) {
                            val k = keys.next()
                            Kv(k, headers.optString(k), copyable = true)
                        }
                    }
                }
            }
        }
    }
}

/** Simple wrapping chip row used by the method picker. */
@Composable
private fun FlowChips(options: List<String>, selected: Set<String>, onPick: (Set<String>) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        options.chunked(5).forEach { rowOptions ->
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                rowOptions.forEach { opt ->
                    FilterChip(
                        selected = opt in selected,
                        onClick = { onPick(setOf(opt)) },
                        label = { Text(opt, fontSize = 11.sp) },
                    )
                }
            }
        }
    }
}

// ------------------------------------------------------------------ providers

@Composable
private fun ProvidersNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    var ip by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var lookup by remember { mutableStateOf<JSONObject?>(null) }
    var providers by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var loaded by remember { mutableStateOf(false) }
    var syncing by remember { mutableStateOf(false) }
    var syncNote by remember { mutableStateOf<String?>(null) }
    var syncError by remember { mutableStateOf<String?>(null) }

    suspend fun reloadProviders() {
        val res = api("providers", emptyArray())
        if (res.optBoolean("ok")) {
            val arr = res.optJSONArray("providers")
            if (arr != null) providers = (0 until arr.length()).map { arr.getJSONObject(it) }
        }
        loaded = true
    }

    LaunchedEffect(Unit) { reloadProviders() }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                OutlinedTextField(
                    value = ip, onValueChange = { ip = it },
                    label = { Text("IP address") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Button(
                    onClick = {
                        busy = true; error = null; lookup = null
                        scope.launch {
                            val res = api("provider_lookup", arrayOf(ip.trim()))
                            busy = false
                            if (res.optBoolean("ok")) lookup = res
                            else error = res.optString("error", "lookup failed")
                        }
                    },
                    enabled = !busy && ip.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Look up provider", fontWeight = FontWeight.Bold) }
                BusyRow(busy)
                ErrorCard(error)
                lookup?.let { res ->
                    Kv("Built-in ranges", res.optString("builtin").ifBlank { "Not Found" })
                    val ext = res.opt("external")
                    Kv("External DB", if (ext == null || ext.toString() in listOf("null", "[]", "{}")) "Not Found" else ext.toString().take(200))
                }
            }
        }
        item {
            FxCard {
                Text("External provider database", fontWeight = FontWeight.Bold)
                Text(
                    "Downloads every provider's official CIDR feeds into the local database. Takes a while — keep the app open.",
                    color = NxMuted, fontSize = 12.sp,
                )
                Button(
                    onClick = {
                        syncing = true; syncNote = null; syncError = null
                        scope.launch {
                            val res = api("providers_sync", emptyArray())
                            syncing = false
                            if (res.optBoolean("ok")) {
                                val s = res.optJSONObject("summary")
                                syncNote = "Sync done — updated ${s?.optInt("updated") ?: 0} · " +
                                    "unchanged ${s?.optInt("unchanged") ?: 0} · " +
                                    "failed ${(s?.optJSONArray("failed")?.length() ?: 0)}"
                                reloadProviders()
                            } else {
                                syncError = res.optString("error", "sync failed")
                            }
                        }
                    },
                    enabled = !syncing,
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(12.dp),
                ) { Text(if (syncing) "Syncing…" else "Sync provider DB now", fontWeight = FontWeight.Bold) }
                BusyRow(syncing, "Syncing provider feeds")
                syncNote?.let { Text(it, color = NxGreen, fontSize = 12.sp) }
                ErrorCard(syncError)
            }
        }
        item {
            Text("Synced providers — ${providers.size}", fontWeight = FontWeight.Bold)
        }
        if (loaded && providers.isEmpty()) {
            item {
                Text(
                    "No providers synced yet — use the sync button above.",
                    color = NxMuted, fontSize = 13.sp,
                )
            }
        }
        items(providers) { p ->
            FxCard {
                Text(p.optString("name"), fontWeight = FontWeight.Medium)
                Text(
                    "IPv4 ranges: ${p.optInt("ipv4")} · IPv6: ${p.optInt("ipv6")}",
                    color = NxMuted, fontSize = 12.sp,
                )
            }
        }
    }
}

// ------------------------------------------------------------------ shared helpers

/** Share a file the engine wrote (results, exports) via the FileProvider. */
private fun shareFile(ctx: Context, path: String) {
    try {
        val file = File(path)
        val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".files", file)
        val mime = when (file.extension.lowercase()) {
            "json" -> "application/json"
            "csv" -> "text/csv"
            else -> "text/plain"
        }
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = mime
            putExtra(Intent.EXTRA_STREAM, uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        ctx.startActivity(
            Intent.createChooser(intent, "Share file").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        )
    } catch (e: Exception) {
        // FileProvider path not covering the file — nothing else sensible to do
    }
}

@Composable
private fun ProtocolPicker(selected: Set<String>, onChange: (Set<String>) -> Unit) {
    Text("Protocols", color = NxMuted, fontSize = 12.sp)
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        PROTOCOLS.take(5).forEach { p ->
            FilterChip(
                selected = p in selected,
                onClick = { onChange(if (p in selected) selected - p else selected + p) },
                label = { Text(p.uppercase(), fontSize = 12.sp) },
            )
        }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        PROTOCOLS.drop(5).forEach { p ->
            FilterChip(
                selected = p in selected,
                onClick = { onChange(if (p in selected) selected - p else selected + p) },
                label = { Text(p.uppercase(), fontSize = 12.sp) },
            )
        }
    }
}

// ------------------------------------------------------------------ import & scan

@Composable
private fun ImportNative(onStarted: () -> Unit) {
    val api = rememberApi()
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var pickedNames by remember { mutableStateOf<List<String>>(emptyList()) }
    var pickedPaths by remember { mutableStateOf<List<String>>(emptyList()) }
    var reading by remember { mutableStateOf(false) }
    var selected by remember { mutableStateOf(setOf("http", "https")) }
    var threads by remember { mutableStateOf(50f) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var note by remember { mutableStateOf<String?>(null) }

    val picker = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments()
    ) { uris: List<Uri> ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        reading = true
        scope.launch {
            val names = mutableListOf<String>()
            val paths = mutableListOf<String>()
            for (uri in uris) {
                val name = (uri.lastPathSegment ?: "import").substringAfterLast('/')
                    .ifBlank { "import" }
                val dest = withContext(Dispatchers.IO) {
                    val dir = File(ctx.filesDir, "finderx/imports").apply { mkdirs() }
                    val out = File(dir, name.replace(Regex("[^A-Za-z0-9._-]"), "_"))
                    try {
                        ctx.contentResolver.openInputStream(uri)?.use { input ->
                            out.outputStream().use { input.copyTo(it) }
                        }
                        out
                    } catch (e: Exception) {
                        null
                    }
                }
                if (dest != null) {
                    names.add(name)
                    paths.add(dest.absolutePath)
                }
            }
            reading = false
            if (paths.isNotEmpty()) {
                pickedNames = names
                pickedPaths = paths
                error = null
            } else {
                error = "could not read the selected files"
            }
        }
    }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                Text("Import target files — the engine's smart parser reads TXT, JSON, CSV, TSV and XLSX and pulls out IPs, CIDRs, ranges and domains. You can pick several files at once; all targets merge into one scan.",
                    color = NxMuted, fontSize = 12.sp)
                OutlinedButton(onClick = { picker.launch(arrayOf("*/*")) }, enabled = !reading) {
                    Text(if (reading) "Reading files…" else "Pick file(s)")
                }
                if (pickedNames.isNotEmpty()) {
                    Text(
                        "Selected ${pickedNames.size} file(s): ${pickedNames.joinToString(", ")}",
                        fontSize = 13.sp,
                    )
                }
                ProtocolPicker(selected) { selected = it }
                Text("Threads — ${threads.toInt()}", color = NxMuted, fontSize = 12.sp)
                Slider(value = threads, onValueChange = { threads = it }, valueRange = 10f..200f)
                Button(
                    onClick = {
                        if (pickedPaths.isEmpty()) return@Button
                        busy = true; error = null; note = null
                        scope.launch {
                            val res = api(
                                "scan_start_files",
                                arrayOf(
                                    JSONArray(pickedPaths).toString(),
                                    JSONArray(selected.toList()).toString(),
                                    threads.toInt(),
                                ),
                            )
                            busy = false
                            if (res.optBoolean("ok")) {
                                note = "${res.optInt("targets")} targets · ${res.optInt("total")} checks — opening the Scanner…"
                                com.finderx.app.python.FinderSession.startNativeScanWatch(ctx)
                                onStarted()
                            } else {
                                error = res.optString("error", "could not start")
                            }
                        }
                    },
                    enabled = !busy && !reading && pickedPaths.isNotEmpty() && selected.isNotEmpty(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Start scan", fontWeight = FontWeight.Bold) }
                BusyRow(busy, "Parsing files")
                note?.let { Text(it, color = NxGreen, fontSize = 12.sp) }
                ErrorCard(error)
            }
        }
    }
}

// ------------------------------------------------------------------ provider CIDR scan

@Composable
private fun ProviderCidrNative(onStarted: () -> Unit) {
    val api = rememberApi()
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var builtin by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var external by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var chosen by remember { mutableStateOf<Set<String>>(emptySet()) }
    var selected by remember { mutableStateOf(setOf("http", "https")) }
    var threads by remember { mutableStateOf(50f) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        val b = api("providers_builtin", emptyArray())
        if (b.optBoolean("ok")) {
            val arr = b.optJSONArray("providers")
            if (arr != null) builtin = (0 until arr.length()).map { arr.getJSONObject(it) }
        }
        val e = api("providers", emptyArray())
        if (e.optBoolean("ok")) {
            val arr = e.optJSONArray("providers")
            if (arr != null) external = (0 until arr.length()).map { arr.getJSONObject(it) }
        }
    }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            FxCard {
                Text("Pick providers, then scan their whole CIDR ranges. Ranges can be millions of IPs — watch the total on the Scanner screen and stop anytime.",
                    color = NxMuted, fontSize = 12.sp)
                ProtocolPicker(selected) { selected = it }
                Text("Threads — ${threads.toInt()}", color = NxMuted, fontSize = 12.sp)
                Slider(value = threads, onValueChange = { threads = it }, valueRange = 10f..200f)
                Button(
                    onClick = {
                        busy = true; error = null
                        scope.launch {
                            val res = api(
                                "scan_start_providers",
                                arrayOf(
                                    JSONArray(chosen.toList()).toString(),
                                    JSONArray(selected.toList()).toString(),
                                    threads.toInt(),
                                ),
                            )
                            busy = false
                            if (res.optBoolean("ok")) {
                                com.finderx.app.python.FinderSession.startNativeScanWatch(ctx)
                                onStarted()
                            } else {
                                error = res.optString("error", "could not start")
                            }
                        }
                    },
                    enabled = !busy && chosen.isNotEmpty() && selected.isNotEmpty(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Scan selected ranges", fontWeight = FontWeight.Bold) }
                BusyRow(busy)
                ErrorCard(error)
            }
        }
        item { Text("Built-in providers", fontWeight = FontWeight.Bold) }
        items(builtin) { p ->
            val key = p.optString("key")
            FxCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(p.optString("name"), fontWeight = FontWeight.Medium)
                        Text("${p.optInt("v4")} IPv4 ranges · ${p.optInt("v6")} IPv6", color = NxMuted, fontSize = 12.sp)
                    }
                    Switch(
                        checked = key in chosen,
                        onCheckedChange = { on -> chosen = if (on) chosen + key else chosen - key },
                    )
                }
            }
        }
        if (external.isNotEmpty()) {
            item { Text("Synced external providers", fontWeight = FontWeight.Bold) }
            items(external) { p ->
                val key = "ext:" + p.optString("slug")
                FxCard {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(p.optString("name"), fontWeight = FontWeight.Medium)
                            Text("${p.optInt("ipv4")} IPv4 ranges · ${p.optInt("ipv6")} IPv6", color = NxMuted, fontSize = 12.sp)
                        }
                        Switch(
                            checked = key in chosen,
                            onCheckedChange = { on -> chosen = if (on) chosen + key else chosen - key },
                        )
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ port scan

@Composable
private fun PortScanNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    var target by remember { mutableStateOf("") }
    var ports by remember { mutableStateOf("80, 443, 8000-8100") }
    var udp by remember { mutableStateOf(false) }
    var running by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var done by remember { mutableStateOf(0) }
    var total by remember { mutableStateOf(0) }
    var hits by remember { mutableStateOf<List<JSONObject>>(emptyList()) }

    LaunchedEffect(running) {
        if (!running) return@LaunchedEffect
        while (true) {
            val p = api("port_scan_poll", emptyArray())
            done = p.optInt("done"); total = p.optInt("total")
            val arr = p.optJSONArray("hits")
            if (arr != null) hits = (0 until arr.length()).map { arr.getJSONObject(it) }
            if (!p.optBoolean("running")) {
                running = false
                break
            }
            delay(600)
        }
    }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                OutlinedTextField(
                    value = target, onValueChange = { target = it },
                    label = { Text("Target — IP or domain") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = ports, onValueChange = { ports = it },
                    label = { Text("Ports — e.g. 80,443 or 1-1024") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    FilterChip(selected = !udp, onClick = { udp = false }, label = { Text("TCP") })
                    FilterChip(selected = udp, onClick = { udp = true }, label = { Text("UDP") })
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            error = null
                            scope.launch {
                                val params = JSONObject()
                                    .put("target", target.trim())
                                    .put("ports", ports.trim())
                                    .put("udp", udp)
                                    .put("threads", 100)
                                val res = api("port_scan_start", arrayOf(params.toString()))
                                if (res.optBoolean("ok")) {
                                    total = res.optInt("total"); done = 0; hits = emptyList()
                                    running = true
                                } else {
                                    error = res.optString("error", "could not start")
                                }
                            }
                        },
                        enabled = !running && target.isNotBlank() && ports.isNotBlank(),
                        colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                        shape = RoundedCornerShape(12.dp),
                    ) { Text("Start scan", fontWeight = FontWeight.Bold) }
                    if (running) {
                        OutlinedButton(onClick = { scope.launch { api("port_scan_stop", emptyArray()) } }) {
                            Text("Stop")
                        }
                    }
                }
                ErrorCard(error)
                if (total > 0) {
                    LinearProgressIndicator(
                        progress = { if (total > 0) done.toFloat() / total else 0f },
                        color = NxGreen,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Text("$done / $total ports · ${hits.size} open", color = NxMuted, fontSize = 12.sp)
                }
            }
        }
        items(hits) { h ->
            Card(
                colors = CardDefaults.cardColors(containerColor = NxSurface),
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { clipboard.setText(AnnotatedString("${h.optInt("port")}")) },
            ) {
                Row(
                    Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("${h.optInt("port")}/${h.optString("proto", "tcp")}",
                        fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace, fontSize = 14.sp)
                    Spacer(Modifier.weight(1f))
                    Text(
                        listOf(h.optString("service"), h.optString("banner"), "${h.optDouble("ms", 0.0)} ms")
                            .filter { it.isNotBlank() && it != "0.0 ms" }.joinToString(" · "),
                        color = NxMuted, fontSize = 12.sp,
                    )
                }
            }
        }
    }
}

// ------------------------------------------------------------------ reverse lookup

@Composable
private fun ReverseNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    val ctx = LocalContext.current
    var query by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var res by remember { mutableStateOf<JSONObject?>(null) }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                OutlinedTextField(
                    value = query, onValueChange = { query = it },
                    label = { Text("IP address or domain") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Button(
                    onClick = {
                        busy = true; error = null; res = null
                        scope.launch {
                            val r = api("reverse_lookup", arrayOf(query.trim()))
                            busy = false
                            if (r.optBoolean("ok")) res = r
                            else error = r.optString("error", "lookup failed")
                        }
                    },
                    enabled = !busy && query.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Look up", fontWeight = FontWeight.Bold) }
                BusyRow(busy)
                ErrorCard(error)
                res?.let { r ->
                    Kv("IP", r.optString("ip"))
                    if (r.optString("ptr").isNotBlank()) Kv("PTR", r.optString("ptr"))
                    r.optJSONObject("asn")?.let { asn ->
                        val holder = asn.optString("holder").ifBlank { asn.optString("org") }
                        if (holder.isNotBlank()) Kv("ASN / Org", listOf(asn.optString("asn"), holder).filter { it.isNotBlank() }.joinToString(" · "))
                    }
                    r.optJSONObject("geo")?.let { geo ->
                        val place = listOf(geo.optString("city"), geo.optString("country")).filter { it.isNotBlank() }.joinToString(", ")
                        if (place.isNotBlank()) Kv("Location", place)
                    }
                }
            }
        }
        res?.optJSONArray("hosts")?.let { arr ->
            item { Text("Domains on this IP — ${arr.length()}", fontWeight = FontWeight.Bold) }
            items((0 until arr.length()).map { arr.optString(it) }) { host ->
                FxCard {
                    Text(host, fontFamily = FontFamily.Monospace, fontSize = 13.sp,
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable {
                                clipboard.setText(AnnotatedString(host))
                                toastCopied(ctx)
                            })
                }
            }
        }
    }
}

// ------------------------------------------------------------------ CDN finder

@Composable
private fun CdnNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    val ctx = LocalContext.current
    var host by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var rows by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var note by remember { mutableStateOf<String?>(null) }
    var job by remember { mutableStateOf<kotlinx.coroutines.Job?>(null) }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                OutlinedTextField(
                    value = host, onValueChange = { host = it },
                    label = { Text("Domain or IP address") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Text("For a domain it builds the content-delivery graph — the page, its resource hosts and CNAME chain. For an IP it probes the endpoint directly. Each host gets fingerprinted for CDN, provider and ASN.",
                    color = NxMuted, fontSize = 12.sp)
                Button(
                    onClick = {
                        busy = true; error = null; rows = emptyList(); note = null
                        job = scope.launch {
                            val r = api("cdn_check", arrayOf(host.trim()))
                            busy = false
                            if (r.optBoolean("ok")) {
                                val arr = r.optJSONArray("hosts")
                                if (arr != null) rows = (0 until arr.length()).map { arr.getJSONObject(it) }
                                if (!r.optBoolean("doc_ok")) {
                                    note = r.optString("error", "The site itself could not be fetched.")
                                }
                            } else {
                                error = r.optString("error", "check failed")
                            }
                        }
                    },
                    enabled = !busy && host.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Analyze", fontWeight = FontWeight.Bold) }
                BusyRow(busy, "Analyzing", onCancel = {
                    job?.cancel(); busy = false
                })
                note?.let { Text(it, color = NxMuted, fontSize = 12.sp) }
                ErrorCard(error)
            }
        }
        items(rows) { r ->
            FxCard {
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clickable {
                            clipboard.setText(AnnotatedString(r.optString("host")))
                            toastCopied(ctx)
                        }
                ) {
                    Text(r.optString("host"), fontWeight = FontWeight.Bold, fontSize = 13.sp, modifier = Modifier.weight(1f))
                    val cdn = r.optString("cdn")
                    if (cdn.isNotBlank() && cdn != "—") {
                        Text(cdn, color = NxGreen, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    }
                }
                val bits = listOf(
                    r.optString("role"),
                    r.optString("ip"),
                    r.optString("provider"),
                    r.optString("asn_holder"),
                    r.optString("confidence_level").takeIf { it.isNotBlank() }?.let { "confidence: $it" } ?: "",
                ).filter { it.isNotBlank() }
                if (bits.isNotEmpty()) Text(bits.joinToString(" · "), color = NxMuted, fontSize = 12.sp)
                val schemes = r.optJSONArray("schemes")
                if (schemes != null && schemes.length() > 0) {
                    (0 until schemes.length()).forEach { i ->
                        val s = schemes.getJSONObject(i)
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text(
                                s.optString("scheme").uppercase(),
                                fontSize = 11.sp, fontWeight = FontWeight.Bold,
                                color = NxMuted, modifier = Modifier.width(44.dp),
                            )
                            if (s.optBoolean("ok")) {
                                CodeChip(s.optInt("code").toString())
                            } else {
                                Text(
                                    s.optString("error").ifBlank { "no answer" },
                                    color = NxRed, fontSize = 11.sp,
                                )
                            }
                            if (s.optString("server").isNotBlank()) {
                                Text(s.optString("server"), fontSize = 11.sp, color = NxMuted)
                            }
                            if (s.optString("scheme") == "https" && s.optBoolean("ok")) {
                                Text(
                                    if (s.optBoolean("tls_handshake")) "TLS handshake ok" else "TLS n/a",
                                    fontSize = 11.sp,
                                    color = if (s.optBoolean("tls_handshake")) NxGreen else NxAmber,
                                )
                            }
                        }
                    }
                } else {
                    val legacy = listOf(
                        r.optString("server"),
                        if (r.optInt("code") != 0) "HTTP ${r.optInt("code")}" else "",
                        r.optString("error"),
                    ).filter { it.isNotBlank() }
                    if (legacy.isNotEmpty()) Text(legacy.joinToString(" · "), color = NxMuted, fontSize = 12.sp)
                }
                val cname = r.opt("cname")
                if (cname != null && cname.toString() !in listOf("null", "[]", "\"\"")) {
                    Text("CNAME: ${cname.toString().take(160)}", color = NxMuted, fontSize = 11.sp)
                }
            }
        }
    }
}

// ------------------------------------------------------------------ sync ranges

@Composable
private fun SyncNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var results by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var warnings by remember { mutableStateOf<List<String>>(emptyList()) }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                Text(
                    "Merges built-in + official provider feeds + RIPEstat BGP supplements. Sync never replaces baseline ranges — a failed feed keeps its current CIDRs.",
                    color = NxMuted, fontSize = 12.sp,
                )
                Text(
                    "BGP supplements are observed routes, not provider allowlists; they may include shared or withdrawn edge ranges.",
                    color = NxMuted, fontSize = 12.sp,
                )
                Button(
                    onClick = {
                        busy = true; error = null; results = emptyList(); warnings = emptyList()
                        scope.launch {
                            val r = api("ranges_sync", emptyArray())
                            busy = false
                            if (r.optBoolean("ok")) {
                                val arr = r.optJSONArray("results")
                                if (arr != null) results = (0 until arr.length()).map { arr.getJSONObject(it) }
                                val w = r.optJSONObject("warnings")
                                if (w != null) {
                                    warnings = w.keys().asSequence()
                                        .map { k -> "$k: ${w.optString(k)}" }.toList()
                                }
                            } else {
                                error = r.optString("error", "sync failed")
                            }
                        }
                    },
                    enabled = !busy,
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(14.dp),
                ) { Text(if (busy) "Syncing…" else "Sync now", fontWeight = FontWeight.Bold) }
                BusyRow(busy, "Fetching official + BGP ranges")
                ErrorCard(error)
            }
        }
        items(results) { r ->
            FxCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(r.optString("name"), fontWeight = FontWeight.Bold, fontSize = 13.sp,
                        modifier = Modifier.weight(1f))
                    if (r.optBoolean("ok")) {
                        Text("${"%,d".format(r.optInt("count"))} CIDRs", color = NxGreen,
                            fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    } else {
                        Text("failed — kept old", color = NxAmber, fontSize = 12.sp,
                            fontWeight = FontWeight.Bold)
                    }
                }
                if (!r.optBoolean("ok")) {
                    Text(r.optString("error"), color = NxMuted, fontSize = 11.sp)
                }
            }
        }
        if (warnings.isNotEmpty()) {
            item {
                FxCard {
                    Text("Partial warnings", fontWeight = FontWeight.Bold, color = NxAmber)
                    warnings.forEach { Text(it, color = NxMuted, fontSize = 11.sp) }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ subdomains / Dosu

@Composable
private fun HostListNative(title: String, hint: String, button: String, apiFn: String, resultKey: String) {
    val api = rememberApi()
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    var query by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var hosts by remember { mutableStateOf<List<String>>(emptyList()) }
    var sources by remember { mutableStateOf<String?>(null) }
    var job by remember { mutableStateOf<kotlinx.coroutines.Job?>(null) }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            FxCard {
                OutlinedTextField(
                    value = query, onValueChange = { query = it },
                    label = { Text(hint) }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Text("Passive sources only — certificate logs, search indexes and archives. Nothing touches the target directly.",
                    color = NxMuted, fontSize = 12.sp)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            busy = true; error = null; hosts = emptyList(); sources = null
                            job = scope.launch {
                                val r = api(apiFn, arrayOf(query.trim()))
                                busy = false
                                if (r.optBoolean("ok")) {
                                    val arr = r.optJSONArray(resultKey)
                                    if (arr != null) hosts = (0 until arr.length()).map { arr.optString(it) }
                                    val bs = r.optJSONObject("by_source")
                                    if (bs != null) {
                                        sources = bs.keys().asSequence()
                                            .map { k -> "$k: ${bs.optInt(k)}" }
                                            .filter { !it.endsWith(": 0") }
                                            .joinToString(" · ")
                                    }
                                } else {
                                    error = r.optString("error", "search failed")
                                }
                            }
                        },
                        enabled = !busy && query.isNotBlank(),
                        colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                        shape = RoundedCornerShape(12.dp),
                    ) { Text(button, fontWeight = FontWeight.Bold) }
                    if (hosts.isNotEmpty()) {
                        OutlinedButton(onClick = {
                            val intent = Intent(Intent.ACTION_SEND).apply {
                                type = "text/plain"
                                putExtra(Intent.EXTRA_TEXT, hosts.joinToString("\n"))
                            }
                            ctx.startActivity(Intent.createChooser(intent, title).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                        }) { Text("Share all") }
                        OutlinedButton(onClick = {
                            val safe = query.trim().replace(Regex("[^A-Za-z0-9._-]"), "_")
                            shareTextFile(ctx, "${apiFn}_$safe.txt", hosts.joinToString("\n"))
                        }) { Text("Export .txt") }
                    }
                }
                BusyRow(busy, "Searching", onCancel = {
                    job?.cancel(); busy = false
                })
                ErrorCard(error)
                sources?.let { Text(it, color = NxMuted, fontSize = 12.sp) }
            }
        }
        if (hosts.isNotEmpty()) {
            item { Text("${hosts.size} found — tap to copy", fontWeight = FontWeight.Bold) }
        }
        items(hosts) { host ->
            FxCard {
                Text(host, fontFamily = FontFamily.Monospace, fontSize = 13.sp,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable {
                            clipboard.setText(AnnotatedString(host))
                            toastCopied(ctx)
                        })
            }
        }
    }
}

// ------------------------------------------------------------------ saved scans

@Composable
private fun SavedNative(onResume: () -> Unit) {
    val api = rememberApi()
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var scans by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var loaded by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    suspend fun reload() {
        val res = api("saved_scans", emptyArray())
        if (res.optBoolean("ok")) {
            val arr = res.optJSONArray("scans")
            if (arr != null) scans = (0 until arr.length()).map { arr.getJSONObject(it) }
        }
        loaded = true
    }
    LaunchedEffect(Unit) { reload() }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item { ErrorCard(error) }
        if (loaded && scans.isEmpty()) {
            item { Text("No saved scans. A scan that is interrupted keeps a checkpoint here so it can resume.", color = NxMuted, fontSize = 13.sp) }
        }
        items(scans) { s ->
            FxCard {
                val key = s.optString("key")
                Text(key.take(64), fontFamily = FontFamily.Monospace, fontSize = 12.sp)
                val doneN = s.optInt("done"); val totalN = s.optInt("total")
                if (totalN > 0) {
                    LinearProgressIndicator(
                        progress = { doneN.toFloat() / totalN },
                        color = NxGreen,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
                Text("$doneN / $totalN checks · ${s.optString("time")}", color = NxMuted, fontSize = 12.sp)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (s.optBoolean("resumable")) {
                        Button(
                            onClick = {
                                error = null
                                scope.launch {
                                    val r = api("saved_scan_resume", arrayOf(key))
                                    if (r.optBoolean("ok")) {
                                        com.finderx.app.python.FinderSession.startNativeScanWatch(ctx)
                                        onResume()
                                    } else {
                                        error = r.optString("error", "resume failed")
                                    }
                                }
                            },
                            colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                            shape = RoundedCornerShape(12.dp),
                        ) { Text("Resume", fontWeight = FontWeight.Bold) }
                    }
                    OutlinedButton(onClick = {
                        scope.launch {
                            api("saved_scan_delete", arrayOf(key))
                            reload()
                        }
                    }) { Text("Delete") }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ custom rules

@Composable
private fun RulesNative() {
    val api = rememberApi()
    var rules by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var loaded by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        val res = api("rules_list", emptyArray())
        if (res.optBoolean("ok")) {
            val arr = res.optJSONArray("rules")
            if (arr != null) rules = (0 until arr.length()).map { arr.optJSONObject(it) ?: JSONObject() }
        }
        loaded = true
    }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        if (loaded && rules.isEmpty()) {
            item {
                Text("No custom rules yet. Rules are created in the Console tool today (menu 18) and apply everywhere, including native scans.",
                    color = NxMuted, fontSize = 13.sp)
            }
        }
        items(rules) { r ->
            FxCard {
                Text(r.optString("name"), fontWeight = FontWeight.Bold, fontSize = 14.sp)
                r.keys().asSequence().filter { it != "name" }.forEach { k ->
                    val v = r.opt(k)
                    if (v != null && v.toString() !in listOf("null", "", "[]")) {
                        Text("$k: ${v.toString().take(140)}", color = NxMuted, fontSize = 12.sp)
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ engine settings

@Composable
private fun EngineSettingsNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    var settings by remember { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var uaText by remember { mutableStateOf("") }
    var hostText by remember { mutableStateOf("") }
    var codesText by remember { mutableStateOf("") }
    var widthText by remember { mutableStateOf("") }
    // Sliders keep a local value while dragging and commit on release —
    // every commit is a Python call plus a config file write.
    var threadsF by remember { mutableStateOf(0f) }
    var timeoutF by remember { mutableStateOf(5f) }
    var portTimeoutF by remember { mutableStateOf(1f) }

    fun applyResponse(res: JSONObject) {
        if (res.optBoolean("ok")) {
            val s = res.optJSONObject("settings")
            settings = s
            if (s != null) {
                uaText = s.optString("user_agent")
                hostText = s.optString("host_header")
                threadsF = s.optInt("threads").toFloat()
                timeoutF = s.optDouble("timeout", 5.0).toFloat()
                portTimeoutF = s.optDouble("port_timeout", 1.0).toFloat()
                val codes = s.optJSONArray("custom_codes")
                codesText = if (codes != null) (0 until codes.length()).joinToString(",") { codes.optInt(it).toString() } else ""
                widthText = s.optInt("force_width").toString()
            }
        } else {
            error = res.optString("error", "settings failed")
        }
    }

    fun set(key: String, valueJson: String) {
        scope.launch { applyResponse(api("settings_set", arrayOf(key, valueJson))) }
    }

    LaunchedEffect(Unit) { applyResponse(api("settings_get", emptyArray())) }

    val s = settings
    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item { ErrorCard(error) }
        if (s == null) {
            item { BusyRow(true) }
        } else {
            item {
                FxCard {
                    Text("Scan engine — the same settings the Termux build uses, saved by the engine itself.", color = NxMuted, fontSize = 12.sp)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Threads (0 = auto)", modifier = Modifier.weight(1f), fontSize = 14.sp)
                        Text("${threadsF.toInt()}", fontWeight = FontWeight.Bold)
                    }
                    Slider(
                        value = threadsF,
                        onValueChange = { threadsF = it },
                        onValueChangeFinished = { set("threads", threadsF.toInt().toString()) },
                        valueRange = 0f..500f,
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Timeout — ${Math.round(timeoutF * 2) / 2.0}s", modifier = Modifier.weight(1f), fontSize = 14.sp)
                    }
                    Slider(
                        value = timeoutF,
                        onValueChange = { timeoutF = it },
                        onValueChangeFinished = { set("timeout", (Math.round(timeoutF * 2) / 2.0).toString()) },
                        valueRange = 0.5f..60f,
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Port timeout — ${Math.round(portTimeoutF * 10) / 10.0}s", modifier = Modifier.weight(1f), fontSize = 14.sp)
                    }
                    Slider(
                        value = portTimeoutF,
                        onValueChange = { portTimeoutF = it },
                        onValueChangeFinished = { set("port_timeout", (Math.round(portTimeoutF * 10) / 10.0).toString()) },
                        valueRange = 0.1f..30f,
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Retries", modifier = Modifier.weight(1f), fontSize = 14.sp)
                        (0..3).forEach { n ->
                            FilterChip(
                                selected = s.optInt("retries") == n,
                                onClick = { set("retries", n.toString()) },
                                label = { Text("$n", fontSize = 12.sp) },
                            )
                            Spacer(Modifier.padding(horizontal = 2.dp))
                        }
                    }
                }
            }
            item {
                FxCard {
                    Text("Match & request", fontWeight = FontWeight.Bold)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Rule set", modifier = Modifier.weight(1f), fontSize = 14.sp)
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("official", "2xx", "live", "custom").forEach { r ->
                            FilterChip(
                                selected = s.optString("rules") == r,
                                onClick = { set("rules", JSONObject.quote(r)) },
                                label = { Text(r, fontSize = 12.sp) },
                            )
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("HTTP method", fontSize = 14.sp)
                        listOf("GET", "HEAD").forEach { m ->
                            FilterChip(
                                selected = s.optString("method") == m,
                                onClick = { set("method", JSONObject.quote(m)) },
                                label = { Text(m, fontSize = 12.sp) },
                            )
                        }
                    }
                    OutlinedTextField(
                        value = codesText, onValueChange = { codesText = it },
                        label = { Text("Custom hit codes (comma separated)") }, singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedButton(onClick = {
                        val codes = codesText.split(",").mapNotNull { it.trim().toIntOrNull() }
                        if (codes.isNotEmpty()) set("custom_codes", JSONArray(codes).toString())
                    }) { Text("Save codes") }
                }
            }
            item {
                FxCard {
                    Text("Request identity", fontWeight = FontWeight.Bold)
                    OutlinedTextField(
                        value = uaText, onValueChange = { uaText = it },
                        label = { Text("User-Agent") }, singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedButton(onClick = { set("user_agent", JSONObject.quote(uaText)) }) {
                        Text("Save User-Agent")
                    }
                    OutlinedTextField(
                        value = hostText, onValueChange = { hostText = it },
                        label = { Text("Host header override (blank = none)") }, singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedButton(onClick = { set("host_header", JSONObject.quote(hostText)) }) {
                        Text("Save Host header")
                    }
                    OutlinedTextField(
                        value = widthText, onValueChange = { widthText = it.filter { c -> c.isDigit() } },
                        label = { Text("Force display width (0 = auto)") }, singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedButton(onClick = { set("force_width", (widthText.toIntOrNull() ?: 0).toString()) }) {
                        Text("Save width")
                    }
                }
            }
            item {
                FxCard {
                    Text("Behaviour", fontWeight = FontWeight.Bold)
                    listOf(
                        Triple("live_save", "Live-save hits instantly", "Append every hit to disk the moment it is found"),
                        Triple("auto_pause_offline", "Auto-pause when offline", "Pause and resume scans as the connection drops and returns"),
                        Triple("ssl_err_hit", "SSL errors count as hits", "Keep off normally — use a reverse host instead"),
                        Triple("legacy_files", "Legacy .txt files", "Also append active_ips.txt / subdomains.txt"),
                        Triple("show_all", "Show all results", "Include non-hit rows in result views"),
                        Triple("animations", "Animations", "Console banner and spinner animations"),
                    ).forEach { (key, label, sub) ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(label, fontSize = 14.sp)
                                Text(sub, color = NxMuted, fontSize = 11.sp)
                            }
                            Switch(
                                checked = s.optBoolean(key),
                                onCheckedChange = { on -> set(key, on.toString()) },
                            )
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text("Export format", fontSize = 14.sp)
                        listOf("txt", "json", "csv", "all").forEach { f ->
                            FilterChip(
                                selected = s.optString("export") == f,
                                onClick = { set("export", JSONObject.quote(f)) },
                                label = { Text(f, fontSize = 12.sp) },
                            )
                        }
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ history

@Composable
private fun HistoryNative() {
    val api = rememberApi()
    val clipboard = LocalClipboardManager.current
    val ctx = LocalContext.current
    var entries by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var loaded by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        val res = api("history", emptyArray())
        if (res.optBoolean("ok")) {
            val arr = res.optJSONArray("history")
            if (arr != null) entries = (0 until arr.length()).map { arr.getJSONObject(it) }
        }
        loaded = true
    }

    LazyColumn(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        if (loaded && entries.isEmpty()) {
            item { Text("No history yet — run a scan or a lookup.", color = NxMuted, fontSize = 13.sp) }
        }
        items(entries) { e ->
            FxCard {
                Row(Modifier.fillMaxWidth()) {
                    Text(e.optString("tool"), fontWeight = FontWeight.Bold, fontSize = 13.sp, modifier = Modifier.weight(1f))
                    Text(e.optString("time"), color = NxMuted, fontSize = 12.sp)
                }
                if (e.optString("target").isNotBlank()) {
                    Text(
                        e.optString("target"),
                        fontFamily = FontFamily.Monospace, fontSize = 13.sp,
                        modifier = Modifier.clickable {
                            clipboard.setText(AnnotatedString(e.optString("target")))
                            toastCopied(ctx)
                        },
                    )
                }
                if (e.optString("info").isNotBlank()) {
                    Text(e.optString("info"), color = NxMuted, fontSize = 12.sp)
                }
            }
        }
    }
}
