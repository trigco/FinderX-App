package com.finderx.app

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.FileProvider
import java.io.File
import androidx.compose.animation.core.LinearEasing
import androidx.compose.foundation.Canvas
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.RepeatMode
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Checkbox
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Surface
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.composed
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.Animatable
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.text.font.Font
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

/** Accent theming: presets + Material You dynamic color (Android 12+).
 *  The whole app reads its accent through these getters, so one tap in
 *  Settings recolors every screen live. */
object AppThemeState {
    var palette by mutableStateOf(FX_PALETTES[0])
    var dynamic by mutableStateOf(false)
    var dynAccent by mutableStateOf(Color(0xFF2EEA8C))
    var dynSoft by mutableStateOf(Color(0xFF10301E))
    val accent: Color get() = if (dynamic) dynAccent else palette.accent
    val accentSoft: Color get() = if (dynamic) dynSoft else palette.soft
    val modeName: String get() = if (dynamic) "Dynamic" else palette.name
    /** Primary text tone - tuned per palette so type always sits right on
     *  its own background (warm white on Amber, cool white on Ocean...).
     *  The old scheme froze this at one grey for every palette. */
    val text: Color get() = if (dynamic) Color(0xFFE9EDEA) else palette.text
    /** Text drawn ON the accent (buttons, selected chips). Computed from
     *  the accent's luminance in dynamic mode; a palette constant else. */
    val onAccent: Color
        get() = if (dynamic) {
            if (dynAccent.luminance() > 0.45f) Color.Black else Color.White
        } else {
            palette.onAccent
        }
}

/** A full colour scheme — background, surfaces, borders, accent and text
 * tones all change together, like the big apps' Look & feel galleries.
 * Changing only the accent (the old presets) never changed the mood. */
data class FxPalette(
    val name: String,
    val bg: Color, val surface: Color, val surfaceHi: Color, val border: Color,
    val accent: Color, val soft: Color, val muted: Color,
    val text: Color, val onAccent: Color,
)

/** Manrope - the app's voice. Rounded, geometric, premium at small sizes;
 *  five weights bundled so hierarchy never fakes bold. */
val ManropeFamily = FontFamily(
    Font(R.font.manrope_regular, FontWeight.Normal),
    Font(R.font.manrope_medium, FontWeight.Medium),
    Font(R.font.manrope_semibold, FontWeight.SemiBold),
    Font(R.font.manrope_bold, FontWeight.Bold),
    Font(R.font.manrope_extrabold, FontWeight.ExtraBold),
)

val FX_PALETTES = listOf(
    FxPalette("Emerald Night", Color(0xFF050807), Color(0xFF101713), Color(0xFF1D2B22), Color(0xFF2C4034), Color(0xFF2EEA8C), Color(0xFF10301E), Color(0xFF9DB4A6), Color(0xFFEBF5EE), Color.Black),
    FxPalette("Ocean Deep", Color(0xFF04090F), Color(0xFF0D1A28), Color(0xFF183046), Color(0xFF27455E), Color(0xFF38BDF8), Color(0xFF0C2A3D), Color(0xFF9DB4C6), Color(0xFFE9F3FA), Color.Black),
    FxPalette("Lavender Dusk", Color(0xFF0A0714), Color(0xFF181231), Color(0xFF251C47), Color(0xFF3A2E63), Color(0xFFB79CFF), Color(0xFF2A1E4D), Color(0xFFB3A6D1), Color(0xFFF0EBFA), Color.Black),
    FxPalette("Amber Dusk", Color(0xFF100A04), Color(0xFF211710), Color(0xFF332416), Color(0xFF4A3520), Color(0xFFF5B04C), Color(0xFF3A2708), Color(0xFFC9B08A), Color(0xFFF8EFDD), Color.Black),
    FxPalette("Rosewood", Color(0xFF100509), Color(0xFF22101A), Color(0xFF331A29), Color(0xFF4A2739), Color(0xFFFB7185), Color(0xFF3D1220), Color(0xFFC7A3AF), Color(0xFFFAEBEF), Color.Black),
    FxPalette("Teal Lagoon", Color(0xFF03100F), Color(0xFF0B2623), Color(0xFF143834), Color(0xFF225049), Color(0xFF2DD4BF), Color(0xFF09332D), Color(0xFF9CC2BA), Color(0xFFE6F6F2), Color.Black),
    FxPalette("Crimson", Color(0xFF0F0507), Color(0xFF200D13), Color(0xFF30161F), Color(0xFF472631), Color(0xFFF87171), Color(0xFF3A1215), Color(0xFFC7A3A3), Color(0xFFFAECEC), Color.Black),
    FxPalette("Slate Mono", Color(0xFF0A0B0D), Color(0xFF16181C), Color(0xFF22252B), Color(0xFF363B44), Color(0xFF9FB4C7), Color(0xFF1E2A33), Color(0xFFA8B0BC), Color(0xFFECEFF3), Color.Black),
    FxPalette("Indigo Night", Color(0xFF070812), Color(0xFF12142A), Color(0xFF1E2142), Color(0xFF30355C), Color(0xFF818CF8), Color(0xFF1B1E3D), Color(0xFFAAAED0), Color(0xFFEBECF8), Color.Black),
    FxPalette("Coral Ember", Color(0xFF0F0705), Color(0xFF221209), Color(0xFF33200F), Color(0xFF4D3018), Color(0xFFFB923C), Color(0xFF3A1E08), Color(0xFFCCA98F), Color(0xFFF9EFE6), Color.Black),
    FxPalette("Arctic Mist", Color(0xFF06090B), Color(0xFF0F181E), Color(0xFF1A2831), Color(0xFF2A404C), Color(0xFF67E8F9), Color(0xFF0B2E38), Color(0xFF9FBEC7), Color(0xFFE9F6F9), Color.Black),
    FxPalette("Royal Gold", Color(0xFF0C0A05), Color(0xFF1B160C), Color(0xFF2A2210), Color(0xFF40351A), Color(0xFFFACC15), Color(0xFF33270A), Color(0xFFC6B78F), Color(0xFFF8F2DE), Color.Black),
)

fun applyPalette(palette: FxPalette) {
    AppThemeState.dynamic = false
    AppThemeState.palette = palette
}

/** Type system - one family (Manrope), strict roles. Headings are never
 *  improvised per screen again: H1 screen titles, H2 page sections,
 *  H3 card titles, Body running text, Value for data readouts, Label for
 *  the small caps field labels, Caption for quiet notes. Weights are part
 *  of the role: headings Bold/ExtraBold, values SemiBold, body Regular,
 *  emphasis Medium - nothing else anywhere. */
@Composable
internal fun FxH1(text: String, modifier: Modifier = Modifier, color: Color = NxInk) {
    Text(text, modifier, color = color, fontSize = 32.sp, fontWeight = FontWeight.ExtraBold, letterSpacing = (-0.6).sp)
}

@Composable
internal fun FxH2(text: String, modifier: Modifier = Modifier, color: Color = NxInk) {
    Text(text, modifier, color = color, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, letterSpacing = (-0.3).sp)
}

@Composable
internal fun FxCardTitle(text: String, modifier: Modifier = Modifier, color: Color = NxInk) {
    Text(text, modifier, color = color, fontSize = 17.sp, fontWeight = FontWeight.Bold)
}

@Composable
internal fun FxBody(text: String, modifier: Modifier = Modifier, color: Color = NxInk) {
    Text(text, modifier, color = color, fontSize = 14.sp, fontWeight = FontWeight.Normal, lineHeight = 20.sp)
}

@Composable
internal fun FxValue(text: String, modifier: Modifier = Modifier, color: Color = NxInk) {
    Text(text, modifier, color = color, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
}

@Composable
internal fun FxCaption(text: String, modifier: Modifier = Modifier, color: Color = NxMuted) {
    Text(text, modifier, color = color, fontSize = 12.sp, fontWeight = FontWeight.Medium, lineHeight = 17.sp)
}

@Composable
internal fun FxLabel(text: String, modifier: Modifier = Modifier, color: Color = NxMuted) {
    Text(text.uppercase(), modifier, color = color, fontSize = 11.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 1.1.sp)
}

/** Soft press: the surface dips a breath and springs back - the calm,
 *  physical feel of the big apps, instead of a hard ripple flash. */
internal fun Modifier.pressScale(interactionSource: MutableInteractionSource): Modifier = composed {
    val pressed by interactionSource.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (pressed) 0.98f else 1f,
        animationSpec = spring(dampingRatio = 0.82f, stiffness = 300f),
        label = "pressScale",
    )
    graphicsLayer { scaleX = scale; scaleY = scale }
}

/** Staggered entrance: the item fades and rises in on a soft spring,
 *  delayed a breath after the one above it, so a page assembles
 *  itself instead of appearing all at once. Each index animates only
 *  the first time it is seen - scrolling back never replays it. */
internal fun Modifier.staggerIn(index: Int, entered: MutableSet<Int>): Modifier = composed {
    val already = remember(index) { index in entered }
    val progress = remember(index) { Animatable(if (already) 1f else 0f) }
    LaunchedEffect(index) {
        if (!already) {
            delay((index * 45).coerceAtMost(360).toLong())
            progress.animateTo(1f, spring(dampingRatio = 0.82f, stiffness = 240f))
            entered.add(index)
        }
    }
    graphicsLayer {
        alpha = progress.value
        translationY = (1f - progress.value) * 28.dp.toPx()
        val sc = 0.97f + 0.03f * progress.value
        scaleX = sc
        scaleY = sc
    }
}

val NxGreen: Color get() = AppThemeState.accent
internal val NxInk: Color get() = AppThemeState.text
internal val NxOnAccent: Color get() = AppThemeState.onAccent
/** HCT tonal palette generated from the accent seed - the same
 *  colour science Material You uses, so every tone is a true
 *  Material tone of the seed, not a hand-mixed approximation. */
private var hctCacheSeed: Int = 0
private var hctCachePalette: com.google.android.material.color.utilities.TonalPalette? = null

internal fun hctTone(tone: Int): Color {
    val seed = AppThemeState.accent
    val argb = android.graphics.Color.argb(
        255,
        (seed.red * 255).toInt(),
        (seed.green * 255).toInt(),
        (seed.blue * 255).toInt(),
    )
    // Cached per seed: these getters run on every recomposition, and
    // regenerating a TonalPalette (HCT colour math) each access burned
    // real CPU on low-end phones while a scan was polling.
    val palette = hctCachePalette?.takeIf { hctCacheSeed == argb }
        ?: com.google.android.material.color.utilities.TonalPalette.fromInt(argb)
            .also { hctCacheSeed = argb; hctCachePalette = it }
    return Color(palette.tone(tone))
}

internal val NxBg: Color get() = hctTone(4)
internal val NxSurface: Color get() = hctTone(10)
internal val NxSurfaceHi: Color get() = hctTone(17)
internal val NxBorder: Color get() = hctTone(24)
val NxGreenSoft: Color get() = AppThemeState.accentSoft
internal val NxAmber = Color(0xFFF5A623)
internal val NxBlue = Color(0xFF58A6FF)
internal val NxMuted: Color get() = AppThemeState.palette.muted
internal val NxRed = Color(0xFFF47067)

// ------------------------------------------------------------------ tools

data class ToolDef(val id: String, val title: String, val sub: String, val native: Boolean, val icon: Int)

val ALL_TOOLS = listOf(
    ToolDef("scan", "Network Scanner", "IP · CIDR · range · wildcard · domain", true, R.drawable.ic_tool_scan),
    ToolDef("import", "Import & Scan File", "TXT / JSON / CSV / XLSX targets", true, R.drawable.ic_tool_import),
    ToolDef("scan", "Wildcard Range Scan", "e.g. 104.42.1xx.2xx", true, R.drawable.ic_tool_wildcard),
    ToolDef("providercidr", "Provider CIDR Ranges", "Scan a provider's official ranges", true, R.drawable.ic_tool_ranges),
    ToolDef("response", "Response Analyzer Pro", "One-shot HTTP/HTTPS check", true, R.drawable.ic_tool_response),
    ToolDef("cdn", "CDN / Content Delivery", "Find the CDN behind a site", true, R.drawable.ic_tool_cdn),
    ToolDef("reverse", "Reverse IP / Domain Lookup", "Co-hosted domains on an IP", true, R.drawable.ic_tool_reverse),
    ToolDef("ports", "Port Scanner", "TCP / UDP port checks", true, R.drawable.ic_tool_ports),
    ToolDef("dnslookup", "DNS Lookup Pro", "All record types + DNSSEC", true, R.drawable.ic_tool_dnslookup),
    ToolDef("whois", "WHOIS Pro", "RDAP · ASN · geo · PTR", true, R.drawable.ic_tool_whois),
    ToolDef("subdomains", "Subdomain Finder", "Passive sources + brute force", true, R.drawable.ic_tool_subdomains),
    ToolDef("dosu", "Dosu — Deep Keyword Finder", "Hosts matching a keyword", true, R.drawable.ic_tool_dosu),
    ToolDef("sync", "Sync Provider CIDRs", "Refresh built-in provider ranges", true, R.drawable.ic_tool_sync),
    ToolDef("providers", "Provider CIDR Database", "External provider intelligence", true, R.drawable.ic_tool_provider),
    ToolDef("history", "Scan History", "Everything you ran, newest first", true, R.drawable.ic_tool_history),
    ToolDef("appsettings", "Settings", "App + engine settings", true, R.drawable.ic_nav_settings),
    ToolDef("dnstest", "DNS Resolver Pro", "UDP / DoH / DoT resolver tests", true, R.drawable.ic_tool_resolver),
    ToolDef("saved", "Saved Scans", "Resume checkpoints", true, R.drawable.ic_tool_saved),
    ToolDef("rules", "Custom CDN / Provider Rules", "Your own detection rules", true, R.drawable.ic_tool_rules),
    ToolDef("providers", "External Provider DB", "Lookup + provider list", true, R.drawable.ic_tool_extdb),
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
    val haptics = LocalHapticFeedback.current
    val ctx = LocalContext.current
    var gridLayout by remember {
        mutableStateOf(
            ctx.getSharedPreferences("finderx_ui", android.content.Context.MODE_PRIVATE)
                .getString("tools_layout", "list") == "grid"
        )
    }
    val enteredTools = remember { mutableSetOf<Int>() }
    val density = androidx.compose.ui.platform.LocalDensity.current
    val navInset = with(density) {
        WindowInsets.navigationBars.getBottom(this).toDp()
    }
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp,
            bottom = 96.dp + navInset,
        ),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            Row(
                Modifier.staggerIn(0, enteredTools),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text("Tools", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
                    Text(
                        "Native screens call the same FinderX engine directly — no terminal.",
                        color = NxMuted, fontSize = 13.sp,
                    )
                }
                Row(
                    Modifier
                        .clip(RoundedCornerShape(50))
                        .background(NxSurfaceHi)
                        .padding(4.dp),
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    listOf(true to R.drawable.ic_view_grid, false to R.drawable.ic_view_list).forEach { (grid, icon) ->
                        val active = gridLayout == grid
                        Box(
                            Modifier
                                .size(38.dp)
                                .clip(RoundedCornerShape(50))
                                .background(if (active) NxGreen else Color.Transparent)
                                .clickable {
                                    gridLayout = grid
                                    ctx.getSharedPreferences("finderx_ui", android.content.Context.MODE_PRIVATE)
                                        .edit()
                                        .putString("tools_layout", if (grid) "grid" else "list")
                                        .apply()
                                },
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                painterResource(icon), contentDescription = null,
                                tint = if (active) NxOnAccent else NxMuted,
                                modifier = Modifier.size(19.dp),
                            )
                        }
                    }
                }
            }
            Spacer(Modifier.height(4.dp))
        }
        if (gridLayout) {
            itemsIndexed(ALL_TOOLS.chunked(2)) { rowIdx, rowTools ->
                Row(Modifier.animateItem(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    rowTools.forEachIndexed { colIdx, tool ->
                        val interaction = remember { MutableInteractionSource() }
                        Card(
                            colors = CardDefaults.cardColors(containerColor = NxSurface),
                            shape = RoundedCornerShape(24.dp),
                            modifier = Modifier
                                .weight(1f)
                                .staggerIn(1 + rowIdx * 2 + colIdx, enteredTools)
                                .height(172.dp)
                                .pressScale(interaction)
                                .clickable(interactionSource = interaction, indication = null) {
                                    haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                    onOpen(tool)
                                },
                        ) {
                            Column(
                                Modifier.padding(14.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                ToolIcon(tool.icon)
                                Text(tool.title, fontWeight = FontWeight.Medium, fontSize = 14.sp, maxLines = 2)
                                Text(tool.sub, color = NxMuted, fontSize = 11.sp, maxLines = 2)
                            }
                        }
                    }
                    if (rowTools.size == 1) Spacer(Modifier.weight(1f))
                }
            }
        } else {
        itemsIndexed(ALL_TOOLS) { idx, tool ->
            Card(
                colors = CardDefaults.cardColors(containerColor = NxSurface),
                shape = RoundedCornerShape(24.dp),
                modifier = Modifier
                    .animateItem()
                    .staggerIn(1 + idx, enteredTools)
                    .fillMaxWidth()
                    .clickable {
                        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        onOpen(tool)
                    },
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
}

@Composable
fun NativeToolScreen(
    tool: ToolDef,
    onBack: () -> Unit,
    onOpenConsole: () -> Unit,
    onOpenTool: (ToolDef) -> Unit = {},
) {
    Column(Modifier.fillMaxSize()) {
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(bottomStart = 26.dp, bottomEnd = 26.dp),
            color = NxSurface,
        ) {
            Row(
                Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 8.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                TextButton(onClick = onBack) { Text("‹ Tools", color = NxGreen) }
                ToolIcon(tool.icon, size = 40)
                FxH2(tool.title)
            }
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
            colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
            shape = RoundedCornerShape(14.dp),
        ) { Text("Open in Console", fontWeight = FontWeight.Bold) }
    }
}

// ------------------------------------------------------------------ shared

@Composable
internal fun FxCard(content: @Composable ColumnScope.() -> Unit) {
    Card(
        colors = CardDefaults.cardColors(containerColor = NxSurface),
        shape = RoundedCornerShape(28.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            content()
        }
    }
}

/** Premium filled input: small caps label above, soft filled box with a
 *  subtle border and 14dp corners — no floating-label notch, fixed rhythm.
 *  Replaces the stock outlined fields that looked dated and uneven. */
@Composable
internal fun FxField(
    value: String,
    onValueChange: (String) -> Unit,
    label: String = "",
    modifier: Modifier = Modifier,
    singleLine: Boolean = false,
    minLines: Int = 1,
    placeholder: String = "",
) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        if (label.isNotBlank()) {
            Text(label.uppercase(), color = NxMuted, fontSize = 11.sp,
                fontWeight = FontWeight.SemiBold, letterSpacing = 1.sp)
        }
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            singleLine = singleLine,
            minLines = if (singleLine) 1 else minLines,
            textStyle = TextStyle(color = Color(0xFFE6E6E6), fontSize = 15.sp),
            cursorBrush = SolidColor(NxGreen),
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(18.dp))
                .background(NxSurfaceHi)
                .border(1.dp, NxBorder, RoundedCornerShape(18.dp)),
            decorationBox = { inner ->
                Box(Modifier.padding(horizontal = 16.dp, vertical = 14.dp)) {
                    if (value.isEmpty() && placeholder.isNotBlank()) {
                        Text(placeholder, color = NxMuted, fontSize = 13.sp)
                    }
                    inner()
                }
            },
        )
    }
}

/** HTTP status / state as a small colored pill. */
@Composable
fun CodeChip(code: String) {
    val n = code.toIntOrNull()
    // Material 3 tonal container: the semantic colour at low alpha on
    // the surface, never a hard-coded dark fill - it stays harmonious
    // on every palette and dynamic colour, like Google's own chips.
    val fg = when {
        n != null && n in 200..299 -> NxGreen
        n != null && n in 300..399 -> NxAmber
        n != null && n >= 400 -> NxRed
        code.contains("DNS") || code.contains("PTR") -> NxBlue
        code.contains("TLS ok") -> NxGreen
        code.contains("timeout", ignoreCase = true) || code.contains("Reset") -> NxRed
        else -> NxMuted
    }
    val bg = fg.copy(alpha = 0.16f)
    Row(
        Modifier
            .clip(RoundedCornerShape(50))
            .background(bg)
            .border(1.dp, fg.copy(alpha = 0.35f), RoundedCornerShape(50))
            .padding(horizontal = 10.dp, vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Box(
            Modifier
                .size(7.dp)
                .clip(RoundedCornerShape(50))
                .background(fg)
        )
        Text(code, color = fg, fontWeight = FontWeight.Bold, fontSize = 11.5.sp, maxLines = 1)
    }
}

@Composable
internal fun Kv(label: String, value: String, copyable: Boolean = false) {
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
internal fun ErrorCard(error: String?) {
    if (error != null) {
        Card(
            colors = CardDefaults.cardColors(containerColor = NxRed.copy(alpha = 0.12f)),
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(error, color = NxRed, fontSize = 13.sp, modifier = Modifier.padding(12.dp))
        }
    }
}

@Composable
internal fun BusyRow(busy: Boolean, label: String = "Working", onCancel: (() -> Unit)? = null) {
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
            // Wavy indeterminate - the old segmented bar read as a
            // watchdog timer, not as work in progress.
            val infinite = rememberInfiniteTransition(label = "busyWave")
            val wave by infinite.animateFloat(
                initialValue = 0.08f,
                targetValue = 0.92f,
                animationSpec = infiniteRepeatable(
                    tween(1400, easing = FastOutSlowInEasing),
                    RepeatMode.Reverse,
                ),
                label = "busyWaveP",
            )
            WavyProgress(wave, Modifier.fillMaxWidth())
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("$label… ${formatEta(seconds)}", color = NxMuted, fontSize = 12.sp, modifier = Modifier.weight(1f))
                if (onCancel != null) {
                    TextButton(onClick = onCancel) { Text("Cancel", color = NxRed, fontSize = 12.sp) }
                }
            }
        }
    }
}

/** Writes a text file into the app's export folder and opens the share sheet. */
internal fun shareTextFile(ctx: Context, name: String, text: String) {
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

internal fun toastCopied(ctx: Context) {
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
internal fun rememberApi(): (suspend (String, Array<out Any>) -> JSONObject) {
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

/** Compact counts: 999, 1k, 1.1k, 12k, 100k, 1M - never a fixed 1000. */
internal fun formatCount(n: Int): String = when {
    n < 1000 -> "$n"
    n < 10000 -> {
        val v = n / 1000.0
        if (v % 1.0 == 0.0) "${v.toInt()}k" else String.format("%.1fk", v)
    }
    n < 1000000 -> "${n / 1000}k"
    else -> {
        val v = n / 1000000.0
        if (v % 1.0 == 0.0) "${v.toInt()}M" else String.format("%.1fM", v)
    }
}

internal val PROTOCOLS = listOf("http", "https", "ws", "wss", "udp", "ping", "dns", "doh", "dot")

internal fun formatEta(totalSec: Int): String = when {
    totalSec >= 3600 -> "${totalSec / 3600}h ${(totalSec % 3600) / 60}m"
    totalSec >= 60 -> "${totalSec / 60}m ${totalSec % 60}s"
    else -> "${totalSec}s"
}


/** Expressive-style wavy progress, drawn locally — the BOM's material3
 *  keeps LinearWavyProgressIndicator internal, so the scan screen uses
 *  this: a sine wave that fills to [progress] with a flowing phase. */
@Composable
internal fun WavyProgress(progress: Float, modifier: Modifier = Modifier) {
    val infinite = rememberInfiniteTransition(label = "wavy")
    val phase by infinite.animateFloat(
        initialValue = 0f,
        targetValue = (2 * Math.PI).toFloat(),
        animationSpec = infiniteRepeatable(tween(1100, easing = LinearEasing)),
        label = "wavyPhase",
    )
    Canvas(modifier.height(12.dp)) {
        val w = size.width
        val midY = size.height / 2f
        val amp = 2.4.dp.toPx()
        val waveLen = 30.dp.toPx()
        val stroke = 3.dp.toPx()
        drawLine(NxSurfaceHi, Offset(0f, midY), Offset(w, midY), strokeWidth = stroke, cap = StrokeCap.Round)
        val endX = w * progress.coerceIn(0f, 1f)
        if (endX > 0f) {
            val path = Path()
            var x = 0f
            path.moveTo(0f, midY + amp * kotlin.math.sin(phase))
            while (x < endX) {
                x = minOf(x + 2f, endX)
                path.lineTo(x, midY + amp * kotlin.math.sin(phase + x / waveLen * (2 * Math.PI).toFloat()))
            }
            drawPath(path, NxGreen, style = Stroke(width = stroke, cap = StrokeCap.Round))
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ScanNative() {
    val api = rememberApi()
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current
    var targets by rememberSaveable {
        mutableStateOf(
            com.finderx.app.python.FinderSession.pendingText.also {
                com.finderx.app.python.FinderSession.pendingText = null
            } ?: ""
        )
    }
    // Saveable: plain remember lost the protocol selection (and targets /
    // threads) whenever the tool page was recreated - leaving and
    // re-entering mid-scan reattached to the running scan showing
    // "0 selected" with default threads.
    var selectedList by rememberSaveable { mutableStateOf(emptyList<String>()) }
    val selected: Set<String> get() = selectedList.toSet()
    var threads by rememberSaveable { mutableStateOf(100f) }
    var threadsTouched by rememberSaveable { mutableStateOf(false) }
    var running by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var done by remember { mutableStateOf(0) }
    var total by remember { mutableStateOf(0) }
    var hitsCount by remember { mutableStateOf(0) }
    var errors by remember { mutableStateOf(0) }
    var elapsed by remember { mutableStateOf(0.0) }
    var hits by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var paused by remember { mutableStateOf(false) }
    var redirects by remember { mutableStateOf(0) }
    var otherCount by remember { mutableStateOf(0) }
    var recent by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var resultTab by rememberSaveable { mutableStateOf("Hits") }
    var recentCount by remember { mutableIntStateOf(0) }
    var selectedHit by remember { mutableStateOf<JSONObject?>(null) }
    var selectedResponse by remember { mutableStateOf<JSONObject?>(null) }
    var redirectSummary by remember { mutableStateOf("") }
    var portalRedirects by remember { mutableIntStateOf(0) }
    var portalTarget by remember { mutableStateOf("") }
    var checkpoint by remember { mutableStateOf<JSONObject?>(null) }
    var etaSec by remember { mutableStateOf(-1) }
    var ratePerSec by remember { mutableStateOf(-1.0) }

    LaunchedEffect(running) {
        if (!running) return@LaunchedEffect
        while (true) {
            // A transient bridge error must not kill the loop: the scan
            // service's own poller can finish the scan (and post its
            // notification) while this UI would otherwise freeze forever
            // on a stale "running" frame.
            val p = try {
                api("scan_poll", emptyArray())
            } catch (e: Exception) {
                delay(900)
                continue
            }
            done = p.optInt("done"); total = p.optInt("total")
            hitsCount = p.optInt("hits_count"); errors = p.optInt("errors")
            paused = p.optBoolean("paused")
            redirects = p.optInt("redirects"); otherCount = p.optInt("other")
            recentCount = p.optInt("recent_count", recent.size)
            val recentArr = p.optJSONArray("recent")
            if (recentArr != null && recentArr.length() > 0) {
                val first = recentArr.getJSONObject(0)
                val curFirst = recent.firstOrNull()
                if (recentArr.length() != recent.size ||
                    curFirst?.optString("host") != first.optString("host") ||
                    curFirst?.optString("code") != first.optString("code")
                ) {
                    recent = (0 until recentArr.length()).map { recentArr.getJSONObject(it) }
                }
            }
            val rt = p.optJSONObject("redirect_targets")
            portalRedirects = p.optInt("portal_redirects")
            portalTarget = p.optString("portal_target")
            redirectSummary = if (rt != null && rt.length() > 0) {
                val key = rt.keys().next()
                "$key (${rt.optInt(key)}×)"
            } else ""
            elapsed = p.optDouble("elapsed", 0.0)
            etaSec = if (p.isNull("eta_seconds")) -1 else p.optInt("eta_seconds", -1)
            ratePerSec = if (p.isNull("rate_per_sec")) -1.0 else p.optDouble("rate_per_sec", -1.0)
            val arr = p.optJSONArray("hits")
            if (arr != null && arr.length() != hits.size) {
                hits = (0 until arr.length()).map { arr.getJSONObject(it) }.reversed()
            }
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
            if (selectedList.isEmpty()) {
                val protos = p.optJSONArray("protocols")
                if (protos != null) {
                    selectedList = (0 until protos.length()).map { protos.optString(it) }
                        .filter { it in PROTOCOLS }
                }
            }
            if (!threadsTouched && p.optInt("threads") > 0) {
                threads = p.optInt("threads").toFloat()
            }
            running = true
        } else {
            if (!threadsTouched) {
                // Console parity: a threads value set in engine settings
                // (CFG) is what the .py scan uses; the app slider used to
                // ignore it and always start at 100.
                val cfgThreads = api("settings_get", emptyArray())
                    .optJSONObject("settings")?.optInt("threads") ?: 0
                if (cfgThreads > 0) threads = cfgThreads.coerceIn(10, 500).toFloat()
            }
            val ck = api("scan_checkpoint", emptyArray())
            if (ck.optBoolean("available")) checkpoint = ck
        }
    }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (!running && checkpoint?.optBoolean("available") == true) {
            item {
                FxCard {
                    Text("Unfinished scan", fontWeight = FontWeight.Bold)
                    Text(
                        "${checkpoint?.optString("label")} — ${checkpoint?.optInt("done")} / " +
                            "${checkpoint?.optInt("total")} checks done, ${checkpoint?.optInt("hits")} hits so far",
                        color = NxMuted, fontSize = 12.sp,
                    )
                    Button(
                        onClick = {
                            scope.launch {
                                val res = api("scan_resume", emptyArray())
                                if (res.optBoolean("ok")) {
                                    total = res.optInt("total")
                                    checkpoint = null
                                    running = true
                                    com.finderx.app.python.FinderSession.startNativeScanWatch(ctx)
                                } else {
                                    error = res.optString("error", "could not resume")
                                }
                            }
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
                        shape = RoundedCornerShape(12.dp),
                    ) { Text("Resume scan", fontWeight = FontWeight.Bold) }
                }
            }
        }
        item {
            FxCard {
                FxField(
                    value = targets,
                    onValueChange = { targets = it },
                    label = "Targets",
                    placeholder = "IP, CIDR, range, wildcard, domain — one per line",
                    minLines = 3,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    ActionChip(R.drawable.ic_paste, "Paste") {
                        clipboard.getText()?.text?.takeIf { it.isNotBlank() }?.let { pasted ->
                            targets = if (targets.isBlank()) pasted else targets.trimEnd() + "\n" + pasted
                        }
                    }
                    ActionChip(R.drawable.ic_close, "Clear") { targets = "" }
                }
                val cidrIp = Regex("""\b(?:\d{1,3}\.){3}\d{1,3}\b""")
                    .find(targets)?.value
                if (cidrIp != null) {
                    Text("Expand $cidrIp as a block:", color = NxMuted, fontSize = 12.sp)
                    FlowChips(
                        listOf("/32 host", "/24", "/22", "/20", "/16", "/8"),
                        emptySet(),
                    ) { picked ->
                        val prefix = picked.first().substringBefore(" ")
                        val lines = targets.lines().toMutableList()
                        val idx = lines.indexOfFirst { it.contains(cidrIp) }
                        if (idx >= 0) {
                            lines[idx] = lines[idx].replace(
                                Regex("""(\b(?:\d{1,3}\.){3}\d{1,3})(/\d{1,2})?\b"""),
                                "$cidrIp$prefix",
                            )
                            targets = lines.joinToString("\n")
                        }
                    }
                }
                Text("Protocols — ${selected.size} selected", color = NxMuted, fontSize = 12.sp)
                FlowChips(PROTOCOLS, selected, multi = true) { picked -> selectedList = picked.toList() }
                Text("Threads — ${threads.toInt()}", color = NxMuted, fontSize = 12.sp)
                Slider(
                    value = threads,
                    onValueChange = { threads = it; threadsTouched = true },
                    valueRange = 10f..500f,
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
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
                        colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
                        shape = RoundedCornerShape(50),
                        modifier = Modifier.height(50.dp),
                    ) { Text("Start scan", fontWeight = FontWeight.Bold) }
                    if (running) {
                        OutlinedButton(onClick = {
                            scope.launch {
                                if (paused) api("scan_unpause", emptyArray()) else api("scan_pause", emptyArray())
                                paused = !paused
                            }
                        }) { Text(if (paused) "Resume" else "Pause") }
                        OutlinedButton(onClick = { scope.launch { api("scan_stop", emptyArray()) } }) {
                            Text("Stop")
                        }
                    }
                    if (!running && total > 0) {
                        OutlinedButton(onClick = {
                            scope.launch {
                                val res = api("scan_restart", emptyArray())
                                if (res.optBoolean("ok")) {
                                    total = res.optInt("total")
                                    done = 0; hitsCount = 0; errors = 0; hits = emptyList()
                                    recent = emptyList(); redirects = 0; otherCount = 0
                                    portalRedirects = 0; portalTarget = ""
                                    running = true
                                    com.finderx.app.python.FinderSession.startNativeScanWatch(ctx)
                                } else {
                                    error = res.optString("error", "could not restart")
                                }
                            }
                        }) { Text("Restart scan") }
                    }
                    if (hits.isNotEmpty()) {
                        ActionChip(R.drawable.ic_share, "Share hits") {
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
                        }
                    }
                }
                if (hits.isNotEmpty()) {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        ActionChip(R.drawable.ic_copy, "Copy all") {
                            val text = hits.joinToString("\n") { h ->
                                "%s://%s:%s %s %s".format(
                                    h.optString("scheme"), h.optString("host"), h.optString("port"),
                                    h.optString("code"),
                                    h.optString("provider").ifBlank { h.optString("cdn") },
                                )
                            }
                            clipboard.setText(AnnotatedString(text))
                            toastCopied(ctx)
                        }
                        listOf("txt", "json", "csv").forEach { fmt ->
                            ActionChip(R.drawable.ic_export, "Export .$fmt") {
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
                            }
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
                    WavyProgress(progress = animatedProgress, modifier = Modifier.fillMaxWidth())
                    Text(
                        "$done / $total checks · $hitsCount hits · $errors errors · ${formatEta(elapsed.toInt())}" +
                            (if (ratePerSec > 0) " · $ratePerSec/s" else "") +
                            if (etaSec > 0) " · ~${formatEta(etaSec)} left" else "",
                        color = NxMuted, fontSize = 12.sp,
                    )
                    if (running && done == 0) {
                        Text(
                            "Working — silent hosts only answer after a full timeout, so first results can take a while on dead ranges.",
                            color = NxMuted, fontSize = 11.sp,
                        )
                    }
                    if (paused) {
                        Text("Paused — progress is saved; Resume continues where it stopped.", color = NxAmber, fontSize = 12.sp)
                    }
                    if (recent.isNotEmpty() || redirects > 0 || otherCount > 0) {
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            listOf(
                                Triple("Hits $hitsCount", NxGreen, 0.16f),
                                Triple("Redirects $redirects", NxAmber, 0.16f),
                                Triple("Other $otherCount", NxInk, 0.10f),
                                Triple("Errors $errors", NxRed, 0.16f),
                            ).forEach { (label, tint, alpha) ->
                                Box(
                                    Modifier
                                        .clip(RoundedCornerShape(50))
                                        .background(tint.copy(alpha = alpha))
                                        .border(1.dp, tint.copy(alpha = 0.35f), RoundedCornerShape(50))
                                        .padding(horizontal = 10.dp, vertical = 4.dp),
                                ) {
                                    Text(label, fontSize = 11.sp, fontWeight = FontWeight.SemiBold, color = tint, maxLines = 1)
                                }
                            }
                        }
                        if (portalRedirects > 0) {
                            Box(
                                Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(14.dp))
                                    .background(NxRed.copy(alpha = 0.14f))
                                    .border(1.dp, NxRed.copy(alpha = 0.4f), RoundedCornerShape(14.dp))
                                    .padding(horizontal = 12.dp, vertical = 9.dp)
                            ) {
                                Text(
                                    "PORTAL INTERCEPTION — $portalRedirects redirects land on $portalTarget. " +
                                        "IP and domain HTTP alike are being answered by the ISP portal, not the targets. " +
                                        "Trust HTTPS results only on this network.",
                                    color = NxRed, fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
                                )
                            }
                        } else if (redirectSummary.isNotBlank()) {
                            Text(
                                "Most redirects → $redirectSummary. A wall of identical redirect targets usually means the ISP is intercepting.",
                                color = NxMuted, fontSize = 11.sp,
                            )
                        }
                    }
                }
            }
        }
        if (hits.isNotEmpty() || recent.isNotEmpty()) {
            item {
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(50))
                        .background(NxSurfaceHi)
                        .padding(4.dp),
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    listOf("Hits", "Responses").forEach { tab ->
                        val active = resultTab == tab
                        Box(
                            Modifier
                                .weight(1f)
                                .clip(RoundedCornerShape(50))
                                .background(if (active) NxGreen else Color.Transparent)
                                .clickable { resultTab = tab }
                                .padding(vertical = 9.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            Text(
                                if (tab == "Hits") "Hits (${formatCount(hitsCount)})" else "Responses (${formatCount(maxOf(recentCount, recent.size))})",
                                fontWeight = FontWeight.Bold, fontSize = 13.sp,
                                color = if (active) Color.Black else NxMuted,
                            )
                        }
                    }
                }
            }
        }
        if (resultTab == "Responses") {
            itemsIndexed(recent, key = { i, row -> "$i-${row.optString("scheme")}-${row.optString("host")}-${row.optString("port")}" }) { _, row ->
                Card(
                    colors = CardDefaults.cardColors(containerColor = NxSurface),
                    shape = RoundedCornerShape(16.dp),
                    border = BorderStroke(1.dp, NxBorder),
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { selectedResponse = row },
                ) {
                    Row(
                        Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Text(
                                    row.optString("scheme").uppercase(),
                                    color = NxGreen, fontWeight = FontWeight.Bold, fontSize = 11.sp,
                                )
                                Text(
                                    row.optString("host"),
                                    fontWeight = FontWeight.SemiBold, fontSize = 13.sp,
                                    maxLines = 1,
                                    overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
                                    modifier = Modifier.weight(1f, fill = false),
                                )
                                val prov = row.optString("provider")
                                if (prov.isNotBlank()) {
                                    Box(
                                        Modifier
                                            .clip(RoundedCornerShape(50))
                                            .background(NxSurfaceHi)
                                            .padding(horizontal = 8.dp, vertical = 3.dp),
                                    ) {
                                        Text(prov, color = NxMuted, fontSize = 10.sp, fontWeight = FontWeight.Medium, maxLines = 1)
                                    }
                                }
                            }
                        }
                        val kind = row.optString("kind")
                        if (kind == "hit" && row.optString("code") == "200") {
                            VerifiedBadge()
                        } else {
                            StatusPill(shortOutcome(row.optString("code")), kind)
                        }
                    }
                }
            }
        }
        if (resultTab == "Hits") {
        itemsIndexed(hits, key = { i, h -> "$i-${h.optString("scheme")}-${h.optString("host")}-${h.optString("port")}" }) { _, h ->
            Card(
                colors = CardDefaults.cardColors(containerColor = NxSurface),
                shape = RoundedCornerShape(16.dp),
                border = BorderStroke(1.dp, NxBorder),
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { selectedHit = h },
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
                        val hcode = h.optString("code").ifBlank { h.optString("state") }
                        if (hcode == "200") {
                            VerifiedBadge()
                        } else {
                            CodeChip(shortOutcome(hcode))
                        }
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
                    val probes = h.optJSONObject("probes")
                    if (probes != null && probes.length() > 0) {
                        ProbePills(probes)
                    }
                }
            }
        }
        }
    }
    selectedHit?.let { h ->
        HitDetailSheet(h, onDismiss = { selectedHit = null })
    }
    selectedResponse?.let { row ->
        ResponseDetailSheet(row, onDismiss = { selectedResponse = null })
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ResponseDetailSheet(row: JSONObject, onDismiss: () -> Unit) {
    val api = rememberApi()
    val clipboard = LocalClipboardManager.current
    val ctx = LocalContext.current
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var detail by remember { mutableStateOf<JSONObject?>(null) }
    var loading by remember { mutableStateOf(true) }
    val host = row.optString("host")
    val scheme = row.optString("scheme").ifBlank { "https" }
    LaunchedEffect(host, scheme) {
        val res = api("response_check", arrayOf(host, scheme, row.optInt("port")))
        loading = false
        if (res.optBoolean("ok")) detail = res
    }
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = NxSurface,
        shape = RoundedCornerShape(topStart = 30.dp, topEnd = 30.dp),
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(horizontal = 20.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Column(Modifier.weight(1f)) {
                    Text(host, fontWeight = FontWeight.ExtraBold, fontSize = 18.sp, fontFamily = FontFamily.Monospace)
                    Text("$scheme://${host}:${row.optString("port")}", color = NxMuted, fontSize = 12.sp, fontFamily = FontFamily.Monospace)
                }
                StatusPill(shortOutcome(row.optString("code")), row.optString("kind"))
            }
            if (loading) {
                BusyRow(true, "Loading full detail…")
            }
            val d = detail
            if (d != null) {
                val fields = listOf(
                    "Response" to d.optString("code"),
                    "IP" to d.optString("ip"),
                    "Provider" to d.optString("provider"),
                    "CDN" to d.optString("cdn"),
                    "Server" to d.optString("server"),
                    "Redirect →" to d.optString("location"),
                    "Elapsed" to (d.opt("elapsed_ms")?.takeIf { it != JSONObject.NULL }?.let { "$it ms" } ?: ""),
                    "TLS" to d.optString("tls_version"),
                    "ASN" to listOf(d.optString("asn"), d.optString("asn_holder")).filter { it.isNotBlank() }.joinToString(" · "),
                ).filter { it.second.isNotBlank() }
                fields.forEach { (label, value) ->
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(14.dp))
                            .background(NxSurfaceHi)
                            .clickable {
                                clipboard.setText(AnnotatedString(value))
                                toastCopied(ctx)
                            }
                            .padding(horizontal = 14.dp, vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(label, color = NxMuted, fontSize = 12.sp, modifier = Modifier.width(110.dp))
                        Text(value, fontSize = 13.sp, fontFamily = FontFamily.Monospace, modifier = Modifier.weight(1f))
                        Text("Copy", color = NxGreen, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
            OutlinedButton(
                onClick = onDismiss,
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier.fillMaxWidth().height(50.dp),
            ) { Text("Close") }
            Spacer(Modifier.height(12.dp))
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun HitDetailSheet(h: JSONObject, onDismiss: () -> Unit) {
    val clipboard = LocalClipboardManager.current
    val ctx = LocalContext.current
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val code = h.optString("code").ifBlank { h.optString("state") }
    val url = "%s://%s:%s".format(h.optString("scheme"), h.optString("host"), h.optString("port"))
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = NxSurface,
        shape = RoundedCornerShape(topStart = 30.dp, topEnd = 30.dp),
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(horizontal = 20.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Column(Modifier.weight(1f)) {
                    Text(h.optString("host"), fontWeight = FontWeight.ExtraBold, fontSize = 18.sp, fontFamily = FontFamily.Monospace)
                    Text(url, color = NxMuted, fontSize = 12.sp, fontFamily = FontFamily.Monospace)
                }
                if (code == "200") VerifiedBadge() else CodeChip(shortOutcome(code))
            }
            val fields = listOf(
                "Response" to code,
                "Scheme" to h.optString("scheme").uppercase(),
                "Port" to h.optString("port"),
                "IP" to h.optString("ip"),
                "Provider" to h.optString("provider").ifBlank { h.optString("ip_provider") },
                "CDN" to h.optString("cdn"),
                "Server" to h.optString("server"),
                "Redirect →" to h.optString("location"),
                "Elapsed" to (h.opt("elapsed_ms")?.takeIf { it != JSONObject.NULL }?.let { "$it ms" } ?: ""),
                "TLS state" to h.optString("tls_state"),
                "TLS version" to h.optString("tls_version"),
                "TLS cipher" to h.optString("tls_cipher"),
                "Cert status" to h.optString("cert_status"),
                "SNI" to h.optString("tls_sni"),
                "Host mode" to h.optString("host_mode"),
            ).filter { it.second.isNotBlank() && it.second != "0" }
            fields.forEach { (label, value) ->
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(14.dp))
                        .background(NxSurfaceHi)
                        .clickable {
                            clipboard.setText(AnnotatedString(value))
                            toastCopied(ctx)
                        }
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(label, color = NxMuted, fontSize = 12.sp, modifier = Modifier.width(110.dp))
                    Text(value, fontSize = 13.sp, fontFamily = FontFamily.Monospace, modifier = Modifier.weight(1f))
                    Text("Copy", color = NxGreen, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                }
            }
            val probes = h.optJSONObject("probes")
            if (probes != null && probes.length() > 0) {
                Text("DNS probes", fontWeight = FontWeight.Bold, color = NxGreen)
                ProbePills(probes)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    onClick = {
                        clipboard.setText(AnnotatedString(url))
                        toastCopied(ctx)
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.weight(1f).height(50.dp),
                ) { Text("Copy URL", fontWeight = FontWeight.Bold) }
                OutlinedButton(
                    onClick = onDismiss,
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.weight(1f).height(50.dp),
                ) { Text("Close") }
            }
            Spacer(Modifier.height(12.dp))
        }
    }
}

// ------------------------------------------------------------------ DNS test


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
            .padding(start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        FxCard {
            FxField(
                value = domain, onValueChange = { domain = it },
                label = "Domain", singleLine = true,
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
                colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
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


// ------------------------------------------------------------------ response


/** Simple wrapping chip row used by the method picker. */
@Composable
@OptIn(ExperimentalLayoutApi::class)
internal fun FlowChips(
    options: List<String>,
    selected: Set<String>,
    multi: Boolean = false,
    onPick: (Set<String>) -> Unit,
) {
    // FlowRow, not fixed chunked rows: a fixed 5-per-row grid squeezed
    // chips into letter-by-letter columns on narrow phones (his OPENDNS
    // screenshot). Chips now keep their natural width and wrap whole.
    val haptics = LocalHapticFeedback.current
    FlowRow(
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        options.forEach { opt ->
            val isSel = opt in selected
            val interaction = remember { MutableInteractionSource() }
            val chipBg by animateColorAsState(
                if (isSel) NxGreen.copy(alpha = 0.16f) else NxInk.copy(alpha = 0.06f),
                animationSpec = tween(420, easing = FastOutSlowInEasing), label = "chipBg",
            )
            val chipBorder by animateColorAsState(
                if (isSel) NxGreen.copy(alpha = 0.45f) else NxInk.copy(alpha = 0.14f),
                animationSpec = tween(420, easing = FastOutSlowInEasing), label = "chipBorder",
            )
            Box(
                Modifier
                    .clip(RoundedCornerShape(50))
                    .background(chipBg)
                    .border(1.dp, chipBorder, RoundedCornerShape(50))
                    .pressScale(interaction)
                    .clickable(interactionSource = interaction, indication = null) {
                        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        onPick(
                            if (multi) {
                                if (isSel) selected - opt else selected + opt
                            } else {
                                setOf(opt)
                            }
                        )
                    }
                    .padding(horizontal = 16.dp, vertical = 9.dp),
            ) {
                Text(
                    opt.uppercase(),
                    fontSize = 12.sp,
                    fontWeight = if (isSel) FontWeight.Bold else FontWeight.Medium,
                    color = if (isSel) NxGreen else NxMuted,
                    maxLines = 1,
                )
            }
        }
    }
}

/** Premium verified pill for clean 200 hits: check + "200 OK" +
 *  a small VERIFIED tag, in a soft emerald tonal chip. */
@Composable
fun VerifiedBadge() {
    Row(
        Modifier
            .clip(RoundedCornerShape(50))
            .background(NxGreen.copy(alpha = 0.16f))
            .border(1.dp, NxGreen.copy(alpha = 0.45f), RoundedCornerShape(50))
            .padding(horizontal = 9.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(5.dp),
    ) {
        Icon(
            painterResource(R.drawable.ic_check),
            contentDescription = null,
            tint = NxGreen,
            modifier = Modifier.size(12.dp),
        )
        Text("200 OK", color = NxGreen, fontWeight = FontWeight.Bold, fontSize = 11.sp)
        Text(
            "VERIFIED",
            color = NxGreen.copy(alpha = 0.75f),
            fontWeight = FontWeight.Bold,
            fontSize = 8.5.sp,
            letterSpacing = 0.8.sp,
        )
    }
}

/** The DNS probe battery (engine 6.0.45): one pill per probe -
 *  A / NS / TXT / RND / DPI / EDNS / NXD - green with a check when the
 *  server passed, muted red with a cross when it did not. A full
 *  A perfect score earns the server a FULL ACTIVE pill, so a user
 *  can tell a complete resolver from a bare listener at a glance. An
 *  unjudged probe (null, e.g. DPI without a DoH reference) renders as
 *  a neutral pill and stays out of the score. (Was: 6/6 earns the
 *  server a FULL ACTIVE pill, so a user can tell a
 *  complete resolver from a bare listener at a glance. */
@Composable
fun ProbePills(probes: JSONObject) {
    val keys = listOf("A", "NS", "TXT", "RND", "DPI", "EDNS", "NXD")
    val score = probes.optString("score")
    FlowRow(horizontalArrangement = Arrangement.spacedBy(5.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
        keys.forEach { k ->
            if (probes.has(k) && probes.isNull(k)) {
                // Unjudged probe (e.g. DPI with no DoH reference
                // reachable): a neutral pill, never a guessed fail.
                Box(
                    Modifier
                        .clip(RoundedCornerShape(50))
                        .background(NxSurfaceHi)
                        .border(1.dp, NxBorder, RoundedCornerShape(50))
                        .padding(horizontal = 7.dp, vertical = 3.dp),
                ) {
                    Text("$k —", color = NxMuted, fontWeight = FontWeight.Bold, fontSize = 9.5.sp)
                }
            } else if (probes.has(k)) {
                val pass = probes.optBoolean(k)
                val c = if (pass) NxGreen else NxRed
                Row(
                    Modifier
                        .clip(RoundedCornerShape(50))
                        .background(c.copy(alpha = if (pass) 0.14f else 0.10f))
                        .border(1.dp, c.copy(alpha = 0.35f), RoundedCornerShape(50))
                        .padding(horizontal = 7.dp, vertical = 3.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(3.dp),
                ) {
                    Icon(
                        painterResource(if (pass) R.drawable.ic_check else R.drawable.ic_close),
                        contentDescription = null,
                        tint = c,
                        modifier = Modifier.size(9.dp),
                    )
                    Text(k, color = c, fontWeight = FontWeight.Bold, fontSize = 9.5.sp)
                }
            }
        }
        if (score.isNotBlank()) {
            val full = score.substringBefore("/").trim() == score.substringAfter("/").trim() &&
                score.substringBefore("/").trim() != "0"
            Box(
                Modifier
                    .clip(RoundedCornerShape(50))
                    .background(if (full) NxGreen.copy(alpha = 0.18f) else NxSurfaceHi)
                    .border(1.dp, if (full) NxGreen.copy(alpha = 0.45f) else NxBorder, RoundedCornerShape(50))
                    .padding(horizontal = 8.dp, vertical = 3.dp),
            ) {
                Text(
                    if (full) "$score · FULL ACTIVE" else score,
                    color = if (full) NxGreen else NxMuted,
                    fontWeight = FontWeight.Bold, fontSize = 9.5.sp,
                )
            }
        }
    }
}

/** Small tonal pill for a scan outcome, tinted by kind - sits at the
 *  right edge of a response row like the Hits tab's code chip. */
@Composable
fun StatusPill(label: String, kind: String) {
    val c = when (kind) {
        "hit" -> NxGreen
        "redirect" -> NxAmber
        "error" -> NxRed
        else -> NxMuted
    }
    Box(
        Modifier
            .clip(RoundedCornerShape(50))
            .background(c.copy(alpha = 0.15f))
            .border(1.dp, c.copy(alpha = 0.4f), RoundedCornerShape(50))
            .padding(horizontal = 9.dp, vertical = 4.dp),
    ) {
        Text(
            label, color = c, fontWeight = FontWeight.Bold, fontSize = 11.sp, maxLines = 1,
            overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
            modifier = Modifier.widthIn(max = 150.dp),
        )
    }
}

/** A real tappable chip for small actions (Paste, Copy, Export,
 *  Share): tonal pill + icon + label, so nobody has to guess that a
 *  bare word is a button. Colours come from the theme roles, so it
 *  follows every palette and dynamic colour. */
@Composable
fun ActionChip(icon: Int, label: String, onClick: () -> Unit) {
    val inter = remember { MutableInteractionSource() }
    Row(
        Modifier
            .clip(RoundedCornerShape(50))
            .background(NxSurfaceHi)
            .border(1.dp, NxBorder, RoundedCornerShape(50))
            .pressScale(inter)
            .clickable(interactionSource = inter, indication = null, onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Icon(painterResource(icon), contentDescription = null, tint = NxInk, modifier = Modifier.size(14.dp))
        Text(label, color = NxInk, fontWeight = FontWeight.SemiBold, fontSize = 12.5.sp, maxLines = 1)
    }
}

/** Short, human outcome labels for scan rows: the engine's raw codes
 *  (TCP_CONNECT_TIMEOUT and friends) are too long for a result row. */
fun shortOutcome(code: String): String = when (code) {
    "TCP_CONNECT_TIMEOUT" -> "Timeout"
    "TCP_CONNECT_REFUSED", "CONNECTION_REFUSED" -> "Refused"
    "TCP_CONNECT_ERROR" -> "Connect error"
    "TLS_HANDSHAKE_FAILED", "TLS_ERROR", "TLS_FAIL" -> "TLS failed"
    "DNS_ERROR", "DNS_FAIL", "DNS_NO_ANSWER" -> "DNS failed"
    "TIMEOUT", "READ_TIMEOUT" -> "Timeout"
    "TLS_HANDSHAKED_NO_HTTP" -> "TLS ok, no HTTP"
    else -> when {
        code.contains("connection reset", ignoreCase = true) -> "Reset"
        code.contains("handshake timeout", ignoreCase = true) -> "TLS timeout"
        code.contains("timeout", ignoreCase = true) -> "Timeout"
        code.contains("refused", ignoreCase = true) -> "Refused"
        code.length > 14 && code.all { it.isUpperCase() || it == '_' || it.isDigit() } ->
            code.split('_').joinToString(" ") { w -> w.lowercase() }
                .replaceFirstChar { it.uppercase() }
        else -> code
    }
}

// ------------------------------------------------------------------ providers


// ------------------------------------------------------------------ shared helpers

/** Share a file the engine wrote (results, exports) via the FileProvider. */
internal fun shareFile(ctx: Context, path: String) {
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
internal fun ProtocolPicker(selected: Set<String>, onChange: (Set<String>) -> Unit) {
    Text("Protocols — ${selected.size} selected", color = NxMuted, fontSize = 12.sp)
    FlowChips(PROTOCOLS, selected, multi = true) { picked -> onChange(picked) }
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
    var selected by remember { mutableStateOf(emptySet<String>()) }
    var threads by remember { mutableStateOf(100f) }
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
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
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
                Slider(value = threads, onValueChange = { threads = it }, valueRange = 10f..300f)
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
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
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
    var selected by remember { mutableStateOf(emptySet<String>()) }
    var threads by remember { mutableStateOf(100f) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    // Per-range selection (console parity): a provider can be expanded
    // to its individual CIDRs and any subset scanned - one range, a few,
    // or all. customSel[key] holds the chosen subset; no entry = full.
    var expandedKey by remember { mutableStateOf<String?>(null) }
    var rangesCache by remember { mutableStateOf<Map<String, List<String>>>(emptyMap()) }
    var customSel by remember { mutableStateOf<Map<String, Set<String>>>(emptyMap()) }
    var family by remember { mutableStateOf("both") }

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

    fun toggleExpand(key: String) {
        if (expandedKey == key) {
            expandedKey = null
            return
        }
        expandedKey = key
        if (key !in rangesCache) {
            scope.launch {
                val r = api("provider_ranges", arrayOf(key))
                if (r.optBoolean("ok")) {
                    val list = mutableListOf<String>()
                    r.optJSONArray("v4")?.let { a -> for (i in 0 until a.length()) list.add(a.optString(i)) }
                    r.optJSONArray("v6")?.let { a -> for (i in 0 until a.length()) list.add(a.optString(i)) }
                    rangesCache = rangesCache + (key to list)
                }
            }
        }
    }

    @Composable
    fun ProviderCard(name: String, sub: String, key: String) {
        val ranges = rangesCache[key]
        val sel = customSel[key] ?: ranges?.toSet()
        FxCard {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(name, fontWeight = FontWeight.Medium)
                    Text(sub, color = NxMuted, fontSize = 12.sp)
                    if (key in customSel && ranges != null) {
                        Text("${sel?.size ?: 0} of ${ranges.size} ranges selected", color = NxGreen, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
                    }
                }
                TextButton(onClick = { toggleExpand(key) }) {
                    Text(if (expandedKey == key) "Hide" else "Ranges", fontSize = 12.5.sp)
                    Icon(
                        painterResource(if (expandedKey == key) R.drawable.ic_chevron_up else R.drawable.ic_chevron_down),
                        contentDescription = null,
                        modifier = Modifier.size(16.dp),
                    )
                }
                Switch(
                    checked = key in chosen,
                    onCheckedChange = { on -> chosen = if (on) chosen + key else chosen - key },
                )
            }
            if (expandedKey == key) {
                if (ranges == null) {
                    Text("Loading ranges…", color = NxMuted, fontSize = 12.sp)
                } else {
                    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        TextButton(onClick = {
                            customSel = customSel + (key to ranges.toSet())
                            chosen = chosen + key
                        }) { Text("All", fontSize = 12.5.sp) }
                        TextButton(onClick = {
                            customSel = customSel + (key to emptySet())
                            chosen = chosen - key
                        }) { Text("None", fontSize = 12.5.sp) }
                        Text(
                            "${sel?.size ?: 0} selected",
                            color = NxMuted, fontSize = 12.sp,
                            modifier = Modifier.align(Alignment.CenterVertically),
                        )
                    }
                    Column(
                        Modifier
                            .heightIn(max = 280.dp)
                            .verticalScroll(rememberScrollState()),
                    ) {
                        val v4Ranges = ranges.filter { ":" !in it }
                        val v6Ranges = ranges.filter { ":" in it }
                        val sections = when (family) {
                            "ipv4" -> listOf("IPv4 ranges" to v4Ranges)
                            "ipv6" -> listOf("IPv6 ranges" to v6Ranges)
                            else -> listOf("IPv4 ranges" to v4Ranges, "IPv6 ranges" to v6Ranges)
                        }
                        sections.forEach { (title, sectionRanges) ->
                            if (sectionRanges.isNotEmpty()) {
                                Text(
                                    "$title · ${sectionRanges.size}",
                                    color = NxGreen, fontSize = 12.sp,
                                    fontWeight = FontWeight.Bold,
                                    modifier = Modifier.padding(vertical = 6.dp),
                                )
                            }
                            sectionRanges.forEach { cidr ->
                            val on = sel?.contains(cidr) == true
                            Row(
                                Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(10.dp))
                                    .clickable {
                                        val cur = customSel[key] ?: ranges.toSet()
                                        val next = if (cidr in cur) cur - cidr else cur + cidr
                                        customSel = customSel + (key to next)
                                        chosen = if (next.isEmpty()) chosen - key else chosen + key
                                    }
                                    .padding(vertical = 2.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Checkbox(
                                    checked = on,
                                    onCheckedChange = { checked ->
                                        val cur = customSel[key] ?: ranges.toSet()
                                        val next = if (checked) cur + cidr else cur - cidr
                                        customSel = customSel + (key to next)
                                        chosen = if (next.isEmpty()) chosen - key else chosen + key
                                    },
                                )
                                Text(cidr, fontSize = 13.sp, fontFamily = FontFamily.Monospace)
                            }
                            }
                        }
                    }
                }
            }
        }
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
                Text("Pick providers, then scan their CIDR ranges. Tap Ranges on a provider to scan only some of its CIDRs - one, a few, or all. Ranges can be millions of IPs; huge sweeps stream in batches, so they no longer crash the app.",
                    color = NxMuted, fontSize = 12.sp)
                ProtocolPicker(selected) { selected = it }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("ipv4" to "IPv4", "ipv6" to "IPv6", "both" to "Both").forEach { (value, label) ->
                        val active = family == value
                        Box(
                            Modifier
                                .clip(RoundedCornerShape(50))
                                .background(if (active) NxGreen else NxSurfaceHi)
                                .border(1.dp, if (active) NxGreen else NxBorder, RoundedCornerShape(50))
                                .clickable { family = value }
                                .padding(horizontal = 16.dp, vertical = 8.dp),
                        ) {
                            Text(
                                label, fontSize = 12.5.sp, fontWeight = FontWeight.Bold,
                                color = if (active) NxOnAccent else NxMuted,
                            )
                        }
                    }
                }
                Text("Threads — ${threads.toInt()}", color = NxMuted, fontSize = 12.sp)
                Slider(value = threads, onValueChange = { threads = it }, valueRange = 10f..300f)
                Button(
                    onClick = {
                        busy = true; error = null
                        scope.launch {
                            val selObj = JSONObject()
                            for ((k, v) in customSel) {
                                if (k in chosen) selObj.put(k, JSONArray(v.toList()))
                            }
                            val res = api(
                                "scan_start_providers",
                                arrayOf(
                                    JSONArray(chosen.toList()).toString(),
                                    JSONArray(selected.toList()).toString(),
                                    threads.toInt(),
                                    selObj.toString(),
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
                    colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Scan selected ranges", fontWeight = FontWeight.Bold) }
                BusyRow(busy)
                ErrorCard(error)
            }
        }
        item { Text("Built-in providers", fontWeight = FontWeight.Bold) }
        items(builtin) { p ->
            val key = p.optString("key")
            ProviderCard(
                p.optString("name"),
                "${p.optInt("v4")} IPv4 ranges · ${p.optInt("v6")} IPv6",
                key,
            )
        }
        if (external.isNotEmpty()) {
            item { Text("Synced external providers", fontWeight = FontWeight.Bold) }
            items(external) { p ->
                val key = "ext:" + p.optString("slug")
                ProviderCard(
                    p.optString("name"),
                    "${p.optInt("ipv4")} IPv4 ranges · ${p.optInt("ipv6")} IPv6",
                    key,
                )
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
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            FxCard {
                FxField(
                    value = target, onValueChange = { target = it },
                    label = "Target — IP or domain", singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                FxField(
                    value = ports, onValueChange = { ports = it },
                    label = "Ports — e.g. 80,443 or 1-1024", singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                FlowChips(listOf("TCP", "UDP"), setOf(if (udp) "UDP" else "TCP")) { udp = it.first() == "UDP" }
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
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
                        colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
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
        itemsIndexed(hits, key = { i, h -> "$i-${h.optString("scheme")}-${h.optString("host")}-${h.optString("port")}" }) { _, h ->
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


// ------------------------------------------------------------------ CDN finder


// ------------------------------------------------------------------ sync ranges


// ------------------------------------------------------------------ subdomains / Dosu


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
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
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
                            colors = ButtonDefaults.buttonColors(containerColor = NxGreen, contentColor = NxOnAccent),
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


// ------------------------------------------------------------------ engine settings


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
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(
            start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp,
        ),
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
