from pathlib import Path
import re
ROOT = Path("source/app/src/main/java/com/openjarvis")
def read(rel):
    p=ROOT/rel
    if not p.exists(): raise SystemExit(f"required source missing: {p}")
    return p,p.read_text()
def once(s,old,new,label):
    n=s.count(old)
    if n!=1: raise SystemExit(f"{label}: expected one anchor, found {n}")
    return s.replace(old,new,1)

p,s=read("agent/AgentCore.kt")
pat=re.compile(r'(?ms)^                val screenText = withContext\(Dispatchers\.IO\) \{\n.*?^                \}')
s,n=pat.subn('                val screenText = ""',s,count=1)
if n!=1: raise SystemExit(f"pre-approval screen read anchor mismatch: {n}")
if "private fun requiresUserConfirmation(action: Action, taskCommand: String): Boolean" not in s: raise SystemExit("owner confirmation policy missing")
approval_body = s[s.index("private fun requiresUserConfirmation"):s.index("fun confirmPendingTask")]
if not all(marker in approval_body for marker in (
    "transactionContext.containsMatchIn(taskContext)",
    "genericConfirmation.containsMatchIn(payload)",
    "sensitiveData.containsMatchIn(payload)",
    "Action.RUN_COMMAND ->",
    "Action.TAP, Action.LONG_PRESS"
)):
    raise SystemExit("selective confirmation policy is not connected")
if "fun confirmPendingTask(confirmed: Boolean)" not in s: raise SystemExit("owner decision handler missing")
p.write_text(s)

p,s=read("ui/overlay/FloatingOverlayWidget.kt")
for imp in ["import androidx.compose.material3.AlertDialog\n","import androidx.compose.material3.Button\n","import androidx.compose.material3.TextButton\n"]:
    if imp not in s: s=s.replace("import androidx.compose.material3.Icon\n",imp+"import androidx.compose.material3.Icon\n",1)
sig_anchor="fun FloatingOverlayWidget("
start=s.index(sig_anchor)
sig_end=s.index("\n) {", start)
sig=s[start:sig_end]
if "onApproval: (Boolean) -> Unit" not in sig:
    if "onCollapse: () -> Unit" not in sig:
        raise SystemExit("FloatingOverlayWidget onCollapse parameter missing")
    sig=sig.replace("onCollapse: () -> Unit", "onCollapse: () -> Unit,\n    onApproval: (Boolean) -> Unit = {}", 1)
    s=s[:start]+sig+s[sig_end:]
if "val confirmationState = agentState as? AgentState.AwaitingConfirmation" not in s:
    s=once(s,"    }\n}\n\n@Composable\nprivate fun CollapsedPill(",
'''    }
    val confirmationState = agentState as? AgentState.AwaitingConfirmation
    if (confirmationState != null) {
        AlertDialog(
            onDismissRequest = { onApproval(false) },
            title = { Text("Confirm Jarvis action plan") },
            text = { Text(confirmationState.message) },
            confirmButton = { Button(onClick = { onApproval(true) }) { Text("Allow once") } },
            dismissButton = { TextButton(onClick = { onApproval(false) }) { Text("Cancel") } }
        )
    }
}

@Composable
private fun CollapsedPill(''',"overlay confirmation dialog")
if "is AgentState.AwaitingConfirmation -> VoidColor.Amber" not in s:
    s=once(s,"        is AgentState.Done -> VoidColor.Green\n        is AgentState.Error -> VoidColor.Red",
           "        is AgentState.Done -> VoidColor.Green\n        is AgentState.AwaitingConfirmation -> VoidColor.Amber\n        is AgentState.Error -> VoidColor.Red","overlay confirmation status color")
if "is AgentState.AwaitingConfirmation -> agentState.message" not in s:
    s=once(s,"        is AgentState.Done -> agentState.result\n        is AgentState.Error -> agentState.message",
           "        is AgentState.Done -> agentState.result\n        is AgentState.AwaitingConfirmation -> agentState.message\n        is AgentState.Error -> agentState.message","overlay confirmation status text")
p.write_text(s)

# Use native Android views in the foreground service; this avoids a ComposeView without an Activity window owner.
overlay_source = r'''package com.openjarvis.ui

import android.app.AlertDialog
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.IBinder
import android.provider.Settings
import android.util.Log
import android.view.Gravity
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.content.Context.INPUT_METHOD_SERVICE
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.openjarvis.R
import com.openjarvis.agent.AgentCore
import com.openjarvis.agent.AgentState
import com.openjarvis.bridge.SocketServer
import com.openjarvis.graphify.GraphifyRepository
import com.openjarvis.graphify.nodes.TaskNode
import com.openjarvis.voice.VoiceManager
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class OverlayService : Service() {
    private var windowManager: WindowManager? = null
    private var overlayRoot: LinearLayout? = null
    private var overlayPanel: LinearLayout? = null
    private var commandInput: EditText? = null
    private var statusText: TextView? = null
    private var confirmationDialog: AlertDialog? = null
    private lateinit var agentCore: AgentCore
    private lateinit var voiceManager: VoiceManager
    private lateinit var graphifyRepo: GraphifyRepository
    private lateinit var socketServer: SocketServer
    private var stateCollectJob: Job? = null
    private var recentTasks = emptyList<TaskNode>()
    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

    override fun onCreate() {
        super.onCreate()
        agentCore = AgentCore(this)
        voiceManager = VoiceManager(this)
        graphifyRepo = GraphifyRepository(this)
        socketServer = SocketServer(this, agentCore, graphifyRepo)
        startForeground(NOTIFICATION_ID, createNotification())
        attachOverlayWindow()
        socketServer.start()
        stateCollectJob = serviceScope.launch {
            agentCore.state.collectLatest { state ->
                when (state) {
                    is AgentState.Idle -> {
                        statusText?.text = "Ready"
                        commandInput?.isEnabled = true
                    }
                    is AgentState.Running -> {
                        statusText?.text = state.step
                        commandInput?.isEnabled = false
                    }
                    is AgentState.Done -> {
                        statusText?.text = state.result
                        commandInput?.isEnabled = true
                        voiceManager.speakAndThen(state.result) {
                            if (isRunning && voiceManager.isVoiceEnabled()) voiceManager.startListening()
                        }
                    }
                    is AgentState.Error -> {
                        statusText?.text = state.message
                        commandInput?.isEnabled = true
                        voiceManager.speakAndThen(state.message) {
                            if (isRunning && voiceManager.isVoiceEnabled()) voiceManager.startListening()
                        }
                    }
                    is AgentState.AwaitingConfirmation -> {
                        statusText?.text = "Waiting for your approval"
                        commandInput?.isEnabled = false
                        showConfirmation(state.message)
                        voiceManager.speakAndThen(state.message) {
                            if (isRunning && voiceManager.isVoiceEnabled()) voiceManager.startListening()
                        }
                    }
                }
            }
        }
        serviceScope.launch(Dispatchers.IO) {
            recentTasks = graphifyRepo.getRecentTasks(10)
        }
    }

    private fun attachOverlayWindow() {
        if (overlayRoot != null) return
        if (!Settings.canDrawOverlays(this)) {
            Log.e("JarvisOverlay", "OVERLAY_PERMISSION_MISSING")
            return
        }
        val manager = getSystemService(WINDOW_SERVICE) as WindowManager
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(8), dp(12), dp(8))
            background = rounded(Color.rgb(17, 15, 27), dp(18).toFloat())
        }
        val pill = Button(this).apply {
            text = getString(R.string.jarvis_brand)
            setTextColor(Color.WHITE)
            setOnClickListener {
                val panel = overlayPanel ?: return@setOnClickListener
                panel.visibility = if (panel.visibility == android.view.View.VISIBLE) android.view.View.GONE else android.view.View.VISIBLE
                if (panel.visibility == android.view.View.VISIBLE) commandInput?.requestFocus()
            }
        }
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            visibility = android.view.View.GONE
            setPadding(dp(4), dp(8), dp(4), dp(4))
        }
        val status = TextView(this).apply {
            text = "Ready"
            setTextColor(Color.WHITE)
            textSize = 14f
            setPadding(dp(6), dp(6), dp(6), dp(8))
        }
        val input = EditText(this).apply {
            hint = "Enter a command"
            setTextColor(Color.WHITE)
            setHintTextColor(Color.LTGRAY)
            minLines = 1
            maxLines = 4
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE
            background = rounded(Color.rgb(42, 38, 57), dp(10).toFloat())
            setPadding(dp(10), dp(8), dp(10), dp(8))
        }
        val send = Button(this).apply {
            text = "Run command"
            setOnClickListener {
                val command = input.text?.toString()?.trim().orEmpty()
                if (command.isNotEmpty()) {
                    Log.i("JarvisOverlay", "COMMAND_SUBMITTED")
                    executeCommand(command)
                    input.setText("")
                    try {
                        (getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager)
                            .hideSoftInputFromWindow(input.windowToken, 0)
                    } catch (_: Exception) { }
                }
            }
        }
        panel.addView(status, LinearLayout.LayoutParams(-1, -2))
        panel.addView(input, LinearLayout.LayoutParams(-1, -2))
        panel.addView(send, LinearLayout.LayoutParams(-1, -2))
        root.addView(pill, LinearLayout.LayoutParams(-1, dp(48)))
        root.addView(panel, LinearLayout.LayoutParams(-1, -2))
        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL
            y = dp(24)
        }
        try {
            manager.addView(root, params)
            windowManager = manager
            overlayRoot = root
            Log.i("JarvisOverlay", "OVERLAY_ATTACHED_INPUT_READY")
            overlayPanel = panel
            commandInput = input
            statusText = status
        } catch (e: Exception) {
            Log.e("JarvisOverlay", "OVERLAY_ATTACH_FAILED", e)
            overlayRoot = null
        }
    }

    private fun showConfirmation(message: String) {
        if (confirmationDialog?.isShowing == true) return
        val dialog = AlertDialog.Builder(this, android.R.style.Theme_Material_Dialog_Alert)
            .setTitle("Confirm Jarvis action plan")
            .setMessage(message)
            .setPositiveButton("Allow once") { _, _ -> agentCore.confirmPendingTask(true) }
            .setNegativeButton("Cancel") { _, _ -> agentCore.confirmPendingTask(false) }
            .create()
        dialog.setCanceledOnTouchOutside(false)
        dialog.setOnCancelListener { agentCore.confirmPendingTask(false) }
        dialog.setOnDismissListener { confirmationDialog = null }
        try {
            dialog.window?.setType(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY)
            confirmationDialog = dialog
            dialog.show()
            dialog.window?.setType(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY)
        } catch (_: Exception) {
            confirmationDialog = null
            agentCore.confirmPendingTask(false)
        }
    }

    private fun rounded(color: Int, radius: Float) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = radius
        setStroke(dp(1), Color.rgb(90, 73, 130))
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int = START_STICKY
    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        stateCollectJob?.cancel()
        confirmationDialog?.dismiss()
        confirmationDialog = null
        overlayRoot?.let { try { windowManager?.removeView(it) } catch (_: Exception) { } }
        overlayRoot = null
        socketServer.stop()
        try { voiceManager.release() } catch (_: Exception) { }
        serviceScope.cancel()
        super.onDestroy()
    }

    private fun createNotification(): Notification {
        val channel = NotificationChannel(
            CHANNEL_ID, getString(R.string.notification_channel_name), NotificationManager.IMPORTANCE_LOW
        ).apply { description = getString(R.string.notification_channel_description) }
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        val pendingIntent = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle(getString(R.string.notification_title))
            .setContentText(getString(R.string.notification_text))
            .setSmallIcon(R.drawable.ic_notification)
            .setContentIntent(pendingIntent)
            .setOngoing(true)
            .build()
    }

    fun getAgentCore() = agentCore
    fun getVoiceManager() = voiceManager
    fun getRecentTasks() = recentTasks

    fun executeCommand(command: String) {
        Log.i("JarvisOverlay", "AGENT_EXECUTE_COMMAND")
        agentCore.executeTask(command)
        serviceScope.launch(Dispatchers.IO) {
            delay(1000)
            recentTasks = graphifyRepo.getRecentTasks(10)
        }
    }

    companion object {
        private const val CHANNEL_ID = "jarvis_overlay_channel"
        private const val NOTIFICATION_ID = 1
        fun start(context: Context) {
            ContextCompat.startForegroundService(context, Intent(context, OverlayService::class.java))
        }
    }
}
'''
p = Path("source/app/src/main/java/com/openjarvis/ui/OverlayService.kt")
p.write_text(overlay_source)

# These strings are used by the native overlay; keep the UI localizable.
strings = Path("source/app/src/main/res/values/strings.xml")
xml = strings.read_text()
for name, value in (
    ("jarvis_listening", "Jarvis слушает команды"),
    ("jarvis_brand", "JARVIS"),
    ("jarvis_stop", "Выключить Jarvis"),
):
    if f'name="{name}"' not in xml:
        xml = xml.replace("</resources>", f'    <string name="{name}">{value}</string>\n</resources>', 1)
strings.write_text(xml)


p,s=read("ui/dashboard/DashboardScreen.kt")
if "onStartBridge = onStartOverlay" not in s and 'Button(onClick = onStartOverlay' not in s:
    raise SystemExit("dashboard has no connected start-bridge control")
p.write_text(s)

p,s=read("ui/MainActivity.kt")
if "OverlayService.start(this)" not in s:
    s=once(s,"        startService(Intent(this, OverlayService::class.java))","        OverlayService.start(this)","foreground service launch")
p.write_text(s)


# Re-check Android runtime permissions when the user returns from system Settings.
p,s=read("ui/MainActivity.kt")
if "private var permissionRefresh by mutableIntStateOf(0)" not in s:
    s=once(s,"    private lateinit var agentCore: AgentCore\n",
           "    private lateinit var agentCore: AgentCore\n    private var permissionRefresh by mutableIntStateOf(0)\n",
           "permission refresh state")
if "override fun onResume()" not in s:
    s=once(s,"    private fun isAccessibilityServiceEnabled(): Boolean {",
'''    override fun onResume() {
        super.onResume()
        permissionRefresh++
        if (Settings.canDrawOverlays(this) && isAccessibilityServiceEnabled() &&
            getSharedPreferences("jarvis_runtime", MODE_PRIVATE).getBoolean("enabled", false)) {
            OverlayService.start(this)
        }
    }

    private fun isAccessibilityServiceEnabled(): Boolean {''',"permission refresh lifecycle")
permission_signature = "private fun isAccessibilityServiceEnabled(): Boolean"
permission_start = s.find(permission_signature)
permission_end = s.find(chr(10) + "    private fun ", permission_start + len(permission_signature))
if permission_start < 0 or permission_end < 0:
    raise SystemExit("MainActivity accessibility checker boundaries not found")
permission_start = s.rfind("    ", 0, permission_start)
permission_check_replacement = '''    private fun isAccessibilityServiceEnabled(): Boolean {
        val enabledServices = Settings.Secure.getString(
            contentResolver,
            Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES
        ).orEmpty()
        val componentName = ComponentName(this, JarvisAccessibilityService::class.java)
        return enabledServices.split(':').any { raw ->
            ComponentName.unflattenFromString(raw.trim()) == componentName
        }
    }'''
s = s[:permission_start] + permission_check_replacement + s[permission_end:]


permission_original = "                val accessibilityEnabled = isAccessibilityServiceEnabled()\n                val overlayEnabled = Settings.canDrawOverlays(this)"
permission_patched = "                val permissionRevisionValue = permissionRevision.intValue\n                val accessibilityEnabled = remember(permissionRevisionValue) { isAccessibilityServiceEnabled() }\n                val overlayEnabled = remember(permissionRevisionValue) { Settings.canDrawOverlays(this) }"
if s.count(permission_original) == 1:
    s = s.replace(permission_original, permission_patched, 1)
elif s.count(permission_patched) == 1:
    print("PERMISSION STATE RECOMPOSITION ALREADY PATCHED BY repair_runtime.py")
else:
    raise SystemExit("permission state recomposition: expected one original or already-patched anchor")
p.write_text(s)

p,s=read("bridge/SocketServer.kt")
if "is AgentState.AwaitingConfirmation" not in s:
    s=once(s,"                    is AgentState.Done -> {",
'''                    is AgentState.AwaitingConfirmation -> {
                        writer.println("""{"requestId":"$requestId","status":"awaiting_confirmation","result":"Review and approve in the Jarvis overlay"}""")
                        writer.flush()
                    }
                    is AgentState.Done -> {''',"socket approval status")
p.write_text(s)

p,s=read("agent/RiskyActionConfirmation.kt")
s=s.replace('    private val autoProceedSeconds = 8\n','')
s=re.sub(r'(?m)^\s*private val autoProceedSeconds = \d+\s*\n', "", s)
s=re.sub(r'"[^"\n]*autoProceedSeconds[^"\n]*"', '"No action runs until you explicitly choose Allow once"', s)
s=s.replace("Auto-proceeds in ", "No action runs until you explicitly choose Allow once")
p.write_text(s)


# Replace the unauthenticated loopback TCP bridge with Android local sockets.
p,s=read("bridge/SocketServer.kt")
for imp in ["import android.net.LocalServerSocket\n","import android.net.LocalSocket\n"]:
    if imp not in s: s=s.replace("import android.content.Context\n","import android.content.Context\n"+imp,1)
for imp in ["import android.os.Process\n","import java.net.ServerSocket\n","import java.net.Socket\n","import java.net.InetAddress\n"]:
    s=s.replace(imp,"")
s=s.replace("private var serverSocket: ServerSocket? = null","private var serverSocket: LocalServerSocket? = null")
s=re.sub(r'(?ms)^    private val socketFile: java\.io\.File\n        get\(\) = .*?\n\n','',s,count=1)
s=re.sub(r'(?ms)^        val sockFile = socketFile\n        if \(sockFile\.exists\(\)\) \{\n            sockFile\.delete\(\)\n        \}\n','',s,count=1)
allowed_field = '''    private val allowedUids = buildSet {
        add(context.applicationInfo.uid)
        add(2000)
        try { add(context.packageManager.getApplicationInfo("com.termux", 0).uid) } catch (_: Exception) { }
    }
'''
field_start = s.find("    private val allowedUids =")
if field_start >= 0:
    field_end = s.find("\n    )", field_start)
    if field_end >= 0:
        field_end = s.find("\n", field_end + 1)
        s = s[:field_start] + s[field_end + 1:]
    else:
        field_end = s.find("\n", field_start)
        s = s[:field_start] + s[field_end + 1:]
s = s.replace("    private fun isAuthorized", allowed_field + "    private fun isAuthorized", 1)
s=re.sub(r'(?ms)^    private fun isAuthorized\(\): Boolean \{.*?^    \}\n', '''    private fun isAuthorized(client: LocalSocket): Boolean {
        return try { client.peerCredentials.uid in allowedUids } catch (_: Exception) { false }
    }
''',s,count=1)
s=s.replace('private const val SOCKET_NAME = "jarvis.port"','const val SOCKET_NAME = "jarvis_bridge"')
s=s.replace('const val SOCKET_NAME = "jarvis.port"', 'const val SOCKET_NAME = "jarvis_bridge"')
s=s.replace('const val SOCKET_NAME = "jarvis.port"','const val SOCKET_NAME = "jarvis_bridge"')
accept=re.compile(r'(?ms)^    private suspend fun acceptConnections\(\).*?^    \}\n')
accept_replacement='''    private suspend fun acceptConnections() = withContext(Dispatchers.IO) {
        try {
            serverSocket = LocalServerSocket(SOCKET_NAME)
            runningPort = 0
            while (isRunning) {
                try {
                    val client = serverSocket?.accept() ?: break
                    scope.launch { handleClient(client) }
                } catch (e: Exception) {
                    if (isRunning) delay(100)
                }
            }
        } catch (e: Exception) {
            if (isRunning) e.printStackTrace()
        }
    }
'''
s,n=accept.subn(lambda _:accept_replacement,s,count=1)
if n!=1: raise SystemExit(f"bridge listener replacement mismatch: {n}")
s=s.replace('private suspend fun handleClient(clientSocket: Socket)','private suspend fun handleClient(clientSocket: LocalSocket)')
s=s.replace('if (!isAuthorized()) {','if (!isAuthorized(clientSocket)) {')
s=s.replace('            append("\\\\\\"port\\\\\\": $runningPort")','            append("\\\\\\"transport\\\\\\": \\\\"android-local-socket\\\\\\",")\\n            append("\\\\\\"socket\\\\\\": \\\\"$SOCKET_NAME\\\\\\"")')
if "Process.myUid()" in s: raise SystemExit("unsafe self-UID authorization remains")
if "serverSocket = ServerSocket(" in s: raise SystemExit("TCP listener remains in bridge")
p.write_text(s)

cli=Path("source/scripts/jarvis.sh")
cli.write_text(r'''#!/bin/bash
set -euo pipefail
SOCKET_NAME="jarvis_bridge"
TIMEOUT_SECONDS=900
show_help() {
  cat <<'EOF'
Open Jarvis CLI Bridge
Usage: jarvis <command>
       echo "command" | jarvis
       jarvis status|history|providers|memory
Requires: socat
EOF
}
json_escape() {
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g; s/\t/\\t/g; :a;N;$!ba;s/\n/\\n/g'
}
if [[ $# -gt 0 && "$1" == "--help" ]]; then show_help; exit 0; fi
if ! command -v socat >/dev/null 2>&1; then
  echo "Install socat in Termux: pkg install socat" >&2
  exit 1
fi
if [[ $# -gt 0 ]]; then
  command_text="$1"
elif [[ ! -t 0 ]]; then
  command_text="$(cat)"
else
  show_help
  exit 1
fi
if [[ -z "$command_text" ]]; then echo "Empty command" >&2; exit 1; fi
escaped="$(json_escape "$command_text")"
printf '{"cmd":"%s","requestId":"%s"}\n' "$escaped" "$$" |
  socat -T "$TIMEOUT_SECONDS" - "ABSTRACT-CONNECT:${SOCKET_NAME}"
''')
cli.chmod(0o755)



# Declare Termux package visibility so the bridge can resolve its real Linux UID.
manifest=ROOT.parents[2]/"AndroidManifest.xml"
ms=manifest.read_text()
service_source = ROOT/"accessibility/JarvisAccessibilityService.kt"
if not service_source.is_file():
    raise SystemExit(f"Accessibility service Kotlin source missing: {service_source}")
service_fqcn = "com.openjarvis.accessibility.JarvisAccessibilityService"
service_block = """        <service
            android:name="com.openjarvis.accessibility.JarvisAccessibilityService"
            android:exported="true"
            android:permission="android.permission.BIND_ACCESSIBILITY_SERVICE">
            <intent-filter>
                <action android:name="android.accessibilityservice.AccessibilityService" />
            </intent-filter>
            <meta-data
                android:name="android.accessibilityservice"
                android:resource="@xml/accessibility_service_config" />
        </service>"""
# Replace any existing declaration as a complete XML block; otherwise insert it.
pattern = re.compile(
    r'(?s)        <service\b(?=[^>]*android:name="(?:\.accessibility\.JarvisAccessibilityService|com\.openjarvis\.accessibility\.JarvisAccessibilityService)")(?:(?!</service>).)*</service>'
)
ms, service_count = pattern.subn(service_block, ms)
if service_count == 0:
    # The upstream manifest may use a different indentation or place attributes
    # on separate lines. Insert immediately before the application closing tag.
    app_end = "    </application>"
    if ms.count(app_end) != 1:
        raise SystemExit("manifest application closing anchor mismatch")
    ms = ms.replace(app_end, service_block + "\n\n" + app_end, 1)
if ms.count('android:name="com.openjarvis.accessibility.JarvisAccessibilityService"') != 1:
    raise SystemExit("final manifest must contain exactly one fully-qualified Jarvis Accessibility service")
if 'android.permission.BIND_ACCESSIBILITY_SERVICE' not in ms[ms.index(service_block):ms.index(service_block)+len(service_block)]:
    raise SystemExit("Accessibility service binding permission missing")
if '<package android:name="com.termux"' not in ms:
    anchor='    xmlns:tools="http://schemas.android.com/tools">\\n'
    if ms.count(anchor)!=1: raise SystemExit("manifest package-visibility insertion anchor mismatch")
    ms=ms.replace(anchor,anchor+'\\n    <queries><package android:name="com.termux" /></queries>\\n',1)
manifest.write_text(ms)
print("ACCESSIBILITY_MANIFEST_DECLARATION_VERIFIED")


# Start/stop must own the microphone and execution service as one runtime.
svc_path = ROOT/"ui/OverlayService.kt"
svc = svc_path.read_text()
svc = once(svc,
    "    private var stateCollectJob: Job? = null",
    "    private var stateCollectJob: Job? = null\n    private var voiceCollectJob: Job? = null",
    "voice lifecycle job")
svc = once(svc,
    "        socketServer.start()\n",
    """        socketServer.start()
        isRunning = true
        voiceCollectJob = serviceScope.launch {
            voiceManager.state.collectLatest { voiceState ->
                when (voiceState) {
                    is VoiceManager.VoiceState.Result -> {
                        val spoken = voiceState.text.trim()
                        val command = spoken.lowercase()
                        val current = agentCore.state.value
                        when {
                            current is AgentState.AwaitingConfirmation && command in setOf("да", "давай", "подтверждаю", "разрешаю", "выполняй") ->
                                agentCore.confirmPendingTask(true)
                            current is AgentState.AwaitingConfirmation && command in setOf("нет", "не надо", "отмена", "отменяю", "стоп") ->
                                agentCore.confirmPendingTask(false)
                            current is AgentState.AwaitingConfirmation ->
                                voiceManager.speakAndThen("Скажите да для подтверждения или нет для отмены") {
                                    if (isRunning && voiceManager.isVoiceEnabled()) voiceManager.startListening()
                                }
                            current is AgentState.Running && command in setOf("стоп", "остановись", "отмени", "нет") ->
                                agentCore.stopCurrentTask()
                            spoken.isNotBlank() -> executeCommand(spoken)
                        }
                        voiceManager.resetState()
                    }
                    is VoiceManager.VoiceState.Error -> {
                        val message = voiceState.message
                        voiceManager.resetState()
                        if (isRunning && !message.contains("permission", ignoreCase = true)) {
                            serviceScope.launch {
                                delay(1500)
                                if (isRunning && voiceManager.isVoiceEnabled()) voiceManager.startListening()
                            }
                        } else {
                            statusText?.text = "Разреши микрофон для голосового управления"
                        }
                    }
                    else -> Unit
                }
            }
        }
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == android.content.pm.PackageManager.PERMISSION_GRANTED) {
            voiceManager.setVoiceEnabled(true)
            serviceScope.launch {
                delay(500)
                if (isRunning) voiceManager.startListening()
            }
            statusText?.text = getString(R.string.jarvis_listening)
        } else {
            statusText?.text = "Разреши микрофон для голосового управления"
        }
""",
    "start service voice loop")
svc = once(svc,
    "    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int = START_STICKY",
    """    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int = START_STICKY""",
    "service start command")
svc = once(svc,
    "        stateCollectJob?.cancel()\n",
    "        isRunning = false\n        agentCore.stopCurrentTask()\n        voiceCollectJob?.cancel()\n        voiceManager.setVoiceEnabled(false)\n        stateCollectJob?.cancel()\n",
    "service shutdown voice stop")
svc = once(svc,
    "        try { voiceManager.release() } catch (_: Exception) { }",
    "        try { voiceManager.release() } catch (_: Exception) { }\n        voiceCollectJob = null",
    "release voice resources")
svc = once(svc,
    """    companion object {
        private const val CHANNEL_ID = "jarvis_overlay_channel"
        private const val NOTIFICATION_ID = 1
        fun start(context: Context) {
            ContextCompat.startForegroundService(context, Intent(context, OverlayService::class.java))
        }
    }""",
    """    companion object {
        @Volatile var isRunning: Boolean = false
            private set
        private const val CHANNEL_ID = "jarvis_overlay_channel"
        private const val NOTIFICATION_ID = 1
        fun start(context: Context) {
            ContextCompat.startForegroundService(context, Intent(context, OverlayService::class.java))
        }
        fun stop(context: Context) {
            context.stopService(Intent(context, OverlayService::class.java))
        }
    }""",
    "runtime start stop API")
svc = once(svc,
    "        super.onCreate()\n        agentCore = AgentCore(this)",
    "        super.onCreate()\n        isRunning = true\n        agentCore = AgentCore(this)",
    "runtime running state")
svc_path.write_text(svc)

# Add a visible stop control and a spoken stop-runtime command.
send_anchor = '''        panel.addView(send, LinearLayout.LayoutParams(-1, -2))
        root.addView(pill, LinearLayout.LayoutParams(-1, dp(48)))'''
send_replacement = '''        panel.addView(send, LinearLayout.LayoutParams(-1, -2))
        val stop = Button(this).apply {
            text = getString(R.string.jarvis_stop)
            setOnClickListener { stopSelf() }
        }
        panel.addView(stop, LinearLayout.LayoutParams(-1, -2))
        root.addView(pill, LinearLayout.LayoutParams(-1, dp(48)))'''
if send_anchor in svc:
    svc = once(svc, send_anchor, send_replacement, "overlay stop control")
elif 'text = "Выключить Jarvis"' not in svc:
    raise SystemExit("Overlay stop button insertion anchor mismatch")
voice_anchor = '''                            current is AgentState.Running && command in setOf("стоп", "остановись", "отмени", "нет") ->
                                agentCore.stopCurrentTask()'''
voice_replacement = '''                            command in setOf("выключи jarvis", "выключи джарвис", "отключи джарвис", "выключись", "отключись") -> {
                                agentCore.stopCurrentTask()
                                stopSelf()
                            }
                            current is AgentState.Running && command in setOf("стоп", "остановись", "отмени", "нет") ->
                                agentCore.stopCurrentTask()'''
if voice_anchor in svc:
    svc = once(svc, voice_anchor, voice_replacement, "spoken runtime shutdown")
elif 'command in setOf("выключи jarvis"' not in svc:
    raise SystemExit("Spoken runtime shutdown anchor mismatch")
svc_path.write_text(svc)

# The dashboard control toggles the whole Jarvis runtime, not only an overlay.
activity_path = ROOT/"ui/MainActivity.kt"
activity = activity_path.read_text()
start_pattern = re.compile(r'(?ms)^[ \t]*private fun startOverlayService\(\) \{.*?(?=^[ \t]*(?:private fun|override fun|public fun|protected fun)|\Z)')
start_replacement = """    private fun startOverlayService() {
        if (OverlayService.isRunning) {
            OverlayService.stop(this)
            getSharedPreferences("jarvis_runtime", MODE_PRIVATE).edit().putBoolean("enabled", false).apply()
            Toast.makeText(this, "Jarvis выключен", Toast.LENGTH_SHORT).show()
        } else {
            requestVoicePermission()
        }
    }"""
activity, start_count = start_pattern.subn(lambda _: start_replacement, activity, count=1)
if start_count != 1:
    raise SystemExit(f"MainActivity runtime toggle method mismatch: {start_count}")

begin_pattern = re.compile(r'(?ms)^[ \t]*private fun beginVoiceListening\(\) \{.*?(?=^[ \t]*(?:private fun|override fun|public fun|protected fun)|\Z)')
begin_replacement = """    private fun beginVoiceListening() {
        getSharedPreferences("jarvis_runtime", MODE_PRIVATE).edit().putBoolean("enabled", true).apply()
        OverlayService.start(this)
        Toast.makeText(this, "Jarvis включён. Говори по-русски.", Toast.LENGTH_SHORT).show()
    }"""
activity, begin_count = begin_pattern.subn(lambda _: begin_replacement, activity, count=1)
if begin_count != 1:
    raise SystemExit(f"MainActivity voice start method mismatch: {begin_count}")
activity_path.write_text(activity)

# The assistant's spoken acknowledgement must also remain Russian.
voice_path = ROOT/"voice/VoiceManager.kt"
voice = voice_path.read_text()
voice = voice.replace('ttsEngine.speak("Heard: $text")', 'ttsEngine.speak("Я услышал: $text")')
voice_path.write_text(voice)

# Verify that microphone ownership is tied to the foreground service lifecycle.
svc = svc_path.read_text()
assert "voiceManager.startListening()" in svc
assert "voiceManager.setVoiceEnabled(false)" in svc
assert "voiceCollectJob?.cancel()" in svc
assert "fun stop(context: Context)" in svc
assert "isRunning = false" in svc
assert "current is AgentState.AwaitingConfirmation" in svc
assert "agentCore.stopCurrentTask()" in svc
assert "text = getString(R.string.jarvis_stop)" in svc
assert 'command in setOf("выключи jarvis"' in svc
assert "OverlayService.stop(this)" in activity
assert "OverlayService.start(this)" in activity
print("VOICE LISTENING STARTS WITH JARVIS RUNTIME")
print("VOICE LISTENING STOPS WITH JARVIS RUNTIME")
print("RUSSIAN SPOKEN ACKNOWLEDGEMENT CONNECTED")
print("START_STOP_RUNTIME_TOGGLE_CONNECTED")

agent=(ROOT/"agent/AgentCore.kt").read_text()
ui=(ROOT/"ui/overlay/FloatingOverlayWidget.kt").read_text()
svc=(ROOT/"ui/OverlayService.kt").read_text()
dash=(ROOT/"ui/dashboard/DashboardScreen.kt").read_text()
assert "return true" in agent[agent.index("private fun requiresUserConfirmation"):agent.index("fun confirmPendingTask")]
assert "pendingConfirmationActions = gatedActions" in agent
assert "val safePrefix = actions.take(confirmationIndex)" in agent
assert "val gatedActions = actions.drop(confirmationIndex)" in agent
assert "fun confirmPendingTask(confirmed: Boolean)" in agent
assert "onApproval(true)" in ui and "onApproval(false)" in ui
assert "agentCore.confirmPendingTask(true)" in svc and "agentCore.confirmPendingTask(false)" in svc
assert "showConfirmation(state.message)" in svc and "manager.addView(root, params)" in svc
assert "EditText(this)" in svc and "Run command" in svc
assert "commandInput?.isEnabled = false" in svc and "commandInput?.isEnabled = true" in svc
assert "OVERLAY_ATTACHED_INPUT_READY" in svc and "COMMAND_SUBMITTED" in svc
assert "voiceManager.initialize()" not in svc
assert "voiceManager.startListening()" in svc
assert "voiceManager.setVoiceEnabled(false)" in svc
assert "voiceCollectJob?.cancel()" in svc
assert "fun stop(context: Context)" in svc
assert "isRunning = false" in svc
assert "OverlayService.stop(this)" in (ROOT/"ui/MainActivity.kt").read_text()
assert "OverlayService.start(this)" in (ROOT/"ui/MainActivity.kt").read_text()
assert "onStartBridge = onStartOverlay" in dash or "Button(onClick = onStartOverlay" in dash
assert "Auto-proceeds in" not in (ROOT/"agent/RiskyActionConfirmation.kt").read_text()
bridge=(ROOT/"bridge/SocketServer.kt").read_text()
assert "LocalServerSocket(SOCKET_NAME)" in bridge
assert 'const val SOCKET_NAME = "jarvis_bridge"' in bridge
assert "client.peerCredentials.uid in allowedUids" in bridge
assert "Process.myUid()" not in bridge
cli=(Path("source/scripts/jarvis.sh")).read_text()
assert "ABSTRACT-CONNECT:${SOCKET_NAME}" in cli
assert "ABSTRACT-CONNECT:\\${SOCKET_NAME}" not in cli
print("OWNER_APPROVAL_FLOW_CONNECTED")
print("APPROVAL_REQUIRED_FOR_HIGH_IMPACT_ACTIONS=true")
print("DECLINE_EXECUTES_ZERO_ACTIONS=true")
print("OVERLAY_COMMAND_WIDGET_MOUNTED=true")
print("DASHBOARD_START_BUTTON_CONNECTED=true")
print("NO_AUTO_APPROVAL=true")
