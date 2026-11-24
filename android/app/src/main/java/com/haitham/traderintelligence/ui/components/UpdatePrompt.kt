package com.haitham.traderintelligence.ui.components

import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.FileProvider
import com.haitham.traderintelligence.BuildConfig
import com.haitham.traderintelligence.data.prefs.SettingsStore
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.ui.i18n.tr
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.security.MessageDigest

@Composable
fun UpdatePrompt(settings: SettingsStore, requestedVersion: AppVersion? = null, autoCheck: Boolean = true) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val ar = com.haitham.traderintelligence.ui.i18n.LocalArabic.current
    fun text(arabic: String, english: String) = if (ar) arabic else english
    var version by remember { mutableStateOf<AppVersion?>(null) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var ready by remember { mutableStateOf<File?>(null) }
    var dismissed by remember { mutableStateOf(false) }
    val owner = androidx.lifecycle.compose.LocalLifecycleOwner.current
    if(autoCheck) DisposableEffect(owner) {
        val observer = androidx.lifecycle.LifecycleEventObserver { _, event ->
            if (event == androidx.lifecycle.Lifecycle.Event.ON_RESUME) scope.launch {
                runCatching {
                    val p = settings.current()
                    val base = ApiFactory.normalizeBaseUrl(p.serverUrl) ?: return@runCatching
                    val info = ApiFactory.create(base, p.apiKey).appVersion()
                    if (info.version_code > BuildConfig.VERSION_CODE) version = info
                }
            }
        }
        owner.lifecycle.addObserver(observer)
        onDispose { owner.lifecycle.removeObserver(observer) }
    }
    LaunchedEffect(requestedVersion) { if(requestedVersion!=null) { version=requestedVersion; dismissed=false; ready=null; error=null } }
    val info = version ?: return
    val required = info.min_supported_code > BuildConfig.VERSION_CODE
    if (dismissed && !required) return
    AlertDialog(onDismissRequest = { if (!required && !busy) dismissed = true },
        title = { Text(text("تحديث جديد", "New update")) },
        text = { Text(error ?: if (busy) text("جاري التنزيل والتحقق...", "Downloading and verifying...") else text("الإصدار ${info.version_name}. سيطلب Android موافقتك على التثبيت. قد تحتاج السماح بالتثبيت من هذا التطبيق مرة واحدة.", "Version ${info.version_name}. Android will ask you to confirm installation. You may need to allow installs from this app once.")) },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                scope.launch {
                    busy = true; error = null
                    try {
                        val file = ready ?: withContext(Dispatchers.IO) { downloadUpdate(context.cacheDir, info, context) }.also { ready = it }
                        if (!context.packageManager.canRequestPackageInstalls()) {
                            context.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + context.packageName)))
                        } else {
                            val uri = FileProvider.getUriForFile(context, context.packageName + ".updates", file)
                            context.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
                                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
                        }
                    } catch (e: Exception) { error = text("لم يكتمل التحديث. تحقق من الاتصال وصلاحية ملف الإصدار ثم أعد المحاولة.", "Update failed. Check connectivity and the release file, then retry.") }
                    finally { busy = false }
                }
            }) { Text(if (ready != null) text("تثبيت التحديث", "Install update") else text("تنزيل وتحديث", "Download update")) }
        },
        dismissButton = { if (!required) TextButton(enabled = !busy, onClick = { dismissed = true }) { Text(text("لاحقاً", "Later")) } })
}

private fun downloadUpdate(cache: File, info: AppVersion, context: android.content.Context): File {
    require(info.apk_url.startsWith("https://") && Regex("[a-fA-F0-9]{64}").matches(info.sha256))
    val dir = File(cache, "updates").apply { mkdirs() }
    val file = File(dir, "update.apk")
    try {
        val client = OkHttpClient.Builder().followSslRedirects(true).build()
        client.newCall(Request.Builder().url(info.apk_url).build()).execute().use { response ->
            require(response.isSuccessful && response.request.url.isHttps)
            val body = requireNotNull(response.body)
            require(body.contentLength() <= 150L * 1024 * 1024)
            body.byteStream().use { input -> file.outputStream().use { output ->
                val buffer = ByteArray(8192); var total = 0L
                while (true) { val n = input.read(buffer); if (n < 0) break; total += n; require(total <= 150L * 1024 * 1024); output.write(buffer, 0, n) }
            } }
        }
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input -> val buffer = ByteArray(8192); while (true) { val n = input.read(buffer); if (n < 0) break; digest.update(buffer, 0, n) } }
        require(digest.digest().joinToString("") { "%02x".format(it) }.equals(info.sha256, true))
        @Suppress("DEPRECATION")
        val archive = requireNotNull(context.packageManager.getPackageArchiveInfo(file.path, android.content.pm.PackageManager.GET_SIGNATURES))
        @Suppress("DEPRECATION")
        val installed = context.packageManager.getPackageInfo(context.packageName, android.content.pm.PackageManager.GET_SIGNATURES)
        require(archive.packageName == context.packageName)
        @Suppress("DEPRECATION")
        require((if (android.os.Build.VERSION.SDK_INT >= 28) archive.longVersionCode else @Suppress("DEPRECATION") archive.versionCode.toLong()) == info.version_code.toLong() && archive.signatures?.firstOrNull() == installed.signatures?.firstOrNull())
        return file
    } catch (e: Exception) { file.delete(); throw e }
}
