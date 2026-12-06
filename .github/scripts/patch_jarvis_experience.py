from pathlib import Path
import re

ROOT = Path("source/app/src/main/java/com/openjarvis")
service_path = ROOT / "ui/OverlayService.kt"
service = service_path.read_text()

# Keep the assistant visually silent: no floating JARVIS pill or bottom overlay.
attach_call = "        attachOverlayWindow()\n"
if service.count(attach_call) == 1:
    service = service.replace(attach_call, "        // No floating overlay: keep the user's screen clear.\n", 1)
elif attach_call not in service and "No floating overlay: keep the user's screen clear." in service:
    pass
else:
    raise SystemExit("OverlayService attachOverlayWindow call anchor mismatch")

# Android requires an ongoing foreground-service notification while the microphone is active.
notification_anchor = """            .setOngoing(true)
            .build()"""
notification_replacement = """            .setOngoing(true)
            .setSilent(true)
            .setShowWhen(false)
            .setOnlyAlertOnce(true)
            .build()"""
if service.count(notification_anchor) == 1:
    service = service.replace(notification_anchor, notification_replacement, 1)
elif notification_replacement not in service:
    raise SystemExit("Foreground notification quiet-mode anchor mismatch")
service_path.write_text(service)

# No transient toast banners when the user toggles the voice session.
activity_path = ROOT / "ui/MainActivity.kt"
activity = activity_path.read_text()
for toast in (
    '            Toast.makeText(this, "Jarvis включён. Говори по-русски.", Toast.LENGTH_SHORT).show()\n',
    '            Toast.makeText(this, "Jarvis выключен", Toast.LENGTH_SHORT).show()\n',
):
    activity = activity.replace(toast, "")
activity_path.write_text(activity)

# Select the best installed voice separately for Russian and English utterances.
tts_path = ROOT / "voice/AndroidTTSEngine.kt"
tts_code = r'''package com.openjarvis.voice

import android.content.Context
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import java.util.Locale
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

class AndroidTTSEngine(private val context: Context) {
    private var tts: TextToSpeech? = null
    @Volatile private var isReady = false
    private var speechRate = 0.96f
    private var pitch = 0.98f
    private val completionCallbacks = ConcurrentHashMap<String, () -> Unit>()

    init {
        tts = TextToSpeech(context) { status ->
            val engine = tts
            if (status == TextToSpeech.SUCCESS && engine != null) {
                engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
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
                })
                engine.setSpeechRate(speechRate)
                engine.setPitch(pitch)
                isReady = engine.setLanguage(Locale("ru", "RU")) >= TextToSpeech.LANG_AVAILABLE ||
                    engine.setLanguage(Locale.US) >= TextToSpeech.LANG_AVAILABLE
            }
        }
    }

    private fun languageFor(text: String): Locale {
        val cyrillic = text.count { it in '\u0400'..'\u052F' }
        val latin = text.count { it in 'A'..'Z' || it in 'a'..'z' }
        return if (cyrillic > latin) Locale("ru", "RU") else Locale.US
    }

    private fun selectBestVoice(text: String, engine: TextToSpeech) {
        val locale = languageFor(text)
        val matching = engine.voices.orEmpty()
            .filter { it.locale.language == locale.language }
            .sortedWith(compareByDescending<Voice> { it.quality }.thenBy { it.isNetworkConnectionRequired })
        val selected = matching.firstOrNull()
        if (selected != null) {
            engine.voice = selected
        } else {
            val languageStatus = engine.setLanguage(locale)
            if (languageStatus < TextToSpeech.LANG_AVAILABLE) {
                val fallback = engine.voices.orEmpty()
                    .sortedWith(compareBy<Voice> { it.isNetworkConnectionRequired }.thenByDescending { it.quality })
                    .firstOrNull()
                if (fallback != null) engine.voice = fallback
            }
        }
    }

    fun speak(text: String, onDone: (() -> Unit)? = null) {
        val clean = text.replace(Regex("\\[\\{.*?\\}\\]"), "")
            .replace(Regex("[\\[\\]{}\":]"), " ")
            .replace(Regex("\\s+"), " ").trim()
        if (clean.isBlank()) { onDone?.invoke(); return }
        val engine = tts
        if (!isReady || engine == null) { onDone?.invoke(); return }
        selectBestVoice(clean, engine)
        val id = "jarvis_" + UUID.randomUUID().toString()
        if (onDone != null) completionCallbacks[id] = onDone
        val result = engine.speak(clean, TextToSpeech.QUEUE_FLUSH, null, id)
        if (result == TextToSpeech.ERROR) completionCallbacks.remove(id)?.invoke()
    }

    fun speakQueued(text: String) {
        val clean = text.replace(Regex("\\s+"), " ").trim()
        val engine = tts
        if (isReady && engine != null && clean.isNotBlank()) {
            selectBestVoice(clean, engine)
            engine.speak(clean, TextToSpeech.QUEUE_ADD, null, "jarvis_" + UUID.randomUUID().toString())
        }
    }

    fun stop() { completionCallbacks.clear(); tts?.stop() }

    fun setSpeechRate(rate: Float) {
        speechRate = rate.coerceIn(0.85f, 1.12f)
        tts?.setSpeechRate(speechRate)
    }

    fun setPitch(pitchValue: Float) {
        pitch = pitchValue.coerceIn(0.90f, 1.08f)
        tts?.setPitch(pitch)
    }

    fun getSpeechRate(): Float = speechRate
    fun getPitch(): Float = pitch
    fun isSpeaking(): Boolean = tts?.isSpeaking ?: false
    fun release() { stop(); tts?.shutdown(); tts = null; isReady = false }
}
'''
tts_path.write_text(tts_code)

# Enable Russian/English speech recognition switching where the Android recognizer supports it.
stt_path = ROOT / "voice/AndroidSTTEngine.kt"
stt = stt_path.read_text()
ru_block = '''            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ru-RU")
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "ru-RU")'''
multi_block = '''            val deviceLanguage = Locale.getDefault().toLanguageTag().ifBlank { "ru-RU" }
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, deviceLanguage)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, deviceLanguage)
            if (android.os.Build.VERSION.SDK_INT >= 34) {
                putExtra("android.speech.extra.ENABLE_LANGUAGE_DETECTION", true)
                putExtra("android.speech.extra.LANGUAGE_DETECTION_ALLOWED_LANGUAGES", arrayListOf("ru-RU", "en-US"))
                putExtra("android.speech.extra.ENABLE_LANGUAGE_SWITCH", true)
                putExtra("android.speech.extra.LANGUAGE_SWITCH_ALLOWED_LANGUAGES", arrayListOf("ru-RU", "en-US"))
            }'''
if stt.count(ru_block) == 1:
    stt = stt.replace(ru_block, multi_block, 1)
elif multi_block in stt:
    pass
elif 'putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.forLanguageTag("ru-RU"))' in stt:
    old = '            putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.forLanguageTag("ru-RU"))'
    stt = stt.replace(old, multi_block, 1)
elif 'putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault())' in stt:
    old = '            putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault())'
    stt = stt.replace(old, multi_block, 1)
else:
    raise SystemExit("Speech recognizer language block mismatch")
stt_path.write_text(stt)

# Verify the advertised phone-control actions are wired to actual AccessibilityService methods.
agent_path = ROOT / "agent/AgentCore.kt"
agent = agent_path.read_text()
required_actions = (
    "Action.OPEN_APP", "Action.TAP", "Action.TAP_COORDS", "Action.LONG_PRESS",
    "Action.TYPE", "Action.CLEAR_TYPE", "Action.SWIPE", "Action.SCROLL",
    "Action.PRESS_BACK", "Action.PRESS_HOME", "Action.PRESS_RECENTS",
    "Action.WAIT_FOR", "Action.SCREENSHOT", "Action.READ_SCREEN",
    "Action.AI_PROMPT", "Action.EXTRACT_TEXT"
)
missing = [name for name in required_actions if name not in agent]
if missing:
    raise SystemExit("AgentCore is missing advertised action handlers: " + repr(missing))

access_path = ROOT / "accessibility/JarvisAccessibilityService.kt"
access = access_path.read_text()

# Text labels are often child nodes of a clickable row/button. Walk upward to the
# nearest clickable ancestor instead of requiring the text node itself to be clickable.
# Reject empty UI targets so an empty phrase can never click the first visible control.
tap_anchor = '''    fun tapByText(text: String): Boolean {
        val root = rootInActiveWindow ?: return false'''
tap_replacement = '''    fun tapByText(text: String): Boolean {
        if (text.isBlank()) return false
        val root = rootInActiveWindow ?: return false'''
if access.count(tap_anchor) == 1:
    access = access.replace(tap_anchor, tap_replacement, 1)
elif tap_replacement not in access:
    raise SystemExit("tapByText empty-target safety anchor mismatch")
long_anchor = '''    suspend fun longPressByText(text: String): Boolean {
        val root = rootInActiveWindow ?: return false'''
long_replacement = '''    suspend fun longPressByText(text: String): Boolean {
        if (text.isBlank()) return false
        val root = rootInActiveWindow ?: return false'''
if access.count(long_anchor) == 1:
    access = access.replace(long_anchor, long_replacement, 1)
elif long_replacement not in access:
    raise SystemExit("longPressByText empty-target safety anchor mismatch")

click_pattern = re.compile(r'(?ms)^    private fun clickMatchingNode\(node: AccessibilityNodeInfo, target: String\): Boolean \{.*?^    \}\n(?=\n    fun typeText)')
click_replacement = '''    private fun clickMatchingNode(node: AccessibilityNodeInfo, target: String): Boolean {
        val nodeText = node.text?.toString()?.lowercase().orEmpty()
        val description = node.contentDescription?.toString()?.lowercase().orEmpty()
        if ((nodeText.contains(target) || description.contains(target)) && node.isVisibleToUser) {
            var candidate: AccessibilityNodeInfo? = AccessibilityNodeInfo.obtain(node)
            while (candidate != null) {
                val parent = candidate.parent
                val clicked = candidate.isClickable && candidate.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                candidate.recycle()
                if (clicked) {
                    parent?.recycle()
                    return true
                }
                candidate = parent
            }
        }
        for (i in 0 until node.childCount) {
            val child = node.getChild(i) ?: continue
            val clicked = try { clickMatchingNode(child, target) } finally { child.recycle() }
            if (clicked) return true
        }
        return false
    }
'''
access, click_count = click_pattern.subn(lambda _: click_replacement, access, count=1)
if click_count != 1:
    if "var candidate: AccessibilityNodeInfo? = AccessibilityNodeInfo.obtain(node)" not in access:
        raise SystemExit("Accessibility text-to-clickable-parent patch anchor mismatch")
access_path.write_text(access)

# Some Android apps expose an input node but reject ACTION_SET_TEXT. Fall back
# to the system clipboard + ACTION_PASTE and report false if neither works.
for imp in ("import android.content.ClipData", "import android.content.ClipboardManager", "import android.content.Context"):
    if imp not in access:
        access = access.replace("import android.accessibilityservice.AccessibilityService\\n",
                                "import android.accessibilityservice.AccessibilityService\\n" + imp + "\\n", 1)
type_pattern = re.compile(r'(?ms)^    fun typeText\\(text: String\\): Boolean \\{.*?^    \\}\\n(?=\\n    suspend fun tapAt)')
type_replacement = '''    fun typeText(text: String): Boolean {
        if (text.isEmpty()) {
            val root = rootInActiveWindow ?: return false
            return try {
                val focused = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) ?: return false
                try {
                    focused.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, android.os.Bundle().apply {
                        putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, "")
                    })
                } finally { focused.recycle() }
            } finally { root.recycle() }
        }
        val root = rootInActiveWindow ?: return false
        return try {
            val focused = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) ?: return false
            try {
                val args = android.os.Bundle().apply {
                    putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
                }
                if (focused.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)) {
                    true
                } else {
                    val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                        ?: return false
                    clipboard.setPrimaryClip(ClipData.newPlainText("Jarvis", text))
                    focused.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
                    focused.performAction(AccessibilityNodeInfo.ACTION_PASTE)
                }
            } finally { focused.recycle() }
        } finally { root.recycle() }
    }
'''
access, type_count = type_pattern.subn(lambda _: type_replacement, access, count=1)
if type_count != 1:
    raise SystemExit("Accessibility ACTION_SET_TEXT/clipboard fallback anchor mismatch")
access_path.write_text(access)

required_methods = (
    "fun openAppByPackage(", "fun tapByText(", "suspend fun tapAt(",
    "suspend fun longPressByText(", "suspend fun swipe(",
    "fun typeText(", "fun pressBack()", "fun pressHome()", "fun pressRecents()",
    "suspend fun captureScreenshotBase64("
)
missing = [name for name in required_methods if name not in access]
if missing:
    raise SystemExit("AccessibilityService is missing device-control methods: " + repr(missing))

manifest = Path("source/app/src/main/AndroidManifest.xml").read_text()
queries_start = manifest.find("<queries>")
queries_end = manifest.find("</queries>", queries_start)
if queries_start < 0 or queries_end < 0:
    raise SystemExit("Android package-visibility queries block missing")
queries_block = manifest[queries_start:queries_end]
launcher_query = """<intent>
            <action android:name="android.intent.action.MAIN" />
            <category android:name="android.intent.category.LAUNCHER" />
        </intent>
        """
if 'android.intent.action.MAIN' not in queries_block or 'android.intent.category.LAUNCHER' not in queries_block:
    manifest = manifest[:queries_end] + launcher_query + manifest[queries_end:]
    Path("source/app/src/main/AndroidManifest.xml").write_text(manifest)
access_config = Path("source/app/src/main/res/xml/accessibility_service_config.xml").read_text()
if ".accessibility.JarvisAccessibilityService" not in manifest:
    raise SystemExit("Jarvis AccessibilityService is not registered in AndroidManifest")
if 'android:canPerformGestures="true"' not in access_config or 'android:canRetrieveWindowContent="true"' not in access_config:
    raise SystemExit("Accessibility configuration does not permit gestures and screen reading")

dashboard = Path("source/app/src/main/java/com/openjarvis/ui/dashboard/DashboardScreen.kt").read_text()
if "Включить Jarvis" not in dashboard or "Выключить Jarvis" not in dashboard:
    raise SystemExit("Single Jarvis start/stop button labels are missing")
if "\n        attachOverlayWindow()\n" in service:
    raise SystemExit("Floating overlay is still attached to the screen")

print("CLEAN_SCREEN_NO_FLOATING_OVERLAY")
print("QUIET_REQUIRED_FOREGROUND_NOTIFICATION")
print("RUSSIAN_ENGLISH_TTS_BEST_AVAILABLE_VOICE")
print("RUSSIAN_ENGLISH_STT_LANGUAGE_DETECTION_WHEN_SUPPORTED")
print("DEVICE_CONTROL_ACTIONS_AND_ACCESSIBILITY_GESTURES_VERIFIED")
print("SINGLE_START_STOP_BUTTON_VERIFIED")
