package com.haitham.traderintelligence.ui.components

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.BuildConfig
import com.haitham.traderintelligence.data.prefs.SettingsStore
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import kotlinx.coroutines.launch

@Composable
fun AboutUpdateCard(settings:SettingsStore) {
    var result by remember { mutableStateOf<Result<AppVersion>?>(null) }
    var checking by remember { mutableStateOf(false) }
    var install by remember { mutableStateOf<AppVersion?>(null) }
    val scope=rememberCoroutineScope()
    AboutUpdateContent(result,checking,{
        scope.launch {
            checking=true
            result=runCatching {
                val p=settings.current()
                val base=requireNotNull(ApiFactory.normalizeBaseUrl(p.serverUrl))
                ApiFactory.create(base,p.apiKey).appVersion().also { require(it.version_code>0 && it.version_name.isNotBlank()) }
            }
            checking=false
        }
    },{ install=result?.getOrNull() })
    UpdatePrompt(settings,install,autoCheck=false)
}

@Composable
fun AboutUpdateContent(result:Result<AppVersion>?, checking:Boolean, check:()->Unit, update:()->Unit) {
    val context=androidx.compose.ui.platform.LocalContext.current
    var contactError by remember { mutableStateOf(false) }
    val tc=LocalTrade.current
    TCard(Modifier.fillMaxWidth()) {
        Text(tr("حول التطبيق والتحديثات", "About and updates"),style=MaterialTheme.typography.titleLarge)
        Spacer(Modifier.height(8.dp))
        Text("HAITHAM FX · SIGNALS PRO",color=tc.gold)
        Text(tr("الإصدار المثبت: ", "Installed version: ")+"\u200E"+BuildConfig.VERSION_NAME+" ("+BuildConfig.VERSION_CODE+")")
        val remote=result?.getOrNull()
        when {
            checking -> Text(tr("جارٍ التحقق من التحديث...", "Checking for updates..."),color=tc.muted)
            result?.isFailure==true -> Text(tr("تعذر التحقق. الإصدار الأحدث غير مؤكد، أعد المحاولة.", "Could not check. Latest version is unconfirmed, retry."),color=tc.warn)
            remote!=null -> {
                Text(tr("الإصدار المنشور: ", "Published version: ")+"\u200E"+remote.version_name+" ("+remote.version_code+")")
                Text(if(remote.version_code>BuildConfig.VERSION_CODE) tr("تحديث جديد متاح", "New update available")
                    else if(remote.version_code==BuildConfig.VERSION_CODE) tr("أنت على أحدث إصدار منشور", "You have the latest published version")
                    else tr("نسختك أحدث من الإصدار المنشور", "Your build is newer than the published version"),color=tc.info)
                if(remote.version_code>BuildConfig.VERSION_CODE) Button(onClick=update) {Text(tr("تنزيل وتثبيت التحديث", "Download and install update"))}
            }
        }
        OutlinedButton(enabled=!checking,onClick=check) { Text(tr("التحقق من التحديثات", "Check for updates")) }
        Text(tr("التنزيل يتحقق من الملف والتوقيع، والتثبيت بموافقة Android.", "Download verifies the file and signature. Android asks before installing."),style=MaterialTheme.typography.labelSmall,color=tc.muted)
        HorizontalDivider(Modifier.padding(vertical=12.dp),color=tc.border)
        Text("برمجة وتصميم: هيثم العريفي",style=MaterialTheme.typography.titleMedium)
        Text("\u200E775130005",style=MaterialTheme.typography.titleLarge,color=tc.gold)
        OutlinedButton(onClick={
            contactError=runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW,
                android.net.Uri.parse("whatsapp://send?phone=967775130005"))) }.isFailure
        }) { Text(tr("التواصل عبر WhatsApp", "Contact via WhatsApp")) }
        if(contactError) Text(tr("تعذر فتح WhatsApp، تأكد من تثبيته أو استخدم الرقم أعلاه.", "Could not open WhatsApp. Check it is installed or use the number above."),style=MaterialTheme.typography.bodySmall,color=tc.warn)
    }
}
