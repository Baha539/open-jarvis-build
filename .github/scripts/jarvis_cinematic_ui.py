from pathlib import Path
import re

def once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old, new, 1)

dashboard_path = Path("source/app/src/main/java/com/openjarvis/ui/dashboard/DashboardScreen.kt")
s = dashboard_path.read_text()

call = "            HeroSection(isSystemActive = isSystemActive)"
replacement = """            JarvisHeroSection(
                isActive = isSystemActive,
                onVoiceClick = onStartOverlay,
                onConnectPhone = onOpenSettings
            )"""
if s.count(call) == 1:
    s = s.replace(call, replacement, 1)
elif replacement not in s:
    raise SystemExit("Dashboard hero insertion anchor mismatch")

hero = r'''@Composable
private fun JarvisHeroSection(isActive: Boolean, onVoiceClick: () -> Unit, onConnectPhone: () -> Unit) {
    val pulse = rememberInfiniteTransition(label = "jarvis_core")
    val glow by pulse.animateFloat(
        initialValue = 0.45f,
        targetValue = 0.95f,
        animationSpec = infiniteRepeatable(tween(1700, easing = FastOutSlowInEasing), RepeatMode.Reverse),
        label = "core_glow"
    )
    val gaze by pulse.animateFloat(
        initialValue = -2.5f,
        targetValue = 2.5f,
        animationSpec = infiniteRepeatable(tween(2400, easing = FastOutSlowInEasing), RepeatMode.Reverse),
        label = "robot_gaze"
    )
    val blink by pulse.animateFloat(
        initialValue = 1f,
        targetValue = 0.12f,
        animationSpec = infiniteRepeatable(
            keyframes {
                durationMillis = 4600
                1f at 0
                1f at 3900
                0.12f at 3960
                1f at 4040
                1f at 4600
            }
        ),
        label = "robot_blink"
    )
    val speaking by SpeechActivity.isSpeaking.collectAsState()
    val mouthPulse by pulse.animateFloat(
        initialValue = 0.12f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(150, easing = FastOutSlowInEasing), RepeatMode.Reverse),
        label = "speech_mouth"
    )
    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column {
                Text("J.A.R.V.I.S.", color = VoidColor.Cyan, fontSize = 11.sp, letterSpacing = 4.sp, fontWeight = FontWeight.Bold)
                Text("ПЕРСОНАЛЬНЫЙ ИИ-АССИСТЕНТ", color = VoidColor.TextDisabled, fontSize = 9.sp, letterSpacing = 1.5.sp)
            }
            Surface(
                shape = RoundedCornerShape(50),
                color = if (isActive) VoidColor.Green.copy(alpha = 0.12f) else VoidColor.Void800,
                border = BorderStroke(1.dp, if (isActive) VoidColor.Green.copy(alpha = 0.55f) else VoidColor.BorderSubtle)
            ) {
                Row(Modifier.padding(horizontal = 11.dp, vertical = 7.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text("●", color = if (isActive) VoidColor.Green else VoidColor.TextDisabled, fontSize = 9.sp)
                    Spacer(Modifier.width(6.dp))
                    Text(if (isActive) "АКТИВЕН" else "ОЖИДАЕТ", color = if (isActive) VoidColor.Green else VoidColor.TextSecondary, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
        Spacer(Modifier.height(8.dp))
        Box(
            modifier = Modifier.fillMaxWidth().height(270.dp),
            contentAlignment = Alignment.Center
        ) {
            Canvas(Modifier.fillMaxSize()) {
                val c = Offset(size.width / 2f, size.height * 0.52f)
                val radius = size.minDimension * 0.37f
                drawCircle(Color(0xFF00BFFF).copy(alpha = 0.06f), radius * 1.18f, c)
                drawCircle(Color(0xFF00BFFF).copy(alpha = 0.14f * glow), radius, c, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.dp.toPx()))
                drawCircle(Color(0xFF267DFF).copy(alpha = 0.32f), radius * 0.82f, c, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 1.dp.toPx()))
                drawCircle(Color(0xFF00D8FF).copy(alpha = 0.38f * glow), radius * 0.62f, c, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 1.dp.toPx()))
                val headW = radius * 0.76f
                val headH = radius * 0.88f
                val headTop = Offset(c.x - headW / 2f, c.y - headH * 0.78f)
                drawRoundRect(Color(0xFF102C4D), headTop, androidx.compose.ui.geometry.Size(headW, headH), androidx.compose.ui.geometry.CornerRadius(28.dp.toPx()))
                drawRoundRect(Color(0xFF38BFFF).copy(alpha = 0.72f), headTop, androidx.compose.ui.geometry.Size(headW, headH), androidx.compose.ui.geometry.CornerRadius(28.dp.toPx()), style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.dp.toPx()))
                drawRoundRect(Color(0xFF050E1B), Offset(headTop.x + headW * 0.10f, headTop.y + headH * 0.40f), androidx.compose.ui.geometry.Size(headW * 0.80f, headH * 0.24f), androidx.compose.ui.geometry.CornerRadius(16.dp.toPx()))
                val eyeHeight = (10.dp.toPx() * blink).coerceAtLeast(1.5.dp.toPx())
                val eyeWidth = 13.dp.toPx()
                val eyeY = c.y - headH * 0.19f
                drawRoundRect(Color(0xFF00D9FF).copy(alpha = glow), Offset(c.x - headW * 0.22f - eyeWidth / 2f + gaze.dp.toPx(), eyeY - eyeHeight / 2f), androidx.compose.ui.geometry.Size(eyeWidth, eyeHeight), androidx.compose.ui.geometry.CornerRadius(eyeHeight))
                drawRoundRect(Color(0xFF00D9FF).copy(alpha = glow), Offset(c.x + headW * 0.22f - eyeWidth / 2f + gaze.dp.toPx(), eyeY - eyeHeight / 2f), androidx.compose.ui.geometry.Size(eyeWidth, eyeHeight), androidx.compose.ui.geometry.CornerRadius(eyeHeight))
                val mouthWidth = if (speaking) 23.dp.toPx() else 16.dp.toPx()
                val mouthHeight = if (speaking) (3.dp.toPx() + 8.dp.toPx() * mouthPulse) else 2.dp.toPx()
                drawRoundRect(
                    Color(0xFF00DFFF).copy(alpha = if (speaking) 0.96f else 0.42f),
                    Offset(c.x - mouthWidth / 2f, c.y + headH * 0.10f - mouthHeight / 2f),
                    androidx.compose.ui.geometry.Size(mouthWidth, mouthHeight),
                    androidx.compose.ui.geometry.CornerRadius(mouthHeight)
                )
                drawRoundRect(Color(0xFF123B63), Offset(c.x - radius * 0.72f, c.y + headH * 0.20f), androidx.compose.ui.geometry.Size(radius * 1.44f, radius * 0.82f), androidx.compose.ui.geometry.CornerRadius(34.dp.toPx()))
                drawRoundRect(Color(0xFF168DCE).copy(alpha = 0.72f), Offset(c.x - radius * 0.72f, c.y + headH * 0.20f), androidx.compose.ui.geometry.Size(radius * 1.44f, radius * 0.82f), androidx.compose.ui.geometry.CornerRadius(34.dp.toPx()), style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.dp.toPx()))
                drawCircle(Color(0xFF00DFFF).copy(alpha = if (speaking) 0.98f else glow), radius * 0.16f, Offset(c.x, c.y + headH * 0.58f))
            }
        }
        Spacer(Modifier.height(4.dp))
        OutlinedButton(
            onClick = onConnectPhone,
            modifier = Modifier.fillMaxWidth().height(52.dp),
            shape = RoundedCornerShape(16.dp),
            border = BorderStroke(1.dp, VoidColor.Cyan),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = VoidColor.Cyan)
        ) {
            Text("ПОДКЛЮЧИТЬ ТЕЛЕФОН", fontSize = 13.sp, letterSpacing = 1.2.sp, fontWeight = FontWeight.Bold)
        }
        Spacer(Modifier.height(8.dp))
        Button(
            onClick = onVoiceClick,
            modifier = Modifier.fillMaxWidth().height(58.dp),
            shape = RoundedCornerShape(18.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF075A9D), contentColor = Color.White)
        ) {
            Text("🎙  ОТКРЫТЬ ГОЛОСОВОЙ РЕЖИМ", fontSize = 13.sp, letterSpacing = 1.3.sp, fontWeight = FontWeight.Bold)
        }
        Spacer(Modifier.height(9.dp))
        Text(if (speaking) "ГОВОРЮ • ГОЛОСОВОЙ КАНАЛ АКТИВЕН" else "ГОТОВ К ДИАЛОГУ • ГОЛОСОВОЕ УПРАВЛЕНИЕ", color = if (speaking) VoidColor.Cyan else VoidColor.TextDisabled, fontSize = 8.sp, letterSpacing = 1.sp)
    }
}

'''
pattern = re.compile(r'(?ms)^@Composable\nprivate fun HeroSection\(isSystemActive: Boolean\) \{.*?(?=^@Composable\nprivate fun StatusBadge)', re.M)
s, n = pattern.subn(lambda _: hero, s, count=1)
if n != 1:
    raise SystemExit("Original HeroSection block was not found exactly once")
dashboard_path.write_text(s)
if "import com.openjarvis.voice.SpeechActivity" not in s:
    s = s.replace("import com.openjarvis.ui.theme.VoidColor", "import com.openjarvis.ui.theme.VoidColor\nimport com.openjarvis.voice.SpeechActivity", 1)
if "import androidx.compose.runtime.collectAsState" not in s:
    s = s.replace("import androidx.compose.runtime.*", "import androidx.compose.runtime.*\nimport androidx.compose.runtime.collectAsState", 1)
dashboard_path.write_text(s)

# Share real TextToSpeech utterance state with the dashboard animation.
speech_path = Path("source/app/src/main/java/com/openjarvis/voice/SpeechActivity.kt")
speech_path.write_text("""package com.openjarvis.voice

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

object SpeechActivity {
    private val _isSpeaking = MutableStateFlow(false)
    val isSpeaking: StateFlow<Boolean> = _isSpeaking.asStateFlow()
    fun setSpeaking(value: Boolean) { _isSpeaking.value = value }
}
""")
tts_path = Path("source/app/src/main/java/com/openjarvis/voice/AndroidTTSEngine.kt")
tts = tts_path.read_text()
old_listener = """                engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) {}
                    override fun onDone(utteranceId: String?) {
                        utteranceId?.let { completionCallbacks.remove(it)?.invoke() }
                    }
                    @Deprecated("Deprecated in Java")
                    override fun onError(utteranceId: String?) {
                        utteranceId?.let { completionCallbacks.remove(it)?.invoke() }
                    }
                    override fun onError(utteranceId: String?, errorCode: Int) {
                        utteranceId?.let { completionCallbacks.remove(it)?.invoke() }
                    }
                })"""
new_listener = """                engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) {
                        SpeechActivity.setSpeaking(true)
                    }
                    override fun onDone(utteranceId: String?) {
                        SpeechActivity.setSpeaking(false)
                        utteranceId?.let { completionCallbacks.remove(it)?.invoke() }
                    }
                    override fun onStop(utteranceId: String?, interrupted: Boolean) {
                        SpeechActivity.setSpeaking(false)
                        utteranceId?.let { completionCallbacks.remove(it)?.invoke() }
                    }
                    @Deprecated("Deprecated in Java")
                    override fun onError(utteranceId: String?) {
                        SpeechActivity.setSpeaking(false)
                        utteranceId?.let { completionCallbacks.remove(it)?.invoke() }
                    }
                    override fun onError(utteranceId: String?, errorCode: Int) {
                        SpeechActivity.setSpeaking(false)
                        utteranceId?.let { completionCallbacks.remove(it)?.invoke() }
                    }
                })"""
if old_listener in tts:
    tts = tts.replace(old_listener, new_listener, 1)
elif "SpeechActivity.setSpeaking(true)" not in tts:
    raise SystemExit("TTS utterance listener anchor mismatch")
tts=once(tts,"private var speechRate = 0.96f","private var speechRate = 0.92f","cinematic TTS rate");
tts=once(tts,"private var pitch = 0.98f","private var pitch = 0.86f","cinematic TTS pitch");
tts=once(tts,"fun stop() { completionCallbacks.clear(); tts?.stop() }","fun stop() { completionCallbacks.clear(); tts?.stop(); SpeechActivity.setSpeaking(false) }","TTS stop state");
tts_path.write_text(tts)

voiceManagerPath = Path("source/app/src/main/java/com/openjarvis/voice/VoiceManager.kt")
vm = voiceManagerPath.read_text()
oldRate = "fun getSpeechRate(): Float = prefs.getFloat(KEY_SPEECH_RATE, 1.05f)"
newRate = "fun getSpeechRate(): Float = prefs.getFloat(KEY_SPEECH_RATE, 0.92f)"
if oldRate in vm:
    vm = vm.replace(oldRate, newRate, 1)
elif newRate not in vm:
    raise SystemExit("VoiceManager default speech-rate anchor mismatch")
voiceManagerPath.write_text(vm)

settings_path = Path("source/app/src/main/java/com/openjarvis/ui/settings/SettingsScreen.kt")
s = settings_path.read_text()
if "import androidx.compose.ui.graphics.Brush" not in s:
    s = s.replace("import androidx.compose.ui.graphics.Color\n", "import androidx.compose.ui.graphics.Color\nimport androidx.compose.ui.graphics.Brush\n", 1)
intro_call = """                SettingsHeroCard()
                
                Spacer(modifier = Modifier.height(22.dp))
                
                SectionLabel("ПОДКЛЮЧЕНИЕ ИИ")"""
if "SettingsHeroCard()" not in s:
    # ProviderSelectorCard remains present after localization passes.
    pos = s.find("ProviderSelectorCard(")
    if pos < 0:
        raise SystemExit("Settings intro insertion anchor mismatch: ProviderSelectorCard not found")
    line_start = s.rfind("\n", 0, pos) + 1
    indent = s[line_start:pos]
    intro = indent + "SettingsHeroCard()\n\n" + indent + "Spacer(modifier = Modifier.height(22.dp))\n\n"
    s = s[:line_start] + intro + s[line_start:]

settings_hero = r'''@Composable
private fun SettingsHeroCard() {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(22.dp),
        color = VoidColor.Void900,
        border = BorderStroke(1.dp, VoidColor.BorderGlow)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(18.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(
                modifier = Modifier.size(58.dp).clip(RoundedCornerShape(18.dp))
                    .background(Brush.radialGradient(listOf(Color(0xFF087FC4), Color(0xFF071629)))),
                contentAlignment = Alignment.Center
            ) {
                Text("◈", color = Color(0xFF54D9FF), fontSize = 34.sp, fontWeight = FontWeight.Bold)
            }
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f)) {
                Text("ЦЕНТР УПРАВЛЕНИЯ", color = VoidColor.Cyan, fontSize = 9.sp, letterSpacing = 2.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(4.dp))
                Text("Настройте своего Jarvis", color = VoidColor.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                Text("Модель ИИ • голос • доступ к телефону", color = VoidColor.TextDisabled, fontSize = 10.sp)
            }
        }
    }
}

'''
if "private fun SettingsHeroCard()" not in s:
    idx = s.find("@Composable\nprivate fun SettingsHeader")
    if idx < 0:
        raise SystemExit("SettingsHeader insertion anchor mismatch")
    s = s[:idx] + settings_hero + s[idx:]
settings_path.write_text(s)


# Exact-anchor helper: fail loudly rather than silently applying a partial patch.
def once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old, new, 1)

# Guided first-run phone permission wizard: Accessibility, Overlay and Microphone.
main_path = Path("source/app/src/main/java/com/openjarvis/ui/MainActivity.kt")
m = main_path.read_text()
if "setupMicrophonePermissionLauncher" not in m:
    revision_anchor = "    private val permissionRevision = mutableIntStateOf(0)"
    if m.count(revision_anchor) != 1:
        raise SystemExit("MainActivity permissionRevision anchor mismatch")
    m = m.replace(revision_anchor, revision_anchor + """
    private val setupMicrophonePermissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) {
            permissionRevision.intValue++
        }
""", 1)
if "private fun requestSetupMicrophonePermission()" not in m:
    request_anchor = "    private fun requestVoicePermission()"
    if m.count(request_anchor) != 1:
        raise SystemExit("MainActivity requestVoicePermission anchor mismatch")
    m = m.replace(request_anchor, """    private fun requestSetupMicrophonePermission() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            permissionRevision.intValue++
        } else {
            setupMicrophonePermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

""" + request_anchor, 1)
permission_state_anchor = """                val overlayEnabled = remember(permissionRevisionValue) { Settings.canDrawOverlays(this) }"""
permission_state_new = permission_state_anchor + """
                val microphoneEnabled = remember(permissionRevisionValue) {
                    checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
                }"""
if "val microphoneEnabled = remember(permissionRevisionValue)" not in m:
    m = once(m, permission_state_anchor, permission_state_new, "MainActivity microphone status")
if "if (!accessibilityEnabled || !overlayEnabled || !microphoneEnabled)" not in m:
    m = once(m, "if (!accessibilityEnabled || !overlayEnabled) {",
             "if (!accessibilityEnabled || !overlayEnabled || !microphoneEnabled) {",
             "MainActivity permission gate")
permission_call = """                    PermissionScreen(
                        accessibilityEnabled = accessibilityEnabled,
                        overlayEnabled = overlayEnabled,
                        onEnableAccessibility = { startAccessibilitySettings() },
                        onEnableOverlay = { startOverlaySettings() }
                    )"""
permission_call_new = """                    PermissionScreen(
                        accessibilityEnabled = accessibilityEnabled,
                        overlayEnabled = overlayEnabled,
                        microphoneEnabled = microphoneEnabled,
                        onEnableAccessibility = { startAccessibilitySettings() },
                        onEnableOverlay = { startOverlaySettings() },
                        onEnableMicrophone = { requestSetupMicrophonePermission() }
                    )"""
if permission_call_new not in m:
    m = once(m, permission_call, permission_call_new, "MainActivity PermissionScreen call")
permission_signature = """fun PermissionScreen(
    accessibilityEnabled: Boolean,
    overlayEnabled: Boolean,
    onEnableAccessibility: () -> Unit,
    onEnableOverlay: () -> Unit
)"""
permission_signature_new = """fun PermissionScreen(
    accessibilityEnabled: Boolean,
    overlayEnabled: Boolean,
    microphoneEnabled: Boolean,
    onEnableAccessibility: () -> Unit,
    onEnableOverlay: () -> Unit,
    onEnableMicrophone: () -> Unit
)"""
if permission_signature_new not in m:
    m = once(m, permission_signature, permission_signature_new, "PermissionScreen signature")
if "Разрешить микрофон" not in m:
    active_anchor = """        if (accessibilityEnabled && overlayEnabled) {"""
    mic_button = """        if (!microphoneEnabled) {
            androidx.compose.foundation.layout.Spacer(modifier = Modifier.height(16.dp))
            androidx.compose.material3.Button(
                onClick = onEnableMicrophone,
                modifier = Modifier.fillMaxWidth()
            ) {
                androidx.compose.material3.Text("Разрешить микрофон")
            }
        }

        if (accessibilityEnabled && overlayEnabled && microphoneEnabled) {"""
    m = once(m, active_anchor, mic_button, "PermissionScreen microphone action")
else:
    m = m.replace("if (accessibilityEnabled && overlayEnabled) {",
                  "if (accessibilityEnabled && overlayEnabled && microphoneEnabled) {", 1)
main_path.write_text(m)

# Persist the voice preferences through the same encrypted store used by the service.
s = settings_path.read_text()
for imp in [
    "import com.openjarvis.voice.VoiceManager",
    "import com.openjarvis.voice.STTMode",
    "import androidx.compose.ui.platform.LocalUriHandler"
]:
    if imp not in s:
        s = s.replace("package com.openjarvis.ui.settings\n",
                      "package com.openjarvis.ui.settings\n" + imp + "\n", 1)

voice_state_anchor = """    var selectedProvider by remember { mutableStateOf(initialProvider) }"""
voice_state_new = """    val voiceContext = LocalContext.current
    val voiceSettingsManager = remember(voiceContext) { VoiceManager(voiceContext) }
    DisposableEffect(voiceSettingsManager) { onDispose { voiceSettingsManager.release() } }

    var selectedProvider by remember { mutableStateOf(initialProvider) }"""
if "val voiceSettingsManager = remember(voiceContext)" not in s:
    s = once(s, voice_state_anchor, voice_state_new, "SettingsScreen VoiceManager state")

old_speak = "var speakResults by remember { mutableStateOf(true) }"
new_speak = "var speakResults by remember(voiceSettingsManager) { mutableStateOf(voiceSettingsManager.isSpeakResultsEnabled()) }"
if old_speak in s:
    s = s.replace(old_speak, new_speak, 1)
elif new_speak not in s:
    raise SystemExit("SettingsScreen speak-results state anchor mismatch")

old_rate = "var speechRate by remember { mutableFloatStateOf(1.05f) }"
new_rate = "var speechRate by remember(voiceSettingsManager) { mutableFloatStateOf(voiceSettingsManager.getSpeechRate()) }"
if old_rate in s:
    s = s.replace(old_rate, new_rate, 1)
elif new_rate not in s:
    raise SystemExit("SettingsScreen speech-rate state anchor mismatch")

old_mode = 'var sttMode by remember { mutableStateOf("Нажми и говори") }'
new_mode = 'var sttMode by remember(voiceSettingsManager) { mutableStateOf(if (voiceSettingsManager.getSTTMode() == STTMode.AUTO_VAD) "Автоматически (VAD)" else "Нажми и говори") }'
if old_mode in s:
    s = s.replace(old_mode, new_mode, 1)
elif "voiceSettingsManager.getSTTMode()" not in s:
    raise SystemExit("SettingsScreen STT mode state anchor mismatch")

s = s.replace("onToggle = { speakResults = !speakResults }",
              "onToggle = { val next = !speakResults; speakResults = next; voiceSettingsManager.setSpeakResultsEnabled(next) }", 1)

old_stt = """                                .clickable { 
                                    sttMode = if (sttMode == "Нажми и говори") "Автоматически (VAD)" else "Нажми и говори"
                                }"""
new_stt = """                                .clickable {
                                    val nextMode = if (sttMode == "Нажми и говори") "Автоматически (VAD)" else "Нажми и говори"
                                    sttMode = nextMode
                                    voiceSettingsManager.setSTTMode(
                                        if (nextMode == "Автоматически (VAD)") STTMode.AUTO_VAD else STTMode.PUSH_TO_TALK
                                    )
                                }"""
if old_stt in s:
    s = s.replace(old_stt, new_stt, 1)
elif "voiceSettingsManager.setSTTMode(" not in s:
    raise SystemExit("SettingsScreen STT mode action anchor mismatch")

slider_anchor = """                    // Model status
                    Surface("""
slider_block = """                    Column(Modifier.fillMaxWidth().padding(horizontal = 8.dp)) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            Text("Темп речи", color = VoidColor.TextSecondary, fontSize = 12.sp)
                            Text(String.format(java.util.Locale.US, "%.2f×", speechRate), color = VoidColor.Cyan, fontSize = 12.sp)
                        }
                        Slider(
                            value = speechRate,
                            onValueChange = { value ->
                                speechRate = value
                                voiceSettingsManager.setSpeechRate(value)
                            },
                            valueRange = 0.85f..1.12f
                        )
                    }

                    Spacer(modifier = Modifier.height(8.dp))

                    // Model status
                    Surface("""
if "voiceSettingsManager.setSpeechRate(value)" not in s:
    s = once(s, slider_anchor, slider_block, "SettingsScreen speech rate slider")

about_anchor = """private fun AboutRow(
    title: String,
    value: String,
    isLink: Boolean = false
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(16.dp),"""
about_new = """private fun AboutRow(
    title: String,
    value: String,
    isLink: Boolean = false
) {
    val uriHandler = LocalUriHandler.current
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(enabled = isLink) { uriHandler.openUri("https://github.com/tokenarc/open-jarvis") }
            .padding(16.dp),"""
if 'uriHandler.openUri("https://github.com/tokenarc/open-jarvis")' not in s:
    s = once(s, about_anchor, about_new, "About GitHub link")

permissions_anchor = """                Spacer(modifier = Modifier.height(32.dp))
                
                SectionLabel("О ПРИЛОЖЕНИИ")"""
permissions_new = """                Spacer(modifier = Modifier.height(12.dp))

                PermissionRow(
                    title = "Микрофон",
                    subtitle = if (settingsContext.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == android.content.pm.PackageManager.PERMISSION_GRANTED) "Разрешение включено" else "Нужно для голосовых команд",
                    onClick = { settingsContext.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, android.net.Uri.parse("package:" + settingsContext.packageName))) }
                )

                Spacer(modifier = Modifier.height(12.dp))

                PermissionRow(
                    title = "Уведомления",
                    subtitle = if (android.os.Build.VERSION.SDK_INT < 33 || settingsContext.checkSelfPermission("android.permission.POST_NOTIFICATIONS") == android.content.pm.PackageManager.PERMISSION_GRANTED) "Разрешение включено" else "Уведомления о работе Jarvis",
                    onClick = { settingsContext.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, android.net.Uri.parse("package:" + settingsContext.packageName))) }
                )

                Spacer(modifier = Modifier.height(32.dp))

                SectionLabel("О ПРИЛОЖЕНИИ")"""
if 'title = "Уведомления"' not in s:
    s = once(s, permissions_anchor, permissions_new, "SettingsScreen additional permission rows")
settings_path.write_text(s)

print("SPEECH_SYNC_MOUTH_AND_CORE_CONNECTED_TO_TTS")
print("RUSSIAN_CINEMATIC_TTS_RATE_PITCH_AND_BEST_VOICE")
print("GUIDED_ACCESSIBILITY_OVERLAY_MICROPHONE_PERMISSION_WIZARD")
print("VOICE_SETTINGS_PERSIST_SPEAK_RESULTS_STT_MODE_AND_RATE")
print("SETTINGS_MICROPHONE_NOTIFICATION_STATUS_AND_ABOUT_LINK_CONNECTED")

print("JARVIS_CINEMATIC_DASHBOARD_APPLIED")
print("ANIMATED_ROBOT_CORE_AND_VOICE_CONTROL_APPLIED")
print("SETTINGS_CINEMATIC_HEADER_AND_RUSSIAN_SECTIONS_APPLIED")

print("JARVIS_CINEMATIC_DASHBOARD_APPLIED")
print("ANIMATED_ROBOT_CORE_AND_VOICE_CONTROL_APPLIED")
print("SETTINGS_CINEMATIC_HEADER_AND_RUSSIAN_SECTIONS_APPLIED")
