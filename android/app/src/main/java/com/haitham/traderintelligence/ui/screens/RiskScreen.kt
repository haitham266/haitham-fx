package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.JournalEntry
import com.haitham.traderintelligence.data.remote.RiskRequest
import com.haitham.traderintelligence.data.remote.RiskResult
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

class RiskVm(private val repo: TraderRepository) : ViewModel() {
    val result = MutableStateFlow<Result<RiskResult>?>(null)
    val journal = MutableStateFlow<List<JournalEntry>>(emptyList())
    val busy = MutableStateFlow(false)

    init { loadJournal() }

    fun loadJournal() = viewModelScope.launch { repo.journal().onSuccess { journal.value = it.filter { e -> visibleAppAsset(e.symbol) } } }

    fun calc(req: RiskRequest) = viewModelScope.launch {
        busy.value = true
        result.value = repo.riskCalc(req)
        busy.value = false
    }

    fun close(id: Long, pnl: Double) = viewModelScope.launch { repo.closeJournal(id, pnl); loadJournal() }
}

/** Parses user input; accepts both Western and Arabic-Indic digits and the Arabic decimal comma. */
fun parseNumber(s: String): Double? {
    val map = mapOf('٠' to '0', '١' to '1', '٢' to '2', '٣' to '3', '٤' to '4', '٥' to '5', '٦' to '6',
                    '٧' to '7', '٨' to '8', '٩' to '9', '٫' to '.', ',' to '.')
    return s.trim().map { map[it] ?: it }.joinToString("").toDoubleOrNull()
}

@Composable
fun RiskScreen() {
    val vm = appViewModel { RiskVm(it.repository) }
    val result by vm.result.collectAsState()
    val journal by vm.journal.collectAsState()
    val busy by vm.busy.collectAsState()
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    var symbol by rememberSaveable { mutableStateOf("XAUUSD") }
    var dir by rememberSaveable { mutableStateOf("BUY") }
    var entry by rememberSaveable { mutableStateOf("") }
    var stop by rememberSaveable { mutableStateOf("") }
    var risk by rememberSaveable { mutableStateOf("") }

    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp)) {
        Text(tr("إدارة المخاطر", "Risk management"), style = MaterialTheme.typography.titleLarge)
        SectionTitle(tr("حاسبة اللوت", "Lot calculator"))
        TCard(Modifier.fillMaxWidth()) {
            FilterRow { SYMBOLS.forEach { s -> FilterRowItem(s, s == symbol) { symbol = s } } }
            Row(Modifier.padding(vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterRowItem(Labels.direction("BUY", ar), dir == "BUY") { dir = "BUY" }
                FilterRowItem(Labels.direction("SELL", ar), dir == "SELL") { dir = "SELL" }
            }
            NumField(tr("سعر الدخول", "Entry price"), entry) { entry = it }
            NumField(tr("وقف الخسارة", "Stop loss"), stop) { stop = it }
            NumField(tr("المخاطرة بالدولار (فارغ = من الإعدادات)", "Risk in $ (empty = settings)"), risk) { risk = it }
            Spacer(Modifier.height(8.dp))
            val e = parseNumber(entry); val s = parseNumber(stop)
            Button(onClick = { vm.calc(RiskRequest(symbol, dir, e!!, s!!, parseNumber(risk))) },
                   enabled = e != null && s != null && !busy, modifier = Modifier.fillMaxWidth()) {
                Text(tr("احسب", "Calculate"))
            }
        }
        result?.let { r ->
            Spacer(Modifier.height(10.dp))
            r.fold({ rr ->
                TCard(Modifier.fillMaxWidth(), accent = if (rr.allowed) tc.buy else tc.sell) {
                    Text(Fmt.num(rr.lots, 2) + tr(" لوت", " lots"), style = MaterialTheme.typography.headlineSmall, color = tc.info)
                    KeyValue(tr("المخاطرة الفعلية", "Actual risk"), "${Fmt.num(rr.risk_amount)} ${rr.account_currency}")
                    KeyValue(tr("نسبة من رأس المال", "% of capital"), Fmt.num(rr.risk_percent, 2) + "%")
                    KeyValue(tr("مسافة الوقف", "Stop distance"), Fmt.num(rr.stop_pips, 1) + " pips")
                    KeyValue(tr("قيمة النقطة لكل لوت", "Pip value per lot"), Fmt.num(rr.pip_value_per_lot) + " " + rr.account_currency)
                    KeyValue(tr("الخسارة لكل لوت", "Loss per lot"), Fmt.num(rr.loss_per_lot) + " " + rr.account_currency)
                    rr.correlations.forEach { (k, v) -> KeyValue(tr("ارتباط ", "Correlation ") + k, Fmt.num(v, 2)) }
                    if (!rr.allowed) Banner(tr("الصفقة تتجاوز حدودك — لا يُنصح بفتحها", "Exceeds your limits — not advised"), tc.sell)
                    rr.warnings.forEach { Text("• $it", color = tc.warn, style = MaterialTheme.typography.bodySmall) }
                }
            }, { Banner(Labels.error(it.message ?: "", ar), tc.sell) })
        }
        SectionTitle(tr("دفتر صفقاتي", "My trade journal"))
        if (journal.isEmpty()) EmptyState(tr("لا توجد صفقات مسجلة. سجّل الصفقة من صفحة التوصية عند دخولك.",
                                             "No trades yet. Add one from a signal page when you take it."))
        journal.forEach { j -> JournalRow(j, onClose = { vm.close(j.id, it) }) }
    }
}

@Composable
private fun NumField(label: String, value: String, onChange: (String) -> Unit) {
    OutlinedTextField(value, onChange, label = { Text(label) }, singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
        modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp))
}

@Composable
private fun JournalRow(j: JournalEntry, onClose: (Double) -> Unit) {
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    var pnl by remember { mutableStateOf("") }
    TCard(Modifier.fillMaxWidth().padding(vertical = 4.dp), accent = if (j.direction == "BUY") tc.buy else tc.sell) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(j.symbol, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            DirectionPill(j.direction)
        }
        KeyValue(tr("اللوت / المخاطرة", "Lots / risk"), "${Fmt.num(j.lots)} / ${Fmt.num(j.risk_amount)}$")
        KeyValue(tr("الدخول / الوقف", "Entry / stop"), "${Fmt.price(j.entry)} / ${Fmt.price(j.stop_loss)}")
        if (j.closed_at != null) {
            KeyValue(tr("الربح/الخسارة", "P&L"), Fmt.signed(j.pnl) + "$", if ((j.pnl ?: 0.0) >= 0) tc.buy else tc.sell)
        } else Row(verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(pnl, { pnl = it }, label = { Text(tr("الربح/الخسارة $", "P&L $")) }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Text), modifier = Modifier.weight(1f))
            Spacer(Modifier.width(8.dp))
            TextButton(onClick = { parseNumber(pnl.replace("−", "-"))?.let(onClose) }) { Text(tr("إغلاق", "Close")) }
        }
        Text(Labels.status(if (j.closed_at == null) "ACTIVE" else "CLOSED", ar), color = tc.muted, style = MaterialTheme.typography.labelSmall)
    }
}
