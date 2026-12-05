from pathlib import Path
import re

ROOT = Path("source/app/src/main/java/com/openjarvis")

def once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

# ---------------------------------------------------------------------------
# Russian-first speech: never silently switch Jarvis to an English TTS voice.
# Prefer a Russian voice whose Android voice identifier explicitly says male.
# Android does not expose a reliable gender field, so retain the best Russian
# voice if the engine does not publish gender in its identifier.
# ---------------------------------------------------------------------------
p = ROOT / "voice/AndroidTTSEngine.kt"
s = p.read_text()
s = once(s, "private var speechRate = 0.92f", "private var speechRate = 0.88f", "TTS speech rate")
s = once(s, "private var pitch = 0.86f", "private var pitch = 0.82f", "TTS pitch")
s = s.replace(
    "isReady = engine.setLanguage(Locale(\"ru\", \"RU\")) >= TextToSpeech.LANG_AVAILABLE ||\n                    engine.setLanguage(Locale.US) >= TextToSpeech.LANG_AVAILABLE",
    "isReady = engine.setLanguage(Locale(\"ru\", \"RU\")) >= TextToSpeech.LANG_AVAILABLE"
)
if "engine.setLanguage(Locale.US) >= TextToSpeech.LANG_AVAILABLE" in s:
    raise SystemExit("English TTS fallback is still enabled")
language_pattern = re.compile(r"(?ms)    private fun languageFor\(text: String\): Locale \{.*?^    \}")
s, n = language_pattern.subn(
    '    private fun languageFor(text: String): Locale = Locale("ru", "RU")',
    s, count=1
)
if n != 1:
    raise SystemExit("TTS languageFor replacement mismatch")
old_sort = ".sortedWith(compareByDescending<Voice> { it.quality }.thenBy { it.isNetworkConnectionRequired })"
new_sort = """.sortedWith(
                compareByDescending<Voice> { voice ->
                    listOf("male", "man", "муж", "мужск").any { voice.name.contains(it, ignoreCase = true) }
                }.thenByDescending { it.quality }
                    .thenBy { it.isNetworkConnectionRequired }
            )"""
if old_sort in s:
    s = s.replace(old_sort, new_sort, 1)
elif "listOf(\"male\", \"man\", \"муж\", \"мужск\")" not in s:
    raise SystemExit("Russian male voice preference anchor mismatch")
# No English voice fallback if a Russian voice is not installed.
fallback_pattern = re.compile(
    r"(?ms)        \} else \{\n            val languageStatus = engine\.setLanguage\(locale\)\n"
    r"            if \(languageStatus < TextToSpeech\.LANG_AVAILABLE\) \{\n"
    r"                val fallback = engine\.voices\.orEmpty\(\)\n"
    r"                    \.sortedWith\(compareBy<Voice> \{ it\.isNetworkConnectionRequired \}\.thenByDescending \{ it\.quality \}\)\n"
    r"                    \.firstOrNull\(\)\n"
    r"                if \(fallback != null\) engine\.voice = fallback\n"
    r"            \}\n        \}"
)
s, n = fallback_pattern.subn("        } else {\n            engine.setLanguage(locale)\n        }", s, count=1)
if n != 1 and "val fallback = engine.voices.orEmpty()" in s:
    raise SystemExit("English fallback voice block was not removed")
p.write_text(s)

# Russian speech recognition is the default, independent of Android UI locale.
p = ROOT / "voice/AndroidSTTEngine.kt"
s = p.read_text()
s = s.replace(
    'val deviceLanguage = Locale.getDefault().toLanguageTag().ifBlank { "ru-RU" }',
    'val deviceLanguage = "ru-RU"'
)
s = s.replace(
    'val deviceLanguage = Locale.getDefault().toLanguageTag()',
    'val deviceLanguage = "ru-RU"'
)
if 'putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ru-RU")' not in s:
    s = s.replace(
        'putExtra(RecognizerIntent.EXTRA_LANGUAGE, deviceLanguage)',
        'putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ru-RU")'
    )
if 'putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "ru-RU")' not in s:
    s = s.replace(
        'putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, deviceLanguage)',
        'putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "ru-RU")'
    )
if 'putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ru-RU")' not in s:
    raise SystemExit("Speech recognition is not configured for Russian")
p.write_text(s)

# ---------------------------------------------------------------------------
# The main screen becomes a monitor, not a standalone robot portrait.
# The central animated robot remains; real task/app counts and real recent
# task records are shown around it. No fake market prices/trades are invented.
# ---------------------------------------------------------------------------
p = ROOT / "ui/dashboard/DashboardScreen.kt"
s = p.read_text()
if "var showPhoneWizard by remember" not in s:
    s = once(
        s,
        "    var isSystemActive by remember { mutableStateOf(true) }",
        "    var isSystemActive by remember { mutableStateOf(true) }\n"
        "    var showPhoneWizard by remember { mutableStateOf(false) }",
        "Dashboard phone wizard state"
    )
s = s.replace("onConnectPhone = onOpenSettings", "onConnectPhone = { showPhoneWizard = true }")
hero_call = """            JarvisHeroSection(
                isActive = isSystemActive,
                onVoiceClick = onStartOverlay,
                onConnectPhone = { showPhoneWizard = true }
            )"""
monitor_call = hero_call + """
            Spacer(Modifier.height(14.dp))
            JarvisMonitorPanels(
                isActive = isSystemActive,
                taskCount = recentTasks.size,
                appCount = mostUsedApps.size,
                recentTasks = recentTasks.take(3)
            )
            if (showPhoneWizard) {
                PhoneConnectionWizard(onDismiss = { showPhoneWizard = false })
            }"""
if monitor_call not in s:
    s = once(s, hero_call, monitor_call, "Dashboard monitor insertion")
if "private fun JarvisMonitorPanels(" not in s:
    s += r'''

@Composable
private fun JarvisMonitorPanels(
    isActive: Boolean,
    taskCount: Int,
    appCount: Int,
    recentTasks: List<com.openjarvis.graphify.nodes.TaskNode>
) {
    val panel = Color(0xFF071629)
    val cyan = Color(0xFF35D8FF)
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(18.dp),
            color = panel,
            border = BorderStroke(1.dp, cyan.copy(alpha = 0.48f))
        ) {
            Column(Modifier.padding(14.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("СИСТЕМНЫЙ МОНИТОР", color = cyan, fontSize = 10.sp, letterSpacing = 2.sp, fontWeight = FontWeight.Bold)
                    Text(if (isActive) "● ONLINE" else "● STANDBY",
                        color = if (isActive) Color(0xFF55D69E) else Color(0xFFFFC266),
                        fontSize = 9.sp, fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.height(12.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    MonitorMetric("ЗАДАЧИ", taskCount.toString(), Modifier.weight(1f))
                    MonitorMetric("ПРИЛОЖЕНИЯ", appCount.toString(), Modifier.weight(1f))
                    MonitorMetric("ГОЛОС", "RU", Modifier.weight(1f))
                }
            }
        }
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(18.dp),
            color = panel,
            border = BorderStroke(1.dp, Color(0xFF287EB5).copy(alpha = 0.55f))
        ) {
            Column(Modifier.padding(14.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("ЖУРНАЛ ОПЕРАЦИЙ", color = cyan, fontSize = 10.sp, letterSpacing = 1.8.sp, fontWeight = FontWeight.Bold)
                    Text("LIVE", color = Color(0xFF55D69E), fontSize = 9.sp)
                }
                Spacer(Modifier.height(8.dp))
                if (recentTasks.isEmpty()) {
                    Text("Ожидаю первые команды и действия", color = Color(0xFF8EA8BD), fontSize = 11.sp)
                } else {
                    recentTasks.forEach { task ->
                        Column(Modifier.fillMaxWidth().padding(vertical = 5.dp)) {
                            Text(task.command, color = Color(0xFFE8F7FF), fontSize = 12.sp, maxLines = 2)
                            Text(task.result.orEmpty(), color = Color(0xFF8EA8BD), fontSize = 10.sp, maxLines = 2)
                        }
                        Divider(color = Color(0xFF1B4565))
                    }
                }
                Spacer(Modifier.height(4.dp))
                Text("РЫНОЧНЫЕ СДЕЛКИ: источник данных не подключён",
                    color = Color(0xFFFFC266), fontSize = 9.sp)
            }
        }
    }
}

@Composable
private fun MonitorMetric(label: String, value: String, modifier: Modifier = Modifier) {
    Surface(
        modifier = modifier,
        color = Color(0xFF0B2742),
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, Color(0xFF35D8FF).copy(alpha = 0.24f))
    ) {
        Column(Modifier.padding(horizontal = 8.dp, vertical = 10.dp)) {
            Text(value, color = Color(0xFF35D8FF), fontSize = 19.sp, fontWeight = FontWeight.Bold)
            Text(label, color = Color(0xFF8EA8BD), fontSize = 8.sp, letterSpacing = 0.7.sp)
        }
    }
}

@Composable
private fun PhoneConnectionWizard(onDismiss: () -> Unit) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val micGranted = androidx.core.content.ContextCompat.checkSelfPermission(
        context, android.Manifest.permission.RECORD_AUDIO
    ) == android.content.pm.PackageManager.PERMISSION_GRANTED
    val overlayGranted = android.provider.Settings.canDrawOverlays(context)
    val accessibilityGranted = com.openjarvis.accessibility.JarvisAccessibilityService.instance != null

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = Color(0xFF071629),
        title = { Text("ПОДКЛЮЧЕНИЕ ТЕЛЕФОНА", color = Color(0xFF35D8FF), fontSize = 15.sp) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
                Text("Включите разрешения по шагам. Android откроет системные экраны, а Jarvis продолжит после возврата.",
                    color = Color(0xFFD8EAF5), fontSize = 11.sp)
                Text((if (accessibilityGranted) "✓" else "1.") + " Управление экраном",
                    color = if (accessibilityGranted) Color(0xFF55D69E) else Color.White, fontSize = 12.sp)
                Button(onClick = {
                    context.startActivity(android.content.Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS)
                        .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK))
                }, modifier = Modifier.fillMaxWidth()) { Text("Открыть специальные возможности") }
                Text((if (overlayGranted) "✓" else "2.") + " Отображение поверх окон",
                    color = if (overlayGranted) Color(0xFF55D69E) else Color.White, fontSize = 12.sp)
                Button(onClick = {
                    context.startActivity(android.content.Intent(
                        android.provider.Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        android.net.Uri.parse("package:" + context.packageName)
                    ).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK))
                }, modifier = Modifier.fillMaxWidth()) { Text("Разрешить отображение") }
                Text((if (micGranted) "✓" else "3.") + " Микрофон",
                    color = if (micGranted) Color(0xFF55D69E) else Color.White, fontSize = 12.sp)
                Button(onClick = {
                    val activity = context as? android.app.Activity
                    if (activity != null) androidx.core.app.ActivityCompat.requestPermissions(
                        activity, arrayOf(android.Manifest.permission.RECORD_AUDIO), 4103
                    )
                }, modifier = Modifier.fillMaxWidth()) { Text("Разрешить микрофон") }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) { Text("ГОТОВО", color = Color(0xFF35D8FF)) }
        }
    )
}
'''
# Ensure all Compose and Android references used by the new monitor are imported.
imports = [
    "import androidx.compose.material3.AlertDialog",
    "import androidx.compose.material3.Button",
    "import androidx.compose.material3.TextButton",
    "import androidx.compose.ui.graphics.Color",
    "import androidx.compose.foundation.BorderStroke",
    "import androidx.compose.foundation.shape.RoundedCornerShape",
    "import androidx.compose.foundation.layout.*",
    "import androidx.compose.ui.text.font.FontWeight",
    "import androidx.compose.ui.unit.sp",
    "import androidx.compose.material3.Surface",
    "import androidx.compose.material3.Divider",
    "import androidx.core.net.toUri"
]
for imp in imports:
    if imp not in s:
        s = s.replace("package com.openjarvis.ui.dashboard\n", "package com.openjarvis.ui.dashboard\n\n" + imp + "\n", 1)
p.write_text(s)

# ---------------------------------------------------------------------------
# Deterministic phone commands execute locally before any model is contacted.
# Anything outside this narrow, safe command set continues to GPT planning.
# ---------------------------------------------------------------------------
router = ROOT / "agent/LocalCommandRouter.kt"
router.write_text(r'''package com.openjarvis.agent

import android.content.Context
import android.content.Intent
import android.provider.Settings
import com.openjarvis.accessibility.JarvisAccessibilityService

class LocalCommandRouter(private val context: Context) {
    fun execute(raw: String): String? {
        if (raw.length !in 1..160) return null
        val command = raw.trim().lowercase()
            .replace(Regex("[.!?]+$"), "")
            .replace(Regex("\\s+"), " ")

        when (command) {
            "назад", "вернись назад", "на шаг назад", "back" ->
                return if (JarvisAccessibilityService.instance?.pressBack() == true) "Выполнено: назад" else "Служба управления экраном не включена"
            "домой", "на главный экран", "перейди на главный экран", "home" ->
                return if (JarvisAccessibilityService.instance?.pressHome() == true) "Выполнено: главный экран" else "Служба управления экраном не включена"
            "последние приложения", "открой последние приложения", "недавние приложения", "recents" ->
                return if (JarvisAccessibilityService.instance?.pressRecents() == true) "Открыты последние приложения" else "Служба управления экраном не включена"
            "открой настройки", "открой настройки телефона", "настройки телефона", "open settings" -> {
                return launch(Intent(Settings.ACTION_SETTINGS), "Открыты настройки телефона")
            }
        }

        val appName = Regex("^(?:открой|запусти|открыть|open|launch)\\s+(.+)$")
            .matchEntire(command)?.groupValues?.getOrNull(1)?.trim()
            ?: return null
        if (appName.isBlank()) return null

        val packageManager = context.packageManager
        val match = packageManager.getInstalledApplications(0).firstOrNull { app ->
            val label = packageManager.getApplicationLabel(app).toString().lowercase()
            label == appName || label.contains(appName)
        } ?: return "Приложение не найдено: $appName"
        val intent = packageManager.getLaunchIntentForPackage(match.packageName)
            ?: return "У приложения нет экрана запуска: $appName"
        return launch(intent, "Открыто приложение: " + packageManager.getApplicationLabel(match))
    }

    private fun launch(intent: Intent, success: String): String {
        return try {
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
            success
        } catch (error: Exception) {
            "Не удалось выполнить команду: " + (error.message ?: error.javaClass.simpleName)
        }
    }
}
''')

p = ROOT / "agent/AgentCore.kt"
s = p.read_text()
if "LocalCommandRouter(context).execute(cleanCommand)" not in s:
    pattern = re.compile(r"(?m)^(\s*)try \{\n\1    val sanitized = PromptSanitizer\.sanitize\(cleanCommand\)")
    def inject(match):
        indent = match.group(1)
        return (
            indent + "try {\n" +
            indent + "    val localResult = LocalCommandRouter(context).execute(cleanCommand)\n" +
            indent + "    if (localResult != null) {\n" +
            indent + "        _state.value = AgentState.Done(localResult)\n" +
            indent + "        graphifyRepo.logTask(cleanCommand, localResult, \"local\", 0L)\n" +
            indent + "        return@withLock\n" +
            indent + "    }\n" +
            indent + "    val sanitized = PromptSanitizer.sanitize(cleanCommand)"
        )
    s, n = pattern.subn(inject, s, count=1)
    if n != 1:
        raise SystemExit("AgentCore local-command insertion anchor mismatch")
# Require Russian answers and keep GPT as the configured planner for complex tasks.
if "ОТВЕЧАЙТЕ ВЛАДЕЛЬЦУ НА РУССКОМ ЯЗЫКЕ" not in s:
    anchor = "RULES:"
    if s.count(anchor) != 1:
        raise SystemExit("AgentCore Russian response prompt anchor mismatch")
    s = s.replace(anchor, "ОТВЕЧАЙТЕ ВЛАДЕЛЬЦУ НА РУССКОМ ЯЗЫКЕ, если владелец явно не попросил другой язык. Голосовые ответы формулируйте естественным русским языком.\n\n" + anchor, 1)
p.write_text(s)

# Qwen is a secondary EC2 provider, never the primary model selected for planning.
# Testing Qwen stores it in the dedicated fallback slot and leaves GPT/OpenAI settings intact.
p = ROOT / "ui/settings/SettingsScreen.kt"
settings = p.read_text()
primary_save = """                onSave(provider, baseUrl, apiKey, model)
                adapter.saveSettings(provider, baseUrl, apiKey, model)"""
secondary_save = """                if (provider == "Qwen 3 (EC2)") {
                    adapter.saveFallbackSettings(provider, baseUrl, apiKey, model)
                } else {
                    onSave(provider, baseUrl, apiKey, model)
                    adapter.saveSettings(provider, baseUrl, apiKey, model)
                }"""
if primary_save in settings:
    settings = once(settings, primary_save, secondary_save, "Qwen secondary provider persistence")
elif secondary_save not in settings:
    raise SystemExit("Qwen primary/secondary persistence anchor mismatch")
p.write_text(settings)

# Build-time guardrails: fail if any regression silently restores English TTS
# or disconnects the monitor/local command router.
tts = (ROOT / "voice/AndroidTTSEngine.kt").read_text()
stt = (ROOT / "voice/AndroidSTTEngine.kt").read_text()
dashboard = (ROOT / "ui/dashboard/DashboardScreen.kt").read_text()
agent = (ROOT / "agent/AgentCore.kt").read_text()
assert 'Locale("ru", "RU")' in tts and "Locale.US) >= TextToSpeech.LANG_AVAILABLE" not in tts
assert '"ru-RU"' in stt
assert "JarvisMonitorPanels(" in dashboard and "PhoneConnectionWizard(" in dashboard
assert "LocalCommandRouter(context).execute(cleanCommand)" in agent
assert "ОТВЕЧАЙТЕ ВЛАДЕЛЬЦУ НА РУССКОМ ЯЗЫКЕ" in agent
print("JARVIS_MONITOR_AND_PHONE_WIZARD_PATCHED")
print("RUSSIAN_FIRST_STT_TTS_AND_MALE_VOICE_PREFERENCE_PATCHED")
print("LOCAL_SAFE_COMMAND_ROUTER_BEFORE_LLM_PATCHED")
