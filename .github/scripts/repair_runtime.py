from pathlib import Path
import re

# Restore actual LLM-based intent analysis rather than the previous empty-object stub.
p = Path("source/app/src/main/java/com/openjarvis/agent/PromptEngine.kt")
s = p.read_text()
s = s.replace("IntentAnalyzer.analyze(resolvedPrompt)", "IntentAnalyzer.analyze(resolvedPrompt, context)")
old = 'suspend fun analyze(prompt: String): JSONObject = withContext(Dispatchers.IO) { JSONObject() }'
new = '''suspend fun analyze(prompt: String, context: Context): JSONObject = withContext(Dispatchers.IO) {
        val adapter = UniversalAdapter(context)
        val result = adapter.complete(systemPrompt, prompt)
        val raw = result.getOrElse { throw it }
        val clean = raw.trim().removePrefix("\\u0060\\u0060\\u0060json").removePrefix("\\u0060\\u0060\\u0060").removeSuffix("\\u0060\\u0060\\u0060").trim()
        if (clean.startsWith("{")) JSONObject(clean)
        else {
            val array = JSONArray(clean)
            if (array.length() == 0) JSONObject() else array.getJSONObject(0)
        }
    }'''
if s.count(old) != 1:
    raise SystemExit("PromptEngine analyzer stub anchor mismatch")
p.write_text(s.replace(old, new, 1))

# Screen reading must degrade gracefully if Accessibility is not connected.
p = Path("source/app/src/main/java/com/openjarvis/agent/AgentCore.kt")
s = p.read_text()
old_reader = 'private val screenReader by lazy { ScreenReader(JarvisAccessibilityService.instance ?: throw IllegalStateException("Accessibility service unavailable")) }'
if s.count(old_reader) != 1:
    raise SystemExit("AgentCore screen reader anchor mismatch")
s = s.replace(old_reader, 'private fun readScreenText(): String = JarvisAccessibilityService.instance?.let { ScreenReader(it).extractAllText() } ?: ""', 1)
s = s.replace("screenReader.extractAllText()", "readScreenText()")
old_start = '''fun executeTask(cleanCommand: String) {
        workingMemory = TaskWorkingMemory()
        
        scope.launch {
            taskMutex.withLock {
                try {'''
new_start = '''fun executeTask(cleanCommand: String) {
        _state.value = AgentState.Idle
        scope.launch {
            taskMutex.withLock {
                workingMemory = TaskWorkingMemory()
                try {'''
if s.count(old_start) != 1:
    raise SystemExit("AgentCore task start anchor mismatch")
s = s.replace(old_start, new_start, 1)

# Every planned step is attempted; failures are collected rather than aborting the plan.
action_pattern = re.compile(r'(?ms)^    private suspend fun executeActions\(actions: List<Action>\) \{.*?^    private fun findPackageByLabel')
action_replacement = '''    private suspend fun executeActions(actions: List<Action>) {
        val failures = mutableListOf<String>()
        for ((index, action) in actions.withIndex()) {
            _state.value = AgentState.Running("action " + (index + 1) + "/" + actions.size)
            val failure = try {
                val service = JarvisAccessibilityService.instance
                when (action.action) {
                    Action.OPEN_APP -> {
                        val packageName = action.packageName ?: action.label?.let { findPackageByLabel(it) }
                        when {
                            service == null -> "Accessibility service is not enabled"
                            packageName.isNullOrBlank() -> "App not found: " + (action.label ?: "unknown")
                            service.openAppByPackage(packageName) -> {
                                graphifyRepo.logAppOpened(packageName, action.label ?: packageName)
                                null
                            }
                            else -> "App could not be launched: " + packageName
                        }
                    }
                    Action.TAP -> {
                        val target = action.text
                        when {
                            service == null -> "Accessibility service is not enabled"
                            target.isNullOrBlank() -> "Tap action has no target text"
                            service.tapByText(target) -> null
                            else -> "Could not tap: " + target
                        }
                    }
                    Action.TAP_COORDS -> {
                        if (service == null) "Accessibility service is not enabled"
                        else if (action.x == null || action.y == null) "Tap coordinates are missing"
                        else if (service.tapAt(action.x, action.y)) null else "Coordinate tap failed"
                    }
                    Action.LONG_PRESS -> {
                        val target = action.text
                        if (service == null) "Accessibility service is not enabled"
                        else if (target.isNullOrBlank()) "Long-press target is missing"
                        else if (service.longPressByText(target)) null else "Could not long-press: " + target
                    }
                    Action.TYPE, Action.CLEAR_TYPE -> {
                        val value = workingMemory.interpolate(action.value ?: "")
                        if (service == null) "Accessibility service is not enabled"
                        else if (value.isEmpty()) "Text value is empty"
                        else if (service.typeText(value)) null else "Could not type into the focused field"
                    }
                    Action.SWIPE, Action.SCROLL -> {
                        if (service == null) "Accessibility service is not enabled"
                        else {
                            val direction = action.direction ?: if (action.action == Action.SCROLL) "down" else "up"
                            if (service.swipe(direction, action.distance ?: "medium")) null
                            else "Swipe/scroll failed: " + direction
                        }
                    }
                    Action.PRESS_BACK -> if (service?.pressBack() == true) null else "Back action failed"
                    Action.PRESS_HOME -> if (service?.pressHome() == true) null else "Home action failed"
                    Action.PRESS_RECENTS -> if (service?.pressRecents() == true) null else "Recents action failed"
                    Action.WAIT_FOR -> {
                        val target = action.text
                        if (target.isNullOrBlank()) "wait_for has no target text" else {
                            val deadline = System.currentTimeMillis() + action.timeoutMs.coerceIn(250L, 30000L)
                            var found = false
                            while (System.currentTimeMillis() < deadline && !found) {
                                found = readScreenText().contains(target, ignoreCase = true)
                                if (!found) kotlinx.coroutines.delay(250)
                            }
                            if (found) null else "Timed out waiting for: " + target
                        }
                    }
                    Action.READ_SCREEN, Action.EXTRACT_TEXT -> {
                        workingMemory.set(action.outputKey ?: "screen_text", readScreenText())
                        null
                    }
                    Action.SCREENSHOT -> "Screenshot capture requires Android screen-capture consent; use read_screen for accessible text"
                    Action.AI_PROMPT -> {
                        val packageName = action.packageName
                        val meta = packageName?.let { AIApps.KNOWN_AI_APPS[it] }
                        if (meta == null) "Unsupported or unknown AI app: " + (packageName ?: "missing package") else {
                            val prompt = workingMemory.interpolate(action.prompt ?: "")
                            if (!aiAppInteractor.openAIApp(meta)) "Could not open AI app: " + packageName
                            else {
                                kotlinx.coroutines.delay(1500)
                                if (!aiAppInteractor.typePrompt(prompt)) "Could not enter prompt in AI app" else {
                                    val response = aiAppInteractor.waitForResponse()
                                    action.outputKey?.let { workingMemory.set(it, response) }
                                    if (response.isBlank()) "AI app returned no readable response" else null
                                }
                            }
                        }
                    }
                    Action.ERROR -> action.message ?: "The model marked this step as blocked"
                    else -> "Action is not implemented by the Android executor: " + action.action
                }
            } catch (e: Exception) {
                e.message ?: e.javaClass.simpleName
            }
            if (failure != null) failures += "step " + (index + 1) + " (" + action.action + "): " + failure
            kotlinx.coroutines.delay(250)
        }
        if (failures.isNotEmpty()) {
            _state.value = AgentState.Error("Partial execution; remaining steps were attempted. " + failures.joinToString(" | ").take(1800))
        }
    }

    private fun findPackageByLabel'''
s, count = action_pattern.subn(lambda _: action_replacement, s, count=1)
if count != 1:
    raise SystemExit("AgentCore executor replacement anchor mismatch")
p.write_text(s)

# Add supported touch gestures and ensure accessibility nodes are recycled exactly once.
p = Path("source/app/src/main/java/com/openjarvis/accessibility/JarvisAccessibilityService.kt")
s = p.read_text()
imports = [
    "import android.accessibilityservice.GestureDescription",
    "import android.graphics.Path",
    "import android.graphics.Rect",
    "import kotlinx.coroutines.Dispatchers",
    "import kotlinx.coroutines.suspendCancellableCoroutine",
    "import kotlinx.coroutines.withContext",
    "import kotlin.coroutines.resume"
]
for imp in imports:
    if imp not in s:
        s = s.replace("import android.accessibilityservice.AccessibilityService\n", "import android.accessibilityservice.AccessibilityService\n" + imp + "\n", 1)
methods_pattern = re.compile(r'(?ms)^    fun openAppByPackage\(packageName: String\).*?^    companion object \{')
methods_replacement = '''    fun openAppByPackage(packageName: String): Boolean {
        val intent = packageManager.getLaunchIntentForPackage(packageName) ?: return false
        return try {
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            startActivity(intent)
            true
        } catch (_: Exception) { false }
    }

    fun openAppByLabel(label: String): Boolean {
        val pm = packageManager
        val intent = Intent(Intent.ACTION_MAIN, null).apply { addCategory(Intent.CATEGORY_LAUNCHER) }
        val apps = pm.queryIntentActivities(intent, 0)
        val target = label.trim().lowercase()
        val match = apps.firstOrNull { app ->
            val appLabel = app.loadLabel(pm).toString().trim().lowercase()
            appLabel == target || appLabel.contains(target)
        } ?: return false
        return openAppByPackage(match.activityInfo.packageName)
    }

    fun tapByText(text: String): Boolean {
        val root = rootInActiveWindow ?: return false
        return try { clickMatchingNode(root, text.trim().lowercase()) }
        finally { root.recycle() }
    }

    private fun clickMatchingNode(node: AccessibilityNodeInfo, target: String): Boolean {
        val nodeText = node.text?.toString()?.lowercase().orEmpty()
        val description = node.contentDescription?.toString()?.lowercase().orEmpty()
        if ((nodeText.contains(target) || description.contains(target)) && node.isClickable && node.isVisibleToUser) {
            return node.performAction(AccessibilityNodeInfo.ACTION_CLICK)
        }
        for (i in 0 until node.childCount) {
            val child = node.getChild(i) ?: continue
            val clicked = try { clickMatchingNode(child, target) } finally { child.recycle() }
            if (clicked) return true
        }
        return false
    }

    fun typeText(text: String): Boolean {
        val root = rootInActiveWindow ?: return false
        return try {
            val focused = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) ?: return false
            try {
                val args = android.os.Bundle().apply {
                    putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
                }
                focused.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
            } finally { focused.recycle() }
        } finally { root.recycle() }
    }

    suspend fun tapAt(x: Int, y: Int): Boolean {
        val path = Path().apply { moveTo(x.toFloat(), y.toFloat()) }
        return dispatchPath(path, 80L)
    }

    suspend fun longPressByText(text: String): Boolean {
        val root = rootInActiveWindow ?: return false
        val bounds = try { findBounds(root, text.trim().lowercase()) } finally { root.recycle() }
        val rect = bounds ?: return false
        val path = Path().apply { moveTo(rect.exactCenterX(), rect.exactCenterY()) }
        return dispatchPath(path, 750L)
    }

    private fun findBounds(node: AccessibilityNodeInfo, target: String): Rect? {
        val nodeText = node.text?.toString()?.lowercase().orEmpty()
        val description = node.contentDescription?.toString()?.lowercase().orEmpty()
        if ((nodeText.contains(target) || description.contains(target)) && node.isVisibleToUser) {
            return Rect().also { node.getBoundsInScreen(it) }
        }
        for (i in 0 until node.childCount) {
            val child = node.getChild(i) ?: continue
            val result = try { findBounds(child, target) } finally { child.recycle() }
            if (result != null) return result
        }
        return null
    }

    suspend fun swipe(direction: String, distance: String = "medium"): Boolean {
        val metrics = resources.displayMetrics
        val cx = metrics.widthPixels / 2f
        val cy = metrics.heightPixels / 2f
        val amount = metrics.heightPixels * when (distance.lowercase()) {
            "short" -> 0.18f
            "long" -> 0.38f
            else -> 0.28f
        }
        val sx: Float
        val sy: Float
        val ex: Float
        val ey: Float
        when (direction.lowercase()) {
            "down" -> { sx = cx; sy = cy - amount; ex = cx; ey = cy + amount }
            "left" -> { sx = cx + metrics.widthPixels * 0.25f; sy = cy; ex = cx - metrics.widthPixels * 0.25f; ey = cy }
            "right" -> { sx = cx - metrics.widthPixels * 0.25f; sy = cy; ex = cx + metrics.widthPixels * 0.25f; ey = cy }
            else -> { sx = cx; sy = cy + amount; ex = cx; ey = cy - amount }
        }
        val path = Path().apply { moveTo(sx, sy); lineTo(ex, ey) }
        return dispatchPath(path, 350L)
    }

    private suspend fun dispatchPath(path: Path, durationMs: Long): Boolean = withContext(Dispatchers.Main) {
        suspendCancellableCoroutine { continuation ->
            val gesture = GestureDescription.Builder()
                .addStroke(GestureDescription.StrokeDescription(path, 0L, durationMs))
                .build()
            val accepted = dispatchGesture(gesture, object : GestureResultCallback() {
                override fun onCompleted(gestureDescription: GestureDescription?) {
                    if (continuation.isActive) continuation.resume(true)
                }
                override fun onCancelled(gestureDescription: GestureDescription?) {
                    if (continuation.isActive) continuation.resume(false)
                }
            }, null)
            if (!accepted && continuation.isActive) continuation.resume(false)
        }
    }

    fun pressBack() = performGlobalAction(GLOBAL_ACTION_BACK)
    fun pressHome() = performGlobalAction(GLOBAL_ACTION_HOME)
    fun pressRecents() = performGlobalAction(GLOBAL_ACTION_RECENTS)

    companion object {'''
s, count = methods_pattern.subn(lambda _: methods_replacement, s, count=1)
if count != 1:
    raise SystemExit("AccessibilityService methods replacement anchor mismatch")
p.write_text(s)

# Observe the task after starting it, avoiding stale Done/Error state on the first emission.
p = Path("source/app/src/main/java/com/openjarvis/bridge/SocketServer.kt")
s = p.read_text()
handle_pattern = re.compile(r'(?ms)^    private suspend fun handleCommand\(writer: PrintWriter, requestId: String, cmd: String\) \{.*?^    \}\n\n    private fun parseRequest')
handle_replacement = '''    private suspend fun handleCommand(writer: PrintWriter, requestId: String, cmd: String) {
        agentCore.executeTask(cmd)
        val job = scope.launch {
            agentCore.getStateFlow().collectLatest { state ->
                when (state) {
                    is AgentState.Running -> {
                        writer.println("{\\"requestId\\":\\"" + requestId + "\\",\\"status\\":\\"progress\\",\\"result\\":\\"" + escapeJson(state.step) + "\\"}")
                        writer.flush()
                    }
                    is AgentState.Done -> {
                        writer.println("{\\"requestId\\":\\"" + requestId + "\\",\\"status\\":\\"done\\",\\"result\\":\\"" + escapeJson(state.result) + "\\"}")
                        writer.flush()
                        cancel()
                    }
                    is AgentState.Error -> {
                        writer.println("{\\"requestId\\":\\"" + requestId + "\\",\\"status\\":\\"error\\",\\"result\\":\\"" + escapeJson(state.message) + "\\"}")
                        writer.flush()
                        cancel()
                    }
                    is AgentState.Idle -> Unit
                }
            }
        }
        job.join()
    }

    private fun parseRequest'''
s, count = handle_pattern.subn(lambda _: handle_replacement, s, count=1)
if count != 1:
    raise SystemExit("SocketServer handleCommand anchor mismatch")
s = s.replace('''            if (cmd.isBlank()) null
    else Pair(requestId, cmd)''',
              '''            if (cmd.isBlank() || cmd.length > MAX_COMMAND_LENGTH) null
    else Pair(requestId, cmd)''')
p.write_text(s)

# Wire the dashboard to the agent and connect speech recognition to task execution.
p = Path("source/app/src/main/java/com/openjarvis/ui/dashboard/DashboardScreen.kt")
s = p.read_text()
if "import com.openjarvis.agent.AgentState" not in s:
    s = s.replace("import com.openjarvis.graphify.GraphifyRepository", "import com.openjarvis.agent.AgentState\nimport com.openjarvis.graphify.GraphifyRepository")
old_sig = '''    onStartOverlay: () -> Unit,
    onOpenSettings: () -> Unit,
    graphifyRepo: GraphifyRepository,
    modifier: Modifier = Modifier'''
new_sig = '''    onStartOverlay: () -> Unit,
    onOpenSettings: () -> Unit,
    onExecuteCommand: (String) -> Unit,
    onStartVoice: () -> Unit,
    agentState: AgentState,
    graphifyRepo: GraphifyRepository,
    modifier: Modifier = Modifier'''
if s.count(old_sig) != 1:
    raise SystemExit("DashboardScreen parameter anchor mismatch")
s = s.replace(old_sig, new_sig, 1)
old_call = "            HeroSection(isSystemActive = isSystemActive)\n"
new_call = old_call + '''            Spacer(modifier = Modifier.height(18.dp))
            TaskComposer(
                agentState = agentState,
                onExecuteCommand = onExecuteCommand,
                onStartVoice = onStartVoice,
                onStartBridge = onStartOverlay
            )
'''
if s.count(old_call) != 1:
    raise SystemExit("DashboardScreen hero anchor mismatch")
s = s.replace(old_call, new_call, 1)
composer = '''@Composable
private fun TaskComposer(
    agentState: AgentState,
    onExecuteCommand: (String) -> Unit,
    onStartVoice: () -> Unit,
    onStartBridge: () -> Unit
) {
    var command by remember { mutableStateOf("") }
    val status = when (agentState) {
        is AgentState.Idle -> "Ready"
        is AgentState.Running -> agentState.step
        is AgentState.Done -> agentState.result
        is AgentState.Error -> agentState.message
    }
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(18.dp),
        color = VoidColor.Void900,
        border = androidx.compose.foundation.BorderStroke(1.dp, VoidColor.BorderGlow)
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text("TELL JARVIS", color = VoidColor.Violet, fontSize = 10.sp, letterSpacing = 2.sp)
            Spacer(modifier = Modifier.height(8.dp))
            OutlinedTextField(
                value = command,
                onValueChange = { command = it },
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text("Open an app, research, or run a task…") },
                minLines = 2,
                maxLines = 4
            )
            Spacer(modifier = Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = onStartVoice, modifier = Modifier.weight(1f)) { Text("Speak") }
                Button(
                    onClick = {
                        val value = command.trim()
                        if (value.isNotEmpty()) {
                            onExecuteCommand(value)
                            command = ""
                        }
                    },
                    enabled = command.isNotBlank() && agentState !is AgentState.Running,
                    modifier = Modifier.weight(1f)
                ) { Text("Run task") }
            }
            Spacer(modifier = Modifier.height(8.dp))
            OutlinedButton(onClick = onStartBridge, modifier = Modifier.fillMaxWidth()) {
                Text("Start Jarvis / Termux bridge")
            }
            Text(status, color = VoidColor.TextSecondary, fontSize = 11.sp)
        }
    }
}

'''
if "private fun TaskComposer(" not in s:
    if "@Composable\nprivate fun OrbBackground()" not in s: raise SystemExit("TaskComposer insertion anchor missing")
s = s.replace("@Composable\nprivate fun OrbBackground()", composer + "@Composable\nprivate fun OrbBackground()", 1)
p.write_text(s)

p = Path("source/app/src/main/java/com/openjarvis/ui/MainActivity.kt")
s = p.read_text()
imports = [
    "import android.Manifest",
    "import android.content.pm.PackageManager",
    "import androidx.activity.result.contract.ActivityResultContracts",
    "import com.openjarvis.voice.VoiceManager",
    "import com.openjarvis.voice.VoiceManager.VoiceState"
]
for imp in imports:
    if imp not in s:
        s = s.replace("import android.content.ComponentName\n", "import android.content.ComponentName\n" + imp + "\n", 1)
if "private lateinit var voiceManager: VoiceManager" not in s:
    s = s.replace("    private lateinit var agentCore: AgentCore", "    private lateinit var agentCore: AgentCore\n    private lateinit var voiceManager: VoiceManager", 1)
launcher = '''    private val audioPermissionLauncher = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
    if (granted) beginVoiceListening()
    else Toast.makeText(this, "Microphone permission is required for voice commands", Toast.LENGTH_LONG).show()
}

'''
if "audioPermissionLauncher" not in s:
    s = s.replace("    override fun onCreate(savedInstanceState: Bundle?) {", launcher + "    override fun onCreate(savedInstanceState: Bundle?) {", 1)
s = s.replace("        agentCore = AgentCore(this)", "        agentCore = AgentCore(this)\n        voiceManager = VoiceManager(this)", 1)
s = s.replace("                val agentState by agentCore.state.collectAsState()", '''                val agentState by agentCore.state.collectAsState()
                val voiceState by voiceManager.state.collectAsState()
                LaunchedEffect(voiceState) {
                    if (voiceState is VoiceState.Result) {
                        val spokenCommand = (voiceState as VoiceState.Result).text
                        if (spokenCommand.isNotBlank()) agentCore.executeTask(spokenCommand)
                        voiceManager.resetState()
                    }
                }''', 1)
s = s.replace("                if (!accessibilityEnabled || !overlayEnabled) {", "                if (!accessibilityEnabled) {", 1)
dashboard_args_pattern = re.compile(
    r'(?m)^(\s*)onStartOverlay = \{ startOverlayService\(\) \},\n\1onOpenSettings = \{ openSettings\(\) \},\n\1graphifyRepo = graphifyRepo,'
)
def add_dashboard_callbacks(match):
    indent = match.group(1)
    return (
        indent + "onStartOverlay = { startOverlayService() },\n" +
        indent + "onOpenSettings = { openSettings() },\n" +
        indent + "onExecuteCommand = { agentCore.executeTask(it) },\n" +
        indent + "onStartVoice = { requestVoicePermission() },\n" +
        indent + "agentState = agentState,\n" +
        indent + "graphifyRepo = graphifyRepo,"
    )
s, count = dashboard_args_pattern.subn(add_dashboard_callbacks, s, count=1)
if count != 1:
    raise SystemExit("MainActivity DashboardScreen arguments regex mismatch")
s = s.replace("    private fun startOverlayService() {\n        startService(Intent(this, OverlayService::class.java))\n        Toast.makeText(this, \"Jarvis is active\", Toast.LENGTH_SHORT).show()\n    }", '''    private fun requestVoicePermission() {
    if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
        beginVoiceListening()
    } else {
        audioPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
    }
}

private fun beginVoiceListening() {
    voiceManager.setVoiceEnabled(true)
    voiceManager.startListening()
}

private fun startOverlayService() {
    OverlayService.start(this)
    Toast.makeText(this, "Jarvis / Termux bridge is active", Toast.LENGTH_SHORT).show()
}

override fun onDestroy() {
    if (::voiceManager.isInitialized) voiceManager.release()
    super.onDestroy()
}''', 1)
p.write_text(s)

print("DASHBOARD COMMAND AND VOICE PATH CONNECTED")
print("RUNTIME TASK EXECUTION PATCHES APPLIED")
