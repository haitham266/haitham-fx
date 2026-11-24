package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.data.prefs.SettingsStore
import com.haitham.traderintelligence.ui.components.*
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import androidx.compose.ui.platform.LocalContext

@Composable
fun LoginScreen(settings: SettingsStore) {
    val context = LocalContext.current
    val prefs by settings.prefs.collectAsState(initial = null)
    var url by remember { mutableStateOf("https://trader-intelligence.onrender.com/") }
    var advanced by remember { mutableStateOf(false) }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var register by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val ar = com.haitham.traderintelligence.ui.i18n.LocalArabic.current
    fun text(arabic: String, english: String) = if (ar) arabic else english
    LaunchedEffect(prefs?.serverUrl) { url = prefs?.serverUrl ?: "https://trader-intelligence.onrender.com/" }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Spacer(Modifier.height(32.dp))
        Pill("TI", MaterialTheme.colorScheme.primary, true)
        Text("TRADER\nINTELLIGENCE", style = MaterialTheme.typography.headlineLarge)
        Text(if (register) text("إنشاء حساب", "Create an account") else text("مرحباً بعودتك", "Welcome back"), style = MaterialTheme.typography.titleLarge)
        Text(text("توصياتك وطرقك في مكان واحد", "Your methods and signals in one place"), color = LocalTrade.current.muted)
        if (advanced) OutlinedTextField(url, { url = it.trim() }, label = { Text(text("رابط الخادم", "Server URL")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(email, { email = it.trim() }, label = { Text(text("البريد الإلكتروني", "Email")) }, singleLine = true, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(password, { password = it }, label = { Text(text("كلمة السر", "Password")) }, visualTransformation = PasswordVisualTransformation(), singleLine = true, modifier = Modifier.fillMaxWidth())
        message?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        Button(onClick = {
            scope.launch {
                val base = ApiFactory.normalizeBaseUrl(url)
                if (base == null || (!base.startsWith("https://") && !base.startsWith("http://10.0.2.2") && !base.startsWith("http://localhost"))) {
                    message = text("استخدم رابط HTTPS لحماية حسابك", "Use an HTTPS server URL to protect your account")
                    return@launch
                }
                busy = true; message = null
                try {
                    val api = ApiFactory.create(base, "")
                    val response = if (register) api.register(AuthRequest(email, password)) else api.login(AuthRequest(email, password))
                    withContext(kotlinx.coroutines.Dispatchers.IO) { (context.applicationContext as com.haitham.traderintelligence.TraderApp).container.database.clearAllTables() }
                    settings.setSession(base, response.access_token, response.user.email)
                    password = ""
                } catch (e: Exception) {
                    message = when ((e as? retrofit2.HttpException)?.code()) {
                        401 -> text("البريد أو كلمة السر غير صحيحة", "Incorrect email or password")
                        409 -> text("البريد مسجل بالفعل", "Email already registered")
                        400, 422 -> text("تحقق من البريد وكلمة السر (8 أحرف على الأقل)", "Check email and password (at least 8 characters)")
                        else -> text("تعذر الاتصال بالخادم. تحقق من الرابط والإنترنت", "Cannot connect. Check the server URL and internet")
                    }
                } finally { busy = false }
            }
        }, enabled = !busy && email.isNotBlank() && password.length >= 8, modifier = Modifier.fillMaxWidth().height(52.dp)) {
            if (busy) CircularProgressIndicator(Modifier.size(22.dp)) else Text(if (register) text("إنشاء حساب", "Create account") else text("تسجيل الدخول", "Sign in"))
        }
        TextButton(onClick = { register = !register; message = null }, modifier = Modifier.fillMaxWidth()) {
            Text(if (register) text("عندي حساب بالفعل", "I already have an account") else text("ليس لديك حساب؟ إنشاء حساب", "No account? Sign up"))
        }
        TextButton(onClick = { advanced = !advanced }) { Text(text("إعدادات متقدمة", "Advanced settings")) }
        Text(text("لا تُرسل كلمة السر عبر المحادثة.", "Never send your password in chat."), color = LocalTrade.current.muted, style = MaterialTheme.typography.bodySmall)
    }
}
