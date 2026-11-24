package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.StarBorder
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.Asset
import com.haitham.traderintelligence.data.remote.AssetList
import com.haitham.traderintelligence.domain.Load
import com.haitham.traderintelligence.domain.TraderRepository
import com.haitham.traderintelligence.ui.Fmt
import com.haitham.traderintelligence.ui.appViewModel
import com.haitham.traderintelligence.ui.components.*
import com.haitham.traderintelligence.ui.i18n.Labels
import com.haitham.traderintelligence.ui.i18n.LocalArabic
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.json.*

class AssetsVm(private val repo: TraderRepository) : ViewModel() {
    val state = MutableStateFlow<Load<AssetList>>(Load.Loading)
    val error = MutableStateFlow<String?>(null)
    init { load() }
    fun load() = viewModelScope.launch { state.value = repo.assets() }
    fun save(patch: JsonObject) = viewModelScope.launch {
        repo.saveAsset(patch).fold({ error.value = null; load() }, { error.value = it.message })
    }
    fun delete(symbol: String) = viewModelScope.launch {
        repo.deleteAsset(symbol).fold({ load() }, { error.value = it.message })
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AssetsScreen(onBack: () -> Unit) {
    val vm = appViewModel { AssetsVm(it.repository) }
    val state by vm.state.collectAsState()
    val err by vm.error.collectAsState()
    var editing by remember { mutableStateOf<Asset?>(null) }
    var adding by remember { mutableStateOf(false) }
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    Scaffold(
        topBar = { TopAppBar(title = { Text(tr("إدارة الأصول", "Watch-list")) },
            navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } }) },
        floatingActionButton = { FloatingActionButton(onClick = { adding = true }) { Icon(Icons.Default.Add, null) } },
    ) { pad ->
        LazyColumn(Modifier.padding(pad), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            item { err?.let { Banner(Labels.error(it, ar), tc.sell) } }
            item { LoadView(state, onRetry = { vm.load() }) { } }
            val ready = (state as? Load.Ready)?.data
            items(ready?.assets.orEmpty().filter { visibleAppAsset(it.symbol) }, key = { it.symbol }) { a ->
                TCard(Modifier.fillMaxWidth(), accent = if (a.enabled) MaterialTheme.colorScheme.primary else null) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = { vm.save(buildJsonObject { put("symbol", a.symbol); put("favorite", !a.favorite) }) }) {
                            Icon(if (a.favorite) Icons.Default.Star else Icons.Default.StarBorder, null, tint = tc.gold)
                        }
                        Column(Modifier.weight(1f)) {
                            Text(a.symbol, fontWeight = FontWeight.Bold)
                            Text(a.data_sources.joinToString().ifEmpty { tr("لا يوجد مزود بيانات!", "No data source!") },
                                 color = if (a.data_sources.isEmpty()) tc.sell else tc.muted, style = MaterialTheme.typography.labelSmall)
                        }
                        Switch(a.enabled, { vm.save(buildJsonObject { put("symbol", a.symbol); put("enabled", it) }) })
                        IconButton(onClick = { editing = a }) { Icon(Icons.Default.Edit, null) }
                    }
                    Text(tr("الأطر: ", "TFs: ") + a.timeframes.joinToString(" ") + tr(" · الصفقات على: ", " · trades on: ") +
                         a.setup_timeframes.joinToString(" "), style = MaterialTheme.typography.labelSmall, color = tc.muted)
                    if (!a.spec_verified) Text(tr("⚠ مواصفات العقد لم تُؤكد", "⚠ contract spec not verified"),
                                               color = tc.warn, style = MaterialTheme.typography.labelSmall)
                }
            }
        }
    }
    val all = (state as? Load.Ready)?.data?.all_timeframes.orEmpty()
    editing?.let { a -> AssetDialog(a, all, isNew = false, onDismiss = { editing = null },
        onDelete = { vm.delete(a.symbol); editing = null }, onSave = { vm.save(it); editing = null }) }
    if (adding) AssetDialog(Asset(symbol = "", timeframes = listOf("D1", "H4", "H1", "M15"), setup_timeframes = listOf("H1"),
                                  contract_size = 100000.0, tick_size = 0.00001, pip_size = 0.0001),
                            all, isNew = true, onDismiss = { adding = false }, onDelete = {}, onSave = { vm.save(it); adding = false })
}

@Composable
private fun AssetDialog(a: Asset, allTfs: List<String>, isNew: Boolean, onDismiss: () -> Unit, onDelete: () -> Unit,
                        onSave: (JsonObject) -> Unit) {
    var symbol by remember { mutableStateOf(a.symbol) }
    var contract by remember { mutableStateOf(Fmt.num(a.contract_size, 6).replace(",", "")) }
    var tick by remember { mutableStateOf(a.tick_size.toBigDecimal().toPlainString()) }
    var pip by remember { mutableStateOf(a.pip_size.toBigDecimal().toPlainString()) }
    var quote by remember { mutableStateOf(a.quote_currency) }
    var minLot by remember { mutableStateOf(a.min_lot.toString()) }
    var step by remember { mutableStateOf(a.lot_step.toString()) }
    var commission by remember { mutableStateOf(a.commission_per_lot.toString()) }
    var spread by remember { mutableStateOf(a.typical_spread.toBigDecimal().toPlainString()) }
    var verified by remember { mutableStateOf(a.spec_verified) }
    var priority by remember { mutableStateOf(a.priority.toString()) }
    var cls by remember { mutableStateOf(a.asset_class) }
    var tfs by remember { mutableStateOf(a.timeframes.toSet()) }
    var setup by remember { mutableStateOf(a.setup_timeframes.toSet()) }
    var oanda by remember { mutableStateOf(a.provider_symbols["oanda"] ?: "") }
    var forexcom by remember { mutableStateOf(a.provider_symbols["forexcom"] ?: "") }
    var twelve by remember { mutableStateOf(a.provider_symbols["twelvedata"] ?: "") }
    var tvOanda by remember { mutableStateOf(a.provider_symbols["tv_oanda"] ?: "") }
    var tvFx by remember { mutableStateOf(a.provider_symbols["tv_forexcom"] ?: "") }
    val order = allTfs.ifEmpty { listOf("MN", "W1", "D1", "H4", "H1", "M30", "M15", "M5") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (isNew) tr("إضافة أصل", "Add asset") else a.symbol) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                if (isNew) Field(tr("الرمز مثل EURCHF", "Symbol e.g. EURCHF"), symbol) { symbol = it.uppercase() }
                FilterRow {
                    listOf("fx" to tr("عملات", "FX"), "metal" to tr("معادن", "Metal"), "index" to tr("مؤشر", "Index"),
                           "crypto" to tr("كريبتو", "Crypto"), "energy" to tr("طاقة", "Energy"))
                        .forEach { (k, n) -> FilterRowItem(n, cls == k) { cls = k } }
                }
                Text(tr("أطر التحليل", "Analysis timeframes"), style = MaterialTheme.typography.labelLarge)
                FilterRow { order.forEach { t -> FilterRowItem(t, t in tfs) { tfs = if (t in tfs) tfs - t else tfs + t } } }
                Text(tr("أطر إصدار الصفقات", "Trade timeframes"), style = MaterialTheme.typography.labelLarge)
                FilterRow { order.forEach { t -> FilterRowItem(t, t in setup) { setup = if (t in setup) setup - t else setup + t } } }
                Field(tr("الأولوية (الأعلى أولًا)", "Priority"), priority) { priority = it }
                Text(tr("رموز المزودين", "Provider symbols"), style = MaterialTheme.typography.labelLarge, modifier = Modifier.padding(top = 8.dp))
                Field("OANDA (XAU_USD)", oanda) { oanda = it }
                Field("FOREX.com", forexcom) { forexcom = it }
                Field("Twelve Data (XAU/USD)", twelve) { twelve = it }
                Field("TradingView OANDA", tvOanda) { tvOanda = it }
                Field("TradingView FOREX.com", tvFx) { tvFx = it }
                Text(tr("مواصفات العقد (من منصة الوسيط)", "Contract spec (from your broker)"), style = MaterialTheme.typography.labelLarge,
                     modifier = Modifier.padding(top = 8.dp))
                Field(tr("حجم العقد للوت الواحد", "Contract size per lot"), contract) { contract = it }
                Field(tr("أصغر حركة سعرية Tick", "Tick size"), tick) { tick = it }
                Field(tr("حجم النقطة Pip", "Pip size"), pip) { pip = it }
                Field(tr("عملة التسعير", "Quote currency"), quote) { quote = it.uppercase() }
                Field(tr("أقل لوت", "Min lot"), minLot) { minLot = it }
                Field(tr("خطوة اللوت", "Lot step"), step) { step = it }
                Field(tr("العمولة لكل لوت (ذهاب وعودة)", "Commission per lot (round turn)"), commission) { commission = it }
                Field(tr("الـSpread المعتاد (بالسعر)", "Typical spread (price)"), spread) { spread = it }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(verified, { verified = it }); Text(tr("تأكدت من المواصفات لدى الوسيط", "I verified this with my broker"))
                }
            }
        },
        confirmButton = {
            TextButton(onClick = {
                if (symbol.isBlank() || tfs.isEmpty() || setup.isEmpty()) return@TextButton
                onSave(buildJsonObject {
                    put("symbol", symbol.trim())
                    put("asset_class", cls)
                    putJsonArray("timeframes") { order.filter { it in tfs }.forEach { add(it) } }
                    putJsonArray("setup_timeframes") { order.filter { it in setup && it in tfs }.forEach { add(it) } }
                    parseNumber(priority)?.let { put("priority", it.toInt()) }
                    putJsonObject("provider_symbols") {
                        put("oanda", oanda.trim().ifBlank { null }); put("forexcom", forexcom.trim().ifBlank { null })
                        put("twelvedata", twelve.trim().ifBlank { null }); put("tv_oanda", tvOanda.trim().ifBlank { null })
                        put("tv_forexcom", tvFx.trim().ifBlank { null })
                    }
                    parseNumber(contract)?.let { put("contract_size", it) }
                    parseNumber(tick)?.let { put("tick_size", it) }
                    parseNumber(pip)?.let { put("pip_size", it) }
                    put("quote_currency", quote.trim())
                    parseNumber(minLot)?.let { put("min_lot", it) }
                    parseNumber(step)?.let { put("lot_step", it) }
                    parseNumber(commission)?.let { put("commission_per_lot", it) }
                    parseNumber(spread)?.let { put("typical_spread", it) }
                    put("spec_verified", verified)
                })
            }) { Text(tr("حفظ", "Save")) }
        },
        dismissButton = {
            Row {
                if (!isNew) IconButton(onClick = onDelete) { Icon(Icons.Default.Delete, null, tint = LocalTrade.current.sell) }
                TextButton(onClick = onDismiss) { Text(tr("إلغاء", "Cancel")) }
            }
        },
    )
}

@Composable
private fun Field(label: String, value: String, onChange: (String) -> Unit) {
    OutlinedTextField(value, onChange, label = { Text(label) }, singleLine = true, modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp))
}
