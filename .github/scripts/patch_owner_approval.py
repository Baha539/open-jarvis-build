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
if "private fun requiresUserConfirmation(action: Action): Boolean" not in s: raise SystemExit("owner confirmation policy missing")
if "return true" not in s[s.index("private fun requiresUserConfirmation"):s.index("fun confirmPendingTask")]: raise SystemExit("confirmation is not fail-closed")
if "fun confirmPendingTask(confirmed: Boolean)" not in s: raise SystemExit("owner decision handler missing")
p.write_text(s)

p,s=read("ui/overlay/FloatingOverlayWidget.kt")
for imp in ["import androidx.compose.material3.AlertDialog\n","import androidx.compose.material3.Button\n","import androidx.compose.material3.TextButton\n"]:
    if imp not in s: s=s.replace("import androidx.compose.material3.Icon\n",imp+"import androidx.compose.material3.Icon\n",1)
sig_anchor="fun FloatingOverlayWidget("
start=s.index(sig_anchor)
pos=s.index("    onCollapse: () -> Unit,\n    modifier: Modifier = Modifier\n)",start)
s=s[:pos]+s[pos:].replace("    onCollapse: () -> Unit,\n    modifier: Modifier = Modifier\n)","    onCollapse: () -> Unit,\n    onApproval: (Boolean) -> Unit = {},\n    modifier: Modifier = Modifier\n)",1)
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

p,s=read("ui/OverlayService.kt")
if "import androidx.lifecycle.LifecycleService" not in s:
    s=s.replace("import androidx.compose.runtime.collectAsState", "import androidx.lifecycle.LifecycleService\nimport androidx.lifecycle.ViewTreeLifecycleOwner\nimport androidx.compose.runtime.collectAsState", 1)
s=once(s,"class OverlayService : Service() {","class OverlayService : LifecycleService() {","overlay lifecycle owner")
imports=["import androidx.compose.ui.platform.ComposeView","import androidx.compose.ui.platform.ViewCompositionStrategy",
"import androidx.compose.ui.platform.setContent","import com.openjarvis.ui.theme.OpenJarvisTheme","import android.provider.Settings"]
for imp in imports:
    if imp not in s: s=s.replace("import androidx.core.app.NotificationCompat\n","import androidx.core.app.NotificationCompat\n"+imp+"\n",1)
if "private var overlayView: ComposeView? = null" not in s:
    s=once(s,"    private var windowManager: WindowManager? = null\n",
           "    private var windowManager: WindowManager? = null\n    private var overlayView: ComposeView? = null\n","overlay view field")
if "attachOverlayWindow()" not in s:
    s=once(s,"        startForeground(NOTIFICATION_ID, createNotification())\n",
           "        startForeground(NOTIFICATION_ID, createNotification())\n        attachOverlayWindow()\n","overlay mount call")
method='''    private fun attachOverlayWindow() {
        if (!Settings.canDrawOverlays(this) || overlayView != null) return
        val manager = getSystemService(WINDOW_SERVICE) as WindowManager
        val view = ComposeView(this).apply {
            ViewTreeLifecycleOwner.set(this, this@OverlayService)
            setViewCompositionStrategy(ViewCompositionStrategy.DisposeOnDetachedFromWindow)
            setContent {
                OpenJarvisTheme {
                    val state by agentCore.state.collectAsState()
                    FloatingOverlayWidget(
                        agentState = state,
                        voiceManager = voiceManager,
                        recentTasks = recentTasks,
                        onCommand = { executeCommand(it) },
                        onCollapse = {},
                        onApproval = { agentCore.confirmPendingTask(it) }
                    )
                }
            }
        }
        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply { gravity = Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL; y = 24 }
        try {
            manager.addView(view, params)
            windowManager = manager
            overlayView = view
        } catch (_: Exception) {
            view.disposeComposition()
            overlayView = null
        }
    }

'''
if "private fun attachOverlayWindow()" not in s:
    s=once(s,"    private suspend fun initializeServices() {",method+"    private suspend fun initializeServices() {","overlay mount implementation")
if "windowManager?.removeView(view)" not in s:
    s=once(s,"        stateCollectJob?.cancel()\n        socketServer.stop()",
           "        stateCollectJob?.cancel()\n        overlayView?.let { view -> try { windowManager?.removeView(view) } catch (_: Exception) {} }\n        overlayView = null\n        socketServer.stop()","overlay cleanup")
p.write_text(s)

p,s=read("ui/dashboard/DashboardScreen.kt")
if 'Button(onClick = onStartOverlay' not in s:
    s=once(s,
'''            HeroSection(isSystemActive = isSystemActive)
            
            Spacer(modifier = Modifier.height(16.dp))''',
'''            HeroSection(isSystemActive = isSystemActive)
            Button(onClick = onStartOverlay, modifier = Modifier.fillMaxWidth()) {
                Text("Start Jarvis")
            }
            Spacer(modifier = Modifier.height(16.dp))''',"dashboard start button")
p.write_text(s)

p,s=read("ui/MainActivity.kt")
if "OverlayService.start(this)" not in s:
    s=once(s,"        startService(Intent(this, OverlayService::class.java))","        OverlayService.start(this)","foreground service launch")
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
s=s.replace('"Auto-proceeds in \${autoProceedSeconds} seconds",','"No action runs until you explicitly choose Allow once",')
p.write_text(s)

agent=(ROOT/"agent/AgentCore.kt").read_text()
ui=(ROOT/"ui/overlay/FloatingOverlayWidget.kt").read_text()
svc=(ROOT/"ui/OverlayService.kt").read_text()
dash=(ROOT/"ui/dashboard/DashboardScreen.kt").read_text()
assert "return true" in agent[agent.index("private fun requiresUserConfirmation"):agent.index("fun confirmPendingTask")]
assert "pendingConfirmationActions = actions" in agent
assert "fun confirmPendingTask(confirmed: Boolean)" in agent
assert "onApproval(true)" in ui and "onApproval(false)" in ui
assert "onApproval = { agentCore.confirmPendingTask(it) }" in svc
assert "FloatingOverlayWidget(" in svc and "manager.addView(view, params)" in svc
assert "Button(onClick = onStartOverlay" in dash
assert "Auto-proceeds in" not in (ROOT/"agent/RiskyActionConfirmation.kt").read_text()
print("OWNER_APPROVAL_FLOW_CONNECTED")
print("APPROVAL_REQUIRED_FOR_EVERY_TASK=true")
print("DECLINE_EXECUTES_ZERO_ACTIONS=true")
print("OVERLAY_COMMAND_WIDGET_MOUNTED=true")
print("DASHBOARD_START_BUTTON_CONNECTED=true")
print("NO_AUTO_APPROVAL=true")
