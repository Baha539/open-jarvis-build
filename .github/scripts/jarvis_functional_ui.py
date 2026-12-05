from pathlib import Path
import re
root=Path("source/app/src/main/java/com/openjarvis")

# DASHBOARD: real task outcome metrics and clickable history.
p=root/"ui/dashboard/DashboardScreen.kt"; s=p.read_text()
if "import androidx.compose.foundation.BorderStroke" not in s:
    lines = s.splitlines()
    if not lines or lines[0] != "package com.openjarvis.ui.dashboard":
        raise SystemExit("Dashboard package import anchor mismatch")
    lines.insert(1, "import androidx.compose.foundation.BorderStroke")
    s = "\n".join(lines) + "\n"
for imp in ["import androidx.compose.ui.draw.alpha", "import androidx.compose.foundation.lazy.items"]:
    if imp not in s:
        lines=s.splitlines()
        lines.insert(1, imp)
        s="\n".join(lines)+"\n"
s=s.replace('''    var recentTasks by remember { mutableStateOf<List<TaskNode>>(emptyList()) }
    var mostUsedApps by remember { mutableStateOf<List<AppNode>>(emptyList()) }
    var isSystemActive by remember { mutableStateOf(true) }''','''    var recentTasks by remember { mutableStateOf<List<TaskNode>>(emptyList()) }
    var mostUsedApps by remember { mutableStateOf<List<AppNode>>(emptyList()) }
    var showTaskHistory by remember { mutableStateOf(false) }
    var historyFilter by remember { mutableStateOf("ALL") }
    var isSystemActive by remember { mutableStateOf(true) }''',1)
s=s.replace('''    LaunchedEffect(Unit) {
        recentTasks = graphifyRepo.getRecentTasks(10)
        mostUsedApps = graphifyRepo.getMostUsedApps(4)
    }''','''    LaunchedEffect(graphifyRepo) {
        while (true) {
            recentTasks = graphifyRepo.getRecentTasks(1000)
            mostUsedApps = graphifyRepo.getMostUsedApps(1000)
            kotlinx.coroutines.delay(5000)
        }
    }''',1)
s=s.replace('''            StatsRow(tasks = recentTasks, alpha = statsAlpha)''','''            StatsRow(
                tasks = recentTasks,
                alpha = statsAlpha,
                onTasksClick = { historyFilter = "ALL"; showTaskHistory = true },
                onSuccessClick = { historyFilter = "SUCCESS"; showTaskHistory = true },
                onFailedClick = { historyFilter = "FAILED"; showTaskHistory = true },
                onUnknownClick = { historyFilter = "UNKNOWN"; showTaskHistory = true }
            )''',1)
s=s.replace('''            RecentTasksSection(tasks = recentTasks, alpha = tasksAlpha)''','''            RecentTasksSection(tasks = recentTasks, alpha = tasksAlpha,
                onSeeAll = { historyFilter = "ALL"; showTaskHistory = true })''',1)
anchor='''        BottomNavBar(
            onSettingsClick = onOpenSettings,
            modifier = Modifier.align(Alignment.BottomCenter)
        )
    }
}'''
replacement='''        BottomNavBar(
            onSettingsClick = onOpenSettings,
            onTasksClick = { historyFilter = "ALL"; showTaskHistory = true },
            modifier = Modifier.align(Alignment.BottomCenter)
        )
        if (showTaskHistory) TaskHistoryDialog(
            tasks = recentTasks, selectedFilter = historyFilter,
            onFilterChange = { historyFilter = it }, onDismiss = { showTaskHistory = false }
        )
    }
}'''
s=s.replace(anchor,replacement,1)

start=s.index("@Composable\nprivate fun StatsRow(")
end=s.index("@Composable\nprivate fun RecentTasksSection",start)
stats='''private fun taskOutcome(task: TaskNode): String {
    val r = task.result.trim().lowercase()
    return when {
        r == "success" || r.startsWith("success:") || r.contains("done") -> "SUCCESS"
        r.contains("failed") || r.contains("error") -> "FAILED"
        else -> "UNKNOWN"
    }
}

@Composable
private fun StatsRow(
    tasks: List<TaskNode>, alpha: Float,
    onTasksClick: () -> Unit, onSuccessClick: () -> Unit, onFailedClick: () -> Unit, onUnknownClick: () -> Unit
) {
    val ok = tasks.count { taskOutcome(it) == "SUCCESS" }
    val failed = tasks.count { taskOutcome(it) == "FAILED" }
    val unknown = tasks.count { taskOutcome(it) == "UNKNOWN" }
    Column(Modifier.alpha(alpha), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StatCard(ok, "ВЫПОЛНЕНО", Modifier.weight(1f), onSuccessClick)
            StatCard(failed, "ОШИБКИ", Modifier.weight(1f), onFailedClick)
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StatCard(tasks.size, "ВСЕГО ЗАДАЧ", Modifier.weight(1f), onTasksClick)
            StatCard(unknown, "БЕЗ РЕЗУЛЬТАТА", Modifier.weight(1f), onUnknownClick)
        }
        Text("Последние " + tasks.size + " записей локальной истории (максимум 1000)", color = VoidColor.TextDisabled, fontSize = 9.sp)
    }
}

@Composable
private fun StatCard(count: Int, label: String, modifier: Modifier = Modifier, onClick: () -> Unit = {}) {
    Surface(
        modifier = modifier.height(72.dp).clickable(onClick = onClick),
        shape = RoundedCornerShape(14.dp), color = VoidColor.Void800,
        border = androidx.compose.foundation.BorderStroke(1.dp, VoidColor.BorderSubtle)
    ) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.Center) {
            Text(count.toString(), style = TextStyle(fontWeight = FontWeight(700), fontSize = 22.sp, color = VoidColor.TextPrimary))
            Text(label, style = TextStyle(fontSize = 10.sp, color = VoidColor.TextDisabled))
        }
    }
}

@Composable
private fun TaskHistoryDialog(
    tasks: List<TaskNode>, selectedFilter: String,
    onFilterChange: (String) -> Unit, onDismiss: () -> Unit
) {
    val filtered = when (selectedFilter) {
        "SUCCESS" -> tasks.filter { taskOutcome(it) == "SUCCESS" }
        "FAILED" -> tasks.filter { taskOutcome(it) == "FAILED" }
        "UNKNOWN" -> tasks.filter { taskOutcome(it) == "UNKNOWN" }
        else -> tasks
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("История задач (" + filtered.size + ")") },
        text = {
            Column {
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    listOf("ALL" to "Все", "SUCCESS" to "Успешные", "FAILED" to "Ошибки", "UNKNOWN" to "Без статуса").forEach { pair ->
                        FilterChip(selected = selectedFilter == pair.first, onClick = { onFilterChange(pair.first) }, label = { Text(pair.second, fontSize = 10.sp) })
                    }
                }
                Spacer(Modifier.height(8.dp))
                if (filtered.isEmpty()) Text("Записей пока нет")
                else androidx.compose.foundation.lazy.LazyColumn(Modifier.heightIn(max = 420.dp)) {
                    items(filtered, key = { it.id }) { task ->
                        val outcome = taskOutcome(task)
                        Column(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
                            Text(task.command, color = VoidColor.TextPrimary, fontSize = 13.sp)
                            Text(
                                (when(outcome) { "SUCCESS" -> "Выполнено · "; "FAILED" -> "Ошибка · "; else -> "Результат не подтверждён · " }) + task.result,
                                color = when(outcome) { "SUCCESS" -> VoidColor.Green; "FAILED" -> VoidColor.Red; else -> VoidColor.Amber },
                                fontSize = 10.sp
                            )
                            Text(java.text.SimpleDateFormat("dd.MM.yyyy HH:mm:ss", java.util.Locale.getDefault()).format(java.util.Date(task.timestamp)), color = VoidColor.TextDisabled, fontSize = 9.sp)
                            Divider(color = VoidColor.BorderSubtle)
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Закрыть") } },
        containerColor = VoidColor.Void900, titleContentColor = VoidColor.TextPrimary, textContentColor = VoidColor.TextSecondary
    )
}

'''
s=s[:start]+stats+s[end:]
s=s.replace('private fun RecentTasksSection(tasks: List<TaskNode>, alpha: Float) {','private fun RecentTasksSection(tasks: List<TaskNode>, alpha: Float, onSeeAll: () -> Unit) {',1)
s=s.replace('''                text = "see all →",
                style = TextStyle(''','''                text = "ВСЯ ИСТОРИЯ →",
                modifier = Modifier.clickable(onClick = onSeeAll).padding(6.dp),
                style = TextStyle(''',1)
s=s.replace('''    val isSuccess = task.result.contains("Opened") || task.result.contains("Success")
    val outcomeColor = if (isSuccess) VoidColor.Green else VoidColor.Red''','''    val outcome = taskOutcome(task)
    val isSuccess = outcome == "SUCCESS"
    val outcomeColor = when (outcome) { "SUCCESS" -> VoidColor.Green; "FAILED" -> VoidColor.Red; else -> VoidColor.Amber }''',1)
s=s.replace('''text = if (isSuccess) "done" else "failed",''','''text = when (outcome) { "SUCCESS" -> "выполнено"; "FAILED" -> "ошибка"; else -> "неизвестно" },''',1)
s=s.replace('''color = VoidColor.Green.copy(alpha = 0.12f)''','''color = outcomeColor.copy(alpha = 0.12f)''',1)
# Wire the Tasks tab and app shortcuts to their real destinations.
s=s.replace('''private fun BottomNavBar(
    onSettingsClick: () -> Unit,
    modifier: Modifier = Modifier
)''','''private fun BottomNavBar(
    onSettingsClick: () -> Unit,
    onTasksClick: () -> Unit,
    modifier: Modifier = Modifier
)''',1)
s=s.replace('''modifier = Modifier.clickable {
                            if (isSettings) onSettingsClick()
                        }''','''modifier = Modifier.clickable {
                            when (item) {
                                "Settings" -> onSettingsClick()
                                "Tasks" -> onTasksClick()
                            }
                        }''',1)
s=s.replace('''                        modifier = Modifier.clickable {
                            if (isSettings) onSettingsClick()
                        }''','''                        modifier = Modifier.clickable {
                            when (item) {
                                "Settings" -> onSettingsClick()
                                "Tasks" -> onTasksClick()
                            }
                        }''',1)
if "import androidx.compose.ui.platform.LocalContext" not in s:
    lines=s.splitlines()
    lines.insert(1, "import androidx.compose.ui.platform.LocalContext")
    s="\n".join(lines)+"\n"
s=s.replace('''private fun AppTile(app: AppNode) {
    Surface(
        modifier = Modifier
            .aspectRatio(1f)''','''private fun AppTile(app: AppNode) {
    val context = LocalContext.current
    Surface(
        modifier = Modifier
            .clickable {
                context.packageManager.getLaunchIntentForPackage(app.packageName)?.let { context.startActivity(it) }
            }
            .aspectRatio(1f)''',1)
p.write_text(s)
print("TASK_METRICS_HISTORY_AND_NAVIGATION_PATCHED")

# SETTINGS: real connection test + Android permission settings actions/status.
p=root/"ui/settings/SettingsScreen.kt"; s=p.read_text()
# Keep the permission row source-compatible while Android permission actions are wired.
permission_sig = """private fun PermissionRow(
    title: String,
    subtitle: String
) {"""
permission_new = """private fun PermissionRow(
    title: String,
    subtitle: String,
    isGranted: Boolean = false,
    onClick: () -> Unit = {}
) {"""
if s.count(permission_sig) != 1:
    raise SystemExit("PermissionRow signature anchor mismatch")
s = s.replace(permission_sig, permission_new, 1)
s = s.replace("    val isGranted by remember { mutableStateOf(false) }\\n", "", 1)
surface_anchor = """        modifier = Modifier
            .fillMaxWidth()
            .height(64.dp),"""
surface_new = """        modifier = Modifier
            .fillMaxWidth()
            .height(64.dp)
            .clickable(onClick = onClick),"""
if s.count(surface_anchor) != 1:
    raise SystemExit("PermissionRow Surface modifier anchor mismatch")
s = s.replace(surface_anchor, surface_new, 1)
for imp in [
'import android.content.ComponentName','import android.content.Intent','import android.provider.Settings',
'import androidx.compose.ui.platform.LocalContext','import kotlinx.coroutines.launch',
'import com.openjarvis.accessibility.JarvisAccessibilityService','import com.openjarvis.voice.VoiceManager','import com.openjarvis.voice.STTMode']:
    if imp not in s: s=s.replace("package com.openjarvis.ui.settings\n","package com.openjarvis.ui.settings\n\n"+imp+"\n",1)
s=s.replace('''    var sttMode by remember { mutableStateOf(if (voiceManager.getSTTMode() == STTMode.AUTO_VAD) "Auto (VAD)" else "Push to Talk") }
    
    LaunchedEffect(selectedProvider)''','''    var sttMode by remember { mutableStateOf("Push to Talk") }
    val context = LocalContext.current
    val voiceManager = remember(context) { VoiceManager(context) }
    DisposableEffect(voiceManager) { onDispose { voiceManager.release() } }
    val accessibilityComponent = ComponentName(context, JarvisAccessibilityService::class.java)
    val enabledServices = Settings.Secure.getString(context.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES).orEmpty()
    val accessibilityGranted = enabledServices.split(':').any { it.equals(accessibilityComponent.flattenToString(), ignoreCase = true) }
    val overlayGranted = Settings.canDrawOverlays(context)
    
    LaunchedEffect(selectedProvider)''',1)
s=s.replace('''                TestConnectionButton(
                    apiKey = apiKey,
                    baseUrl = baseUrl,
                    model = model,
                    onSave = { name, url, key, mdl ->
                        onSaveProvider(name, url, key, mdl)
                        lastSaved = System.currentTimeMillis()
                        savedVisible = true
                    }
                )''','''                TestConnectionButton(
                    provider = selectedProvider, apiKey = apiKey, baseUrl = baseUrl, model = model,
                    onSave = { name, url, key, mdl ->
                        onSaveProvider(name, url, key, mdl)
                        lastSaved = System.currentTimeMillis()
                        savedVisible = true
                    }
                )''',1)
s=s.replace('''                PermissionRow(
                    title = "Accessibility",
                    subtitle = "Required — Tap to enable"
                )''','''                PermissionRow(
                    title = "Accessibility",
                    subtitle = if (accessibilityGranted) "Разрешение включено" else "Нажмите, чтобы открыть настройки Android",
                    isGranted = accessibilityGranted,
                    onClick = { context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
                )''',1)
s=s.replace('''                PermissionRow(
                    title = "Overlay",
                    subtitle = "Required — Tap to enable"
                )''','''                PermissionRow(
                    title = "Overlay",
                    subtitle = if (overlayGranted) "Разрешение включено" else "Нажмите, чтобы разрешить отображение поверх окон",
                    isGranted = overlayGranted,
                    onClick = { context.startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, android.net.Uri.parse("package:" + context.packageName)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
                )''',1)

start=s.index("@Composable\nprivate fun TestConnectionButton("); end=s.index("\nsealed class TestState",start)
btn='''@Composable
private fun TestConnectionButton(
    provider: String, apiKey: String, baseUrl: String, model: String,
    onSave: (String, String, String, String) -> Unit
) {
    var testState by remember { mutableStateOf<TestState>(TestState.Idle) }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val adapter = remember(context) { UniversalAdapter(context) }
    val borderColor by animateColorAsState(
        targetValue = when(testState) { is TestState.Idle -> VoidColor.VioletDim; is TestState.Loading -> VoidColor.Violet; is TestState.Success -> VoidColor.Green; is TestState.Error -> VoidColor.Red },
        animationSpec = tween(200), label = "btn_border"
    )
    val textColor = when(testState) { is TestState.Success -> VoidColor.Green; is TestState.Error -> VoidColor.Red; else -> VoidColor.Violet }
    OutlinedButton(
        onClick = {
            if (provider != "Ollama (Local)" && provider != "Local (LlamaCpp)" && apiKey.isBlank()) {
                testState = TestState.Error("API key is empty")
            } else if (provider == "Custom" && baseUrl.isBlank()) {
                testState = TestState.Error("Base URL is empty")
            } else {
                onSave(provider, baseUrl, apiKey, model)
                adapter.saveSettings(provider, baseUrl, apiKey, model)
                testState = TestState.Loading
                scope.launch {
                    val result = adapter.testConnection()
                    testState = result.fold({ TestState.Success(it) }, { TestState.Error(it.message ?: "Connection failed") })
                }
            }
        },
        modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, borderColor),
        colors = ButtonDefaults.outlinedButtonColors(contentColor = textColor),
        enabled = testState !is TestState.Loading
    ) {
        when(val state = testState) {
            is TestState.Idle -> Text("Проверить подключение")
            is TestState.Loading -> CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp, color = VoidColor.Violet)
            is TestState.Success -> { Icon(Icons.Default.Check, contentDescription = null); Spacer(Modifier.width(8.dp)); Text("Подключено — " + state.ms + " мс") }
            is TestState.Error -> Text("Ошибка: " + state.message.take(42))
        }
    }
}

'''
s=s[:start]+btn+s[end:]
start=s.index("@Composable\nprivate fun PermissionRow("); end=s.index("\n@Composable\nprivate fun AboutSection",start)
perm='''@Composable
private fun PermissionRow(title: String, subtitle: String, isGranted: Boolean, onClick: () -> Unit) {
    val statusColor = if (isGranted) VoidColor.Green else VoidColor.Amber
    Surface(
        modifier = Modifier.fillMaxWidth().height(68.dp).clickable(onClick = onClick),
        shape = RoundedCornerShape(16.dp), color = VoidColor.Void900,
        border = BorderStroke(1.dp, VoidColor.BorderSubtle)
    ) {
        Row(Modifier.fillMaxSize().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(36.dp).clip(RoundedCornerShape(8.dp)).background(statusColor.copy(alpha = 0.12f)), contentAlignment = Alignment.Center) {
                Icon(Icons.Default.Check, contentDescription = null, tint = statusColor, modifier = Modifier.size(20.dp))
            }
            Spacer(Modifier.width(16.dp))
            Column(Modifier.weight(1f)) {
                Text(title, color = VoidColor.TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                Text(subtitle, color = statusColor, fontSize = 10.sp)
            }
            Icon(Icons.Filled.KeyboardArrowRight, contentDescription = "Открыть настройки", tint = statusColor)
        }
    }
}
'''
s=s[:start]+perm+s[end:]
p.write_text(s)
print("REAL_CONNECTION_TEST_AND_PERMISSION_ACTIONS_PATCHED")
