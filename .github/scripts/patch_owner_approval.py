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

p,s=read("agent/ActionPlan.kt")
s=once(s,"    data class Running(val step: String) : AgentState()\n",
       "    data class Running(val step: String) : AgentState()\n    data class AwaitingApproval(val preview: String) : AgentState()\n","AgentState")
p.write_text(s)

p,s=read("agent/AgentCore.kt")
if "import kotlinx.coroutines.CompletableDeferred" not in s:
    s=once(s,"import kotlinx.coroutines.CoroutineScope\n","import kotlinx.coroutines.CoroutineScope\nimport kotlinx.coroutines.CompletableDeferred\n","CompletableDeferred import")
s=once(s,"    private val taskMutex = Mutex()\n",
       "    private val taskMutex = Mutex()\n    @Volatile private var pendingApproval: CompletableDeferred<Boolean>? = null\n\n    fun respondToApproval(approved: Boolean) { pendingApproval?.complete(approved) }\n",
       "approval state")
pat=re.compile(r'(?ms)^                val screenText = withContext\(Dispatchers\.IO\) \{\n.*?^                \}')
s,n=pat.subn('                val screenText = ""',s,count=1)
if n!=1: raise SystemExit(f"pre-approval screen read anchor mismatch: {n}")
gate=r'''                        val approval = CompletableDeferred<Boolean>()
                        pendingApproval = approval
                        val preview = actions.mapIndexed { index, action ->
                            val target = listOfNotNull(action.packageName, action.label, action.text).joinToString(" / ")
                            val payload = action.value?.take(160) ?: action.prompt?.take(160) ?: ""
                            (index + 1).toString() + ". " + action.action +
                                (if (target.isBlank()) "" else " — " + target) +
                                (if (payload.isBlank()) "" else " — " + payload)
                        }.joinToString("\n").take(5000)
                        _state.value = AgentState.AwaitingApproval(preview)
                        val approved = try { approval.await() }
                            finally { if (pendingApproval === approval) pendingApproval = null }
                        if (!approved) {
                            _state.value = AgentState.Error("Owner declined. No planned actions were executed.")
                            graphifyRepo.logTask(cleanCommand, "cancelled: owner declined action plan", "", latency)
                            return@fold
                        }

'''
anchor='                        _state.value = AgentState.Running("executing \${actions.size} actions...")'
if s.count(anchor)!=1: raise SystemExit(f"AgentCore execution anchor mismatch: {s.count(anchor)}")
s=s.replace(anchor,gate+anchor,1)
p.write_text(s)

p,s=read("ui/overlay/FloatingOverlayWidget.kt")
for imp in ["import androidx.compose.material3.AlertDialog\n","import androidx.compose.material3.Button\n","import androidx.compose.material3.TextButton\n"]:
    if imp not in s: s=s.replace("import androidx.compose.material3.Icon\n",imp+"import androidx.compose.material3.Icon\n",1)
s=once(s,"    onCollapse: () -> Unit,\n    modifier: Modifier = Modifier\n)",
       "    onCollapse: () -> Unit,\n    onApproval: (Boolean) -> Unit = {},\n    modifier: Modifier = Modifier\n)","overlay approval callback")
s=once(s,"    }\n}\n\n@Composable\nprivate fun CollapsedPill(",
'''    }
    val approvalState = agentState as? AgentState.AwaitingApproval
    if (approvalState != null) {
        AlertDialog(
            onDismissRequest = { onApproval(false) },
            title = { Text("Confirm Jarvis actions") },
            text = { Text("Review the exact action plan. Nothing runs unless you approve.\\n\\n" + approvalState.preview) },
            confirmButton = { Button(onClick = { onApproval(true) }) { Text("Approve and execute") } },
            dismissButton = { TextButton(onClick = { onApproval(false) }) { Text("Decline") } }
        )
    }
}

@Composable
private fun CollapsedPill(''',"approval dialog")
s=once(s,"        is AgentState.Done -> VoidColor.Green\n        is AgentState.Error -> VoidColor.Red",
       "        is AgentState.Done -> VoidColor.Green\n        is AgentState.AwaitingApproval -> VoidColor.Amber\n        is AgentState.Error -> VoidColor.Red","overlay color state")
s=once(s,"        is AgentState.Done -> agentState.result\n        is AgentState.Error -> agentState.message",
       "        is AgentState.Done -> agentState.result\n        is AgentState.AwaitingApproval -> \"Waiting for owner approval\"\n        is AgentState.Error -> agentState.message","overlay state label")
p.write_text(s)

p,s=read("ui/OverlayService.kt")
imports=["import androidx.compose.ui.platform.ComposeView","import androidx.compose.ui.platform.ViewCompositionStrategy",
"import androidx.compose.ui.platform.setContent","import com.openjarvis.ui.theme.OpenJarvisTheme","import android.provider.Settings"]
for imp in imports:
    if imp not in s: s=s.replace("import androidx.core.app.NotificationCompat\n","import androidx.core.app.NotificationCompat\n"+imp+"\n",1)
s=once(s,"    private var windowManager: WindowManager? = null\n",
       "    private var windowManager: WindowManager? = null\n    private var overlayView: ComposeView? = null\n","overlay view field")
s=once(s,"        startForeground(NOTIFICATION_ID, createNotification())\n",
       "        startForeground(NOTIFICATION_ID, createNotification())\n        attachOverlayWindow()\n","overlay mount call")
method='''    private fun attachOverlayWindow() {
        if (!Settings.canDrawOverlays(this) || overlayView != null) return
        val manager = getSystemService(WINDOW_SERVICE) as WindowManager
        val view = ComposeView(this).apply {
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
                        onApproval = { agentCore.respondToApproval(it) }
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
s=once(s,"    private suspend fun initializeServices() {",method+"    private suspend fun initializeServices() {","overlay mount implementation")
s=once(s,"        stateCollectJob?.cancel()\n        socketServer.stop()",
       "        stateCollectJob?.cancel()\n        overlayView?.let { view -> try { windowManager?.removeView(view) } catch (_: Exception) {} }\n        overlayView = null\n        socketServer.stop()","overlay cleanup")
p.write_text(s)

p,s=read("ui/MainActivity.kt")
s=once(s,"        startService(Intent(this, OverlayService::class.java))","        OverlayService.start(this)","foreground service launch")
p.write_text(s)

p,s=read("bridge/SocketServer.kt")
s=once(s,"                    is AgentState.Done -> {",
'''                    is AgentState.AwaitingApproval -> {
                        writer.println("""{"requestId":"$requestId","status":"waiting_confirmation","result":"Review and approve in the Jarvis overlay"}""")
                        writer.flush()
                    }
                    is AgentState.Done -> {''',"socket approval status")
s=once(s,'writer.println("""{"requestId":"$requestId","status":"error","result":"\${escapeJson(state.message)}""")',
       'writer.println("""{"requestId":"$requestId","status":"error","result":"\${escapeJson(state.message)}"}""")',
       "socket error JSON")
p.write_text(s)

agent=(ROOT/"agent/AgentCore.kt").read_text()
ui=(ROOT/"ui/overlay/FloatingOverlayWidget.kt").read_text()
svc=(ROOT/"ui/OverlayService.kt").read_text()
assert "approval.await()" in agent and "AgentState.AwaitingApproval(preview)" in agent
assert "respondToApproval(approved: Boolean)" in agent
assert "onApproval(true)" in ui and "onApproval(false)" in ui
assert "onApproval = { agentCore.respondToApproval(it) }" in svc
risk=(ROOT/"agent/RiskyActionConfirmation.kt").read_text()
assert "Auto-proceeds in" not in risk
print("OWNER_APPROVAL_GATE_PATCHED")
print("APPROVAL_REQUIRED_FOR_EVERY_ACTION_PLAN=true")
print("DECLINE_EXECUTES_ZERO_ACTIONS=true")
print("OVERLAY_COMMAND_WIDGET_MOUNTED=true")
print("NO_AUTO_APPROVAL=true")
