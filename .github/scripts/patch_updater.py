from pathlib import Path
import re
root = Path("source")
p = root / "app/build.gradle"
s = p.read_text()
if "androidx.work:work-runtime-ktx:" not in s:
    s = s.replace("dependencies {", "dependencies {\n    implementation 'androidx.work:work-runtime-ktx:2.9.0'", 1)
s, n = re.subn(r'versionCode 1\s+versionName "1\.0\.0"', 'def jarvisVersionCode = (project.findProperty("JARVIS_VERSION_CODE") ?: "1").toString().toInteger()\n        versionCode jarvisVersionCode\n        versionName "1.0." + jarvisVersionCode', s, count=1)
if n != 1: raise SystemExit("Gradle version anchor mismatch")
if "signingConfigs {" not in s:
    s = s.replace("    buildTypes {", """    signingConfigs {
        release {
            storeFile file(System.getenv("JARVIS_KEYSTORE_PATH") ?: "missing-release-key.jks")
            storeType "PKCS12"
            storePassword System.getenv("JARVIS_KEYSTORE_PASSWORD") ?: ""
            keyAlias System.getenv("JARVIS_KEY_ALIAS") ?: ""
            keyPassword System.getenv("JARVIS_KEY_PASSWORD") ?: ""
        }
    }
    buildTypes {""", 1)
if "signingConfig signingConfigs.release" not in s:
    s = s.replace("        release {\n            minifyEnabled true", "        release {\n            signingConfig signingConfigs.release\n            minifyEnabled true", 1)
if 'debug {\n            if (System.getenv("JARVIS_KEYSTORE_PATH")' not in s:
    s = s.replace("    buildTypes {", """    buildTypes {
        debug {
            if (System.getenv("JARVIS_KEYSTORE_PATH") != null) signingConfig signingConfigs.release
        }""", 1)
p.write_text(s)

p = root / "app/src/main/AndroidManifest.xml"
s = p.read_text()
if "REQUEST_INSTALL_PACKAGES" not in s:
    s = s.replace('    <uses-permission android:name="android.permission.INTERNET" />', '    <uses-permission android:name="android.permission.INTERNET" />\n    <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />')
if "POST_NOTIFICATIONS" not in s:
    s = s.replace('    <uses-permission android:name="android.permission.INTERNET" />', '    <uses-permission android:name="android.permission.INTERNET" />\n    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />')
provider = """
        <provider android:name="androidx.core.content.FileProvider"
            android:authorities="com.openjarvis.fileprovider" android:exported="false"
            android:grantUriPermissions="true">
            <meta-data android:name="android.support.FILE_PROVIDER_PATHS"
                android:resource="@xml/jarvis_update_paths" />
        </provider>
"""
if "com.openjarvis.fileprovider" not in s:
    s = s.replace("    </application>", provider + "    </application>")
p.write_text(s)
xml = root / "app/src/main/res/xml/jarvis_update_paths.xml"
xml.parent.mkdir(parents=True, exist_ok=True)
xml.write_text('''<?xml version="1.0" encoding="utf-8"?>
<paths xmlns:android="http://schemas.android.com/apk/res/android"><cache-path name="updates" path="updates/" /></paths>
''')

p = root / "app/src/main/java/com/openjarvis/AppUpdateManager.kt"
p.write_text(r'''package com.openjarvis
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.widget.Toast
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters

object AppUpdateManager {
 private const val API = "https://api.github.com/repos/Baha539/open-jarvis-build/releases/latest"
 data class Update(val code: Long, val tag: String, val apk: File)

 suspend fun checkAndDownload(context: Context): Update? = withContext(Dispatchers.IO) {
  var c: HttpURLConnection? = null
  try {
   c = URL(API).openConnection() as HttpURLConnection
   c.connectTimeout = 8000
   c.readTimeout = 10000
   c.setRequestProperty("Accept", "application/vnd.github+json")
   c.setRequestProperty("User-Agent", "Jarvis-Android")
   if (c.responseCode != 200) return@withContext null
   val j = JSONObject(c.inputStream.bufferedReader().use { it.readText() })
   if (j.optBoolean("draft") || j.optBoolean("prerelease")) return@withContext null
   val tag = j.optString("tag_name")
   val code = tag.removePrefix("v").toLongOrNull() ?: return@withContext null
   val pi = context.packageManager.getPackageInfo(context.packageName, 0)
   val installed = if (Build.VERSION.SDK_INT >= 28) pi.longVersionCode else pi.versionCode.toLong()
   if (code <= installed) return@withContext null
   val assets = j.optJSONArray("assets") ?: return@withContext null
   var url: String? = null
   var expected: String? = null
   for (i in 0 until assets.length()) {
    val a = assets.getJSONObject(i)
    if (a.optString("name") == "open-jarvis.apk") {
     url = a.optString("browser_download_url")
     expected = a.optString("digest").removePrefix("sha256:").takeIf { it.length == 64 }
    }
   }
   val downloadUrl = url?.takeIf { it.startsWith("https://") } ?: return@withContext null
   val dir = File(context.cacheDir, "updates").apply { mkdirs() }
   val target = File(dir, "jarvis-" + code + ".apk")
   if (target.exists() && target.length() > 1048576L) {
    val cached = context.packageManager.getPackageArchiveInfo(target.absolutePath, 0)
    val cachedCode = cached?.let { if (Build.VERSION.SDK_INT >= 28) it.longVersionCode else it.versionCode.toLong() }
    if (cached?.packageName == context.packageName && cachedCode == code) return@withContext Update(code, tag, target)
    target.delete()
   }
   val temp = File(dir, "jarvis-" + code + ".part")
   var d: HttpURLConnection? = null
   try {
    d = URL(downloadUrl).openConnection() as HttpURLConnection
    d.connectTimeout = 15000
    d.readTimeout = 45000
    if (d.responseCode != 200) return@withContext null
    d.inputStream.use { input -> temp.outputStream().use { output -> input.copyTo(output) } }
   } finally { d?.disconnect() }
   if (temp.length() < 1048576L) { temp.delete(); return@withContext null }
   val digest = MessageDigest.getInstance("SHA-256").digest(temp.readBytes()).joinToString("") { "%02x".format(it) }
   if (expected != null && !digest.equals(expected, true)) { temp.delete(); return@withContext null }
   val archive = context.packageManager.getPackageArchiveInfo(temp.absolutePath, 0)
       ?: run { temp.delete(); return@withContext null }
   val archiveCode = if (Build.VERSION.SDK_INT >= 28) archive.longVersionCode else archive.versionCode.toLong()
   if (archive.packageName != context.packageName || archiveCode != code) { temp.delete(); return@withContext null }
   if (target.exists()) target.delete()
   if (!temp.renameTo(target)) { temp.copyTo(target, overwrite = true); temp.delete() }
   Update(code, tag, target)
  } catch (_: Exception) { null } finally { c?.disconnect() }
 }

 fun notifyUpdate(context: Context, update: Update) {
  if (Build.VERSION.SDK_INT >= 33 &&
      context.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) return
  val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as android.app.NotificationManager
  if (Build.VERSION.SDK_INT >= 26) {
   manager.createNotificationChannel(android.app.NotificationChannel(
    "jarvis_updates", "Обновления Jarvis", android.app.NotificationManager.IMPORTANCE_DEFAULT
   ))
  }
  val open = Intent(context, com.openjarvis.ui.MainActivity::class.java)
   .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
  val pending = android.app.PendingIntent.getActivity(
   context, update.code.toInt(), open,
   android.app.PendingIntent.FLAG_UPDATE_CURRENT or android.app.PendingIntent.FLAG_IMMUTABLE
  )
  val notification = androidx.core.app.NotificationCompat.Builder(context, "jarvis_updates")
   .setSmallIcon(android.R.drawable.stat_sys_download_done)
   .setContentTitle("Обновление Jarvis скачано")
   .setContentText("Версия " + update.tag + " готова к установке")
   .setContentIntent(pending)
   .setAutoCancel(true)
   .build()
  manager.notify(8100, notification)
 }

 fun install(activity: Activity, update: Update) {
  try {
   if (Build.VERSION.SDK_INT >= 26 && !activity.packageManager.canRequestPackageInstalls()) {
    Toast.makeText(activity, "Разрешите установку обновлений Jarvis", Toast.LENGTH_LONG).show()
    activity.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + activity.packageName)))
    return
   }
   val uri = FileProvider.getUriForFile(activity, activity.packageName + ".fileprovider", update.apk)
   val intent = Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
       .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
   activity.startActivity(intent)
  } catch (e: Exception) {
   Toast.makeText(activity, "Ошибка установки: " + (e.message ?: "неизвестно"), Toast.LENGTH_LONG).show()
  }
 }
}
 
class JarvisUpdateWorker(appContext: Context, params: WorkerParameters) : CoroutineWorker(appContext, params) {
 override suspend fun doWork(): Result {
  val update = AppUpdateManager.checkAndDownload(applicationContext)
  if (update != null) AppUpdateManager.notifyUpdate(applicationContext, update)
  return Result.success()
 }
}
''')

p = root / "app/src/main/java/com/openjarvis/ui/MainActivity.kt"
s = p.read_text()
permission_request = """        if (android.os.Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 8101)
        }
"""
if "POST_NOTIFICATIONS), 8101" not in s:
    marker = "super.onCreate(savedInstanceState)"
    at = s.find(marker)
    if at < 0: raise SystemExit("MainActivity onCreate anchor missing")
    end = s.find("\n", at)
    if end < 0: raise SystemExit("MainActivity onCreate line ending missing")
    s = s[:end + 1] + permission_request + s[end + 1:]
if "import com.openjarvis.AppUpdateManager" not in s:
    s = s.replace("package com.openjarvis.ui\n", "package com.openjarvis.ui\n\nimport com.openjarvis.AppUpdateManager\nimport com.openjarvis.JarvisUpdateWorker\nimport androidx.work.Constraints\nimport androidx.work.ExistingPeriodicWorkPolicy\nimport androidx.work.NetworkType\nimport androidx.work.PeriodicWorkRequestBuilder\nimport androidx.work.WorkManager\nimport java.util.concurrent.TimeUnit\n", 1)
old = """        setContent {
            OpenJarvisTheme {
                val context = LocalContext.current"""
new = """        setContent {
            var pendingUpdate by remember { mutableStateOf<AppUpdateManager.Update?>(null) }
            LaunchedEffect(Unit) {
                val updateConstraints = Constraints.Builder()
                    .setRequiredNetworkType(NetworkType.CONNECTED)
                    .build()
                val updateRequest = PeriodicWorkRequestBuilder<JarvisUpdateWorker>(15, TimeUnit.MINUTES)
                    .setConstraints(updateConstraints)
                    .build()
                WorkManager.getInstance(this@MainActivity).enqueueUniquePeriodicWork(
                    "jarvis-background-update-check",
                    ExistingPeriodicWorkPolicy.KEEP,
                    updateRequest
                )
                var promptedCode = 0L
                while (true) {
                    val found = AppUpdateManager.checkAndDownload(this@MainActivity)
                    if (found != null && found.code != promptedCode) {
                        pendingUpdate = found
                        promptedCode = found.code
                    }
                    kotlinx.coroutines.delay(120000L)
                }
            }
            OpenJarvisTheme {
                pendingUpdate?.let { update ->
                    androidx.compose.material3.AlertDialog(
                        onDismissRequest = { pendingUpdate = null },
                        title = { androidx.compose.material3.Text("Обновление Jarvis скачано") },
                        text = { androidx.compose.material3.Text("Версия " + update.tag + " загружена. Установить поверх текущей версии? Данные сохранятся при совпадающей подписи.") },
                        confirmButton = {
                            androidx.compose.material3.TextButton(onClick = {
                                pendingUpdate = null
                                AppUpdateManager.install(this@MainActivity, update)
                            }) { androidx.compose.material3.Text("Установить") }
                        },
                        dismissButton = {
                            androidx.compose.material3.TextButton(onClick = { pendingUpdate = null }) {
                                androidx.compose.material3.Text("Позже")
                            }
                        }
                    )
                }
                val context = LocalContext.current"""
if s.count(old) != 1: raise SystemExit("MainActivity updater insertion anchor mismatch")
p.write_text(s.replace(old, new, 1))
print("AUTOMATIC_BACKGROUND_UPDATE_DOWNLOAD_PATCH_APPLIED")
