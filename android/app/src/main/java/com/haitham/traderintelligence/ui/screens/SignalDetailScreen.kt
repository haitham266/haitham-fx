package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.RadioButtonUnchecked
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.domain.Load
import com.haitham.traderintelligence.domain.TraderRepository
import com.haitham.traderintelligence.ui.Fmt
import com.haitham.traderintelligence.ui.appViewModel
import com.haitham.traderintelligence.ui.components.*
import com.haitham.traderintelligence.ui.i18n.Labels
import com.haitham.traderintelligence.ui.i18n.LocalArabic
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import com.haitham.traderintelligence.ui.theme.Mono
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch

class SignalDetailVm(private val repo: TraderRepository, private val id: Long) : ViewModel() {
    val state = MutableStateFlow<Load<Signal>>(Load.Loading)
    val chart = MutableStateFlow<Result<SignalChartSnapshot>?>(null)
    val risk = MutableStateFlow<Result<RiskResult>?>(null)
    val journalMsg = MutableStateFlow<String?>(null)

    init { load() }

    fun load() = viewModelScope.launch {
        val s = repo.opportunity(id)
        state.value = s
        if (s is Load.Ready) {
            chart.value = null
            chart.value = repo.signalChart(id)
            risk.value = repo.riskCalc(RiskRequest(s.data.symbol, s.data.direction, s.data.entry, s.data.stop_loss))
        }
    }

    fun addToJournal(s: Signal, r: RiskResult) = viewModelScope.launch {
        journalMsg.value = repo.addJournal(JournalEntry(signal_id = s.id, symbol = s.symbol, direction = s.direction,
            lots = r.lots, entry = s.entry, stop_loss = s.stop_loss, risk_amount = r.risk_amount))
            .fold({ "OK" }, { it.message })
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SignalDetailScreen(id: Long, onBack: () -> Unit) {
    val vm = appViewModel(key = "signal-$id") { SignalDetailVm(it.repository, id) }
    val state by vm.state.collectAsState()
    Scaffold(topBar = {
        TopAppBar(title = { Text(tr("تفاصيل الصفقة", "Trade details")) },
                  navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } })
    }) { pad ->
        Column(Modifier.padding(pad).verticalScroll(rememberScrollState()).padding(16.dp)) {
            LoadView(state, onRetry = { vm.load() }) { s -> Detail(s, vm) }
        }
    }
}

@Composable
private fun Detail(s: Signal, vm: SignalDetailVm) {
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    val chart by vm.chart.collectAsState()
    val risk by vm.risk.collectAsState()
    val jmsg by vm.journalMsg.collectAsState()

    SignalCard(s) {}
    Spacer(Modifier.height(16.dp))
    SignalChartPanel(s, chart) { vm.load() }
    Spacer(Modifier.height(16.dp))
    Text(tr("الأسعار من شمعة الإشارة. لا ينفذ التطبيق أي أوامر تداول.", "Prices are from the signal candle. This app does not place trades."), color = tc.muted, style = MaterialTheme.typography.bodySmall)
    TextButton(onClick = { vm.load() }) { Text(tr("تحديث حالة الأهداف", "Refresh target status")) }
}
