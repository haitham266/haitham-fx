package com.haitham.traderintelligence.ui.components

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.ui.i18n.LocalArabic
import kotlinx.coroutines.launch

@Composable
fun PasswordResetDialog(serverUrl: String, initialEmail: String, onDismiss: () -> Unit) {
    val ar = LocalArabic.current
    fun text(a: String, e: String) = if (ar) a else e
    var email by remember { mutableStateOf(initialEmail) }
    var code by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf("") }
    var sent by remember { mutableStateOf(false) }
    var done by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    AlertDialog(onDismissRequest = { if (!busy) onDismiss() },
        title = { Text(text("استعادة كلمة المرور", "Reset password")) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                if (done) Text(text("تم تغيير كلمة المرور. سجل الدخول بالكلمة الجديدة.", "Password changed. Sign in with your new password."))
                else {
                    Text(if (sent) text("إذا كان البريد مسجلاً فسيصلك رمز من 8 أرقام. ينتهي خلال 15 دقيقة. تحقق من الرسائل غير المرغوب فيها أيضاً.", "If the email is registered, an 8-digit code will arrive. It expires in 15 minutes. Check spam too.") else text("أدخل بريد حسابك وسنرسل رمز الاستعادة.", "Enter your account email to request a reset code."))
                    OutlinedTextField(email, { if (!sent) email = it.trim() }, enabled = !sent && !busy, label = { Text(text("البريد الإلكتروني", "Email")) }, singleLine = true)
                    if (sent) {
                        OutlinedTextField(code, { code = it.filter(Char::isDigit).take(8) }, label = { Text(text("رمز الاستعادة", "Reset code")) }, singleLine = true)
                        OutlinedTextField(password, { password = it }, label = { Text(text("كلمة المرور الجديدة", "New password")) }, visualTransformation = PasswordVisualTransformation(), singleLine = true)
                        OutlinedTextField(confirm, { confirm = it }, label = { Text(text("تأكيد كلمة المرور", "Confirm password")) }, visualTransformation = PasswordVisualTransformation(), singleLine = true)
                    }
                    error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                }
            }
        },
        confirmButton = {
            TextButton(enabled = !busy && (done || (if (sent) code.length == 8 && password.length >= 8 && confirm == password else email.contains("@"))), onClick = {
                if (done) { onDismiss(); return@TextButton }
                scope.launch {
                    busy = true; error = null
                    try {
                        val base = requireNotNull(ApiFactory.normalizeBaseUrl(serverUrl))
                        require(base.startsWith("https://"))
                        val api = ApiFactory.create(base, "")
                        if (!sent) { api.forgotPassword(ResetEmail(email)); sent = true }
                        else { api.resetPassword(ResetPassword(email, code, password)); password = ""; confirm = ""; code = ""; done = true }
                    } catch (e: Exception) {
                        error = if (sent) text("الرمز غير صالح أو انتهت صلاحيته، أو تعذر الاتصال. حاول مجدداً.", "Code invalid or expired, or connection failed. Try again.") else text("تعذر الاتصال. أعد المحاولة بعد قليل.", "Cannot connect. Try again shortly.")
                    } finally { busy = false }
                }
            }) { Text(if (busy) text("انتظر...", "Please wait...") else if (done) text("تم", "Done") else if (sent) text("حفظ كلمة المرور", "Save password") else text("إرسال الرمز", "Send code")) }
        },
        dismissButton = { if (!busy && !done) TextButton(onClick = onDismiss) { Text(text("إلغاء", "Cancel")) } })
}
