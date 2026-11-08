package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.prefs.SettingsStore
import com.haitham.traderintelligence.data.remote.Asset
import com.haitham.traderintelligence.domain.Load
import com.haitham.traderintelligence.domain.TraderRepository
import com.haitham.traderintelligence.ui.appViewModel
import com.haitham.traderintelligence.ui.components.FilterRowItem
import com.haitham.traderintelligence.ui.components.TradingViewChart
import com.haitham.traderintelligence.ui.components.tvInterval
import com.haitham.traderintelligence.ui.i18n.LocalArabic
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch

class ChartVm(private val repo: TraderRepository, val settings: SettingsStore) : ViewModel() {
    val assets = MutableStateFlow<List<Asset>>(emptyList())
    init {
        viewModelScope.launch { (repo.assets() as? Load.Ready)?.let { assets.value = it.data.assets } }
    }
}

/** Fallback TradingView symbols when the server's asset list is unavailable. */
fun defaultTvSymbol(symbol: String, source: String): String {
    val forexcom = source == "tv_forexcom"
    return when (symbol) {
        "NAS100" -> if (forexcom) "FOREXCOM:NSXUSD" else "OANDA:NAS100USD"
        "US500" -> if (forexcom) "FOREXCOM:SPXUSD" else "OANDA:SPX500USD"
        "BTCUSD" -> "BITSTAMP:BTCUSD"
        else -> (if (forexcom) "FOREXCOM:" else "OANDA:") + symbol
    }
}

@Composable
fun ChartScreen(dark: Boolean, initialSymbol: String = "XAUUSD") {
    val vm = appViewModel { ChartVm(it.repository, it.settings) }
    val assets by vm.assets.collectAsState()
    val prefs by vm.settings.prefs.collectAsState(initial = null)
    var symbol by rememberSaveable { mutableStateOf(initialSymbol) }
    var tf by rememberSaveable { mutableStateOf("H1") }
    val source = prefs?.chartSource ?: "tv_oanda"
    val tvSymbol = assets.firstOrNull { it.symbol == symbol }?.provider_symbols?.get(source)
        ?: defaultTvSymbol(symbol, source)
    val symbols = assets.filter { it.enabled }.map { it.symbol }.ifEmpty { SYMBOLS }

    Column(Modifier.fillMaxSize()) {
        FilterRow { symbols.forEach { s -> FilterRowItem(s, s == symbol) { symbol = s } } }
        FilterRow {
            listOf("M5", "M15", "M30", "H1", "H4", "D1", "W1", "MN").forEach { t -> FilterRowItem(t, t == tf) { tf = t } }
        }
        Text(tr("شارت TradingView — المصدر: ", "TradingView chart — feed: ") + tvSymbol,
             color = LocalTrade.current.muted, style = MaterialTheme.typography.labelSmall,
             modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp))
        TradingViewChart(tvSymbol, tvInterval(tf), dark, LocalArabic.current, Modifier.fillMaxSize())
    }
}
