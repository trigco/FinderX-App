package com.finderx.app

import android.content.Intent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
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
private val NxSurface = Color(0xFF0D0D10)
private val NxMuted = Color(0xFF9BA3AF)
private val NxRed = Color(0xFFF47067)

// ------------------------------------------------------------------ tools

data class ToolDef(val id: String, val title: String, val sub: String, val native: Boolean)

val ALL_TOOLS = listOf(
    ToolDef("scan", "Network Scanner", "IP · CIDR · range · wildcard · domain", true),
    ToolDef("import", "Import & Scan File", "TXT / JSON / CSV / XLSX targets", false),
    ToolDef("scan", "Wildcard Range Scan", "e.g. 104.42.1xx.2xx", true),
    ToolDef("providercidr", "Provider CIDR Ranges", "Scan a provider's official ranges", false),
    ToolDef("response", "Response Analyzer Pro", "One-shot HTTP/HTTPS check", true),
    ToolDef("cdn", "CDN / Content Delivery", "Find the CDN behind a site", false),
    ToolDef("reverse", "Reverse IP / Domain Lookup", "Co-hosted domains on an IP", false),
    ToolDef("ports", "Port Scanner", "TCP / UDP port checks", false),
    ToolDef("dnslookup", "DNS Lookup Pro", "All record types + DNSSEC", true),
    ToolDef("whois", "WHOIS Pro", "RDAP · ASN · geo · PTR", true),
    ToolDef("subdomains", "Subdomain Finder", "Passive sources + brute force", false),
    ToolDef("dosu", "Dosu — Deep Keyword Finder", "Hosts matching a keyword", false),
    ToolDef("sync", "Sync Provider CIDRs", "Refresh built-in provider ranges", false),
    ToolDef("providers", "Provider CIDR Database", "External provider intelligence", true),
    ToolDef("history", "Scan History", "Everything you ran, newest first", true),
    ToolDef("appsettings", "Settings", "App + engine settings", true),
    ToolDef("dnstest", "DNS Resolver Pro", "UDP / DoH / DoT resolver tests", true),
    ToolDef("saved", "Saved Scans", "Resume checkpoints", false),
    ToolDef("rules", "Custom CDN / Provider Rules", "Your own detection rules", false),
    ToolDef("providers", "External Provider DB", "Lookup + provider list", true),
)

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
                shape = RoundedCornerShape(16.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onOpen(tool) },
            ) {
                Row(
                    Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(tool.title, fontWeight = FontWeight.Medium)
                        Text(tool.sub, color = NxMuted, fontSize = 12.sp)
                    }
                    Text(
                        if (tool.native) "NATIVE" else "CONSOLE",
                        color = if (tool.native) NxGreen else NxMuted,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
            }
        }
    }
}

@Composable
fun NativeToolScreen(tool: ToolDef, onBack: () -> Unit, onOpenConsole: () -> Unit) {
    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = onBack) { Text("‹ Tools") }
            Text(tool.title, fontWeight = FontWeight.Bold, fontSize = 17.sp)
        }
        when (tool.id) {
            "scan" -> ScanNative()
            "dnstest" -> DnsTestNative()
            "dnslookup" -> DnsLookupNative()
            "whois" -> WhoisNative()
            "response" -> ResponseNative()
            "providers" -> ProvidersNative()
            "history" -> HistoryNative()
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
        shape = RoundedCornerShape(18.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            content()
        }
    }
}

@Composable
private fun Kv(label: String, value: String, copyable: Boolean = false) {
    val clipboard = LocalClipboardManager.current
    Row(Modifier.fillMaxWidth()) {
        Text(label, color = NxMuted, fontSize = 13.sp, modifier = Modifier.weight(0.35f))
        Text(
            value,
            fontSize = 13.sp,
            fontFamily = FontFamily.Monospace,
            modifier = Modifier
                .weight(0.65f)
                .then(if (copyable) Modifier.clickable { clipboard.setText(AnnotatedString(value)) } else Modifier),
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
private fun BusyRow(busy: Boolean, label: String = "Working…") {
    if (busy) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            CircularProgressIndicator(color = NxGreen, modifier = Modifier.height(18.dp))
            Text(label, color = NxMuted, fontSize = 13.sp)
        }
    }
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
    var targets by remember { mutableStateOf("") }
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
                    label = { Text("Targets — IP, CIDR, range, wildcard, domain (one per line)") },
                    minLines = 3,
                    modifier = Modifier.fillMaxWidth(),
                )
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
                ErrorCard(error)
                if (total > 0) {
                    LinearProgressIndicator(
                        progress = { if (total > 0) done.toFloat() / total else 0f },
                        color = NxGreen,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Text(
                        "$done / $total checks · $hitsCount hits · $errors errors · ${elapsed}s",
                        color = NxMuted, fontSize = 12.sp,
                    )
                }
            }
        }
        items(hits) { h ->
            Card(
                colors = CardDefaults.cardColors(containerColor = NxSurface),
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier.fillMaxWidth(),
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
                        Text(
                            h.optString("code"),
                            color = NxGreen,
                            fontWeight = FontWeight.Bold,
                            fontSize = 13.sp,
                        )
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
                                        if (v.isNotBlank()) out.add(k.replaceFirstChar { it.uppercase() } to v)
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
    var host by remember { mutableStateOf("") }
    var scheme by remember { mutableStateOf("https") }
    var port by remember { mutableStateOf("") }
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
                        modifier = Modifier.weight(1f),
                    )
                }
                Button(
                    onClick = {
                        busy = true; error = null; result = null
                        scope.launch {
                            val clean = host.trim().substringAfter("://").substringBefore("/")
                            val res = api("response_check", arrayOf(clean, scheme, port.toIntOrNull() ?: 0))
                            busy = false
                            if (res.optBoolean("ok")) result = res
                            else error = res.optString("error", "check failed")
                        }
                    },
                    enabled = !busy && host.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = Color.Black),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Check", fontWeight = FontWeight.Bold) }
                BusyRow(busy)
                ErrorCard(error)
            }
        }
        result?.let { res ->
            item {
                FxCard {
                    val code = res.optString("code")
                    val state = res.optString("state")
                    Kv("Result", listOf(code, state, res.optString("error")).filter { it.isNotBlank() }.joinToString(" · ").ifBlank { "—" })
                    Kv("IP", res.optString("ip"), copyable = true)
                    Kv("Server", res.optString("server").ifBlank { "Not Disclosed" })
                    Kv("CDN", res.optString("cdn").ifBlank { "Not Found" })
                    Kv("Provider", res.optString("provider").ifBlank { res.optString("ip_provider") })
                    if (res.optString("location").isNotBlank()) Kv("Location", res.optString("location"))
                    Kv("Time", "%.0f ms".format(res.optDouble("elapsed_ms", 0.0)))
                    val headers = res.optJSONObject("headers")
                    if (headers != null && headers.length() > 0) {
                        Text("Headers", color = NxMuted, fontSize = 12.sp)
                        val keys = headers.keys()
                        while (keys.hasNext()) {
                            val k = keys.next()
                            Kv(k, headers.optString(k))
                        }
                    }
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

    LaunchedEffect(Unit) {
        val res = api("providers", emptyArray())
        if (res.optBoolean("ok")) {
            val arr = res.optJSONArray("providers")
            if (arr != null) providers = (0 until arr.length()).map { arr.getJSONObject(it) }
        }
        loaded = true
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
            Text("Synced providers — ${providers.size}", fontWeight = FontWeight.Bold)
        }
        if (loaded && providers.isEmpty()) {
            item {
                Text(
                    "No providers synced yet. Sync runs from the Provider DB tools — the native sync screen lands in the next round; the Console tool works today.",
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

// ------------------------------------------------------------------ history

@Composable
private fun HistoryNative() {
    val api = rememberApi()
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
                    Text(e.optString("target"), fontFamily = FontFamily.Monospace, fontSize = 13.sp)
                }
                if (e.optString("info").isNotBlank()) {
                    Text(e.optString("info"), color = NxMuted, fontSize = 12.sp)
                }
            }
        }
    }
}
