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
s = once(s, "private var speechRate = 0.92f", "private var speechRate = 0.86f", "TTS speech rate")
s = once(s, "private var pitch = 0.86f", "private var pitch = 0.78f", "TTS pitch")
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


# ---------------------------------------------------------------------------
# Daily cinematic skin: the date selects one consistent colorway for the
# entire calendar day. The robot gets layered armor details, not a flat face.
# ---------------------------------------------------------------------------
skin = ROOT / "ui/dashboard/DailyJarvisSkin.kt"
skin.write_text(r'''package com.openjarvis.ui.dashboard

import androidx.compose.ui.graphics.Color
import java.util.Calendar

object DailyJarvisSkin {
    private val palettes = listOf(
        listOf(Color(0xFF39D9FF), Color(0xFF1678D5), Color(0xFFB8F3FF), Color(0xFF071629)),
        listOf(Color(0xFFFF9B45), Color(0xFFB63D22), Color(0xFFFFD49A), Color(0xFF21120D)),
        listOf(Color(0xFF9D8BFF), Color(0xFF5944C7), Color(0xFFD7CFFF), Color(0xFF130F2B)),
        listOf(Color(0xFF62E6A5), Color(0xFF167B65), Color(0xFFBDFFE0), Color(0xFF071D19)),
        listOf(Color(0xFFFF6F9D), Color(0xFF9B315D), Color(0xFFFFC6D8), Color(0xFF260D19)),
        listOf(Color(0xFFFFD45E), Color(0xFF98721C), Color(0xFFFFF0B8), Color(0xFF211A08)),
        listOf(Color(0xFFB7D4FF), Color(0xFF496DAD), Color(0xFFE0ECFF), Color(0xFF0B1729))
    )
    private val today: List<Color>
        get() = palettes[(Calendar.getInstance().get(Calendar.DAY_OF_YEAR) - 1) % palettes.size]
    val accent: Color get() = today[0]
    val armor: Color get() = today[1]
    val highlight: Color get() = today[2]
    val background: Color get() = today[3]
    val robotVariant: Int
        get() = (Calendar.getInstance().get(Calendar.DAY_OF_YEAR) - 1) % palettes.size + 1
}
''')

p = ROOT / "ui/dashboard/DashboardScreen.kt"
s = p.read_text()
# The generated screen must consume the same daily palette as the robot.
s = s.replace('val panel = Color(0xFF071629)', 'val panel = DailyJarvisSkin.background')
s = s.replace('val cyan = Color(0xFF35D8FF)', 'val cyan = DailyJarvisSkin.accent')
s = s.replace('Color(0xFF287EB5).copy(alpha = 0.55f)', 'DailyJarvisSkin.armor.copy(alpha = 0.55f)')
s = s.replace('Color(0xFF35D8FF).copy(alpha = 0.24f)', 'DailyJarvisSkin.accent.copy(alpha = 0.24f)')
p.write_text(s)

p = ROOT / "ui/dashboard/DashboardScreen.kt"
s = p.read_text()
# Inject daily skin into the cinematic hero generated by jarvis_cinematic_ui.py.
hero_start = s.find("private fun JarvisHeroSection(")
if hero_start < 0:
    raise SystemExit("Daily skin: JarvisHeroSection not found")
hero_end = s.find("\n@Composable", hero_start + 1)
if hero_end < 0: hero_end = len(s)
hero = s[hero_start:hero_end]
if "val robotAccent = DailyJarvisSkin.accent" not in hero:
    needle = "    val speaking by SpeechActivity.isSpeaking.collectAsState()"
    if hero.count(needle) != 1:
        raise SystemExit("Daily skin: speech state anchor mismatch")
    hero = hero.replace(needle, needle + """
    val robotAccent = DailyJarvisSkin.accent
    val robotArmor = DailyJarvisSkin.armor
    val robotHighlight = DailyJarvisSkin.highlight
""", 1)
    # Replace the robot's fixed cyan/blue shell with the current day's colors.
    hero = hero.replace("Color(0xFF00BFFF)", "robotAccent")
    hero = hero.replace("Color(0xFF267DFF)", "robotArmor")
    hero = hero.replace("Color(0xFF00D8FF)", "robotAccent")
    hero = hero.replace("Color(0xFF102C4D)", "robotArmor.copy(alpha = 0.72f)")
    hero = hero.replace("Color(0xFF38BFFF)", "robotHighlight")
    hero = hero.replace("Color(0xFF00D9FF)", "robotAccent")
    hero = hero.replace("Color(0xFF00DFFF)", "robotAccent")
    hero = hero.replace("Color(0xFF123B63)", "robotArmor")
    # Add armor plating, side actuators, neck and chest reactor highlights.
    marker = "                drawRoundRect(Color(0xFF050E1B),"
    detail = """
                // Layered cinematic armor: temple plates, cheek guards, neck and chest reactor.
                drawRoundRect(robotHighlight.copy(alpha = 0.42f),
                    Offset(headTop.x - headW * 0.12f, headTop.y + headH * 0.28f),
                    androidx.compose.ui.geometry.Size(headW * 0.12f, headH * 0.48f),
                    androidx.compose.ui.geometry.CornerRadius(8.dp.toPx()))
                drawRoundRect(robotHighlight.copy(alpha = 0.42f),
                    Offset(headTop.x + headW, headTop.y + headH * 0.28f),
                    androidx.compose.ui.geometry.Size(headW * 0.12f, headH * 0.48f),
                    androidx.compose.ui.geometry.CornerRadius(8.dp.toPx()))
                drawRoundRect(robotHighlight.copy(alpha = 0.55f),
                    Offset(c.x - headW * 0.13f, c.y + headH * 0.18f),
                    androidx.compose.ui.geometry.Size(headW * 0.26f, headH * 0.24f),
                    androidx.compose.ui.geometry.CornerRadius(8.dp.toPx()))
                drawRoundRect(robotArmor.copy(alpha = 0.92f),
                    Offset(c.x - radius * 0.82f, c.y + headH * 0.28f),
                    androidx.compose.ui.geometry.Size(radius * 1.64f, radius * 0.18f),
                    androidx.compose.ui.geometry.CornerRadius(18.dp.toPx()))
                drawCircle(robotHighlight.copy(alpha = 0.9f), radius * 0.19f,
                    Offset(c.x, c.y + headH * 0.58f))
                drawCircle(robotAccent.copy(alpha = 0.95f), radius * 0.105f,
                    Offset(c.x, c.y + headH * 0.58f))
"""
    if hero.count(marker) != 1:
        raise SystemExit("Daily skin: robot face plating anchor mismatch")
    hero = hero.replace(marker, detail + marker, 1)
    s = s[:hero_start] + hero + s[hero_end:]
p.write_text(s)


# Give each daily robot a distinct silhouette as well as a distinct colorway.
p = ROOT / "ui/dashboard/DashboardScreen.kt"
s = p.read_text()
hero_start = s.find("private fun JarvisHeroSection(")
hero_end = s.find("\n@Composable", hero_start + 1)
hero = s[hero_start:hero_end if hero_end >= 0 else len(s)]
if "val robotVariant = DailyJarvisSkin.robotVariant" not in hero:
    hero = hero.replace(
        "    val robotHighlight = DailyJarvisSkin.highlight",
        "    val robotHighlight = DailyJarvisSkin.highlight\n    val robotVariant = DailyJarvisSkin.robotVariant",
        1
    )
old = """                val headW = radius * 0.76f
                val headH = radius * 0.88f"""
new = """                val headW = radius * when (robotVariant) {
                    1 -> 0.76f; 2 -> 0.84f; 3 -> 0.70f; 4 -> 0.80f
                    5 -> 0.73f; 6 -> 0.87f; else -> 0.78f
                }
                val headH = radius * when (robotVariant) {
                    1 -> 0.88f; 2 -> 0.78f; 3 -> 0.96f; 4 -> 0.84f
                    5 -> 0.91f; 6 -> 0.76f; else -> 0.86f
                }"""
if old in hero:
    hero = hero.replace(old, new, 1)
elif "val headW = radius * when (robotVariant)" not in hero:
    raise SystemExit("Daily robot silhouette anchor mismatch")
# Different shoulder widths make the torso silhouette visibly change day to day.
old = "Offset(c.x - radius * 0.72f, c.y + headH * 0.20f), androidx.compose.ui.geometry.Size(radius * 1.44f, radius * 0.82f)"
new = """Offset(c.x - radius * when (robotVariant) { 2, 6 -> 0.82f; 3, 5 -> 0.66f; else -> 0.72f }, c.y + headH * 0.20f),
                    androidx.compose.ui.geometry.Size(radius * when (robotVariant) { 2, 6 -> 1.64f; 3, 5 -> 1.32f; else -> 1.44f }, radius * 0.82f)"""
if old in hero:
    hero = hero.replace(old, new, 1)
elif "when (robotVariant) { 2, 6 -> 0.82f" not in hero:
    raise SystemExit("Daily robot shoulder silhouette anchor mismatch")
s = s[:hero_start] + hero + s[hero_end if hero_end >= 0 else len(s):]
p.write_text(s)
print("DAILY_ROBOT_VARIANTS=7_DISTINCT_SILHOUETTES_AND_COLORWAYS")

# Fix Android 11 package-visibility lint: query launcher activities via the
# launcher intent instead of enumerating all installed application packages.
router = ROOT / "agent/LocalCommandRouter.kt"
r = router.read_text()
old = """        val match = packageManager.getInstalledApplications(0).firstOrNull { app ->
            val label = packageManager.getApplicationLabel(app).toString().lowercase()
            label == appName || label.contains(appName)
        } ?: return "Приложение не найдено: $appName"
        val intent = packageManager.getLaunchIntentForPackage(match.packageName)
            ?: return "У приложения нет экрана запуска: $appName"
        return launch(intent, "Открыто приложение: " + packageManager.getApplicationLabel(match))"""
new = """        val launcherIntent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val match = packageManager.queryIntentActivities(launcherIntent, 0).firstOrNull { info ->
            val label = info.loadLabel(packageManager).toString().lowercase()
            label == appName || label.contains(appName)
        } ?: return "Приложение не найдено: $appName"
        val intent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
            .setClassName(match.activityInfo.packageName, match.activityInfo.name)
        return launch(intent, "Открыто приложение: " + match.loadLabel(packageManager))"""
if old in r:
    router.write_text(r.replace(old, new, 1))
elif "getInstalledApplications(0)" in r:
    raise SystemExit("Local router app query replacement mismatch")

# Build-time guardrails for the rotating visual identity.
dash = (ROOT / "ui/dashboard/DashboardScreen.kt").read_text()
assert "DailyJarvisSkin.accent" in dash and "robotHighlight" in dash
print("DAILY_ROBOT_COLORWAYS_AND_CINEMATIC_ARMOR_PATCHED")
print("ANDROID_PACKAGE_VISIBILITY_LINT_FIXED")


# Trading panel mirrors the agreed six metrics without fabricating values.
p = ROOT / "ui/dashboard/DashboardScreen.kt"
s = p.read_text()
old = '''                Text("РЫНОЧНЫЕ СДЕЛКИ: источник данных не подключён",
                    color = Color(0xFFFFC266), fontSize = 9.sp)'''
new = '''                Spacer(Modifier.height(10.dp))
                Text("ТОРГОВАЯ СТАТИСТИКА", color = DailyJarvisSkin.accent,
                    fontSize = 10.sp, letterSpacing = 1.8.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(8.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(7.dp)) {
                    MonitorMetric("ВСЕГО", "—", Modifier.weight(1f))
                    MonitorMetric("ПЛЮСОВЫХ", "—", Modifier.weight(1f))
                    MonitorMetric("МИНУСОВЫХ", "—", Modifier.weight(1f))
                }
                Spacer(Modifier.height(7.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(7.dp)) {
                    MonitorMetric("ПРИБЫЛЬ", "$ —", Modifier.weight(1f))
                    MonitorMetric("УБЫТОК", "$ —", Modifier.weight(1f))
                    MonitorMetric("ИТОГО", "$ —", Modifier.weight(1f))
                }
                Spacer(Modifier.height(6.dp))
                Text("Источник торговых сделок пока не подключён — суммы появятся после подключения",
                    color = Color(0xFFFFC266), fontSize = 9.sp)'''
if old in s:
    s=s.replace(old,new,1)
elif 'Text("Источник торговых сделок пока не подключён' not in s:
    raise SystemExit("Trading statistics panel insertion anchor mismatch")
p.write_text(s)
print("TRADING_STATS_PANEL_ADDED_WITH_EXPLICIT_UNCONNECTED_STATE")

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


# ---------------------------------------------------------------------------
# Replace the flat Compose portrait with a real OpenGL ES 2.0 3D robot.
# No third-party renderer/dependency is needed; the daily identity drives
# geometry proportions, armor colors, rotation, eye blink and speaking mouth.
# ---------------------------------------------------------------------------
robot = ROOT / "ui/dashboard/Jarvis3DRobotView.kt"
robot.write_text(r'''package com.openjarvis.ui.dashboard

import android.content.Context
import android.opengl.GLES20
import android.opengl.GLSurfaceView
import android.opengl.Matrix
import kotlin.math.cos
import kotlin.math.sin
import javax.microedition.khronos.egl.EGLConfig
import javax.microedition.khronos.opengles.GL10

class Jarvis3DRobotView(context: Context) : GLSurfaceView(context) {
    private val robotRenderer = RobotRenderer()
    init {
        setEGLContextClientVersion(2)
        setRenderer(robotRenderer)
        renderMode = RENDERMODE_CONTINUOUSLY
        setZOrderOnTop(false)
    }
    fun setSpeaking(value: Boolean) { robotRenderer.speaking = value }
    private class RobotRenderer : Renderer {
        @Volatile var speaking = false
        private var program = 0
        private var position = 0
        private var color = 0
        private var mvp = 0
        private val projection = FloatArray(16)
        private val view = FloatArray(16)
        private val model = FloatArray(16)
        private val temp = FloatArray(16)
        private val cube = floatArrayOf(
            -1f,-1f,1f, 1f,-1f,1f, 1f,1f,1f, -1f,-1f,1f, 1f,1f,1f, -1f,1f,1f,
            1f,-1f,-1f, -1f,-1f,-1f, -1f,1f,-1f, 1f,-1f,-1f, -1f,1f,-1f, 1f,1f,-1f,
            -1f,-1f,-1f, -1f,-1f,1f, -1f,1f,1f, -1f,-1f,-1f, -1f,1f,1f, -1f,1f,-1f,
            1f,-1f,1f, 1f,-1f,-1f, 1f,1f,-1f, 1f,-1f,1f, 1f,1f,-1f, 1f,1f,1f,
            -1f,1f,1f, 1f,1f,1f, 1f,1f,-1f, -1f,1f,1f, 1f,1f,-1f, -1f,1f,-1f,
            -1f,-1f,-1f, 1f,-1f,-1f, 1f,-1f,1f, -1f,-1f,-1f, 1f,-1f,1f, -1f,-1f,1f
        )
        private val vertexShader = "attribute vec4 aPosition; uniform mat4 uMvp; void main(){ gl_Position=uMvp*aPosition; }"
        private val fragmentShader = "precision mediump float; uniform vec4 uColor; void main(){ gl_FragColor=uColor; }"
        override fun onSurfaceCreated(gl: GL10?, config: EGLConfig?) {
            GLES20.glClearColor(0.015f,0.035f,0.075f,1f)
            GLES20.glEnable(GLES20.GL_DEPTH_TEST)
            GLES20.glEnable(GLES20.GL_BLEND)
            GLES20.glBlendFunc(GLES20.GL_SRC_ALPHA,GLES20.GL_ONE_MINUS_SRC_ALPHA)
            val vs=shader(GLES20.GL_VERTEX_SHADER,vertexShader)
            val fs=shader(GLES20.GL_FRAGMENT_SHADER,fragmentShader)
            program=GLES20.glCreateProgram()
            GLES20.glAttachShader(program,vs); GLES20.glAttachShader(program,fs); GLES20.glLinkProgram(program)
            position=GLES20.glGetAttribLocation(program,"aPosition")
            color=GLES20.glGetUniformLocation(program,"uColor")
            mvp=GLES20.glGetUniformLocation(program,"uMvp")
        }
        override fun onSurfaceChanged(gl: GL10?, width: Int, height: Int) {
            GLES20.glViewport(0,0,width,height)
            Matrix.perspectiveM(projection,0,38f,width.toFloat()/height.coerceAtLeast(1),0.1f,100f)
        }
        override fun onDrawFrame(gl: GL10?) {
            GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT or GLES20.GL_DEPTH_BUFFER_BIT)
            GLES20.glUseProgram(program)
            Matrix.setLookAtM(view,0,0f,0f,8.5f,0f,0f,0f,0f,1f,0f)
            val t=System.nanoTime()/1_000_000_000.0
            val variant=DailyJarvisSkin.robotVariant
            val palettes=arrayOf(
                floatArrayOf(.15f,.78f,1f), floatArrayOf(1f,.43f,.16f),
                floatArrayOf(.57f,.42f,1f), floatArrayOf(.18f,.85f,.57f),
                floatArrayOf(1f,.28f,.52f), floatArrayOf(1f,.75f,.18f),
                floatArrayOf(.48f,.68f,1f)
            )
            val a=palettes[(variant-1)%palettes.size]
            val armor=floatArrayOf(a[0]*.34f,a[1]*.38f,a[2]*.48f,1f)
            val glow=floatArrayOf(a[0],a[1],a[2],1f)
            val dim=floatArrayOf(a[0]*.55f,a[1]*.55f,a[2]*.62f,1f)
            Matrix.setIdentityM(model,0)
            Matrix.rotateM(model,0,(sin(t*.45)*9.0).toFloat(),0f,1f,0f)
            Matrix.rotateM(model,0,(sin(t*.22)*3.0).toFloat(),1f,0f,0f)
            // Torso and layered shoulders.
            draw(-.0f,-.75f,0f,1.35f,1.05f,.48f,armor)
            draw(-1.18f,-.43f,0f,.48f,.65f,.52f,dim)
            draw(1.18f,-.43f,0f,.48f,.65f,.52f,dim)
            draw(0f,-1.48f,.02f,.38f,.38f,.36f,glow)
            draw(0f,-1.48f,.08f,.20f,.20f,.39f,floatArrayOf(.7f,.95f,1f,1f))
            // Neck, helmet and daily-changing head silhouette.
            draw(0f,.05f,0f,.34f,.32f,.34f,dim)
            val headW=if(variant%3==0) .88f else if(variant%2==0) 1.02f else .94f
            val headH=if(variant%3==1) .92f else 1.08f
            draw(0f,.92f,0f,headW,headH,.58f,armor)
            draw(0f,.92f,.57f,headW*.88f,headH*.88f,.10f,dim)
            // Brow ridge, cheek guards and side antennae.
            draw(0f,1.48f,.62f,headW*.86f,.12f,.12f,glow)
            draw(-headW*.96f,.72f,0f,.18f,.53f,.48f,glow)
            draw(headW*.96f,.72f,0f,.18f,.53f,.48f,glow)
            // Eyes blink and track gently; mouth pulses only during speech.
            val blink=if((t%5.2) in 4.72..4.86) .10f else 1f
            val gaze=(sin(t*.8)*.10).toFloat()
            draw(-.39f+gaze,1.02f,.70f,.22f,.055f*blink,.08f,glow)
            draw(.39f+gaze,1.02f,.70f,.22f,.055f*blink,.08f,glow)
            val mouthH=if(speaking) (.035f+(sin(t*22)*.035f).toFloat().coerceAtLeast(0f)) else .025f
            draw(0f,.50f,.70f,.23f,mouthH,.07f,glow)
            // Small floating shoulder lights.
            draw(-1.18f,-.30f,.53f,.10f,.10f,.08f,glow)
            draw(1.18f,-.30f,.53f,.10f,.10f,.08f,glow)
        }
        private fun shader(type:Int,source:String):Int {
            val id=GLES20.glCreateShader(type); GLES20.glShaderSource(id,source); GLES20.glCompileShader(id); return id
        }
        private fun draw(x:Float,y:Float,z:Float,sx:Float,sy:Float,sz:Float,c:FloatArray) {
            Matrix.setIdentityM(temp,0)
            Matrix.translateM(temp,0,x,y,z)
            Matrix.scaleM(temp,0,sx,sy,sz)
            val mv=FloatArray(16); Matrix.multiplyMM(mv,0,model,0,temp,0)
            val mvpMatrix=FloatArray(16); Matrix.multiplyMM(mvpMatrix,0,view,0,mv,0)
            Matrix.multiplyMM(mv,0,projection,0,mvpMatrix,0)
            GLES20.glUniformMatrix4fv(mvp,1,false,mv,0)
            GLES20.glUniform4fv(color,1,c,0)
            val buffer=java.nio.ByteBuffer.allocateDirect(cube.size*4).order(java.nio.ByteOrder.nativeOrder()).asFloatBuffer()
            buffer.put(cube).position(0)
            GLES20.glEnableVertexAttribArray(position)
            GLES20.glVertexAttribPointer(position,3,GLES20.GL_FLOAT,false,0,buffer)
            GLES20.glDrawArrays(GLES20.GL_TRIANGLES,0,36)
            GLES20.glDisableVertexAttribArray(position)
        }
    }
}
''')

dash = ROOT / "ui/dashboard/DashboardScreen.kt"
s = dash.read_text()
canvas_start = s.find("            Canvas(Modifier.fillMaxSize()) {")
canvas_end_anchor = "\n            }\n        }\n        Spacer(Modifier.height(4.dp))"
canvas_end = s.find(canvas_end_anchor, canvas_start)
if canvas_start < 0 or canvas_end < 0:
    raise SystemExit("3D replacement: exact hero Canvas boundary not found")
replacement = '''            androidx.compose.ui.viewinterop.AndroidView(
                modifier = Modifier.fillMaxSize(),
                factory = { context -> Jarvis3DRobotView(context) },
                update = { view -> view.setSpeaking(speaking) }
            )'''
s = s[:canvas_start] + replacement + s[canvas_end + len("\n            }"):]
if "import androidx.compose.ui.viewinterop.AndroidView" not in s:
    s = s.replace("package com.openjarvis.ui.dashboard\n",
                  "package com.openjarvis.ui.dashboard\n\nimport androidx.compose.ui.viewinterop.AndroidView\n",1)
dash.write_text(s)
print("TRUE_3D_OPENGL_ES_ROBOT_INSTALLED")
