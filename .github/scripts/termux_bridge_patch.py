from pathlib import Path

# Add Termux's documented RUN_COMMAND permission and package visibility.
manifest_path = Path("source/app/src/main/AndroidManifest.xml")
manifest = manifest_path.read_text()
permission = '<uses-permission android:name="com.termux.permission.RUN_COMMAND" />'
if permission not in manifest:
    app_pos = manifest.find("<application")
    if app_pos < 0:
        raise SystemExit("Manifest application anchor missing")
    manifest = manifest[:app_pos] + permission + "\n    " + manifest[app_pos:]
if '<package android:name="com.termux" />' not in manifest:
    q_end = manifest.find("</queries>")
    if q_end < 0:
        raise SystemExit("Manifest queries block missing")
    manifest = manifest[:q_end] + '    <package android:name="com.termux" />\n    ' + manifest[q_end:]
manifest_path.write_text(manifest)

# A real explicit service Intent, not a permission-only placeholder.
bridge = Path("source/app/src/main/java/com/openjarvis/bridge/TermuxCommandBridge.kt")
bridge.write_text(r'''package com.openjarvis.bridge

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import androidx.core.content.ContextCompat

object TermuxCommandBridge {
    const val ACTION_RUN_COMMAND = "com.termux.RUN_COMMAND"
    const val EXTRA_COMMAND_PATH = "com.termux.RUN_COMMAND_PATH"
    const val EXTRA_ARGUMENTS = "com.termux.RUN_COMMAND_ARGUMENTS"
    const val EXTRA_WORKDIR = "com.termux.RUN_COMMAND_WORKDIR"
    const val EXTRA_BACKGROUND = "com.termux.RUN_COMMAND_BACKGROUND"
    private const val TERMUX_PACKAGE = "com.termux"

    private fun termuxDataDir(context: Context): String =
        context.packageManager.getApplicationInfo(TERMUX_PACKAGE, 0).dataDir

    fun hasPermission(context: Context): Boolean =
        ContextCompat.checkSelfPermission(
            context, "com.termux.permission.RUN_COMMAND"
        ) == PackageManager.PERMISSION_GRANTED

    fun runCommand(context: Context, command: String): Result<Unit> {
        if (command.isBlank()) return Result.failure(IllegalArgumentException("Команда пустая"))
        if (!hasPermission(context)) {
            return Result.failure(SecurityException("Android не выдал Jarvis разрешение Termux RUN_COMMAND"))
        }
        return runCatching {
            val intent = Intent(ACTION_RUN_COMMAND).apply {
                setClassName(TERMUX_PACKAGE, "com.termux.app.RunCommandService")
                val termuxFiles = termuxDataDir(context) + "/files"
                putExtra(EXTRA_COMMAND_PATH, "$termuxFiles/usr/bin/bash")
                putExtra(EXTRA_ARGUMENTS, arrayOf("-lc", command))
                putExtra(EXTRA_WORKDIR, "$termuxFiles/home")
                putExtra(EXTRA_BACKGROUND, true)
            }
            context.startService(intent)
                ?: throw IllegalStateException("Termux не принял команду")
        }.map { Unit }
    }
}
''')

# Wire a visible test button into the connection wizard and report actual dispatch result.
ui = Path("source/app/src/main/java/com/openjarvis/ui/dashboard/DashboardScreen.kt")
s = ui.read_text()
anchor = '''                Text(
                    "В Termux также включи allow-external-apps=true'''
if anchor not in s:
    raise SystemExit("Phone wizard Termux instructions anchor missing")
insert = '''                var termuxTestStatus by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf("Проверка ещё не запускалась") }
                Button(
                    enabled = termuxGranted,
                    onClick = {
                        val result = com.openjarvis.bridge.TermuxCommandBridge.runCommand(
                            context, "echo JARVIS_TERMUX_BRIDGE_OK"
                        )
                        termuxTestStatus = result.fold(
                            { "Команда передана службе Termux" },
                            { "Ошибка отправки: " + (it.message ?: it.javaClass.simpleName) }
                        )
                    },
                    modifier = Modifier.fillMaxWidth()
                ) { Text("Проверить отправку команды") }
                Text(termuxTestStatus, color = Color(0xFF8EA8BD), fontSize = 10.sp)
'''
s = s.replace(anchor, insert + anchor, 1)
ui.write_text(s)

# Static guards prevent silently reverting to permission-only wiring.
check = bridge.read_text()
for required in [ACTION_RUN_COMMAND if False else "com.termux.RUN_COMMAND",
                 "com.termux.app.RunCommandService", "context.startService(intent)",
                 "EXTRA_COMMAND_PATH", "EXTRA_ARGUMENTS"]:
    if required not in check:
        raise SystemExit("Termux bridge implementation missing: " + required)
if permission not in manifest_path.read_text():
    raise SystemExit("RUN_COMMAND manifest permission missing")
print("TERMUX_RUN_COMMAND_PERMISSION_AND_EXPLICIT_SERVICE_BRIDGE_INSTALLED")
