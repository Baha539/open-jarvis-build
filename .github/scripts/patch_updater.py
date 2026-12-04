from pathlib import Path
import re
root = Path("source")
p = root / "app/build.gradle"
s = p.read_text()
s, n = re.subn(r'versionCode 1\s+versionName "1\.0\.0"', 'def jarvisVersionCode = (project.findProperty("JARVIS_VERSION_CODE") ?: "1").toString().toInteger()\n        versionCode jarvisVersionCode\n        versionName "1.0." + jarvisVersionCode', s, count=1)
if n != 1: raise SystemExit("Gradle version anchor mismatch")
if "signingConfigs {" not in s:
 s=s.replace("    buildTypes {", """    signingConfigs {
        release {
            storeFile file(System.getenv("JARVIS_KEYSTORE_PATH") ?: "missing-release-key.jks")
            storePassword System.getenv("JARVIS_KEYSTORE_PASSWORD") ?: ""
            keyAlias System.getenv("JARVIS_KEY_ALIAS") ?: ""
            keyPassword System.getenv("JARVIS_KEY_PASSWORD") ?: ""
        }
    }
    buildTypes {""", 1)
s=s.replace("        release {\n            minifyEnabled true", "        release {\n            signingConfig signingConfigs.release\n            minifyEnabled true", 1)
p.write_text(s)
p = root / "app/src/main/AndroidManifest.xml"
s = p.read_text()
if "REQUEST_INSTALL_PACKAGES" not in s:
 s = s.replace('    <uses-permission android:name="android.permission.INTERNET" />', '    <uses-permission android:name="android.permission.INTERNET" />\n    <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />')
provider = '''
        <provider android:name="androidx.core.content.FileProvider"
            android:authorities="com.openjarvis.fileprovider" android:exported="false"
            android:grantUriPermissions="true">
            <meta-data android:name="android.support.FILE_PROVIDER_PATHS"
                android:resource="@xml/jarvis_update_paths" />
        </provider>
'''
if "com.openjarvis.fileprovider" not in s: s = s.replace("    </application>", provider + "    </application>")
p.write_text(s)
xml = root / "app/src/main/res/xml/jarvis_update_paths.xml"
xml.parent.mkdir(parents=True, exist_ok=True)
xml.write_text('''<?xml version="1.0" encoding="utf-8"?>
<paths xmlns:android="http://schemas.android.com/apk/res/android"><cache-path name="updates" path="updates/" /></paths>
''')
p = root / "app/src/main/java/com/openjarvis/AppUpdateManager.kt"
p.write_text(r'''package com.openjarvis
import android.app.Activity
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
object AppUpdateManager {
 private const val API = "https://api.github.com/repos/Baha539/open-jarvis-build/releases/latest"
 data class Update(val code: Long, val tag: String, val url: String)
 suspend fun check(activity: Activity): Update? = withContext(Dispatchers.IO) {
  var c: HttpURLConnection? = null
  try {
   c = URL(API).openConnection() as HttpURLConnection
   c.connectTimeout=8000; c.readTimeout=10000
   c.setRequestProperty("Accept","application/vnd.github+json")
   c.setRequestProperty("User-Agent","Jarvis-Android")
   if(c.responseCode!=200) return@withContext null
   val j=JSONObject(c.inputStream.bufferedReader().use{it.readText()})
   val tag=j.optString("tag_name")
   val code=tag.removePrefix("v").toLongOrNull() ?: return@withContext null
   val assets=j.optJSONArray("assets") ?: return@withContext null
   var url:String?=null
   for(i in 0 until assets.length()) { val a=assets.getJSONObject(i); if(a.optString("name")=="open-jarvis.apk") url=a.optString("browser_download_url") }
   val pi=activity.packageManager.getPackageInfo(activity.packageName,0)
   val installed=if(Build.VERSION.SDK_INT>=28) pi.longVersionCode else pi.versionCode.toLong()
   if(code>installed && !url.isNullOrBlank()) Update(code,tag,url) else null
  } catch(_:Exception){null} finally{c?.disconnect()}
 }
 suspend fun install(activity:Activity, update:Update) {
  try {
   val apk=withContext(Dispatchers.IO) {
    val dir=File(activity.cacheDir,"updates").apply{mkdirs()}
    val file=File(dir,"jarvis.apk")
    val c=URL(update.url).openConnection() as HttpURLConnection
    try { c.connectTimeout=15000;c.readTimeout=30000;require(c.responseCode==200){"Сервер не отдал APK"};c.inputStream.use{input->file.outputStream().use{input.copyTo(it)}} } finally{c.disconnect()}
    require(file.length()>1024*1024){"APK повреждён"}
    val pi=activity.packageManager.getPackageArchiveInfo(file.absolutePath,0) ?: error("Файл не является APK")
    require(pi.packageName==activity.packageName){"Это не Jarvis APK"}
    val v=if(Build.VERSION.SDK_INT>=28) pi.longVersionCode else pi.versionCode.toLong()
    require(v==update.code){"Номер версии APK не совпадает с релизом"}
    file
   }
   if(Build.VERSION.SDK_INT>=26 && !activity.packageManager.canRequestPackageInstalls()){
    Toast.makeText(activity,"Разрешите установку APK для Jarvis, затем нажмите обновление ещё раз",Toast.LENGTH_LONG).show()
    activity.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+activity.packageName)));return
   }
   val uri=FileProvider.getUriForFile(activity,activity.packageName+".fileprovider",apk)
   activity.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
  } catch(e:Exception){Toast.makeText(activity,"Ошибка обновления: "+(e.message?:"неизвестно"),Toast.LENGTH_LONG).show()}
 }
}
''')
p = root / "app/src/main/java/com/openjarvis/ui/MainActivity.kt"
s = p.read_text()
if "import com.openjarvis.AppUpdateManager" not in s:
 s=s.replace("package com.openjarvis.ui\n","package com.openjarvis.ui\nimport com.openjarvis.AppUpdateManager\nimport androidx.compose.material3.AlertDialog\nimport androidx.compose.material3.Text\nimport androidx.compose.material3.TextButton\nimport androidx.lifecycle.lifecycleScope\nimport kotlinx.coroutines.launch\n",1)
old='''        setContent {
            OpenJarvisTheme {'''
new='''        setContent {
            var update by remember { mutableStateOf<AppUpdateManager.Update?>(null) }
            LaunchedEffect(Unit) { update = AppUpdateManager.check(this@MainActivity) }
            OpenJarvisTheme {
                update?.let { found ->
                    AlertDialog(
                        onDismissRequest = { update = null },
                        title = { Text("Доступно обновление Jarvis") },
                        text = { Text("Версия " + found.tag + ". Android сохранит данные при совместимой подписи.") },
                        confirmButton = { TextButton(onClick = { update = null; lifecycleScope.launch { AppUpdateManager.install(this@MainActivity, found) } }) { Text("Скачать и установить") } },
                        dismissButton = { TextButton(onClick = { update = null }) { Text("Позже") } }
                    )
                }'''
if s.count(old)!=1: raise SystemExit("MainActivity updater UI anchor mismatch")
p.write_text(s.replace(old,new,1))
print("IN_APP_UPDATER_PATCH_APPLIED")
