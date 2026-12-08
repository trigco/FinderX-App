package com.finderx.app

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.finderx.app.net.NetworkBridge
import com.finderx.app.python.FinderSession
import com.finderx.app.python.PythonRunner
import kotlinx.coroutines.delay

private val FinderGreen = Color(0xFF22C55E)
private val FinderSurface = Color(0xFF0D0D10)
private val FinderMuted = Color(0xFF9BA3AF)

private val FinderColors = darkColorScheme(
    primary = FinderGreen,
    background = Color.Black,
    surface = FinderSurface,
    onBackground = Color(0xFFE6E6E6),
    onSurface = Color(0xFFE6E6E6),
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        }
        setContent {
            MaterialTheme(colorScheme = FinderColors) {
                FinderApp()
            }
        }
    }
}

private enum class Tab { Home, Console, Settings }

@Composable
private fun FinderApp() {
    val context = LocalContext.current
    var tab by remember { mutableStateOf(Tab.Home) }
    val prefs = remember { context.getSharedPreferences("finderx_ui", Context.MODE_PRIVATE) }
    var fontSize by remember { mutableFloatStateOf(prefs.getFloat("font_size", 13f)) }

    Scaffold(
        containerColor = Color.Black,
        bottomBar = {
            NavigationBar(containerColor = FinderSurface) {
                NavigationBarItem(
                    selected = tab == Tab.Home,
                    onClick = { tab = Tab.Home },
                    icon = { Icon(painterResource(R.drawable.ic_nav_home), contentDescription = "Home") },
                    label = { Text("Home") },
                )
                NavigationBarItem(
                    selected = tab == Tab.Console,
                    onClick = { tab = Tab.Console },
                    icon = { Icon(painterResource(R.drawable.ic_nav_console), contentDescription = "Console") },
                    label = { Text("Console") },
                )
                NavigationBarItem(
                    selected = tab == Tab.Settings,
                    onClick = { tab = Tab.Settings },
                    icon = { Icon(painterResource(R.drawable.ic_nav_settings), contentDescription = "Settings") },
                    label = { Text("Settings") },
                )
            }
        },
    ) { padding ->
        Box(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .background(Color.Black)
        ) {
            when (tab) {
                Tab.Home -> HomeScreen(onOpenConsole = { tab = Tab.Console })
                Tab.Console -> ConsoleScreen(fontSize = fontSize)
                Tab.Settings -> SettingsScreen(
                    fontSize = fontSize,
                    onFontSize = {
                        fontSize = it
                        prefs.edit().putFloat("font_size", it).apply()
                    },
                )
            }
        }
    }
}

// ---------------------------------------------------------------- Home

@Composable
private fun HomeScreen(onOpenConsole: () -> Unit) {
    val context = LocalContext.current
    var snap by remember { mutableStateOf(NetworkBridge.snapshot(context)) }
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
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                "FinderX",
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold,
            )
            Spacer(Modifier.padding(6.dp))
            Card(
                colors = CardDefaults.cardColors(containerColor = FinderSurface),
                shape = RoundedCornerShape(50),
            ) {
                Text(
                    "6.0.39 · App Edition",
                    Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                    color = FinderGreen,
                    fontSize = 12.sp,
                )
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = FinderSurface),
            shape = RoundedCornerShape(20.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Connected Network", fontWeight = FontWeight.Bold, color = FinderGreen)
                if (snap.networkType.isBlank() && snap.dnsServers.isEmpty()) {
                    Text("No active network", color = FinderMuted)
                } else {
                    NetRow("Network", snap.networkType.ifBlank { "—" })
                    NetRow(
                        "DNS",
                        snap.dnsServers.takeIf { it.isNotEmpty() }?.joinToString(", ") ?: "Not visible",
                    )
                    if (snap.privateDns.isNotBlank()) NetRow("Private DNS", snap.privateDns)
                    NetRow("Gateway", snap.gateways.firstOrNull() ?: "—")
                    NetRow("Interface", snap.iface.ifBlank { "—" })
                    NetRow(
                        "Local IP",
                        snap.localIps.firstOrNull { it.contains('.') } ?: snap.localIps.firstOrNull() ?: "—",
                    )
                }
                Text(
                    "Android থেকে সরাসরি পড়া — কোনো guess না",
                    color = FinderMuted,
                    fontSize = 12.sp,
                )
            }
        }

        Button(
            onClick = {
                FinderSession.start(context)
                onOpenConsole()
            },
            colors = ButtonDefaults.buttonColors(containerColor = FinderGreen, contentColor = Color.Black),
            shape = RoundedCornerShape(16.dp),
            modifier = Modifier
                .fillMaxWidth()
                .height(52.dp),
        ) {
            Text(if (running) "Console খোলো — FinderX চলছে" else "FinderX চালু করো", fontWeight = FontWeight.Bold)
        }

        Text("Tools", fontWeight = FontWeight.Bold)
        val tools = listOf(
            "Network Scanner", "DNS Resolver Pro",
            "CDN Finder", "Dosu Finder",
            "Provider DB", "Scan History",
        )
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            tools.chunked(2).forEach { rowTools ->
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    rowTools.forEach { tool ->
                        Card(
                            colors = CardDefaults.cardColors(containerColor = FinderSurface),
                            shape = RoundedCornerShape(16.dp),
                            modifier = Modifier
                                .weight(1f)
                                .clickable {
                                    FinderSession.start(context)
                                    onOpenConsole()
                                },
                        ) {
                            Text(
                                tool,
                                Modifier.padding(horizontal = 14.dp, vertical = 18.dp),
                                fontWeight = FontWeight.Medium,
                            )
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

@Composable
private fun ConsoleScreen(fontSize: Float) {
    val context = LocalContext.current
    val activity = context as? ComponentActivity
    val running by FinderSession.running.collectAsState()
    val console = FinderSession.console
    val listState = rememberLazyListState()
    var input by remember { mutableStateOf("") }
    var stickToBottom by remember { mutableStateOf(true) }

    DisposableEffect(Unit) {
        activity?.window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        onDispose { activity?.window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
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
                listState.scrollToItem(console.lines.size - 1)
            }
        }
    }

    val density = LocalDensity.current
    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(
                if (running) "● চলছে" else "○ বন্ধ",
                color = if (running) FinderGreen else FinderMuted,
                fontSize = 13.sp,
                fontWeight = FontWeight.Bold,
            )
            Spacer(Modifier.weight(1f))
            if (running) {
                OutlinedButton(onClick = { FinderSession.stop() }) { Text("Stop") }
            }
            TextButton(onClick = { console.clear() }) { Text("Clear") }
        }

        Box(
            Modifier
                .weight(1f)
                .fillMaxWidth()
                .onSizeChanged { size ->
                    val charWidthPx = with(density) { fontSize.sp.toPx() } * 0.602f
                    if (charWidthPx > 0) {
                        val cols = (size.width / charWidthPx).toInt().coerceIn(40, 220)
                        if (cols != FinderSession.columns) {
                            FinderSession.columns = cols
                            PythonRunner.setColumns(cols)
                        }
                    }
                }
        ) {
            if (!running && console.lines.isEmpty()) {
                Column(
                    Modifier.fillMaxSize(),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text("FinderX engine বন্ধ আছে", color = FinderMuted)
                    Spacer(Modifier.height(12.dp))
                    Button(
                        onClick = { FinderSession.start(context) },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = FinderGreen,
                            contentColor = Color.Black,
                        ),
                        shape = RoundedCornerShape(14.dp),
                    ) { Text("চালু করো", fontWeight = FontWeight.Bold) }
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
                        )
                    }
                }
            }
        }

        if (running) {
            Row(
                Modifier
                    .fillMaxWidth()
                    .padding(8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedTextField(
                    value = input,
                    onValueChange = { input = it },
                    singleLine = true,
                    placeholder = { Text("এখানে লিখে Enter…") },
                    modifier = Modifier.weight(1f),
                )
                Button(
                    onClick = {
                        FinderSession.bridge.sendInput(input)
                        input = ""
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = FinderGreen,
                        contentColor = Color.Black,
                    ),
                ) { Text("Send") }
            }
            Row(
                Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 8.dp, vertical = 2.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                TextButton(onClick = { FinderSession.bridge.sendInput("") }) { Text("Enter") }
                TextButton(onClick = { FinderSession.bridge.sendInput("0") }) { Text("0 · Back") }
            }
        }
    }
}

// ---------------------------------------------------------------- Settings

@Composable
private fun SettingsScreen(fontSize: Float, onFontSize: (Float) -> Unit) {
    val context = LocalContext.current
    Column(
        Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Text("Settings", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)

        Card(
            colors = CardDefaults.cardColors(containerColor = FinderSurface),
            shape = RoundedCornerShape(20.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(Modifier.padding(16.dp)) {
                Text("Console font size — ${fontSize.toInt()}sp")
                Slider(
                    value = fontSize,
                    onValueChange = onFontSize,
                    valueRange = 11f..20f,
                )
                Text(
                    "FinderX 6.0.39 · Python engine inside the app · Termux লাগে না",
                    color = FinderMuted,
                    fontSize = 12.sp,
                )
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = FinderSurface),
            shape = RoundedCornerShape(20.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("লম্বা scan-এর জন্য", fontWeight = FontWeight.Bold)
                Text(
                    "Battery optimization বন্ধ রাখলে Android scan মাঝপথে থামাতে পারবে না।",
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
                }) { Text("Battery optimization সেটিং খোলো") }
            }
        }
    }
}
