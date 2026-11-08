package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.prefs.LocalPrefs
import com.haitham.traderintelligence.data.prefs.SettingsStore
import com.haitham.traderintelligence.data.remote.Health
import com.haitham.traderintelligence.domain.Load
import com.haitham.traderintelligence.domain.TraderRepository
import com.haitham.traderintelligence.ui.appViewModel
import com.haitham.traderintelligence.ui.components.*
import com.haitham.traderintelligence.ui.i18n.Labels
import com.haitham.traderintelligence.ui.i18n.LocalArabic
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.json.*

class SettingsVm(private val repo: TraderRepository, val store: SettingsStore) : ViewModel() {
    val server = MutableStateFlow<Load<JsonObject>>(Load.Loading)
    val health = MutableStateFlow<Result<Health>?>(null)
    val saved = MutableStateFlow<String?>(null)

    init { loadServer() }

    fun loadServer() = viewModelScope.launch { server.value = repo.serverSettings() }

    fun connect(url: String, key: String) = viewModelScope.launch {
        store.setServer(url.trim(), key.trim())
        health.value = repo.health()
        // health is public; verify the key against a protected endpoint too
        val s = repo.serverSettings()
        server.value = s
        if (s is Load.Failed) health.value = Result.failure(RuntimeException(s.message))
    }

    fun patch(section: String, values: Map<String, JsonElement>) = viewModelScope.launch {
        repo.patchSettings(buildJsonObject { put(section, JsonObject(values)) })
            .fold({ server.value = Load.Ready(it, System.currentTimeMillis(), false); saved.value = "OK" },
                  { saved.value = it.message })
    }
}

@Composable
fun SettingsScreen(onOpenAssets: () -> Unit) {
    val vm = appViewModel { SettingsVm(it.repository, it.settings) }
    val prefs by vm.store.prefs.collectAsState(initial = LocalPrefs())
    val server by vm.server.collectAsState()
    val health by vm.health.collectAsState()
    val saved by vm.saved.collectAsState()
    val scope = rememberCoroutineScope()
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    var url by remember(prefs.serverUrl) { mutableStateOf(prefs.serverUrl) }
    var key by remember(prefs.apiKey) { mutableStateOf(prefs.apiKey) }

    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp)) {
        Text(tr("الإعدادات", "Settings"), style = MaterialTheme.typography.titleLarge)

        SectionTitle(tr("الاتصال بالخادم (اللابتوب)", "Server connection (your laptop)"))
        TCard(Modifier.fillMaxWidth()) {
            OutlinedTextField(url, { url = it }, label = { Text(tr("عنوان الخادم مثل 192.168.1.10:8000", "Server, e.g. 192.168.1.10:8000")) },
                singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), modifier = Modifier.fillMaxWidth())
            OutlinedTextField(key, { key = it }, label = { Text(tr("مفتاح التطبيق APP_API_TOKEN", "App key (APP_API_TOKEN)")) },
                singleLine = true, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(8.dp))
            Button(onClick = { vm.connect(url, key) }, modifier = Modifier.fillMaxWidth()) { Text(tr("حفظ واختبار الاتصال", "Save & test")) }
            health?.let { h ->
                Spacer(Modifier.height(8.dp))
                h.fold({ hh ->
                    Banner(tr("متصل ✓ — المزودون: ", "Connected ✓ — providers: ") +
                           hh.configured_providers.joinToString().ifEmpty { tr("لا يوجد مزود مُعدّ!", "none configured!") },
                           if (hh.configured_providers.isEmpty()) tc.warn else tc.buy)
                    hh.providers.forEach { p ->
                        Text("${p.provider}: " + (if (p.ok == 1) "OK" else (p.last_error ?: "error")),
                             color = if (p.ok == 1) tc.buy else tc.sell, style = MaterialTheme.typography.labelSmall)
                    }
                }, { Banner(Labels.error(it.message ?: "", ar), tc.sell) })
            }
        }

        SectionTitle(tr("المظهر واللغة", "Appearance & language"))
        TCard(Modifier.fillMaxWidth()) {
            FilterRow {
                FilterRowItem("العربية", prefs.language == "ar") { scope.launch { vm.store.setLanguage("ar") } }
                FilterRowItem("English", prefs.language == "en") { scope.launch { vm.store.setLanguage("en") } }
            }
            FilterRow {
                FilterRowItem(tr("داكن", "Dark"), prefs.theme == "dark") { scope.launch { vm.store.setTheme("dark") } }
                FilterRowItem(tr("فاتح", "Light"), prefs.theme == "light") { scope.launch { vm.store.setTheme("light") } }
                FilterRowItem(tr("حسب النظام", "System"), prefs.theme == "system") { scope.launch { vm.store.setTheme("system") } }
            }
            Text(tr("مصدر أسعار الشارت", "Chart price feed"), modifier = Modifier.padding(top = 8.dp))
            FilterRow {
                FilterRowItem("OANDA", prefs.chartSource == "tv_oanda") { scope.launch { vm.store.setChartSource("tv_oanda") } }
                FilterRowItem("FOREX.com", prefs.chartSource == "tv_forexcom") { scope.launch { vm.store.setChartSource("tv_forexcom") } }
            }
            Text(tr("OANDA يطابق أسعار التحليل. FOREX.com قد يختلف بفارق بسيط.", "OANDA matches the analysis prices; FOREX.com may differ slightly."),
                 color = tc.muted, style = MaterialTheme.typography.labelSmall)
        }

        SectionTitle(tr("الأصول", "Assets"))
        OutlinedButton(onClick = onOpenAssets, modifier = Modifier.fillMaxWidth()) { Text(tr("إدارة قائمة الأصول", "Manage watch-list")) }

        SectionTitle(tr("إعدادات الخادم", "Server settings"))
        saved?.let { Banner(if (it == "OK") tr("تم الحفظ", "Saved") else Labels.error(it, ar), if (it == "OK") tc.buy else tc.sell); Spacer(Modifier.height(6.dp)) }
        LoadView(server, onRetry = { vm.loadServer() }) { s -> ServerSettings(s, vm, prefs, scope) }
        Spacer(Modifier.height(32.dp))
    }
}

@Composable
private fun ServerSettings(s: JsonObject, vm: SettingsVm, prefs: LocalPrefs, scope: kotlinx.coroutines.CoroutineScope) {
    val risk = s["risk"]?.jsonObject ?: JsonObject(emptyMap())
    val scan = s["scan"]?.jsonObject ?: JsonObject(emptyMap())
    val news = s["news"]?.jsonObject ?: JsonObject(emptyMap())
    val report = s["report"]?.jsonObject ?: JsonObject(emptyMap())
    val notif = s["notifications"]?.jsonObject ?: JsonObject(emptyMap())
    val mgmt = s["management"]?.jsonObject ?: JsonObject(emptyMap())

    TCard(Modifier.fillMaxWidth()) {
        Text(tr("رأس المال والمخاطرة", "Capital & risk"))
        NumSetting(tr("رأس المال", "Capital"), risk, "capital") { vm.patch("risk", it) }
        NumSetting(tr("المخاطرة لكل صفقة $", "Risk per trade $"), risk, "risk_per_trade") { vm.patch("risk", it) }
        NumSetting(tr("أقصى صفقات يومية", "Max trades / day"), risk, "max_trades_per_day", int = true) { vm.patch("risk", it) }
        NumSetting(tr("أقصى خسارة يومية $", "Max daily loss $"), risk, "max_daily_loss") { vm.patch("risk", it) }
        NumSetting(tr("أقصى صفقات مفتوحة", "Max open trades"), risk, "max_open_trades", int = true) { vm.patch("risk", it) }
    }
    Spacer(Modifier.height(8.dp))
    TCard(Modifier.fillMaxWidth()) {
        Text(tr("الفحص والتوصيات", "Scanning & signals"))
        NumSetting(tr("الفحص كل (دقيقة)", "Scan every (min)"), scan, "interval_min", int = true) { vm.patch("scan", it) }
        NumSetting(tr("أدنى تقييم للإشعار", "Min score to notify"), scan, "min_score_notify") { vm.patch("scan", it) }
        NumSetting(tr("أدنى تقييم للتوصية", "Min score for a trade"), scan, "min_score_actionable") { vm.patch("scan", it) }
        NumSetting(tr("أدنى عائد/مخاطرة للهدف 2", "Min R:R at TP2"), scan, "min_rr_tp2") { vm.patch("scan", it) }
        NumSetting(tr("صلاحية التوصية (شموع)", "Signal expiry (bars)"), scan, "expiry_bars", int = true) { vm.patch("scan", it) }
        NumSetting(tr("منع قبل الخبر (دقيقة)", "Blackout before news (min)"), news, "blackout_before_min", int = true) { vm.patch("news", it) }
        NumSetting(tr("منع بعد الخبر (دقيقة)", "Blackout after news (min)"), news, "blackout_after_min", int = true) { vm.patch("news", it) }
    }
    Spacer(Modifier.height(8.dp))
    TCard(Modifier.fillMaxWidth()) {
        Text(tr("التقرير اليومي", "Daily report"))
        TextSetting(tr("الوقت (UTC بصيغة HH:MM)", "Time (UTC, HH:MM)"), report, "daily_time_utc") { vm.patch("report", it) }
        BoolSetting(tr("صياغة بالذكاء الاصطناعي إن توفر المفتاح", "AI wording when a key is set"), report, "use_ai") { vm.patch("report", it) }
        Text(tr("مثال: توقيت اليمن UTC+3 ← 08:00 صباحًا = 05:00", "Example: 08:00 in UTC+3 = 05:00 UTC"),
             color = LocalTrade.current.muted, style = MaterialTheme.typography.labelSmall)
    }
    Spacer(Modifier.height(8.dp))
    TCard(Modifier.fillMaxWidth()) {
        Text(tr("الإشعارات", "Notifications"))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(tr("تفعيل الإشعارات على هذا الجهاز", "Enable on this device"), Modifier.weight(1f))
            Switch(prefs.notificationsEnabled, { scope.launch { vm.store.setNotificationsEnabled(it) } })
        }
        listOf("new_signal" to ("فرصة جديدة" to "New idea"), "entry_zone" to ("الوصول لمنطقة الدخول" to "Entry zone"),
               "filled" to ("تفعيل الدخول" to "Filled"), "near_stop" to ("الاقتراب من الوقف" to "Near stop"),
               "targets" to ("الأهداف والوقف" to "Targets & stop"), "cancelled" to ("الإلغاء/الانتهاء" to "Cancel/expiry"),
               "news" to ("خبر مهم" to "Important news")).forEach { (k, n) ->
            BoolSetting(tr(n.first, n.second), notif, k) { vm.patch("notifications", it) }
        }
    }
    Spacer(Modifier.height(8.dp))
    TCard(Modifier.fillMaxWidth()) {
        Text(tr("إدارة الصفقة (لحساب النتائج)", "Trade management (for results)"))
        BoolSetting(tr("نقل الوقف للدخول بعد TP1", "Move stop to entry after TP1"), mgmt, "breakeven_after_tp1") { vm.patch("management", it) }
        Text(tr("نسب الإغلاق الجزئي: ", "Partial closes: ") + (mgmt["partials"]?.jsonArray?.joinToString { it.jsonPrimitive.content } ?: "—"),
             color = LocalTrade.current.muted, style = MaterialTheme.typography.labelSmall)
    }
}

@Composable
private fun NumSetting(label: String, obj: JsonObject, key: String, int: Boolean = false, onSave: (Map<String, JsonElement>) -> Unit) {
    val current = obj[key]?.jsonPrimitive?.content ?: ""
    var v by remember(current) { mutableStateOf(current) }
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 2.dp)) {
        OutlinedTextField(v, { v = it }, label = { Text(label) }, singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal), modifier = Modifier.weight(1f))
        if (v != current) TextButton(onClick = {
            val d = parseNumber(v) ?: return@TextButton
            onSave(mapOf(key to if (int) JsonPrimitive(d.toInt()) else JsonPrimitive(d)))
        }) { Text(tr("حفظ", "Save")) }
    }
}

@Composable
private fun TextSetting(label: String, obj: JsonObject, key: String, onSave: (Map<String, JsonElement>) -> Unit) {
    val current = obj[key]?.jsonPrimitive?.content ?: ""
    var v by remember(current) { mutableStateOf(current) }
    Row(verticalAlignment = Alignment.CenterVertically) {
        OutlinedTextField(v, { v = it }, label = { Text(label) }, singleLine = true, modifier = Modifier.weight(1f))
        if (v != current && Regex("^([01]\\d|2[0-3]):[0-5]\\d$").matches(v))
            TextButton(onClick = { onSave(mapOf(key to JsonPrimitive(v))) }) { Text(tr("حفظ", "Save")) }
    }
}

@Composable
private fun BoolSetting(label: String, obj: JsonObject, key: String, onSave: (Map<String, JsonElement>) -> Unit) {
    val current = obj[key]?.jsonPrimitive?.booleanOrNull ?: false
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Text(label, Modifier.weight(1f))
        Switch(current, { onSave(mapOf(key to JsonPrimitive(it))) })
    }
}
