package com.finderx.app

import android.Manifest
import android.content.Context
import android.content.Intent
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.foundation.Image
import android.graphics.drawable.BitmapDrawable
import android.graphics.Bitmap
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.OpenableColumns
import android.provider.Settings
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.scaleIn
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.blur
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.ui.graphics.lerp
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.FileProvider
import androidx.documentfile.provider.DocumentFile
import com.finderx.app.net.NetworkBridge
import com.finderx.app.python.FinderSession
import com.finderx.app.python.PythonRunner
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private val FinderGreen: Color get() = AppThemeState.accent
private val FinderSurface: Color get() = NxSurface
private val FinderMuted: Color get() = NxMuted

/** Loads the saved theme (full palette or Material You dynamic) once.
 * Fresh installs on Android 12+ start in Dynamic — the wallpaper colours
 * are the point of Material You, so they are on unless turned off. */
private fun loadAccent(context: Context) {
    val prefs = context.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE)
    val hasMode = prefs.contains("accent_mode")
    val mode = prefs.getString("accent_mode", "preset") ?: "preset"
    val wantDynamic = mode == "dynamic" ||
        (!hasMode && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S)
    if (wantDynamic && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        // Full Material You: background, surfaces, borders and text all
        // follow the wallpaper scheme (deepened toward black to keep
        // the matte FinderX mood) - not just the accent.
        val dyn = androidx.compose.material3.dynamicDarkColorScheme(context)
        AppThemeState.dynamic = true
        AppThemeState.dynAccent = dyn.primary
        AppThemeState.dynSoft = dyn.secondaryContainer
        AppThemeState.palette = FxPalette(
            name = "Dynamic",
            bg = lerp(dyn.background, Color.Black, 0.38f),
            surface = lerp(dyn.surfaceContainerLow, Color.Black, 0.28f),
            surfaceHi = lerp(dyn.surfaceContainerHigh, Color.Black, 0.18f),
            border = dyn.outlineVariant.copy(alpha = 0.55f),
            accent = dyn.primary,
            soft = dyn.secondaryContainer,
            muted = dyn.onSurfaceVariant,
            text = dyn.onBackground,
            onAccent = dyn.onPrimary,
        )
        return
    }
    AppThemeState.dynamic = false
    val legacy = mapOf(
        "Emerald" to "Emerald Night", "Cyan" to "Teal Lagoon",
        "Blue" to "Ocean Deep", "Purple" to "Lavender Dusk",
        "Pink" to "Rosewood", "Amber" to "Amber Dusk", "Red" to "Crimson",
    )
    val saved = prefs.getString("palette_name", null)
        ?: legacy[prefs.getString("accent_name", "Emerald")]
        ?: "Emerald Night"
    applyPalette(FX_PALETTES.firstOrNull { it.name == saved } ?: FX_PALETTES[0])
}

private fun finderColors(): androidx.compose.material3.ColorScheme = darkColorScheme(
    primary = AppThemeState.accent,
    onPrimary = AppThemeState.onAccent,
    primaryContainer = AppThemeState.accentSoft,
    onPrimaryContainer = AppThemeState.accent,
    secondary = AppThemeState.accent,
    secondaryContainer = AppThemeState.accentSoft,
    onSecondaryContainer = AppThemeState.accent,
    background = NxBg,
    surface = NxSurface,
    surfaceVariant = NxSurfaceHi,
    surfaceContainerLow = NxSurface,
    surfaceContainer = NxSurface,
    surfaceContainerHigh = NxSurfaceHi,
    surfaceContainerHighest = NxSurfaceHi,
    tertiary = Color(0xFFF5A623),
    error = Color(0xFFF47067),
    outlineVariant = NxBorder,
    onBackground = AppThemeState.text,
    onSurface = AppThemeState.text,
    onSurfaceVariant = AppThemeState.palette.muted,
)

private fun finderTypography(): androidx.compose.material3.Typography {
    val base = androidx.compose.material3.Typography()
    fun androidx.compose.ui.text.TextStyle.manrope() = copy(fontFamily = ManropeFamily)
    return androidx.compose.material3.Typography(
        displayLarge = base.displayLarge.manrope(),
        displayMedium = base.displayMedium.manrope(),
        displaySmall = base.displaySmall.manrope(),
        headlineLarge = base.headlineLarge.manrope(),
        headlineMedium = base.headlineMedium.manrope(),
        headlineSmall = base.headlineSmall.manrope(),
        titleLarge = base.titleLarge.manrope(),
        titleMedium = base.titleMedium.manrope(),
        titleSmall = base.titleSmall.manrope(),
        bodyLarge = base.bodyLarge.manrope(),
        bodyMedium = base.bodyMedium.manrope(),
        bodySmall = base.bodySmall.manrope(),
        labelLarge = base.labelLarge.manrope(),
        labelMedium = base.labelMedium.manrope(),
        labelSmall = base.labelSmall.manrope(),
    )
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        handleIntent(intent)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        }
        UpdateCheckWorker.schedule(this)
        loadAccent(this)
        val official = com.finderx.app.python.SigningInfo.isOfficial(this)
        setContent {
            MaterialTheme(colorScheme = finderColors(), typography = finderTypography()) {
                if (official) {
                    var showSplash by remember { mutableStateOf(true) }
                    LaunchedEffect(Unit) {
                        delay(1700)
                        showSplash = false
                    }
                    if (showSplash) SplashScreen() else FinderApp()
                } else {
                    TamperedScreen()
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIntent(intent)
    }

    /** Launcher shortcuts carry a "route" extra; the share sheet carries
     *  text (an IP/domain picked in another app) straight into the Scanner. */
    private fun handleIntent(intent: Intent?) {
        if (intent == null) return
        intent.getStringExtra("route")?.let { route ->
            FinderSession.pendingRoute = route
            if (route == "update") UpdatePrompt.requested++
        }
        if (intent.action == Intent.ACTION_SEND && intent.type == "text/plain") {
            intent.getStringExtra(Intent.EXTRA_TEXT)?.takeIf { it.isNotBlank() }?.let {
                FinderSession.pendingText = it.trim()
                FinderSession.pendingRoute = "scan"
            }
        }
    }
}

private enum class Tab { Home, Tools, Console, Settings }

/** Incremented when the update notification is tapped while the app
 * is already running, so FinderApp re-checks and opens the sheet. */
private object UpdatePrompt {
    var requested by mutableIntStateOf(0)
}

/** One destination in the floating bottom navigation sheet. The
 * selected item gets a soft accent indicator behind its icon; the
 * whole item gently dips when pressed. */
@Composable
private fun FinderNavItem(
    selected: Boolean,
    label: String,
    iconRes: Int,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    val interaction = remember { MutableInteractionSource() }
    val indicatorAlpha by animateFloatAsState(
        targetValue = if (selected) 1f else 0f,
        animationSpec = tween(220),
        label = "navIndicator",
    )
    // The icon answers the tap: a soft spring pop with a gentle
    // overshoot, settling a touch larger while selected, while the
    // indicator pill stretches out behind it.
    val iconScale by animateFloatAsState(
        targetValue = if (selected) 1.14f else 1f,
        animationSpec = spring(dampingRatio = 0.42f, stiffness = 380f),
        label = "navIconScale",
    )
    val indicatorWidth by animateDpAsState(
        targetValue = if (selected) 58.dp else 44.dp,
        animationSpec = spring(dampingRatio = 0.72f, stiffness = 320f),
        label = "navIndicatorWidth",
    )
    val tint by animateColorAsState(
        targetValue = if (selected) FinderGreen else FinderMuted,
        animationSpec = tween(200),
        label = "navTint",
    )
    Column(
        modifier = modifier
            .fillMaxHeight()
            .clip(RoundedCornerShape(24.dp))
            .pressScale(interaction)
            .clickable(interactionSource = interaction, indication = null, onClick = onClick),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Box(
            Modifier
                .width(indicatorWidth)
                .height(30.dp)
                .clip(RoundedCornerShape(999.dp))
                .background(FinderGreen.copy(alpha = 0.16f * indicatorAlpha))
                .border(
                    1.dp,
                    FinderGreen.copy(alpha = 0.22f * indicatorAlpha),
                    RoundedCornerShape(999.dp),
                ),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                painterResource(iconRes),
                contentDescription = label,
                tint = tint,
                modifier = Modifier
                    .size(21.dp)
                    .graphicsLayer {
                        scaleX = iconScale
                        scaleY = iconScale
                        translationY = (1f - iconScale) * 6f
                    },
            )
        }
        Spacer(Modifier.height(3.dp))
        Text(
            label,
            color = tint,
            fontSize = 11.sp,
            fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
            maxLines = 1,
        )
    }
}

/** Splits release notes into bullet items (continuation lines join
 *  the item above them), dropping the "What's new in..." heading. */
private fun parseNoteItems(notes: String): List<String> {
    val lines = notes.lineSequence()
        .dropWhile { it.trim().startsWith("What's new") }
        .map { it.trim() }
        .filter { it.isNotEmpty() }
        .toList()
    val items = mutableListOf<String>()
    for (line in lines) {
        if (line.startsWith("\u2022") || items.isEmpty()) {
            items.add(line.removePrefix("\u2022").trim())
        } else {
            items[items.lastIndex] = items.last() + " " + line
        }
    }
    return items.filter { it.isNotBlank() }
        .ifEmpty { listOf("A newer FinderX build is ready.") }
}

/** The FinderX logo tile with the verified badge on its corner -
 *  shared by the update sheet and the Settings update card. */
@Composable
private fun LogoBadgeTile(size: Int) {
    Box {
        Box(
            Modifier
                .size(size.dp)
                .clip(RoundedCornerShape((size * 0.31f).dp))
                .background(AppThemeState.accentSoft),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                painterResource(R.drawable.ic_brand),
                contentDescription = null,
                tint = FinderGreen,
                modifier = Modifier.size((size * 0.59f).dp),
            )
        }
        val badge = (size * 0.375f).dp
        Box(
            Modifier
                .align(Alignment.BottomEnd)
                .offset(x = 5.dp, y = 5.dp)
                .size(badge)
                .clip(CircleShape)
                .background(NxSurface)
                .padding(2.5.dp)
                .clip(CircleShape)
                .background(FinderGreen),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                painterResource(R.drawable.ic_check),
                contentDescription = "Verified",
                tint = NxOnAccent,
                modifier = Modifier.size(badge * 0.54f),
            )
        }
    }
}

@Composable
private fun VerifiedPill() {
    Row(
        Modifier
            .clip(RoundedCornerShape(50))
            .background(AppThemeState.accentSoft)
            .padding(horizontal = 8.dp, vertical = 3.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(3.dp),
    ) {
        Icon(
            painterResource(R.drawable.ic_check),
            contentDescription = null,
            tint = FinderGreen,
            modifier = Modifier.size(10.dp),
        )
        Text(
            "VERIFIED",
            fontFamily = ManropeFamily,
            fontWeight = FontWeight.ExtraBold,
            fontSize = 9.5.sp,
            letterSpacing = 0.8.sp,
            color = FinderGreen,
        )
    }
}

@Composable
private fun StatusPill(label: String, hot: Boolean) {
    Row(
        Modifier
            .clip(RoundedCornerShape(50))
            .background(if (hot) AppThemeState.accentSoft else NxSurfaceHi)
            .padding(horizontal = 9.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Icon(
            painterResource(if (hot) R.drawable.ic_sparkle else R.drawable.ic_check),
            contentDescription = null,
            tint = if (hot) FinderGreen else NxMuted,
            modifier = Modifier.size(10.dp),
        )
        Text(
            label,
            fontFamily = ManropeFamily,
            fontWeight = FontWeight.ExtraBold,
            fontSize = 9.5.sp,
            letterSpacing = 0.8.sp,
            color = if (hot) FinderGreen else NxMuted,
        )
    }
}

/** The What's new card: sparkle heading, PREMIUM mark, and the update
 *  list as icon-tile items with bold lead-ins. Shared by the update
 *  sheet and the Settings update card. */
@Composable
private fun WhatsNewCard(notes: String, maxListHeight: Int?) {
    val noteItems = remember(notes) { parseNoteItems(notes) }
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .background(NxSurfaceHi)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(9.dp),
        ) {
            Box(
                Modifier
                    .size(28.dp)
                    .clip(RoundedCornerShape(9.dp))
                    .background(AppThemeState.accentSoft),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    painterResource(R.drawable.ic_sparkle),
                    contentDescription = null,
                    tint = FinderGreen,
                    modifier = Modifier.size(16.dp),
                )
            }
            Text(
                "What's new",
                fontFamily = ManropeFamily,
                fontWeight = FontWeight.ExtraBold,
                fontSize = 15.sp,
                color = NxInk,
            )
            Spacer(Modifier.weight(1f))
            Row(
                Modifier
                    .clip(RoundedCornerShape(50))
                    .background(AppThemeState.accentSoft)
                    .padding(horizontal = 8.dp, vertical = 3.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(3.dp),
            ) {
                Icon(
                    painterResource(R.drawable.ic_sparkle),
                    contentDescription = null,
                    tint = FinderGreen,
                    modifier = Modifier.size(10.dp),
                )
                Text(
                    "PREMIUM",
                    fontFamily = ManropeFamily,
                    fontWeight = FontWeight.ExtraBold,
                    fontSize = 9.5.sp,
                    letterSpacing = 0.8.sp,
                    color = FinderGreen,
                )
            }
        }
        Column(
            // In the sheet the list scrolls inside its cap; in Settings
            // (maxListHeight == null) it expands fully so the page is
            // the only thing that scrolls - no nested-scroll fight.
            if (maxListHeight != null) {
                Modifier
                    .heightIn(max = maxListHeight.dp)
                    .verticalScroll(rememberScrollState())
            } else {
                Modifier
            },
            verticalArrangement = Arrangement.spacedBy(13.dp),
        ) {
            noteItems.forEach { item ->
                Row(horizontalArrangement = Arrangement.spacedBy(11.dp)) {
                    // Verify-ring tile: the circled-mark language of a
                    // verified row, with the item's own icon inside so
                    // the list still scans by topic.
                    Box(
                        Modifier
                            .size(27.dp)
                            .clip(CircleShape)
                            .background(AppThemeState.accentSoft)
                            .border(
                                1.2.dp,
                                FinderGreen.copy(alpha = 0.55f),
                                CircleShape,
                            ),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            painterResource(updateItemIcon(item)),
                            contentDescription = null,
                            tint = FinderGreen,
                            modifier = Modifier.size(14.5.dp),
                        )
                    }
                    val leadEnd = item.indexOf(": ")
                    Text(
                        buildAnnotatedString {
                            if (leadEnd in 1..48) {
                                withStyle(
                                    SpanStyle(
                                        fontWeight = FontWeight.ExtraBold,
                                        color = NxInk,
                                    )
                                ) {
                                    append(item.substring(0, leadEnd + 1))
                                }
                                append(item.substring(leadEnd + 1))
                            } else {
                                append(item)
                            }
                        },
                        fontFamily = ManropeFamily,
                        fontSize = 13.5.sp,
                        lineHeight = 19.sp,
                        color = NxInk.copy(alpha = 0.88f),
                        modifier = Modifier.padding(top = 3.dp),
                    )
                }
            }
        }
    }
}

/** Picks the What's new icon tile for one update item by keyword, so
 *  the list reads premium at a glance instead of plain bullets. */
private fun updateItemIcon(text: String): Int {
    val t = text.lowercase()
    return when {
        "notificat" in t || "reminder" in t -> R.drawable.ic_bell
        "settings" in t -> R.drawable.ic_nav_settings
        "home" in t -> R.drawable.ic_nav_home
        "swipe" in t -> R.drawable.ic_compare
        "dynamic" in t || "material you" in t -> R.drawable.ic_sparkle
        "sheet" in t || "icon" in t || "design" in t || "theme" in t ||
            "palette" in t || "color" in t || "nav" in t -> R.drawable.ic_tool_palette
        "motion" in t || "animat" in t -> R.drawable.ic_bolt
        "dns" in t -> R.drawable.ic_tool_dns
        "scan" in t -> R.drawable.ic_tool_scan
        "speed" in t || "fast" in t || "performance" in t -> R.drawable.ic_bolt
        "verif" in t || "secur" in t || "protect" in t || "badge" in t -> R.drawable.ic_shield
        "download" in t || "install" in t -> R.drawable.ic_download
        "sync" in t || "provider" in t -> R.drawable.ic_tool_sync
        "history" in t -> R.drawable.ic_tool_history
        "export" in t -> R.drawable.ic_export
        "share" in t -> R.drawable.ic_share
        "import" in t -> R.drawable.ic_tool_import
        "fix" in t || "bug" in t || "crash" in t -> R.drawable.ic_check
        else -> R.drawable.ic_sparkle
    }
}

/**
 * The update sheet: a Material 3 bottom sheet - docked, rounded top
 * corners, drag handle, the same sheet language as the bottom nav -
 * over a dimmed, blurred app background. Logo with a verified badge,
 * the full What's new list, download progress inside the sheet, and
 * Download / Later pills pinned at the bottom. Swipe down or Later
 * snoozes it for a day; the notification remains as the reminder.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun UpdateSheet(
    info: Updater.Info,
    currentName: String,
    pct: Int,
    error: String?,
    onDownload: () -> Unit,
    onLater: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onLater,
        sheetState = sheetState,
        shape = RoundedCornerShape(topStart = 30.dp, topEnd = 30.dp),
        containerColor = NxSurface,
        dragHandle = {
            Box(
                Modifier
                    .padding(top = 10.dp, bottom = 2.dp)
                    .size(width = 44.dp, height = 5.dp)
                    .clip(RoundedCornerShape(50))
                    .background(NxBorder),
            )
        },
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .navigationBarsPadding()
                .padding(horizontal = 22.dp)
                .padding(bottom = 20.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                LogoBadgeTile(64)
                Spacer(Modifier.width(16.dp))
                Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(
                        "FinderX ${info.name}",
                        fontFamily = ManropeFamily,
                        fontWeight = FontWeight.ExtraBold,
                        fontSize = 22.sp,
                        color = NxInk,
                    )
                    Text(
                        "A new update is ready",
                        fontFamily = ManropeFamily,
                        fontSize = 13.sp,
                        color = NxMuted,
                    )
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        modifier = Modifier.padding(top = 4.dp),
                    ) {
                        Box(
                            Modifier
                                .clip(RoundedCornerShape(50))
                                .background(NxSurfaceHi)
                                .padding(horizontal = 9.dp, vertical = 3.dp),
                        ) {
                            Text(
                                if (currentName.isNotBlank()) {
                                    "v$currentName \u2192 v${info.name}"
                                } else {
                                    "v${info.name}"
                                },
                                fontFamily = ManropeFamily,
                                fontWeight = FontWeight.Bold,
                                fontSize = 10.5.sp,
                                color = NxMuted,
                            )
                        }
                        Row(
                            Modifier
                                .clip(RoundedCornerShape(50))
                                .background(AppThemeState.accentSoft)
                                .padding(horizontal = 8.dp, vertical = 3.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(3.dp),
                        ) {
                            Icon(
                                painterResource(R.drawable.ic_check),
                                contentDescription = null,
                                tint = FinderGreen,
                                modifier = Modifier.size(10.dp),
                            )
                            Text(
                                "VERIFIED",
                                fontFamily = ManropeFamily,
                                fontWeight = FontWeight.ExtraBold,
                                fontSize = 9.5.sp,
                                letterSpacing = 0.8.sp,
                                color = FinderGreen,
                            )
                        }
                    }
                }
            }
            WhatsNewCard(info.notes, 250)
            if (pct >= 0) {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            "Downloading update\u2026",
                            fontFamily = ManropeFamily,
                            fontWeight = FontWeight.Bold,
                            fontSize = 13.sp,
                            color = NxMuted,
                        )
                        Text(
                            "$pct%",
                            fontFamily = ManropeFamily,
                            fontWeight = FontWeight.ExtraBold,
                            fontSize = 15.sp,
                            color = FinderGreen,
                        )
                    }
                    WavyProgress(pct / 100f, Modifier.fillMaxWidth())
                }
            } else if (error != null) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Icon(
                        painterResource(R.drawable.ic_close),
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.error,
                        modifier = Modifier.size(16.dp),
                    )
                    Text(
                        error,
                        fontFamily = ManropeFamily,
                        fontSize = 13.sp,
                        color = MaterialTheme.colorScheme.error,
                    )
                }
            }
            val laterInteraction = remember { MutableInteractionSource() }
            val downloadInteraction = remember { MutableInteractionSource() }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedButton(
                    onClick = onLater,
                    interactionSource = laterInteraction,
                    shape = RoundedCornerShape(50),
                    border = BorderStroke(1.2.dp, NxBorder),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = NxInk),
                    modifier = Modifier
                        .weight(1f)
                        .height(54.dp)
                        .pressScale(laterInteraction),
                ) {
                    Text(
                        if (pct >= 0) "Hide" else "Later",
                        fontFamily = ManropeFamily,
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                    )
                }
                Button(
                    onClick = onDownload,
                    enabled = pct < 0,
                    interactionSource = downloadInteraction,
                    shape = RoundedCornerShape(50),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = FinderGreen,
                        contentColor = NxOnAccent,
                        disabledContainerColor = FinderGreen.copy(alpha = 0.45f),
                        disabledContentColor = NxOnAccent,
                    ),
                    modifier = Modifier
                        .weight(1.6f)
                        .height(54.dp)
                        .pressScale(downloadInteraction),
                ) {
                    Icon(
                        painterResource(R.drawable.ic_download),
                        contentDescription = null,
                        modifier = Modifier.size(19.dp),
                    )
                    Spacer(Modifier.width(8.dp))
                    Text(
                        when {
                            pct >= 0 -> "Downloading $pct%"
                            error != null -> "Retry download"
                            else -> "Download"
                        },
                        fontFamily = ManropeFamily,
                        fontWeight = FontWeight.ExtraBold,
                        fontSize = 15.sp,
                    )
                }
            }
            Text(
                "Installs over this app \u2014 data and settings stay.",
                fontFamily = ManropeFamily,
                fontSize = 11.5.sp,
                color = NxMuted,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth(),
            )
        }
    }
}

/** Shown when the APK was re-signed with a foreign key (a modified copy):
 * the engine package is bound to the original signature and will not
 * load, so the app stops here with an honest explanation. */
@Composable
private fun TamperedScreen() {
    Column(
        Modifier
            .fillMaxSize()
            .background(NxBg)
            .padding(32.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("This copy of FinderX is not official", fontWeight = FontWeight.Bold, fontSize = 20.sp)
        Spacer(Modifier.height(12.dp))
        Text(
            "The app's signature does not match the original release, so the " +
                "protected engine cannot start. Please install FinderX from " +
                "the original source.",
            color = FinderMuted, fontSize = 14.sp,
        )
    }
}


/** Animated in-app splash: pulsing target rings + wordmark on a matte,
 *  palette-tinted backdrop — the premium first impression, replacing the
 *  bare system splash (black + static logo). */
@Composable
private fun SplashScreen() {
    val infinite = rememberInfiniteTransition(label = "splash")
    val pulse by infinite.animateFloat(
        initialValue = 0.45f, targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(1500, easing = FastOutSlowInEasing), RepeatMode.Reverse),
        label = "pulse",
    )
    var shown by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { shown = true }
    val fade by animateFloatAsState(if (shown) 1f else 0f, tween(550), label = "splashFade")
    val iconPulse by infinite.animateFloat(
        initialValue = 0.95f, targetValue = 1.05f,
        animationSpec = infiniteRepeatable(tween(1200, easing = FastOutSlowInEasing), RepeatMode.Reverse),
        label = "iconPulse",
    )
    Box(
        Modifier
            .fillMaxSize()
            .background(NxBg),
        contentAlignment = Alignment.Center,
    ) {
        Canvas(Modifier.fillMaxSize()) {
            drawCircle(
                brush = Brush.radialGradient(
                    colors = listOf(AppThemeState.accent.copy(alpha = 0.13f), Color.Transparent),
                    center = center,
                    radius = size.minDimension * 0.8f,
                ),
                radius = size.minDimension * 0.8f,
            )
        }
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier.alpha(fade),
        ) {
            Box(contentAlignment = Alignment.Center) {
                Canvas(Modifier.size(170.dp)) {
                    val accent = AppThemeState.accent
                    for (i in 0..2) {
                        val phase = (pulse + i * 0.22f) % 1f
                        drawCircle(
                            color = accent.copy(alpha = (1f - phase) * 0.35f),
                            radius = size.minDimension / 2f * (0.45f + phase * 0.55f),
                            style = Stroke(width = 2.5f),
                        )
                    }
                }
                Icon(
                    painterResource(R.drawable.ic_brand),
                    contentDescription = null,
                    tint = FinderGreen,
                    modifier = Modifier
                        .size(76.dp)
                        .graphicsLayer { scaleX = iconPulse; scaleY = iconPulse },
                )
            }
            Spacer(Modifier.height(22.dp))
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                // Intro-style wordmark: each letter lands on its own beat -
                // fade, rise and settle - instead of one block sliding up.
                Row {
                    "FinderX".forEachIndexed { index, ch ->
                        var on by remember { mutableStateOf(false) }
                        LaunchedEffect(Unit) {
                            delay(240L + index * 58L)
                            on = true
                        }
                        val p by animateFloatAsState(
                            if (on) 1f else 0f,
                            tween(430, easing = FastOutSlowInEasing),
                            label = "splashLetter$index",
                        )
                        Text(
                            ch.toString(),
                            style = MaterialTheme.typography.headlineLarge,
                            fontWeight = FontWeight.ExtraBold,
                            color = Color(0xFFF2F2F2),
                            modifier = Modifier.graphicsLayer {
                                alpha = p
                                translationY = (1f - p) * 34f
                                scaleX = 0.82f + 0.18f * p
                                scaleY = 0.82f + 0.18f * p
                            },
                        )
                    }
                }
                var subOn by remember { mutableStateOf(false) }
                LaunchedEffect(Unit) {
                    delay(700L)
                    subOn = true
                }
                val subP by animateFloatAsState(if (subOn) 1f else 0f, tween(500), label = "splashSub")
                Text(
                    "NETWORK RECON",
                    color = FinderMuted,
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    letterSpacing = 4.sp,
                    modifier = Modifier.alpha(subP),
                )
            }
            Spacer(Modifier.height(30.dp))
            LinearProgressIndicator(
                color = FinderGreen,
                trackColor = NxSurfaceHi,
                modifier = Modifier
                    .width(120.dp)
                    .clip(RoundedCornerShape(50)),
            )
        }
    }
}

@Composable
private fun FinderApp() {
    val context = LocalContext.current
    val startRoute = remember { FinderSession.pendingRoute.also { FinderSession.pendingRoute = null } }
    var tab by remember {
        mutableStateOf(
            when (startRoute) {
                "console" -> Tab.Console
                "update", null -> Tab.Home
                else -> Tab.Tools
            }
        )
    }
    var toolRoute by remember {
        mutableStateOf(
            startRoute?.takeIf { it != "console" && it != "update" }?.let { route ->
                ALL_TOOLS.firstOrNull { it.id == route }
            }
        )
    }
    val prefs = remember { context.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE) }
    var fontSize by remember { mutableFloatStateOf(prefs.getFloat("font_size_v2", 10.5f)) }
    remember {
        // Start the next session with the width that fit this phone last
        // time, instead of a blind default the engine then has to outgrow.
        FinderSession.columns = prefs.getInt("console_cols", 80)
        true
    }

    // In-app updater: quiet check at most once a day; a dialog offers the
    // download when a newer build exists on GitHub Releases.
    val appScope = rememberCoroutineScope()
    // A known update shows its sheet instantly on Home at launch,
    // from cache - no waiting for the network check to finish, and
    // no snooze hiding it on the next open. Later hides it only
    // for this session; until the update is installed, every cold
    // start offers it again.
    var foundUpdate by remember {
        mutableStateOf(
            prefs.getInt("cached_update_code", 0)
                .takeIf { it > Updater.currentCode(context) }
                ?.let { code ->
                    Updater.Info(
                        code = code,
                        name = prefs.getString("cached_update_name", "") ?: "",
                        arm64 = prefs.getString("cached_update_arm64", "") ?: "",
                        arm32 = prefs.getString("cached_update_arm32", "") ?: "",
                        notes = prefs.getString("cached_update_notes", "") ?: "",
                    )
                }
        )
    }
    var showUpdate by remember { mutableStateOf(foundUpdate != null) }
    var updatePct by remember { mutableStateOf(-1) }
    var updateError by remember { mutableStateOf<String?>(null) }
    var handledUpdateRequests by remember { mutableIntStateOf(UpdatePrompt.requested) }

    suspend fun runUpdateCheck(forced: Boolean) {
        prefs.edit().putLong("last_update_check", System.currentTimeMillis()).apply()
        val info = try {
            Updater.check(context)
        } catch (e: Exception) {
            null // offline or no release yet - stay silent
        } ?: return
        foundUpdate = info
        prefs.edit()
            .putInt("cached_update_code", info.code)
            .putString("cached_update_name", info.name)
            .putString("cached_update_arm64", info.arm64)
            .putString("cached_update_arm32", info.arm32)
            .putString("cached_update_notes", info.notes)
            .apply()
        showUpdate = true
    }

    LaunchedEffect(Unit) {
        // Every cold start checks - a time gate here once hid a fresh
        // release until a manual Settings check found it.
        runUpdateCheck(forced = startRoute == "update")
    }
    LaunchedEffect(UpdatePrompt.requested) {
        if (UpdatePrompt.requested <= handledUpdateRequests) return@LaunchedEffect
        handledUpdateRequests = UpdatePrompt.requested
        runUpdateCheck(forced = true)
    }

    val blurRadius by animateFloatAsState(
        targetValue = if (showUpdate) 14f else 0f,
        animationSpec = tween(350),
        label = "updateSheetBlur",
    )
    val pendingInfo = foundUpdate
    if (pendingInfo != null && showUpdate) {
        UpdateSheet(
            info = pendingInfo,
            currentName = Updater.currentName(context),
            pct = updatePct,
            error = updateError,
            onDownload = {
                if (updatePct < 0) {
                    appScope.launch {
                        updateError = null
                        try {
                            updatePct = 0
                            val file = Updater.download(context, pendingInfo) { pct ->
                                updatePct = pct
                            }
                            updatePct = -1
                            Updater.install(context, file, pendingInfo.name, pendingInfo.notes)
                            showUpdate = false
                        } catch (e: Exception) {
                            updatePct = -1
                            updateError =
                                "Download failed - check your connection and try again."
                        }
                    }
                }
            },
            onLater = {
                showUpdate = false
                if (updatePct < 0) {
                    // Session-only hide; the notification stays as
                    // the reminder and the next cold start offers
                    // the sheet on Home again.
                    Updater.notifyUpdate(context, pendingInfo)
                }
                // While downloading, Later only hides the sheet; the
                // download continues and the installer opens after.
            },
        )
    }

    val haptics = LocalHapticFeedback.current
    // Swipeable tabs: the pager follows the finger between Home /
    // Tools / Console / Settings and settles on a soft spring. Nav
    // taps animate the pager; a settled swipe syncs the tab state.
    // Mid-screen swipes change page; the system back gesture keeps
    // the screen edges on gesture phones, and three-button phones
    // have no edge gesture to conflict with at all.
    val pagerState = rememberPagerState(initialPage = tab.ordinal) {
        Tab.entries.size
    }
    LaunchedEffect(tab) {
        if (toolRoute == null && pagerState.currentPage != tab.ordinal && !pagerState.isScrollInProgress) {
            pagerState.animateScrollToPage(tab.ordinal)
        }
    }
    LaunchedEffect(pagerState.settledPage) {
        // While a tool page is open the pager is locked on Tools; a
        // settled-page echo must never yank the user to another tab
        // (Start scan landing on Settings).
        if (toolRoute == null) {
            tab = Tab.entries[pagerState.settledPage]
        }
    }
    Scaffold(
        modifier = Modifier.blur(blurRadius.dp),
        containerColor = NxBg,
        bottomBar = {
            // Docked navigation sheet: flat and full-width like the
            // classic bar, but with the top corners rounded like a
            // bottom sheet. The sheet's background runs to the very
            // bottom edge of the screen; only its content is lifted
            // by the system navigation inset, so the items stay
            // clear of the gesture pill on gesture phones and above
            // the buttons on three-button phones alike.
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable(
                        interactionSource = remember { MutableInteractionSource() },
                        indication = null,
                    ) { },
                shape = RoundedCornerShape(topStart = 26.dp, topEnd = 26.dp),
                color = FinderSurface,
            ) {
                Row(
                    Modifier
                        .navigationBarsPadding()
                        .height(72.dp)
                        .padding(horizontal = 8.dp, vertical = 7.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                        FinderNavItem(
                            selected = pagerState.currentPage == Tab.Home.ordinal,
                            label = "Home",
                            iconRes = R.drawable.ic_nav_home,
                            modifier = Modifier.weight(1f),
                        ) {
                            if (toolRoute == null) {
                                haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                tab = Tab.Home
                            }
                        }
                        FinderNavItem(
                            selected = pagerState.currentPage == Tab.Tools.ordinal,
                            label = "Tools",
                            iconRes = R.drawable.ic_nav_grid,
                            modifier = Modifier.weight(1f),
                        ) {
                            haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            tab = Tab.Tools
                        }
                        FinderNavItem(
                            selected = pagerState.currentPage == Tab.Console.ordinal,
                            label = "Console",
                            iconRes = R.drawable.ic_nav_console,
                            modifier = Modifier.weight(1f),
                        ) {
                            if (toolRoute == null) {
                                haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                tab = Tab.Console
                            }
                        }
                        FinderNavItem(
                            selected = pagerState.currentPage == Tab.Settings.ordinal,
                            label = "Settings",
                            iconRes = R.drawable.ic_nav_settings,
                            modifier = Modifier.weight(1f),
                        ) {
                            if (toolRoute == null) {
                                haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                tab = Tab.Settings
                            }
                        }
                    }
            }
        },
    ) { padding ->
        Box(
            Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .background(NxBg)
        ) {
            HorizontalPager(
                state = pagerState,
                userScrollEnabled = toolRoute == null,
                beyondViewportPageCount = 1,
                modifier = Modifier.fillMaxSize(),
            ) { page ->
                // A whisper of depth while swiping: the leaving page
                // eases back and dims, the arriving page settles in.
                val pageOffset = kotlin.math.abs(
                    (pagerState.currentPage - page) +
                        pagerState.currentPageOffsetFraction
                ).coerceIn(0f, 1f)
                Box(
                    Modifier
                        .fillMaxSize()
                        .graphicsLayer {
                            alpha = 1f - 0.22f * pageOffset
                            val sc = 1f - 0.025f * pageOffset
                            scaleX = sc
                            scaleY = sc
                        }
                ) {
                    when (Tab.entries[page]) {
                        Tab.Home -> HomeScreen(
                            onOpenTools = { tab = Tab.Tools },
                            onOpenTool = { tool ->
                                toolRoute = tool
                                tab = Tab.Tools
                            },
                        )
                        Tab.Tools -> {
                            val route = toolRoute
                            if (route == null) {
                                ToolsScreen(onOpen = { tool -> toolRoute = tool })
                            } else {
                                BackHandler { toolRoute = null }
                                NativeToolScreen(
                                    tool = route,
                                    onBack = { toolRoute = null },
                                    onOpenConsole = {
                                        FinderSession.start(context)
                                        tab = Tab.Console
                                    },
                                    onOpenTool = { toolRoute = it },
                                )
                            }
                        }
                        Tab.Console -> ConsoleScreen(
                            fontSize = fontSize,
                            onExitToHome = { tab = Tab.Home },
                        )
                        Tab.Settings -> SettingsScreen(
                            fontSize = fontSize,
                            onFontSize = {
                                fontSize = it
                                prefs.edit().putFloat("font_size_v2", it).apply()
                            },
                        )
                    }
                }
            }
        }
    }
}

// ---------------------------------------------------------------- Home

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun HomeScreen(onOpenTools: () -> Unit, onOpenTool: (ToolDef) -> Unit) {
    val context = LocalContext.current
    val haptics = LocalHapticFeedback.current
    var engineVer by remember { mutableStateOf("") }
    LaunchedEffect(Unit) {
        engineVer = try {
            withContext(Dispatchers.IO) {
                org.json.JSONObject(
                    com.finderx.app.python.NativeApi.call(context, "engine_version"),
                ).optString("version")
            }
        } catch (e: Exception) {
            ""
        }
    }
    var snap by remember { mutableStateOf(NetworkBridge.snapshot(context)) }
    val wifiPermLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { snap = NetworkBridge.snapshot(context) }
    LaunchedEffect(Unit) {
        while (true) {
            snap = NetworkBridge.snapshot(context)
            delay(3000)
        }
    }
    val running by FinderSession.running.collectAsState()

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(
                Modifier
                    .size(46.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(AppThemeState.accentSoft),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    painterResource(R.drawable.ic_brand),
                    contentDescription = null,
                    tint = FinderGreen,
                    modifier = Modifier.size(26.dp),
                )
            }
            Column(Modifier.weight(1f)) {
                Text(
                    "FinderX",
                    style = MaterialTheme.typography.headlineMedium,
                    fontWeight = FontWeight.ExtraBold,
                )
                Text(
                    if (running) "Engine session live" else "Network recon, native",
                    color = FinderMuted,
                    fontSize = 12.sp,
                )
            }
            Card(
                colors = CardDefaults.cardColors(containerColor = AppThemeState.accentSoft),
                shape = RoundedCornerShape(50),
            ) {
                Text(
                    engineVer.ifBlank { "FinderX" },
                    Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                    color = FinderGreen,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Bold,
                )
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = FinderSurface),
            shape = RoundedCornerShape(24.dp),
            border = BorderStroke(1.dp, NxBorder),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(
                        Modifier
                            .size(46.dp)
                            .clip(RoundedCornerShape(14.dp))
                            .background(AppThemeState.accentSoft),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            painterResource(
                                when {
                                    snap.networkType.contains("Wi-Fi", ignoreCase = true) ||
                                        snap.networkType.contains("WiFi", ignoreCase = true) ||
                                        snap.transports.contains("WIFI") -> R.drawable.ic_net_wifi
                                    snap.transports.contains("CELLULAR") ||
                                        snap.networkType.contains("Mobile", ignoreCase = true) -> R.drawable.ic_net_cell
                                    else -> R.drawable.ic_tool_dns
                                }
                            ),
                            contentDescription = null,
                            tint = FinderGreen,
                            modifier = Modifier.size(24.dp),
                        )
                    }
                    Column(Modifier.weight(1f)) {
                        Text(
                            snap.networkType.ifBlank { "No active network" },
                            fontWeight = FontWeight.Bold, fontSize = 17.sp,
                        )
                        Text(
                            listOfNotNull(
                                snap.wifiName.takeIf { it.isNotBlank() },
                                snap.operator.takeIf { it.isNotBlank() },
                                snap.iface.takeIf { it.isNotBlank() },
                            ).joinToString(" · ").ifBlank { "Read directly from Android" },
                            color = FinderMuted, fontSize = 12.sp,
                        )
                        if (snap.transports.contains("WIFI") && snap.wifiName.isBlank()) {
                            Text(
                                "Show WiFi name",
                                color = FinderGreen, fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
                                modifier = Modifier
                                    .clip(RoundedCornerShape(50))
                                    .clickable { wifiPermLauncher.launch(android.Manifest.permission.ACCESS_FINE_LOCATION) }
                                    .padding(vertical = 2.dp),
                            )
                        }
                    }
                    Card(
                        colors = CardDefaults.cardColors(
                            containerColor = if (snap.validated) AppThemeState.accentSoft else NxSurfaceHi
                        ),
                        shape = RoundedCornerShape(50),
                    ) {
                        Row(
                            Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            Box(
                                Modifier
                                    .size(7.dp)
                                    .clip(RoundedCornerShape(50))
                                    .background(if (snap.validated) FinderGreen else NxAmber),
                            )
                            Text(
                                if (snap.validated) "Online" else "Not validated",
                                fontSize = 11.sp, fontWeight = FontWeight.Bold,
                                color = if (snap.validated) FinderGreen else NxAmber,
                            )
                        }
                    }
                }
                val localIp = snap.localIps.firstOrNull { it.contains('.') }
                    ?: snap.localIps.firstOrNull() ?: "—"
                fun fmtSpeed(kbps: Int) =
                    if (kbps >= 1000) "${kbps / 1000} Mbps" else "$kbps Kbps"
                val tiles = listOf(
                    "Local IP" to localIp,
                    "Gateway" to (snap.gateways.firstOrNull() ?: "—"),
                    "DNS" to (snap.dnsServers.takeIf { it.isNotEmpty() }
                        ?.joinToString("\n") ?: "Not visible"),
                    "Link speed" to buildString {
                        if (snap.downKbps > 0) append("↓ " + fmtSpeed(snap.downKbps))
                        if (snap.upKbps > 0) {
                            if (isNotEmpty()) append("\n")
                            append("↑ " + fmtSpeed(snap.upKbps))
                        }
                        if (isEmpty()) append("—")
                    },
                )
                tiles.chunked(2).forEach { rowTiles ->
                    Row(
                        Modifier.height(IntrinsicSize.Max),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        rowTiles.forEach { (label, value) ->
                            Box(
                                Modifier
                                    .weight(1f)
                                    .fillMaxHeight()
                                    .clip(RoundedCornerShape(14.dp))
                                    .background(NxSurfaceHi)
                                    .padding(horizontal = 12.dp, vertical = 10.dp),
                            ) {
                                Column {
                                    Text(label.uppercase(), color = FinderMuted, fontSize = 9.sp, fontWeight = FontWeight.Bold)
                                    Text(
                                        value,
                                        fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
                                        maxLines = if (label == "DNS") 4 else 2,
                                    )
                                }
                            }
                        }
                        if (rowTiles.size == 1) Spacer(Modifier.weight(1f))
                    }
                }
                val extras = buildList {
                    if (snap.privateDns.isNotBlank()) add("Private DNS: ${snap.privateDns}")
                    if (snap.metered) add("Metered connection")
                }
                if (extras.isNotEmpty()) {
                    HorizontalDivider(color = NxBorder)
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        extras.forEach { extra ->
                            Box(
                                Modifier
                                    .clip(RoundedCornerShape(50))
                                    .background(NxSurfaceHi)
                                    .padding(horizontal = 10.dp, vertical = 5.dp),
                            ) {
                                Text(extra, color = FinderMuted, fontSize = 11.sp, fontWeight = FontWeight.Medium)
                            }
                        }
                    }
                }
            }
        }

        FxH2("Quick tools")
        val quickIds = listOf("scan", "dnstest", "cdn", "dosu", "providers", "history")
        val quickTools = quickIds.mapNotNull { id -> ALL_TOOLS.firstOrNull { it.id == id } }
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            quickTools.chunked(2).forEach { rowTools ->
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    rowTools.forEach { tool ->
                        val interaction = remember { MutableInteractionSource() }
                        Card(
                            colors = CardDefaults.cardColors(containerColor = FinderSurface),
                            shape = RoundedCornerShape(18.dp),
                            border = BorderStroke(1.dp, NxBorder),
                            modifier = Modifier
                                .weight(1f)
                                .height(78.dp)
                                .pressScale(interaction)
                                .clickable(interactionSource = interaction, indication = null) {
                                    haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                    onOpenTool(tool)
                                },
                        ) {
                            Row(
                                Modifier.padding(horizontal = 12.dp, vertical = 14.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                ToolIcon(tool.icon, size = 36)
                                Text(
                                    tool.title,
                                    fontWeight = FontWeight.Medium,
                                    fontSize = 13.sp,
                                    maxLines = 2,
                                )
                            }
                        }
                    }
                    if (rowTools.size == 1) Spacer(Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
private fun NetRow(label: String, value: String) {
    Row(Modifier.fillMaxWidth()) {
        Text(label, color = FinderMuted, modifier = Modifier.weight(0.35f), fontSize = 13.sp)
        Text(value, modifier = Modifier.weight(0.65f), fontSize = 13.sp, fontFamily = FontFamily.Monospace)
    }
}

// ---------------------------------------------------------------- Console

/** Sends a line to the engine and echoes it into the console first, the
 *  way a real terminal echoes typed keys — without the echo the console
 *  felt dead: nothing you typed ever showed up on screen. */
private fun sendWithEcho(text: String) {
    FinderSession.console.append(if (text.isEmpty()) "\r\n" else text + "\r\n")
    FinderSession.bridge.sendInput(text)
}

@Composable
private fun ConsoleScreen(fontSize: Float, onExitToHome: () -> Unit) {
    val context = LocalContext.current
    val activity = context as? ComponentActivity
    val running by FinderSession.running.collectAsState()
    val console = FinderSession.console
    val listState = rememberLazyListState()
    var input by remember { mutableStateOf("") }
    var stickToBottom by remember { mutableStateOf(true) }
    var boxWidthPx by remember { mutableIntStateOf(0) }

    DisposableEffect(Unit) {
        activity?.window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        onDispose { activity?.window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
    }

    BackHandler {
        if (running) sendWithEcho("0") else onExitToHome()
    }

    // ---- exact column measurement -------------------------------------
    // Measure ten real glyphs with the very style the console renders in,
    // so the width handed to the engine is the width that truly fits THIS
    // phone at THIS font size — not a guessed factor. Recomputed whenever
    // the box size (rotation, split screen) or the font size changes.
    val measurer = rememberTextMeasurer()
    LaunchedEffect(boxWidthPx, fontSize) {
        if (boxWidthPx <= 0) return@LaunchedEffect
        val style = TextStyle(fontFamily = FontFamily.Monospace, fontSize = fontSize.sp)
        val tenCharsPx = measurer.measure("MMMMMMMMMM", style).size.width
        val tenBlocksPx = measurer.measure("██████████", style).size.width
        val charPx = maxOf(tenCharsPx, tenBlocksPx) / 10f
        if (charPx <= 0f) return@LaunchedEffect
        val paddingPx = (16.dp).value * context.resources.displayMetrics.density
        val cols = ((boxWidthPx - paddingPx) / charPx).toInt().coerceIn(24, 200)
        if (cols != FinderSession.columns) {
            FinderSession.columns = cols
            PythonRunner.setColumns(cols)
            context.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE)
                .edit().putInt("console_cols", cols).apply()
        }
    }

    // ---- import a file for an engine prompt ----------------------------
    val importLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) {
            Thread {
                try {
                    var name = "imported.txt"
                    context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                        ?.use { c -> if (c.moveToFirst()) name = c.getString(0) }
                    name = name.replace(Regex("[^A-Za-z0-9._-]"), "_")
                    val dir = File(context.filesDir, "finderx/imports").apply { mkdirs() }
                    val dest = File(dir, name)
                    context.contentResolver.openInputStream(uri)?.use { input ->
                        dest.outputStream().use { input.copyTo(it) }
                    }
                    sendWithEcho(dest.absolutePath)
                } catch (e: Exception) {
                    console.append("\r\n[App] Import failed: ${e.message}\r\n")
                }
            }.start()
        }
    }

    LaunchedEffect(listState) {
        snapshotFlow { listState.layoutInfo.visibleItemsInfo.lastOrNull()?.index }
            .collect { lastVisible ->
                val last = console.lines.size - 1
                stickToBottom = lastVisible == null || lastVisible >= last - 2
            }
    }
    LaunchedEffect(Unit) {
        snapshotFlow { console.revision }.collect {
            if (stickToBottom && console.lines.isNotEmpty()) {
                val target = console.lines.size - 1 + if (input.isNotEmpty()) 1 else 0
                listState.scrollToItem(target)
            }
        }
    }
    LaunchedEffect(input) {
        if (stickToBottom && input.isNotEmpty() && console.lines.isNotEmpty()) {
            listState.scrollToItem(console.lines.size)
        }
    }

    Column(
        Modifier
            .fillMaxSize()
            .navigationBarsPadding()
            .padding(bottom = 84.dp)
    ) {
        Row(
            Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Box(
                Modifier
                    .size(9.dp)
                    .clip(RoundedCornerShape(50))
                    .background(if (running) FinderGreen else FinderMuted)
            )
            Text(
                if (running) "Engine running" else "Engine stopped",
                color = if (running) FinderGreen else FinderMuted,
                fontSize = 13.sp,
                fontWeight = FontWeight.Bold,
                softWrap = false,
                modifier = Modifier.weight(1f),
            )
            if (running) {
                TextButton(onClick = { importLauncher.launch(arrayOf("*/*")) }) { Text("Import", softWrap = false) }
                OutlinedButton(onClick = { FinderSession.stop() }) { Text("Stop", softWrap = false) }
            }
            TextButton(onClick = { console.clear() }) { Text("Clear", softWrap = false) }
        }

        Box(
            Modifier
                .weight(1f)
                .fillMaxWidth()
                .padding(horizontal = 10.dp)
                .clip(RoundedCornerShape(18.dp))
                .background(FinderSurface)
                .onSizeChanged { size -> boxWidthPx = size.width }
        ) {
            if (!running && console.lines.isEmpty()) {
                Column(
                    Modifier.fillMaxSize(),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text("FinderX engine is off", color = FinderMuted)
                    Spacer(Modifier.height(12.dp))
                    Button(
                        onClick = { FinderSession.start(context) },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = FinderGreen,
                            contentColor = NxOnAccent,
                        ),
                        shape = RoundedCornerShape(14.dp),
                    ) { Text("Start", fontWeight = FontWeight.Bold) }
                }
            } else {
                LazyColumn(
                    state = listState,
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(horizontal = 8.dp),
                ) {
                    itemsIndexed(console.lines) { _, line ->
                        Text(
                            line,
                            fontFamily = FontFamily.Monospace,
                            fontSize = fontSize.sp,
                            lineHeight = (fontSize * 1.25f).sp,
                            softWrap = false,
                        )
                    }
                    if (input.isNotEmpty()) {
                        item(key = "live-echo") {
                            Text(
                                input + "▌",
                                fontFamily = FontFamily.Monospace,
                                fontSize = fontSize.sp,
                                lineHeight = (fontSize * 1.25f).sp,
                                softWrap = false,
                                color = FinderGreen,
                            )
                        }
                    }
                }
            }
        }

        if (running) {
            // Modern compact composer: one tonal pill for typing and a
            // circular send key - the old outlined field + wide button
            // looked basic and ate vertical space.
            Row(
                Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 12.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Row(
                    Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(26.dp))
                        .background(NxSurfaceHi)
                        .border(1.dp, NxBorder, RoundedCornerShape(26.dp))
                        .padding(horizontal = 16.dp, vertical = 13.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    BasicTextField(
                        value = input,
                        onValueChange = { input = it },
                        singleLine = true,
                        textStyle = TextStyle(
                            color = NxInk,
                            fontSize = 14.5.sp,
                            fontFamily = ManropeFamily,
                            fontWeight = FontWeight.Medium,
                        ),
                        cursorBrush = SolidColor(FinderGreen),
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                        keyboardActions = KeyboardActions(onSend = {
                            sendWithEcho(input)
                            input = ""
                        }),
                        modifier = Modifier.weight(1f),
                        decorationBox = { inner ->
                            if (input.isEmpty()) {
                                Text("Type here…", color = FinderMuted, fontSize = 14.5.sp, fontFamily = ManropeFamily)
                            }
                            inner()
                        },
                    )
                }
                val sendInteraction = remember { MutableInteractionSource() }
                Box(
                    Modifier
                        .size(46.dp)
                        .clip(CircleShape)
                        .background(if (input.isBlank()) NxSurfaceHi else FinderGreen)
                        .pressScale(sendInteraction)
                        .clickable(interactionSource = sendInteraction, indication = null, enabled = input.isNotBlank()) {
                            sendWithEcho(input)
                            input = ""
                        },
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        painterResource(R.drawable.ic_send),
                        contentDescription = "Send",
                        tint = if (input.isBlank()) FinderMuted else NxOnAccent,
                        modifier = Modifier.size(20.dp),
                    )
                }
            }
            Row(
                Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 12.dp),
                horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                TextButton(onClick = { sendWithEcho("") }) { Text("Enter", fontSize = 12.5.sp) }
                TextButton(onClick = { sendWithEcho("0") }) { Text("0 · Back", fontSize = 12.5.sp) }
            }
        } else {
            Row(
                Modifier
                    .fillMaxWidth()
                    .padding(8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text("Session ended", color = FinderMuted, fontSize = 13.sp)
                Spacer(Modifier.weight(1f))
                Button(
                    onClick = { FinderSession.start(context) },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = FinderGreen,
                        contentColor = NxOnAccent,
                    ),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Start again", fontWeight = FontWeight.Bold) }
            }
        }
    }
}

// ---------------------------------------------------------------- Settings

@Composable
private fun SettingsScreen(fontSize: Float, onFontSize: (Float) -> Unit) {
    val context = LocalContext.current
    val dataDir = remember { File(context.filesDir, "finderx/finderx_data") }
    var refreshKey by remember { mutableIntStateOf(0) }
    val enteredCards = remember { mutableSetOf<Int>() }
    val exportFiles = remember(refreshKey) {
        if (dataDir.isDirectory) {
            dataDir.walkTopDown()
                .filter { it.isFile }
                .sortedByDescending { it.lastModified() }
                .take(25)
                .toList()
        } else {
            emptyList()
        }
    }

    val importDataLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null) {
            Thread {
                try {
                    val tree = DocumentFile.fromTreeUri(context, uri)
                    if (tree != null) copyTreeIn(context, tree, dataDir)
                    FinderSession.console.append(
                        "\r\n[App] Old data imported. Restart the session to see history/DB.\r\n"
                    )
                } catch (e: Exception) {
                    FinderSession.console.append("\r\n[App] Data import failed: ${e.message}\r\n")
                }
            }.start()
        }
    }
    val backupLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null && dataDir.isDirectory) {
            Thread {
                try {
                    val tree = DocumentFile.fromTreeUri(context, uri)
                    val dest = tree?.createDirectory("finderx_data") ?: tree
                    if (dest != null) copyDirOut(context, dataDir, dest)
                    FinderSession.console.append("\r\n[App] Data backup done.\r\n")
                } catch (e: Exception) {
                    FinderSession.console.append("\r\n[App] Backup failed: ${e.message}\r\n")
                }
            }.start()
        }
    }

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(start = 16.dp, top = 16.dp, end = 16.dp, bottom = 124.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Text("Settings", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)

        Card(
            colors = CardDefaults.cardColors(containerColor = FinderSurface),
            shape = RoundedCornerShape(24.dp),
            border = BorderStroke(1.dp, NxBorder),
            modifier = Modifier.fillMaxWidth().staggerIn(0, enteredCards),
        ) {
            val updateScope = rememberCoroutineScope()
            var checking by remember { mutableStateOf(false) }
            var checkedLatest by remember { mutableStateOf(false) }
            var updateError by remember { mutableStateOf<String?>(null) }
            var pendingUpdate by remember { mutableStateOf<Updater.Info?>(null) }
            var downloadPct by remember { mutableStateOf(-1) }
            val currentName = remember { Updater.currentName(context) }
            Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    LogoBadgeTile(52)
                    Column(
                        Modifier.weight(1f),
                        verticalArrangement = Arrangement.spacedBy(2.dp),
                    ) {
                        FxCardTitle("App update")
                        Text(
                            "FinderX v$currentName",
                            color = FinderMuted,
                            fontFamily = ManropeFamily,
                            fontSize = 12.5.sp,
                        )
                    }
                    when {
                        pendingUpdate != null -> StatusPill("UPDATE AVAILABLE", hot = true)
                        checkedLatest -> StatusPill("UP TO DATE", hot = false)
                        else -> VerifiedPill()
                    }
                }
                when {
                    downloadPct >= 0 -> Column(
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Row(
                            Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                "Downloading FinderX ${pendingUpdate?.name ?: ""}\u2026",
                                fontFamily = ManropeFamily,
                                fontWeight = FontWeight.Bold,
                                fontSize = 13.sp,
                                color = NxMuted,
                            )
                            Text(
                                "$downloadPct%",
                                fontFamily = ManropeFamily,
                                fontWeight = FontWeight.ExtraBold,
                                fontSize = 15.sp,
                                color = FinderGreen,
                            )
                        }
                        WavyProgress(downloadPct / 100f, Modifier.fillMaxWidth())
                    }
                    pendingUpdate != null -> WhatsNewCard(pendingUpdate!!.notes, null)
                    checking -> Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            color = FinderGreen,
                            strokeWidth = 2.5.dp,
                        )
                        Text(
                            "Checking for updates\u2026",
                            fontFamily = ManropeFamily,
                            fontSize = 13.5.sp,
                            color = NxMuted,
                        )
                    }
                    checkedLatest -> Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(11.dp),
                    ) {
                        Box(
                            Modifier
                                .size(32.dp)
                                .clip(CircleShape)
                                .background(AppThemeState.accentSoft),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                painterResource(R.drawable.ic_check),
                                contentDescription = null,
                                tint = FinderGreen,
                                modifier = Modifier.size(16.dp),
                            )
                        }
                        Column {
                            Text(
                                "You're on the latest version",
                                fontFamily = ManropeFamily,
                                fontWeight = FontWeight.Bold,
                                fontSize = 13.5.sp,
                                color = NxInk,
                            )
                            Text(
                                "FinderX v$currentName is the newest build.",
                                fontFamily = ManropeFamily,
                                fontSize = 12.sp,
                                color = NxMuted,
                            )
                        }
                    }
                    else -> FxCaption(
                        "Installs over this app \u2014 data and settings stay. " +
                            "The app also checks once a day on its own and " +
                            "shows the update sheet."
                    )
                }
                if (updateError != null && downloadPct < 0) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Icon(
                            painterResource(R.drawable.ic_close),
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.error,
                            modifier = Modifier.size(16.dp),
                        )
                        Text(
                            updateError!!,
                            fontFamily = ManropeFamily,
                            fontSize = 13.sp,
                            color = MaterialTheme.colorScheme.error,
                        )
                    }
                }
                val updateBtnInteraction = remember { MutableInteractionSource() }
                Button(
                    onClick = {
                        val info = pendingUpdate
                        if (info == null) {
                            updateScope.launch {
                                checking = true
                                updateError = null
                                try {
                                    val found = Updater.check(context)
                                    if (found == null) {
                                        checkedLatest = true
                                    } else {
                                        pendingUpdate = found
                                        checkedLatest = false
                                    }
                                } catch (e: Exception) {
                                    updateError =
                                        "Check failed \u2014 check your connection and try again."
                                }
                                checking = false
                            }
                        } else {
                            updateScope.launch {
                                updateError = null
                                try {
                                    downloadPct = 0
                                    val file = Updater.download(context, info) { pct ->
                                        downloadPct = pct
                                    }
                                    downloadPct = -1
                                    if (!Updater.install(
                                            context, file, info.name, info.notes
                                        )
                                    ) {
                                        updateError = "Allow \u201cinstall unknown apps\u201d " +
                                            "for FinderX, then tap Update again."
                                    }
                                } catch (e: Exception) {
                                    downloadPct = -1
                                    updateError =
                                        "Download failed \u2014 check your connection and try again."
                                }
                            }
                        }
                    },
                    enabled = !checking && downloadPct < 0,
                    interactionSource = updateBtnInteraction,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = FinderGreen,
                        contentColor = NxOnAccent,
                        disabledContainerColor = FinderGreen.copy(alpha = 0.45f),
                        disabledContentColor = NxOnAccent,
                    ),
                    shape = RoundedCornerShape(50),
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(54.dp)
                        .pressScale(updateBtnInteraction),
                ) {
                    Icon(
                        painterResource(
                            if (pendingUpdate != null) {
                                R.drawable.ic_download
                            } else {
                                R.drawable.ic_tool_sync
                            }
                        ),
                        contentDescription = null,
                        modifier = Modifier.size(19.dp),
                    )
                    Spacer(Modifier.width(8.dp))
                    Text(
                        when {
                            checking -> "Checking\u2026"
                            downloadPct >= 0 -> "Downloading $downloadPct%"
                            pendingUpdate != null ->
                                "Download & install v${pendingUpdate!!.name}"
                            checkedLatest -> "Check again"
                            else -> "Check for updates"
                        },
                        fontFamily = ManropeFamily,
                        fontWeight = FontWeight.ExtraBold,
                        fontSize = 15.sp,
                    )
                }
                // Last install outcome - the custom installer saves
                // it, so a failure reason lives here in the app too,
                // not only in a notification. Refreshed on resume.
                var resumeTick by remember { mutableStateOf(0) }
                DisposableEffect(Unit) {
                    val lc = (context as? androidx.activity.ComponentActivity)?.lifecycle
                    val obs = androidx.lifecycle.LifecycleEventObserver { _, e ->
                        if (e == androidx.lifecycle.Lifecycle.Event.ON_RESUME) resumeTick++
                    }
                    if (lc != null) lc.addObserver(obs)
                    onDispose { if (lc != null) lc.removeObserver(obs) }
                }
                val lastResult = remember(resumeTick) {
                    context.getSharedPreferences(
                        "finderx_ui", android.content.Context.MODE_PRIVATE
                    ).getString("install_result", null)
                }
                if (!lastResult.isNullOrBlank()) {
                    val okRes = lastResult.startsWith("OK|")
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(14.dp))
                            .background(NxSurfaceHi)
                            .padding(horizontal = 12.dp, vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Icon(
                            painterResource(
                                if (okRes) R.drawable.ic_check else R.drawable.ic_close
                            ),
                            contentDescription = null,
                            tint = if (okRes) FinderGreen else MaterialTheme.colorScheme.error,
                            modifier = Modifier.size(15.dp),
                        )
                        Text(
                            "Last install: " + lastResult.substringAfter("|"),
                            fontFamily = ManropeFamily,
                            fontSize = 12.5.sp,
                            color = if (okRes) FinderGreen else MaterialTheme.colorScheme.error,
                        )
                    }
                }
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = FinderSurface),
            shape = RoundedCornerShape(24.dp),
            border = BorderStroke(1.dp, NxBorder),
            modifier = Modifier.fillMaxWidth().staggerIn(1, enteredCards),
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    ToolIcon(R.drawable.ic_download, size = 36)
                    Column(Modifier.weight(1f)) {
                        FxCardTitle("Installer")
                        Text("How updates get installed", color = FinderMuted, fontSize = 12.sp)
                    }
                }
                // Installer choice: custom (in-app session) or system.
                var installerMode by remember { mutableStateOf(Updater.installerMode(context)) }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("custom" to "Custom", "system" to "System").forEach { (mode, label) ->
                        val active = installerMode == mode
                        val inter = remember { MutableInteractionSource() }
                        Box(
                            Modifier
                                .clip(RoundedCornerShape(50))
                                .background(if (active) FinderGreen else NxSurfaceHi)
                                .border(1.dp, if (active) FinderGreen else NxBorder, RoundedCornerShape(50))
                                .pressScale(inter)
                                .clickable(interactionSource = inter, indication = null) {
                                    installerMode = mode
                                    Updater.setInstallerMode(context, mode)
                                }
                                .padding(horizontal = 16.dp, vertical = 8.dp),
                        ) {
                            Text(label, color = if (active) NxOnAccent else NxInk, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                        }
                    }
                }
                FxCaption(
                    if (installerMode == "custom") {
                        "Custom: the install runs inside FinderX — progress here, and if it fails you see the reason here too."
                    } else {
                        "System: the APK is handed to your phone's own installer, like any sideloaded app."
                    }
                )
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = FinderSurface),
            shape = RoundedCornerShape(24.dp),
            border = BorderStroke(1.dp, NxBorder),
            modifier = Modifier.fillMaxWidth().staggerIn(2, enteredCards),
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    ToolIcon(R.drawable.ic_tool_palette, size = 36)
                    Column(Modifier.weight(1f)) {
                        Text("Appearance", fontWeight = FontWeight.Bold)
                        Text("Theme — ${AppThemeState.modeName}", color = FinderMuted, fontSize = 12.sp)
                    }
                }
                // Live preview in the selected palette, like the big
                // apps' Look & feel gallery — the whole mood changes,
                // not just one accent colour.
                Box(
                    Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(16.dp))
                        .background(AppThemeState.palette.bg)
                        .border(1.dp, NxBorder, RoundedCornerShape(16.dp))
                        .padding(12.dp),
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Box(
                            Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .background(AppThemeState.palette.surface)
                                .padding(12.dp),
                        ) {
                            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Box(
                                    Modifier
                                        .fillMaxWidth(0.55f)
                                        .height(10.dp)
                                        .clip(RoundedCornerShape(5.dp))
                                        .background(Color(0xFFE6E6E6)),
                                )
                                Box(
                                    Modifier
                                        .fillMaxWidth(0.35f)
                                        .height(8.dp)
                                        .clip(RoundedCornerShape(4.dp))
                                        .background(AppThemeState.palette.muted),
                                )
                                Box(
                                    Modifier
                                        .fillMaxWidth()
                                        .height(4.dp)
                                        .clip(RoundedCornerShape(2.dp))
                                        .background(AppThemeState.palette.surfaceHi),
                                ) {
                                    Box(
                                        Modifier
                                            .fillMaxWidth(0.6f)
                                            .height(4.dp)
                                            .clip(RoundedCornerShape(2.dp))
                                            .background(AppThemeState.palette.accent),
                                    )
                                }
                            }
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Box(
                                Modifier
                                    .clip(RoundedCornerShape(50))
                                    .background(AppThemeState.palette.accent)
                                    .padding(horizontal = 12.dp, vertical = 5.dp),
                            ) { Text("Connect", color = Color.Black, fontSize = 11.sp, fontWeight = FontWeight.Bold) }
                            Box(
                                Modifier
                                    .clip(RoundedCornerShape(50))
                                    .background(AppThemeState.palette.surfaceHi)
                                    .padding(horizontal = 12.dp, vertical = 5.dp),
                            ) { Text("Details", color = Color(0xFFE6E6E6), fontSize = 11.sp) }
                        }
                    }
                }
                Row(
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    modifier = Modifier.horizontalScroll(rememberScrollState()),
                ) {
                    FX_PALETTES.forEach { palette ->
                        val selectedPalette = !AppThemeState.dynamic && AppThemeState.palette.name == palette.name
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Box(
                                Modifier
                                    .size(56.dp)
                                    .clip(RoundedCornerShape(16.dp))
                                    .background(palette.surface)
                                    .border(
                                        if (selectedPalette) 2.dp else 1.dp,
                                        if (selectedPalette) palette.accent else NxBorder,
                                        RoundedCornerShape(16.dp),
                                    )
                                    .clickable {
                                        applyPalette(palette)
                                        context.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE)
                                            .edit()
                                            .putString("accent_mode", "preset")
                                            .putString("palette_name", palette.name)
                                            .apply()
                                    },
                                contentAlignment = Alignment.Center,
                            ) {
                                Canvas(Modifier.size(38.dp).clip(RoundedCornerShape(50))) {
                                    drawRect(palette.bg)
                                    drawRect(
                                        palette.surfaceHi,
                                        topLeft = androidx.compose.ui.geometry.Offset(size.width / 2, 0f),
                                        size = androidx.compose.ui.geometry.Size(size.width / 2, size.height / 2),
                                    )
                                    drawRect(
                                        palette.accent,
                                        topLeft = androidx.compose.ui.geometry.Offset(size.width / 2, size.height / 2),
                                        size = androidx.compose.ui.geometry.Size(size.width / 2, size.height / 2),
                                    )
                                    drawRect(
                                        palette.surface,
                                        topLeft = androidx.compose.ui.geometry.Offset(0f, size.height / 2),
                                        size = androidx.compose.ui.geometry.Size(size.width / 2, size.height / 2),
                                    )
                                }
                                if (selectedPalette) {
                                    Box(
                                        Modifier
                                            .size(18.dp)
                                            .clip(RoundedCornerShape(50))
                                            .background(palette.accent),
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        Text("✓", color = Color.Black, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                                    }
                                }
                            }
                            Text(
                                palette.name.split(" ").first(),
                                fontSize = 10.sp,
                                color = if (selectedPalette) FinderGreen else FinderMuted,
                            )
                        }
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Dynamic color (Material You)", fontSize = 14.sp)
                        Text(
                            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S)
                                "Accent follows your wallpaper — Android 12+"
                            else
                                "Needs Android 12+ — this phone keeps the preset above",
                            color = FinderMuted, fontSize = 12.sp,
                        )
                    }
                    Switch(
                        checked = AppThemeState.dynamic,
                        enabled = Build.VERSION.SDK_INT >= Build.VERSION_CODES.S,
                        onCheckedChange = { on ->
                            val prefs = context.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE)
                            if (on) {
                                prefs.edit().putString("accent_mode", "dynamic").apply()
                            } else {
                                prefs.edit().putString("accent_mode", "preset").apply()
                            }
                            loadAccent(context)
                        },
                    )
                }
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = FinderSurface),
            shape = RoundedCornerShape(24.dp),
            border = BorderStroke(1.dp, NxBorder),
            modifier = Modifier.fillMaxWidth().staggerIn(3, enteredCards),
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    ToolIcon(R.drawable.ic_nav_settings, size = 36)
                    Column(Modifier.weight(1f)) {
                        Text("Console display", fontWeight = FontWeight.Bold)
                        Text("Font size — ${fontSize}sp", color = FinderMuted, fontSize = 12.sp)
                    }
                }
                Slider(
                    value = fontSize,
                    onValueChange = onFontSize,
                    valueRange = 8f..16f,
                    steps = 15,
                )
                Text(
                    "A smaller font fits more columns per line (like Termux). FinderX · Python engine inside the app · no Termux needed",
                    color = FinderMuted,
                    fontSize = 12.sp,
                )
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = FinderSurface),
            shape = RoundedCornerShape(24.dp),
            border = BorderStroke(1.dp, NxBorder),
            modifier = Modifier.fillMaxWidth().staggerIn(4, enteredCards),
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    ToolIcon(R.drawable.ic_tool_provider, size = 36)
                    Column(Modifier.weight(1f)) {
                        Text("Data", fontWeight = FontWeight.Bold)
                        Text("History, Provider DB, exports", color = FinderMuted, fontSize = 12.sp)
                    }
                    TextButton(onClick = { refreshKey++ }) { Text("Refresh", softWrap = false) }
                }
                Text(
                    "All your data lives inside the app and survives engine updates — like Termux, where the database stays when the .py changes. To bring old Termux data: copy the finderx_data folder to Download in Termux first, then pick that folder here.",
                    color = FinderMuted,
                    fontSize = 13.sp,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(
                        onClick = { importDataLauncher.launch(null) },
                        modifier = Modifier.weight(1f),
                    ) { Text("Import old data", softWrap = false) }
                    OutlinedButton(
                        onClick = { backupLauncher.launch(null) },
                        modifier = Modifier.weight(1f),
                    ) { Text("Back up data", softWrap = false) }
                }
                if (exportFiles.isEmpty()) {
                    Text("No files yet", color = FinderMuted, fontSize = 13.sp)
                } else {
                    exportFiles.forEach { file ->
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .background(Color(0xFF1B1B23))
                                .clickable { shareFile(context, file) }
                                .padding(horizontal = 12.dp, vertical = 10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            Text(
                                file.name,
                                fontSize = 12.sp,
                                fontFamily = FontFamily.Monospace,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f),
                            )
                            Text(
                                "${file.length() / 1024} KB",
                                color = FinderMuted,
                                fontSize = 11.sp,
                                softWrap = false,
                            )
                            Text(
                                "Share",
                                color = FinderGreen,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Bold,
                                softWrap = false,
                            )
                        }
                    }
                }
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = FinderSurface),
            shape = RoundedCornerShape(24.dp),
            border = BorderStroke(1.dp, NxBorder),
            modifier = Modifier.fillMaxWidth().staggerIn(5, enteredCards),
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    ToolIcon(R.drawable.ic_tool_scan, size = 36)
                    Column(Modifier.weight(1f)) {
                        Text("For long scans", fontWeight = FontWeight.Bold)
                        Text("Battery optimization", color = FinderMuted, fontSize = 12.sp)
                    }
                }
                Text(
                    "Turn off battery optimization so Android cannot stop a scan halfway.",
                    color = FinderMuted,
                    fontSize = 13.sp,
                )
                OutlinedButton(onClick = {
                    try {
                        val intent = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS).apply {
                            data = Uri.parse("package:" + context.packageName)
                        }
                        context.startActivity(intent)
                    } catch (e: Exception) {
                        try {
                            context.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                        } catch (ignored: Exception) {
                        }
                    }
                }) { Text("Open battery settings") }
            }
        }
    }
}

private fun shareFile(context: Context, file: File) {
    try {
        val uri = FileProvider.getUriForFile(context, context.packageName + ".files", file)
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = "*/*"
            putExtra(Intent.EXTRA_STREAM, uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(Intent.createChooser(intent, file.name))
    } catch (e: Exception) {
        FinderSession.console.append("\r\n[App] Share failed: ${e.message}\r\n")
    }
}

private fun copyTreeIn(context: Context, src: DocumentFile, destDir: File) {
    destDir.mkdirs()
    for (child in src.listFiles()) {
        val name = child.name ?: continue
        if (child.isDirectory) {
            copyTreeIn(context, child, File(destDir, name))
        } else if (child.isFile) {
            context.contentResolver.openInputStream(child.uri)?.use { input ->
                File(destDir, name).outputStream().use { input.copyTo(it) }
            }
        }
    }
}

private fun copyDirOut(context: Context, srcDir: File, dest: DocumentFile) {
    for (child in srcDir.listFiles() ?: emptyArray()) {
        if (child.isDirectory) {
            val sub = dest.createDirectory(child.name) ?: continue
            copyDirOut(context, child, sub)
        } else {
            val out = dest.createFile("application/octet-stream", child.name) ?: continue
            context.contentResolver.openOutputStream(out.uri)?.use { output ->
                child.inputStream().use { it.copyTo(output) }
            }
        }
    }
}

// ------------------------------------------------------------------
// InstallActivity: FinderX's own installer screen, the way MT
// Manager and friends do it. It is registered for APK files, so
// FinderX appears in "Open with" for .apk files, and the updater's
// Custom mode opens THIS screen instead of throwing the user at the
// system. Android's own confirmation may still appear on older
// versions - but it now sits inside our flow, and the result (or the
// exact failure reason) is shown here, in our UI.
// ------------------------------------------------------------------
class InstallActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        loadAccent(this)
        setContent {
            MaterialTheme(colorScheme = finderColors(), typography = finderTypography()) {
                InstallScreen(intent) { finish() }
            }
        }
    }
}

@Composable
private fun InstallScreen(source: Intent, onDone: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var file by remember { mutableStateOf<File?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var pkgName by remember { mutableStateOf("") }
    var appLabel by remember { mutableStateOf("") }
    var newVersion by remember { mutableStateOf("") }
    var oldVersion by remember { mutableStateOf<String?>(null) }
    var newCode by remember { mutableStateOf(0) }
    var oldCode by remember { mutableStateOf(0) }
    var iconBmp by remember { mutableStateOf<Bitmap?>(null) }
    var parts by remember { mutableStateOf<List<File>>(emptyList()) }
    var obbFiles by remember { mutableStateOf<List<File>>(emptyList()) }
    var bundle by remember { mutableStateOf(false) }
    var obbNote by remember { mutableStateOf("") }
    var phase by remember { mutableStateOf("info") }
    var failReason by remember { mutableStateOf("") }
    val notes = source.getStringExtra("notes") ?: ""
    val buildLabel = source.getStringExtra("build_label") ?: ""

    LaunchedEffect(Unit) {
        withContext(Dispatchers.IO) {
            try {
                val f: File = when {
                    source.getStringExtra("apk_path") != null ->
                        File(source.getStringExtra("apk_path")!!)
                    source.data != null -> {
                        val dst = File(ctx.cacheDir, "install-in.apk")
                        ctx.contentResolver.openInputStream(source.data!!).use { input ->
                            dst.outputStream().use { output -> input?.copyTo(output) }
                        }
                        dst
                    }
                    else -> throw IllegalStateException("No APK was provided")
                }
                // Universal formats: .apks/.xapk/.apkm (and any zip
                // holding .apk entries) are split bundles - extract
                // every part; base + splits install in ONE session.
                var baseFile = f
                val looksBundle = try {
                    java.util.zip.ZipFile(f).use { z ->
                        z.entries().asSequence().any { it.name.lowercase().endsWith(".apk") }
                    }
                } catch (e: Exception) {
                    false
                }
                if (looksBundle) {
                    val dir = File(ctx.cacheDir, "bundle").apply {
                        deleteRecursively()
                        mkdirs()
                    }
                    val foundParts = mutableListOf<File>()
                    val foundObbs = mutableListOf<File>()
                    java.util.zip.ZipFile(f).use { z ->
                        val entries = z.entries()
                        while (entries.hasMoreElements()) {
                            val e = entries.nextElement()
                            if (e.isDirectory) continue
                            val lname = e.name.lowercase()
                            val base = e.name.substringAfterLast('/')
                            when {
                                lname.endsWith(".apk") -> {
                                    val out = File(dir, base)
                                    z.getInputStream(e).use { input ->
                                        out.outputStream().use { input.copyTo(it) }
                                    }
                                    foundParts.add(out)
                                }
                                lname.endsWith(".obb") -> {
                                    val out = File(dir, base)
                                    z.getInputStream(e).use { input ->
                                        out.outputStream().use { input.copyTo(it) }
                                    }
                                    foundObbs.add(out)
                                }
                            }
                        }
                    }
                    if (foundParts.isEmpty()) {
                        throw IllegalStateException("No APK found inside that bundle")
                    }
                    baseFile = foundParts.firstOrNull { it.name.lowercase().contains("base") }
                        ?: foundParts.filter { !it.name.lowercase().startsWith("config.") }
                            .maxByOrNull { it.length() }
                        ?: foundParts.maxByOrNull { it.length() }!!
                    parts = foundParts
                    obbFiles = foundObbs
                    bundle = true
                } else {
                    parts = listOf(f)
                }
                @Suppress("DEPRECATION")
                val pi = ctx.packageManager.getPackageArchiveInfo(baseFile.absolutePath, 0)
                    ?: throw IllegalStateException("That file is not a valid APK")
                val appInfo = pi.applicationInfo
                    ?: throw IllegalStateException("That APK has no application info")
                appInfo.sourceDir = baseFile.absolutePath
                appInfo.publicSourceDir = baseFile.absolutePath
                pkgName = pi.packageName
                appLabel = ctx.packageManager.getApplicationLabel(appInfo).toString()
                newVersion = pi.versionName ?: ""
                @Suppress("DEPRECATION")
                newCode = if (Build.VERSION.SDK_INT >= 28) pi.longVersionCode.toInt() else pi.versionCode
                val installed = try {
                    ctx.packageManager.getPackageInfo(pi.packageName, 0)
                } catch (e: Exception) {
                    null
                }
                oldVersion = installed?.versionName
                @Suppress("DEPRECATION")
                oldCode = installed?.let {
                    if (Build.VERSION.SDK_INT >= 28) it.longVersionCode.toInt() else it.versionCode
                } ?: 0
                iconBmp = try {
                    val d = ctx.packageManager.getApplicationIcon(appInfo)
                    if (d is BitmapDrawable) {
                        d.bitmap
                    } else {
                        val b = Bitmap.createBitmap(
                            maxOf(1, d.intrinsicWidth), maxOf(1, d.intrinsicHeight),
                            Bitmap.Config.ARGB_8888,
                        )
                        val c = android.graphics.Canvas(b)
                        d.setBounds(0, 0, c.width, c.height)
                        d.draw(c)
                        b
                    }
                } catch (e: Exception) {
                    null
                }
                file = f
            } catch (e: Exception) {
                error = e.message ?: "Could not read that APK"
            }
        }
    }

    LaunchedEffect(phase) {
        if (phase == "working") {
            val startTs = System.currentTimeMillis()
            var waited = 0L
            while (waited < 180_000) {
                delay(600)
                waited += 600
                val prefs = ctx.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE)
                val ts = prefs.getLong("install_result_ts", 0)
                val res = prefs.getString("install_result", null)
                if (ts >= startTs && res != null) {
                    if (res.startsWith("OK|")) {
                        if (obbFiles.isNotEmpty()) {
                            obbNote = withContext(Dispatchers.IO) {
                                try {
                                    val obbDir = File(
                                        android.os.Environment.getExternalStorageDirectory(),
                                        "Android/obb/$pkgName",
                                    )
                                    obbDir.mkdirs()
                                    obbFiles.forEach { obb ->
                                        obb.inputStream().use { input ->
                                            File(obbDir, obb.name).outputStream().use { input.copyTo(it) }
                                        }
                                    }
                                    "Expansion files placed in Android/obb/$pkgName."
                                } catch (e: Exception) {
                                    "Installed, but the OBB files could not be placed: " +
                                        (e.message ?: "storage not writable")
                                }
                            }
                        }
                        phase = "done"
                    } else {
                        failReason = res.substringAfter("|")
                        phase = "failed"
                    }
                    break
                }
            }
            if (phase == "working") {
                failReason = "No answer from the installer yet - the result is also in the notification shade."
                phase = "failed"
            }
        }
    }

    Box(Modifier.fillMaxSize().background(NxBg)) {
        Column(
            Modifier.fillMaxSize().padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(11.dp),
            ) {
                Box(
                    Modifier
                        .size(40.dp)
                        .clip(RoundedCornerShape(13.dp))
                        .background(AppThemeState.accentSoft),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        painterResource(R.drawable.ic_download),
                        contentDescription = null,
                        tint = FinderGreen,
                        modifier = Modifier.size(21.dp),
                    )
                }
                Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
                    Text(
                        "FinderX Installer",
                        color = NxInk,
                        fontWeight = FontWeight.ExtraBold,
                        fontSize = 19.sp,
                    )
                    Text(
                        "Installs APKs and split bundles",
                        color = FinderMuted,
                        fontSize = 12.sp,
                    )
                }
                Spacer(Modifier.weight(1f))
                Box(
                    Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(AppThemeState.accentSoft)
                        .border(1.dp, FinderGreen.copy(alpha = 0.35f), RoundedCornerShape(999.dp))
                        .padding(horizontal = 9.dp, vertical = 4.dp),
                ) {
                    Text(
                        "UNIVERSAL",
                        color = FinderGreen,
                        fontWeight = FontWeight.Bold,
                        fontSize = 9.5.sp,
                    )
                }
            }
            if (error != null) {
                FxH2("Cannot install")
                Text(error!!, color = MaterialTheme.colorScheme.error, fontSize = 14.sp)
                Spacer(Modifier.weight(1f))
                Button(
                    onClick = onDone,
                    colors = ButtonDefaults.buttonColors(containerColor = FinderGreen, contentColor = NxOnAccent),
                    shape = RoundedCornerShape(50),
                    modifier = Modifier.fillMaxWidth().height(52.dp),
                ) { Text("Close", fontWeight = FontWeight.Bold) }
            } else if (file == null) {
                Spacer(Modifier.weight(1f))
                WavyProgress(0.35f, Modifier.fillMaxWidth())
                FxCaption("Reading the package…")
                Spacer(Modifier.weight(1f))
            } else {
                Card(
                    colors = CardDefaults.cardColors(containerColor = NxSurface),
                    shape = RoundedCornerShape(20.dp),
                    border = BorderStroke(1.dp, NxBorder),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                Row(
                    Modifier.padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    if (iconBmp != null) {
                        Image(
                            iconBmp!!.asImageBitmap(),
                            contentDescription = null,
                            modifier = Modifier.size(56.dp).clip(RoundedCornerShape(15.dp)),
                        )
                    }
                    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        FxH2(appLabel.ifBlank { pkgName })
                        FxCaption(pkgName)
                        // Some apps ship no versionName at all - fall
                        // back to the versionCode so a version is
                        // always detected and shown.
                        fun verText(name: String?, code: Int): String = when {
                            !name.isNullOrBlank() -> "v$name"
                            code > 0 -> "build $code"
                            else -> "version unknown"
                        }
                        Box(
                            Modifier
                                .clip(RoundedCornerShape(999.dp))
                                .background(AppThemeState.accentSoft)
                                .padding(horizontal = 9.dp, vertical = 3.dp),
                        ) {
                            Text(
                                if (oldVersion != null || oldCode > 0) {
                                    "${verText(oldVersion, oldCode)}  →  ${verText(newVersion, newCode)}"
                                } else {
                                    "New install · ${verText(newVersion, newCode)}"
                                },
                                color = FinderGreen, fontWeight = FontWeight.Bold, fontSize = 12.sp,
                            )
                        }
                        if (bundle) {
                            val totalMb = parts.sumOf { it.length() } / 1_000_000.0
                            FxCaption(
                                "Split bundle · ${parts.size} parts · " +
                                    String.format("%.1f MB", totalMb) +
                                    if (obbFiles.isNotEmpty()) " · + ${obbFiles.size} OBB" else ""
                            )
                        }
                    }
                }
                }
                if (notes.isNotBlank()) {
                    Card(
                        colors = CardDefaults.cardColors(containerColor = NxSurface),
                        shape = RoundedCornerShape(18.dp),
                        border = BorderStroke(1.dp, NxBorder),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Box(
                                    Modifier
                                        .size(26.dp)
                                        .clip(RoundedCornerShape(9.dp))
                                        .background(AppThemeState.accentSoft),
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Icon(
                                        painterResource(R.drawable.ic_sparkle),
                                        contentDescription = null,
                                        tint = FinderGreen,
                                        modifier = Modifier.size(15.dp),
                                    )
                                }
                                Text(
                                    "What's new",
                                    color = NxInk,
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 14.5.sp,
                                )
                            }
                            Text(notes, color = NxInk, fontSize = 13.sp)
                        }
                    }
                }
                when (phase) {
                    "working" -> {
                        WavyProgress(0.6f, Modifier.fillMaxWidth())
                        FxCaption("Installing… if Android shows its own confirmation, tap Install there - the result will come back here.")
                    }
                    "done" -> {
                        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Icon(painterResource(R.drawable.ic_check), contentDescription = null, tint = FinderGreen, modifier = Modifier.size(20.dp))
                                Text("Installed successfully.", color = FinderGreen, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                            }
                            if (obbNote.isNotBlank()) {
                                FxCaption(obbNote)
                            }
                        }
                    }
                    "failed" -> {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Icon(painterResource(R.drawable.ic_close), contentDescription = null, tint = MaterialTheme.colorScheme.error, modifier = Modifier.size(18.dp))
                            Text(failReason, color = MaterialTheme.colorScheme.error, fontSize = 13.5.sp)
                        }
                    }
                }
                Spacer(Modifier.weight(1f))
                if (phase == "done") {
                    Button(
                        onClick = onDone,
                        colors = ButtonDefaults.buttonColors(containerColor = FinderGreen, contentColor = NxOnAccent),
                        shape = RoundedCornerShape(50),
                        modifier = Modifier.fillMaxWidth().height(52.dp),
                    ) { Text("Done", fontWeight = FontWeight.Bold) }
                } else {
                    val installInter = remember { MutableInteractionSource() }
                    Button(
                        onClick = {
                            val f = file ?: return@Button
                            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
                                !ctx.packageManager.canRequestPackageInstalls()
                            ) {
                                val si = Intent(
                                    android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                    Uri.parse("package:" + ctx.packageName),
                                )
                                si.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                ctx.startActivity(si)
                                failReason = "Allow “install unknown apps” for FinderX, then come back and tap Install."
                                phase = "failed"
                            } else {
                                phase = "working"
                                scope.launch {
                                    try {
                                        withContext(Dispatchers.IO) {
                                            Updater.commitInstall(
                                                ctx,
                                                parts.ifEmpty { listOf(f) },
                                                pkgName,
                                                buildLabel.ifBlank { newVersion },
                                            )
                                        }
                                    } catch (e: Exception) {
                                        failReason = e.message ?: "The installer could not start"
                                        phase = "failed"
                                    }
                                }
                            }
                        },
                        enabled = phase == "info" || phase == "failed",
                        colors = ButtonDefaults.buttonColors(containerColor = FinderGreen, contentColor = NxOnAccent),
                        shape = RoundedCornerShape(50),
                        modifier = Modifier.fillMaxWidth().height(52.dp).pressScale(installInter),
                    ) {
                        Text(if (oldVersion != null) "Install update" else "Install", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                    }
                    OutlinedButton(
                        onClick = onDone,
                        shape = RoundedCornerShape(50),
                        border = BorderStroke(1.dp, NxBorder),
                        modifier = Modifier.fillMaxWidth().height(48.dp),
                    ) {
                        Text("Not now", color = FinderMuted, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                    }
                }
            }
        }
    }
}
