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
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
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
import androidx.compose.material3.HorizontalDivider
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
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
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

// Tool screens split out of NativeScreens.kt (shared design system
// — palette, FxCard, FxField, FlowChips, Kv — lives there as internal).

@Composable
internal fun DnsTestNative() {
    val haptics = LocalHapticFeedback.current
    val api = rememberApi()
    val ctx = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val scope = rememberCoroutineScope()
    var name by remember { mutableStateOf("google.com") }
    var qtype by remember { mutableStateOf("A") }
    var transport by remember { mutableStateOf("UDP") }
    var resolverIp by remember { mutableStateOf("") }
    var dohUrl by remember { mutableStateOf("") }
    var dotHost by remember { mutableStateOf("") }
    var dotIp by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var result by remember { mutableStateOf<JSONObject?>(null) }
    var udpPresets by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
    var dohPresets by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
    var dotPresets by remember { mutableStateOf<List<Triple<String, String, String>>>(emptyList()) }
    var compareBusy by remember { mutableStateOf(false) }
    var compareRows by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var compareIdentical by remember { mutableStateOf(false) }
    var compareIntercepted by remember { mutableStateOf(0) }
    var compareInterceptor by remember { mutableStateOf("") }
    var compareExpanded by remember { mutableStateOf(true) }
    var selUdp by remember { mutableStateOf<Set<String>>(emptySet()) }
    var selDoh by remember { mutableStateOf<Set<String>>(emptySet()) }
    var selDot by remember { mutableStateOf<Set<String>>(emptySet()) }
    var inspectTarget by remember { mutableStateOf("") }
    var inspectBusy by remember { mutableStateOf(false) }
    var inspectError by remember { mutableStateOf<String?>(null) }
    var inspectRows by remember { mutableStateOf<List<JSONObject>>(emptyList()) }

    LaunchedEffect(Unit) {
        val p = api("dns_presets", emptyArray())
        if (p.optBoolean("ok")) {
            fun pairs(key: String, field: String): List<Pair<String, String>> {
                val arr = p.optJSONArray(key) ?: return emptyList()
                return (0 until arr.length()).map {
                    val o = arr.getJSONObject(it)
                    o.optString("short").ifBlank { o.optString("name") } to o.optString(field)
                }
            }
            udpPresets = pairs("udp", "ip")
            dohPresets = pairs("doh", "url")
            val darr = p.optJSONArray("dot")
            if (darr != null) {
                dotPresets = (0 until darr.length()).map {
                    val o = darr.getJSONObject(it)
                    Triple(o.optString("short").ifBlank { o.optString("name") }, o.optString("ip"), o.optString("host"))
                }
            }
        }
    }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Icon(painterResource(R.drawable.ic_search), contentDescription = null, tint = NxGreen, modifier = Modifier.size(21.dp))
                    FxCardTitle("Inspect a resolver")
                }
                Text(
                    "Any IP or hostname — one tap tells you if a DNS server is answering there.",
                    color = NxMuted, fontSize = 12.sp,
                )
                FxField(
                    value = inspectTarget, onValueChange = { inspectTarget = it },
                    label = "Resolver IP or hostname", singleLine = true,
                    placeholder = "58.145.191.174",
                    modifier = Modifier.fillMaxWidth(),
                )
                Button(
                    onClick = {
                        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                        inspectBusy = true; inspectError = null; inspectRows = emptyList()
                        scope.launch {
                            try {
                                val res = api("inspect_resolver", arrayOf(inspectTarget))
                                if (res.optBoolean("ok")) {
                                    val arr = res.optJSONArray("results")
                                    inspectRows = if (arr == null) emptyList() else (0 until arr.length()).map { arr.getJSONObject(it) }
                                } else {
                                    inspectError = res.optString("error", "inspect failed")
                                }
                            } catch (e: Exception) {
                                inspectError = e.message ?: "inspect failed"
                            } finally {
                                inspectBusy = false
                            }
                        }
                    },
                    enabled = !inspectBusy && inspectTarget.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
                    shape = RoundedCornerShape(12.dp),
                ) {
                    Icon(painterResource(R.drawable.ic_search), contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Inspect", fontWeight = FontWeight.Bold)
                }
                BusyRow(inspectBusy)
                ErrorCard(inspectError)
                inspectRows.forEach { row ->
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            Column {
                                Text(row.optString("ip"), color = MaterialTheme.colorScheme.onSurface, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, fontFamily = FontFamily.Monospace)
                                val lbl = row.optString("label")
                                if (lbl.isNotBlank()) Text(lbl, color = NxMuted, fontSize = 11.sp)
                            }
                            Column(horizontalAlignment = Alignment.End) {
                                if (row.optBoolean("active")) {
                                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                        Icon(painterResource(R.drawable.ic_check), contentDescription = null, tint = NxGreen, modifier = Modifier.size(15.dp))
                                        Text("DNS ACTIVE", color = NxGreen, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                                    }
                                    Text("${row.optString("status")} · ${row.optDouble("ms").toInt()} ms", color = NxMuted, fontSize = 11.sp)
                                } else {
                                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                        Icon(painterResource(R.drawable.ic_close), contentDescription = null, tint = NxRed, modifier = Modifier.size(15.dp))
                                        Text("NO REPLY", color = NxRed, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                                    }
                                    Text(row.optString("error"), color = NxMuted, fontSize = 11.sp)
                                }
                            }
                        }
                        if (row.optBoolean("intercepted")) {
                            Text(
                                "Answered by ${row.optString("answered_by")} — ISP interception answered instead of this resolver.",
                                color = NxAmber, fontSize = 11.sp,
                            )
                        }
                    }
                }
                if (inspectRows.isNotEmpty()) {
                    Text(
                        "Any reply — even NXDOMAIN or REFUSED — means a live resolver. Silence means nothing answers on UDP 53.",
                        color = NxMuted, fontSize = 11.sp,
                    )
                }
            }
        }
        item {
            FxCard {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Icon(painterResource(R.drawable.ic_tool_dns), contentDescription = null, tint = NxGreen, modifier = Modifier.size(21.dp))
                    FxCardTitle("Single lookup")
                }
                FxCaption("One domain, one resolver.")
                FxField(
                    value = name, onValueChange = { name = it },
                    label = "Domain to look up", singleLine = true,
                    placeholder = "google.com",
                    modifier = Modifier.fillMaxWidth(),
                )
                FlowChips(listOf("A", "AAAA", "CNAME", "MX", "NS", "TXT", "PTR"), setOf(qtype)) { qtype = it.first() }
                FlowChips(listOf("UDP", "DoH", "DoT"), setOf(transport)) { transport = it.first() }
                when (transport) {
                    "UDP" -> FxField(
                        value = resolverIp, onValueChange = { resolverIp = it },
                        label = "Resolver IP (blank = connected DNS)", singleLine = true,
                        placeholder = "8.8.8.8",
                        modifier = Modifier.fillMaxWidth(),
                    )
                    "DoH" -> FxField(
                        value = dohUrl, onValueChange = { dohUrl = it },
                        label = "DoH URL (blank = default)", singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    "DoT" -> FxField(
                        value = dotHost, onValueChange = { dotHost = it },
                        label = "DoT host (blank = default)", singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
                Button(
                    onClick = {
                        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                        busy = true; error = null; result = null
                        compareRows = emptyList(); compareIntercepted = 0
                        compareInterceptor = ""; compareIdentical = false
                        scope.launch {
                            val res = api(
                                "dns_test",
                                arrayOf(name, qtype, transport.lowercase(), resolverIp, dohUrl, dotIp, dotHost),
                            )
                            busy = false
                            if (res.optBoolean("ok")) result = res
                            else {
                                val raw = res.optString("error", "query failed")
                                error = if (raw == "timeout" && transport == "UDP") {
                                    "timeout — no reply came back. This network may block outgoing DNS (UDP port 53) to outside resolvers; the DoH tab runs over HTTPS and usually still works."
                                } else {
                                    raw
                                }
                            }
                        }
                    },
                    enabled = !busy && name.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
                    shape = RoundedCornerShape(12.dp),
                ) {
                    Icon(painterResource(R.drawable.ic_play), contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Run test", fontWeight = FontWeight.Bold)
                }
                BusyRow(busy)
                ErrorCard(error)
                result?.let { res ->
                    HorizontalDivider(color = NxBorder)
                    Kv("Status", res.optString("status"))
                    Kv("Resolver", res.optString("resolver"))
                    if (res.optBoolean("intercepted")) {
                        Text(
                            "Answered by ${res.optString("answered_by")} — your ISP intercepted this query and answered it itself; the reply did not come from the resolver above.",
                            color = NxAmber, fontSize = 12.sp,
                        )
                    }
                    Kv("Time", "%.0f ms".format(res.optDouble("ms", 0.0)))
                    val values = res.optJSONArray("values")
                    if (values != null && values.length() > 0) {
                        Text("Answers — tap to copy", color = NxMuted, fontSize = 12.sp)
                        for (i in 0 until values.length()) {
                            val v = values.optString(i)
                            Text(
                                v,
                                fontFamily = FontFamily.Monospace, fontSize = 13.sp,
                                modifier = Modifier.clickable {
                                    clipboard.setText(AnnotatedString(v))
                                    toastCopied(ctx)
                                },
                            )
                        }
                    } else {
                        val st = res.optString("status")
                        Text(
                            when (st) {
                                "NXDOMAIN" -> "The resolver answered NXDOMAIN — this name does not exist."
                                "NOERROR" -> "The resolver answered, but this name has no $qtype records."
                                "" -> "No answer records."
                                else -> "The resolver answered $st, with no records."
                            },
                            color = NxMuted, fontSize = 13.sp,
                        )
                    }
                }
            }
        }
        item {
            FxCard {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Icon(painterResource(R.drawable.ic_compare), contentDescription = null, tint = NxGreen, modifier = Modifier.size(21.dp))
                    FxCardTitle("Compare resolvers")
                }
                FxCaption("Each ticked provider is asked at its own address. One tick fills the Single resolver field; more leave it blank.")
                val selForTransport = when (transport) {
                    "UDP" -> selUdp
                    "DoH" -> selDoh
                    else -> selDot
                }
                if (compareRows.isNotEmpty()) {
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clickable { compareExpanded = !compareExpanded },
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        FxCaption(if (compareExpanded) "Hide the resolver list" else "Resolver list hidden — ${selForTransport.size} selected")
                        Icon(
                            painterResource(if (compareExpanded) R.drawable.ic_chevron_up else R.drawable.ic_chevron_down),
                            contentDescription = null, tint = NxMuted, modifier = Modifier.size(18.dp),
                        )
                    }
                }
                if (compareExpanded || compareRows.isEmpty()) {
                when (transport) {
                    "UDP" -> if (udpPresets.isNotEmpty()) {
                        Text("Public DNS — tick the ones Compare should ask", color = NxMuted, fontSize = 12.sp)
                        FlowChips(udpPresets.map { it.first }, selUdp, multi = true) { picked ->
                            selUdp = picked
                            resolverIp = if (picked.size == 1) {
                                udpPresets.firstOrNull { it.first == picked.first() }?.second ?: ""
                            } else {
                                ""
                            }
                        }
                    }
                    "DoH" -> if (dohPresets.isNotEmpty()) {
                        Text("DoH providers — tick the ones Compare should ask", color = NxMuted, fontSize = 12.sp)
                        FlowChips(dohPresets.map { it.first }, selDoh, multi = true) { picked ->
                            selDoh = picked
                            dohUrl = if (picked.size == 1) {
                                dohPresets.firstOrNull { it.first == picked.first() }?.second ?: ""
                            } else {
                                ""
                            }
                        }
                    }
                    else -> if (dotPresets.isNotEmpty()) {
                        Text("DoT providers — tick the ones Compare should ask", color = NxMuted, fontSize = 12.sp)
                        FlowChips(dotPresets.map { it.first }, selDot, multi = true) { picked ->
                            selDot = picked
                            if (picked.size == 1) {
                                val t = dotPresets.firstOrNull { it.first == picked.first() }
                                if (t != null) {
                                    dotIp = t.second
                                    dotHost = t.third
                                }
                            } else {
                                dotIp = ""
                                dotHost = ""
                            }
                        }
                    }
                }
                }
                OutlinedButton(
                    onClick = {
                        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                        compareBusy = true; compareRows = emptyList(); compareIdentical = false
                        compareIntercepted = 0; compareInterceptor = ""; error = null; result = null
                        scope.launch {
                            val only = selForTransport.joinToString(",")
                            val res = api("dns_test_all", arrayOf(name, qtype, transport.lowercase(), only))
                            compareBusy = false
                            if (res.optBoolean("ok")) {
                                val arr = res.optJSONArray("rows")
                                if (arr != null) {
                                    compareRows = (0 until arr.length()).map { arr.getJSONObject(it) }
                                }
                                compareExpanded = false
                                compareIdentical = res.optBoolean("identical_answers")
                                compareIntercepted = res.optInt("intercepted_count")
                                compareInterceptor = res.optString("interceptor")
                            } else {
                                error = res.optString("error", "compare failed")
                            }
                        }
                    },
                    enabled = !compareBusy && name.isNotBlank(),
                    shape = RoundedCornerShape(50),
                ) {
                    Icon(painterResource(R.drawable.ic_compare), contentDescription = null, tint = NxGreen, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(
                        if (selForTransport.size >= 2) "Compare selected (${selForTransport.size}) ${transport.uppercase()} resolvers"
                        else "Compare all ${transport.uppercase()} resolvers",
                        fontWeight = FontWeight.Bold,
                    )
                }
                if (compareBusy) Text("Asking every resolver…", color = NxMuted, fontSize = 12.sp)
                if (compareRows.isNotEmpty()) {
                    HorizontalDivider(color = NxBorder)
                    FxCardTitle("Compare — ${compareRows.size} resolvers")
                    if (compareRows.all { it.optString("error").isNotBlank() }) {
                        Text(
                            "No resolver answered — this network seems to block outgoing UDP 53. The DoH tab runs over HTTPS and usually still works.",
                            color = NxAmber, fontSize = 12.sp,
                        )
                    }
                    if (compareIntercepted > 0) {
                        Text(
                            "$compareIntercepted of ${compareRows.size} replies were actually answered by $compareInterceptor — not by the resolver named. Your ISP is intercepting DNS queries on this network and answering them itself, so those NOERRORs are the interceptor's answers, not the resolver's.",
                            color = NxAmber, fontSize = 12.sp,
                        )
                    } else if (compareIdentical) {
                        Text(
                            "All resolvers returned the same answers — normal for CDN domains (same IPs worldwide).",
                            color = NxAmber, fontSize = 12.sp,
                        )
                    }
                    compareRows.forEach { row ->
                        Column {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(row.optString("provider"), fontWeight = FontWeight.SemiBold, fontSize = 13.sp, modifier = Modifier.weight(1f))
                                Text(
                                    row.optString("status").ifBlank { "no answer" },
                                    color = if (row.optString("error").isBlank()) NxGreen else NxRed,
                                    fontSize = 12.sp, fontWeight = FontWeight.Bold,
                                )
                                Text("  %.0f ms".format(row.optDouble("ms", 0.0)), color = NxMuted, fontSize = 12.sp)
                            }
                            val vals = row.optJSONArray("values")
                            if (vals != null && vals.length() > 0) {
                                val joined = (0 until vals.length()).joinToString(", ") { vals.optString(it) }
                                Text(
                                    joined,
                                    color = NxMuted, fontSize = 11.sp, fontFamily = FontFamily.Monospace,
                                    modifier = Modifier.clickable {
                                        clipboard.setText(AnnotatedString(joined))
                                        toastCopied(ctx)
                                    },
                                )
                            }
                            if (row.optBoolean("intercepted")) {
                                Text(
                                    "Answered by ${row.optString("answered_by")} — ISP interception, not this resolver",
                                    color = NxAmber, fontSize = 11.sp,
                                )
                            }
                            if (row.optString("error").isNotBlank()) {
                                Text(row.optString("error"), color = NxRed, fontSize = 11.sp)
                            }
                        }
                    }
                }
            }
        }

    }
}

@Composable
internal fun WhoisNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    var query by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var rows by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
    var raw by remember { mutableStateOf("") }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                FxField(
                    value = query, onValueChange = { query = it },
                    label = "Domain or IP", singleLine = true,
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
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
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

@Composable
internal fun ResponseNative() {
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
    var mode by remember { mutableStateOf("Single") }
    var panels by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var deep by remember { mutableStateOf<JSONObject?>(null) }
    var deepFilter by remember { mutableStateOf<String?>(null) }
    var chainText by remember { mutableStateOf<String?>(null) }
    var chainBusy by remember { mutableStateOf(false) }
    var redirectChain by remember { mutableStateOf<JSONObject?>(null) }
    var redirectBusy by remember { mutableStateOf(false) }
    var reverseIp by remember { mutableStateOf<JSONObject?>(null) }
    var reverseBusy by remember { mutableStateOf(false) }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                FxField(
                    value = host, onValueChange = { host = it },
                    label = "Host or URL", singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                FlowChips(
                    listOf("Single", "Compare HTTP-HTTPS", "Deep scan"),
                    setOf(mode),
                ) { mode = it.first() }
                if (mode == "Single") {
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalAlignment = Alignment.Bottom,
                    ) {
                        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text("SCHEME", color = NxMuted, fontSize = 11.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 1.sp)
                            FlowChips(listOf("https", "http"), setOf(scheme)) { scheme = it.first() }
                        }
                        FxField(
                            value = port, onValueChange = { port = it.filter { c -> c.isDigit() } },
                            label = "Port", singleLine = true,
                            modifier = Modifier.width(110.dp),
                        )
                    }
                    Text("Method", color = NxMuted, fontSize = 12.sp)
                    FlowChips(
                        listOf("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"),
                        setOf(method),
                    ) { picked -> method = picked.first() }
                    FxField(
                        value = proxy, onValueChange = { proxy = it },
                        label = "Proxy (optional) — any format: 1.2.3.4:8080 or socks5://…",
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                } else if (mode == "Compare HTTP-HTTPS") {
                    Text(
                        "Probes http://host:80 and https://host:443 independently and puts the two panels side by side — status, server, TLS, timing.",
                        color = NxMuted, fontSize = 12.sp,
                    )
                } else {
                    Text(
                        "Deep scan: fetches the page, then checks every resource it loads (scripts, styles, images — up to 60) and groups them by CDN, like the reference checker apps.",
                        color = NxMuted, fontSize = 12.sp,
                    )
                }
                Button(
                    onClick = {
                        busy = true; error = null; result = null; panels = emptyList()
                        deep = null; deepFilter = null; chainText = null
                        redirectChain = null; reverseIp = null
                        job = scope.launch {
                            val clean = host.trim().substringAfter("://").substringBefore("/")
                            if (mode == "Deep scan") {
                                val res = api("response_deep", arrayOf(host.trim()))
                                busy = false
                                if (res.optBoolean("ok")) deep = res
                                else error = res.optString("error", "deep scan failed")
                            } else if (mode == "Compare HTTP-HTTPS") {
                                val res = api("response_compare", arrayOf(clean))
                                busy = false
                                if (res.optBoolean("ok")) {
                                    val arr = res.optJSONArray("panels")
                                    if (arr != null) panels = (0 until arr.length()).map { arr.getJSONObject(it) }
                                } else {
                                    error = res.optString("error", "compare failed")
                                }
                            } else {
                                val res = api(
                                    "response_check",
                                    arrayOf(clean, scheme, port.toIntOrNull() ?: 0, proxy.trim(), method),
                                )
                                busy = false
                                if (res.optBoolean("ok")) result = res
                                else error = res.optString("error", "check failed")
                            }
                        }
                    },
                    enabled = !busy && host.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
                    shape = RoundedCornerShape(14.dp),
                ) { Text("Check", fontWeight = FontWeight.Bold) }
                BusyRow(busy, "Checking", onCancel = {
                    job?.cancel(); busy = false
                })
                ErrorCard(error)
            }
        }
        deep?.let { d ->
            item {
                FxCard {
                    Text("Deep scan — ${d.optInt("total")} resources", fontWeight = FontWeight.Bold)
                    Text(
                        "${d.optString("page")} · ${(d.optDouble("elapsed_ms", 0.0) / 1000).toInt()}s · tap a CDN to filter",
                        color = NxMuted, fontSize = 12.sp,
                    )
                    val counts = d.optJSONObject("cdn_counts")
                    if (counts != null) {
                        val names = mutableListOf<String>()
                        val iter = counts.keys()
                        while (iter.hasNext()) names.add(iter.next())
                        FlowChips(
                            names.sortedByDescending { counts.optInt(it) }
                                .map { "$it (${counts.optInt(it)})" },
                            setOfNotNull(deepFilter?.let { "$it (${counts.optInt(it)})" }),
                        ) { picked ->
                            val name = picked.first().substringBeforeLast(" (")
                            deepFilter = if (deepFilter == name) null else name
                        }
                    }
                }
            }
            val rows = d.optJSONArray("results")
            if (rows != null) {
                val all = (0 until rows.length()).map { rows.getJSONObject(it) }
                val shown = all.filter { row ->
                    val cdnName = row.optString("cdn").ifBlank { "Not detected" }
                    deepFilter == null || deepFilter == cdnName
                }
                items(shown) { row ->
                    FxCard {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            CodeChip(row.optInt("code").toString())
                            Column(Modifier.weight(1f)) {
                                Text(
                                    row.optString("url"),
                                    fontSize = 12.sp, fontFamily = FontFamily.Monospace, maxLines = 2,
                                )
                                Text(
                                    listOf(
                                        row.optString("cdn").ifBlank { "CDN: not detected" },
                                        row.optString("server"),
                                        row.optString("error"),
                                    ).filter { it.isNotBlank() }.joinToString(" · "),
                                    color = NxMuted, fontSize = 11.sp,
                                )
                            }
                            Text("${row.optInt("ms")} ms", color = NxMuted, fontSize = 11.sp)
                        }
                    }
                }
            }
        }
        panels.forEach { p ->
            item {
                FxCard {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        if (p.optBoolean("ok")) {
                            CodeChip(p.optInt("code").toString())
                        } else {
                            CodeChip("ERR")
                        }
                        Text(
                            "${p.optString("scheme").uppercase()} :${p.optInt("port")}",
                            fontWeight = FontWeight.Bold, fontSize = 14.sp,
                            modifier = Modifier.weight(1f),
                        )
                        Text("%.0f ms".format(p.optDouble("elapsed_ms", 0.0)), color = NxMuted, fontSize = 12.sp)
                    }
                    if (p.optBoolean("ok")) {
                        Kv("Server", p.optString("server").ifBlank { "Not Disclosed" })
                        if (p.optString("cdn").isNotBlank()) Kv("CDN", p.optString("cdn"))
                        if (p.optString("location").isNotBlank()) Kv("Redirect →", p.optString("location"), copyable = true)
                        Kv("Connection", p.optString("connection"))
                        if (p.optString("scheme") == "https") {
                            Kv("TLS handshake", if (p.optBoolean("tls_handshake")) "Done" else "Not completed")
                            if (p.optDouble("tls_ms", 0.0) > 0) Kv("TLS setup", "%.0f ms".format(p.optDouble("tls_ms", 0.0)))
                        }
                        if (p.optDouble("ttfb_ms", 0.0) > 0) Kv("TTFB", "%.0f ms".format(p.optDouble("ttfb_ms", 0.0)))
                    } else {
                        Text(p.optString("error").ifBlank { "no answer" }, color = NxRed, fontSize = 12.sp)
                    }
                }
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
                    val locLower = res.optString("location").lowercase()
                    val portalHints = listOf("filter.ncnd", "ncnd.", "captive", "portal", "wdp.", "hotspot", "splash", "blocked", "filter.")
                    if (portalHints.any { it in locLower }) {
                        Box(
                            Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(14.dp))
                                .background(NxRed.copy(alpha = 0.14f))
                                .padding(horizontal = 12.dp, vertical = 9.dp)
                        ) {
                            Text(
                                "PORTAL INTERCEPTION — this 302 is the ISP filter portal answering, not the target. Retest with HTTPS.",
                                color = NxRed, fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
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
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(
                            onClick = {
                                if (!redirectBusy) {
                                    redirectBusy = true
                                    scope.launch {
                                        val start = "${res.optString("scheme")}://${res.optString("host")}"
                                        val r = api("response_chain", arrayOf(start))
                                        redirectBusy = false
                                        if (r.optBoolean("ok")) redirectChain = r
                                        else error = r.optString("error", "chain failed")
                                    }
                                }
                            },
                            shape = RoundedCornerShape(12.dp),
                        ) { Text(if (redirectBusy) "Following…" else "Follow redirect chain", fontSize = 12.sp) }
                        if (res.optString("ip").isNotBlank()) {
                            OutlinedButton(
                                onClick = {
                                    if (!reverseBusy) {
                                        reverseBusy = true
                                        scope.launch {
                                            val r = api("reverse_ip", arrayOf(res.optString("ip")))
                                            reverseBusy = false
                                            if (r.optBoolean("ok")) reverseIp = r
                                            else error = r.optString("error", "reverse lookup failed")
                                        }
                                    }
                                },
                                shape = RoundedCornerShape(12.dp),
                            ) { Text(if (reverseBusy) "Looking up…" else "Domains on this IP", fontSize = 12.sp) }
                        }
                    }
                }
            }
            redirectChain?.let { chain ->
                item {
                    FxCard {
                        Text("Redirect chain — ${chain.optString("verdict")}", fontWeight = FontWeight.Bold, color = NxGreen)
                        val hops = chain.optJSONArray("hops")
                        if (hops != null) {
                            for (i in 0 until hops.length()) {
                                val hop = hops.getJSONObject(i)
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                                ) {
                                    CodeChip(hop.optInt("code").takeIf { it > 0 }?.toString() ?: "ERR")
                                    Column(Modifier.weight(1f)) {
                                        Text(hop.optString("host"), fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                        Text(
                                            listOf(hop.optString("ip"), hop.optString("provider"), hop.optString("server"), hop.optString("error"))
                                                .filter { it.isNotBlank() }.joinToString(" · "),
                                            color = NxMuted, fontSize = 11.sp,
                                        )
                                        if (hop.optString("location").isNotBlank()) {
                                            Text("→ ${hop.optString("location")}", color = NxMuted, fontSize = 11.sp, maxLines = 2)
                                        }
                                    }
                                    if (hop.optBoolean("portal")) {
                                        Box(
                                            Modifier
                                                .clip(RoundedCornerShape(50))
                                                .background(NxRed.copy(alpha = 0.18f))
                                                .padding(horizontal = 8.dp, vertical = 3.dp)
                                        ) {
                                            Text("PORTAL", color = NxRed, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                                        }
                                    }
                                }
                            }
                        }
                        Text(
                            "A PORTAL hop means the chain passed through an ISP filter/captive page - that hop is the network answering, not the site.",
                            color = NxMuted, fontSize = 11.sp,
                        )
                    }
                }
            }
            reverseIp?.let { rev ->
                item {
                    FxCard {
                        Text(
                            "${rev.optInt("total")} domains on ${rev.optString("ip")}",
                            fontWeight = FontWeight.Bold, color = NxGreen,
                        )
                        val bs = rev.optJSONObject("by_source")
                        if (bs != null) {
                            Text(
                                bs.keys().asSequence().map { k -> "$k · ${bs.optInt(k)}" }.joinToString("   "),
                                color = NxMuted, fontSize = 11.sp,
                            )
                        }
                        Text(
                            "Shared hosting/CDN addresses carry many unrelated domains - presence on the same IP does not mean same owner.",
                            color = NxMuted, fontSize = 11.sp,
                        )
                        val arr = rev.optJSONArray("hosts")
                        if (arr != null) {
                            val shown = (0 until minOf(arr.length(), 60)).map { arr.optString(it) }
                            shown.forEach { domain ->
                                Text(
                                    domain,
                                    fontFamily = FontFamily.Monospace, fontSize = 12.sp,
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clickable {
                                            clipboard.setText(AnnotatedString(domain))
                                            toastCopied(ctx)
                                        }
                                        .padding(vertical = 2.dp),
                                )
                            }
                            if (arr.length() > shown.size) {
                                Text("…and ${arr.length() - shown.size} more", color = NxMuted, fontSize = 11.sp)
                            }
                        }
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
                    if (res.optString("scheme") == "https") {
                        TextButton(onClick = {
                            if (chainText != null) {
                                chainText = null
                            } else if (!chainBusy) {
                                chainBusy = true
                                scope.launch {
                                    chainText = withContext(Dispatchers.IO) {
                                        com.finderx.app.net.TlsChain.fetch(
                                            res.optString("host"),
                                            res.optInt("port").takeIf { it > 0 } ?: 443,
                                        )
                                    }
                                    chainBusy = false
                                }
                            }
                        }) {
                            Text(
                                if (chainText != null) "Hide certificate chain" else "Full certificate chain",
                                color = NxGreen, fontSize = 12.sp,
                            )
                        }
                        if (chainBusy) Text("Loading chain…", color = NxMuted, fontSize = 12.sp)
                        chainText?.let {
                            Text(it, fontFamily = FontFamily.Monospace, fontSize = 11.sp)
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

@Composable
internal fun ProvidersNative() {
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
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                FxField(
                    value = ip, onValueChange = { ip = it },
                    label = "IP address", singleLine = true,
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
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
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
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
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

@Composable
internal fun ReverseNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    val ctx = LocalContext.current
    var query by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var res by remember { mutableStateOf<JSONObject?>(null) }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                FxField(
                    value = query, onValueChange = { query = it },
                    label = "IP address or domain", singleLine = true,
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
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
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

@Composable
internal fun CdnNative() {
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
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                FxField(
                    value = host, onValueChange = { host = it },
                    label = "Domain or IP address", singleLine = true,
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
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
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

@Composable
internal fun SyncNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var results by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var warnings by remember { mutableStateOf<List<String>>(emptyList()) }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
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
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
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

@Composable
@OptIn(ExperimentalLayoutApi::class)
internal fun HostListNative(title: String, hint: String, button: String, apiFn: String, resultKey: String) {
    val api = rememberApi()
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    var query by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var hosts by remember { mutableStateOf<List<String>>(emptyList()) }
    var sourceChips by remember { mutableStateOf<List<Pair<String, Boolean>>>(emptyList()) }
    var sourceErrors by remember { mutableStateOf<List<String>>(emptyList()) }
    var searched by remember { mutableStateOf(false) }
    var job by remember { mutableStateOf<kotlinx.coroutines.Job?>(null) }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            FxCard {
                FxField(
                    value = query, onValueChange = { query = it },
                    label = "", singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Text("Passive sources only — certificate logs, search indexes and archives. Nothing touches the target directly.",
                    color = NxMuted, fontSize = 12.sp)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = {
                            busy = true; error = null; hosts = emptyList(); sourceChips = emptyList(); sourceErrors = emptyList(); searched = false
                            job = scope.launch {
                                val r = api(apiFn, arrayOf(query.trim()))
                                busy = false
                                searched = true
                                if (r.optBoolean("ok")) {
                                    val arr = r.optJSONArray(resultKey)
                                    if (arr != null) hosts = (0 until arr.length()).map { arr.optString(it) }
                                    val bs = r.optJSONObject("by_source")
                                    val errs = r.optJSONObject("errors")
                                    if (bs != null) {
                                        if (errs != null) {
                                            sourceErrors = errs.keys().asSequence()
                                                .map { k -> "$k: ${errs.optString(k)}" }.toList()
                                        }
                                        sourceChips = bs.keys().asSequence().map { k ->
                                            val failed = errs?.has(k) == true
                                            val label = if (failed) "$k · failed" else "$k · ${bs.optInt(k)}"
                                            label to !failed
                                        }.toList()
                                    }
                                } else {
                                    error = r.optString("error", "search failed")
                                }
                            }
                        },
                        enabled = !busy && query.isNotBlank(),
                        colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
                        shape = RoundedCornerShape(12.dp),
                    ) { Text(button, fontWeight = FontWeight.Bold) }
                    if (apiFn == "dosu" && query.isNotBlank()) {
                        OutlinedButton(onClick = {
                            // Google blocks in-app scraping (JS/captcha),
                            // so the dork runs in the real browser where
                            // Google answers normally.
                            val dork = "site:*." + query.trim() + ".* OR inurl:" + query.trim()
                            val uri = android.net.Uri.parse(
                                "https://www.google.com/search?q=" +
                                    java.net.URLEncoder.encode(dork, "UTF-8"))
                            ctx.startActivity(
                                Intent(Intent.ACTION_VIEW, uri)
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                        }) { Text("Google dork") }
                    }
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
                if (sourceChips.isNotEmpty()) {
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        sourceChips.forEach { (label, ok) ->
                            Box(
                                Modifier
                                    .clip(RoundedCornerShape(50))
                                    .background(if (ok) AppThemeState.accentSoft else NxSurfaceHi)
                                    .padding(horizontal = 10.dp, vertical = 4.dp)
                            ) {
                                Text(
                                    label,
                                    color = if (ok) NxGreen else NxMuted,
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.SemiBold,
                                )
                            }
                        }
                    }
                    sourceErrors.forEach { line ->
                        Text(line, color = NxMuted, fontSize = 11.sp)
                    }
                }
            }
        }
        if (searched && !busy) {
            item {
                Text(
                    if (hosts.isNotEmpty()) "${hosts.size} found — tap to copy"
                    else "0 found — every source came back empty or failed (see chips above). Try again on a better connection.",
                    fontWeight = FontWeight.Bold,
                    color = if (hosts.isNotEmpty()) AppThemeState.text else NxMuted,
                    fontSize = 14.sp,
                )
            }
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

@Composable
internal fun RulesNative() {
    val api = rememberApi()
    val scope = rememberCoroutineScope()
    var rules by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var loaded by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    // editor state (editingIndex = -1 → adding a new rule)
    var editingIndex by remember { mutableStateOf<Int?>(null) }
    var fName by remember { mutableStateOf("") }
    var fDomains by remember { mutableStateOf("") }
    var fCidrs by remember { mutableStateOf("") }
    var fAsn by remember { mutableStateOf("") }
    var fHeaders by remember { mutableStateOf("") }

    fun reload(from: JSONObject?) {
        val arr = from?.optJSONArray("rules")
        if (arr != null) rules = (0 until arr.length()).map { arr.optJSONObject(it) ?: JSONObject() }
        loaded = true
    }

    LaunchedEffect(Unit) {
        reload(api("rules_list", emptyArray()))
    }

    fun saveAll(newRules: List<JSONObject>) {
        busy = true; error = null
        scope.launch {
            val payload = JSONArray()
            newRules.forEach { payload.put(it) }
            val res = api("rules_save", arrayOf(payload.toString()))
            busy = false
            if (res.optBoolean("ok")) {
                reload(res)
                editingIndex = null
            } else {
                error = res.optString("error", "save failed")
            }
        }
    }

    fun openEditor(index: Int?) {
        editingIndex = index ?: -1
        val r = index?.let { rules.getOrNull(it) }
        fName = r?.optString("name") ?: ""
        fun arrText(key: String): String {
            val a = r?.optJSONArray(key) ?: return ""
            return (0 until a.length()).joinToString(", ") { a.optString(it) }
        }
        fDomains = arrText("domains")
        fCidrs = arrText("cidrs")
        fAsn = arrText("asn")
        val h = r?.optJSONObject("headers")
        fHeaders = if (h != null) {
            h.keys().asSequence().joinToString("\n") { k -> "$k: ${h.optString(k)}" }
        } else ""
    }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            FxCard {
                Text(
                    "Your own CDN/provider signatures. A rule matches by hostname suffix, CIDR, response header or ASN holder — and then wins over the built-in detection everywhere (scanner, CDN finder, Response Analyzer).",
                    color = NxMuted, fontSize = 12.sp,
                )
                Button(
                    onClick = { openEditor(null) },
                    enabled = !busy && editingIndex == null,
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
                    shape = RoundedCornerShape(14.dp),
                ) { Text("Add a rule", fontWeight = FontWeight.Bold) }
                BusyRow(busy, "Saving")
                ErrorCard(error)
            }
        }
        if (editingIndex != null) {
            item {
                FxCard {
                    Text(
                        if (editingIndex == -1) "New rule" else "Edit rule",
                        fontWeight = FontWeight.Bold, color = NxGreen,
                    )
                    FxField(
                        value = fName, onValueChange = { fName = it },
                        label = "Name — e.g. Xenon Host", singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    FxField(
                        value = fDomains, onValueChange = { fDomains = it },
                        label = "Domains / host suffixes — comma separated",
                        modifier = Modifier.fillMaxWidth(),
                    )
                    FxField(
                        value = fCidrs, onValueChange = { fCidrs = it },
                        label = "CIDRs — comma separated",
                        modifier = Modifier.fillMaxWidth(),
                    )
                    FxField(
                        value = fAsn, onValueChange = { fAsn = it },
                        label = "ASN holder contains — comma separated",
                        modifier = Modifier.fillMaxWidth(),
                    )
                    FxField(
                        value = fHeaders, onValueChange = { fHeaders = it },
                        label = "Headers — one per line, Name: value",
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = {
                                fun splitCsv(s: String) = s.split(",")
                                    .map { it.trim() }.filter { it.isNotBlank() }
                                val rule = JSONObject().put("name", fName.trim())
                                if (fDomains.isNotBlank()) rule.put("domains", JSONArray(splitCsv(fDomains)))
                                if (fCidrs.isNotBlank()) rule.put("cidrs", JSONArray(splitCsv(fCidrs)))
                                if (fAsn.isNotBlank()) rule.put("asn", JSONArray(splitCsv(fAsn)))
                                val hdrs = JSONObject()
                                fHeaders.lines().forEach { line ->
                                    val parts = line.split(":", limit = 2)
                                    if (parts.size == 2 && parts[0].isNotBlank()) {
                                        hdrs.put(parts[0].trim(), parts[1].trim())
                                    }
                                }
                                if (hdrs.length() > 0) rule.put("headers", hdrs)
                                val idx = editingIndex ?: -1
                                val next = rules.toMutableList()
                                if (idx in next.indices) next[idx] = rule else next.add(rule)
                                saveAll(next)
                            },
                            enabled = !busy && fName.isNotBlank(),
                            colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
                            shape = RoundedCornerShape(12.dp),
                        ) { Text("Save rule", fontWeight = FontWeight.Bold) }
                        OutlinedButton(onClick = { editingIndex = null }) { Text("Cancel") }
                    }
                }
            }
        }
        if (loaded && rules.isEmpty() && editingIndex == null) {
            item {
                Text("No custom rules yet — tap “Add a rule” to teach FinderX a provider it doesn't know.",
                    color = NxMuted, fontSize = 13.sp)
            }
        }
        items(rules.size) { i ->
            val r = rules[i]
            FxCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(r.optString("name"), fontWeight = FontWeight.Bold, fontSize = 14.sp,
                        modifier = Modifier.weight(1f))
                    TextButton(onClick = { openEditor(i) }) { Text("Edit", color = NxGreen) }
                    TextButton(onClick = {
                        val next = rules.toMutableList().also { it.removeAt(i) }
                        saveAll(next)
                    }) { Text("Delete", color = NxRed) }
                }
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

@Composable
internal fun EngineSettingsNative() {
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
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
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
                        FlowChips(listOf("0", "1", "2", "3"), setOf(s.optInt("retries").toString())) {
                            set("retries", it.first())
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
                    FxField(
                        value = codesText, onValueChange = { codesText = it },
                        label = "Custom hit codes (comma separated)", singleLine = true,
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
                    FxField(
                        value = uaText, onValueChange = { uaText = it },
                        label = "User-Agent", singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedButton(onClick = { set("user_agent", JSONObject.quote(uaText)) }) {
                        Text("Save User-Agent")
                    }
                    FxField(
                        value = hostText, onValueChange = { hostText = it },
                        label = "Host header override (blank = none)", singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedButton(onClick = { set("host_header", JSONObject.quote(hostText)) }) {
                        Text("Save Host header")
                    }
                    FxField(
                        value = widthText, onValueChange = { widthText = it.filter { c -> c.isDigit() } },
                        label = "Force display width (0 = auto)", singleLine = true,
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
