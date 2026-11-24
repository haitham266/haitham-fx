package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.Performance
import com.haitham.traderintelligence.data.remote.Signal
import com.haitham.traderintelligence.domain.Load
import com.haitham.traderintelligence.domain.TraderRepository
import com.haitham.traderintelligence.ui.appViewModel
import com.haitham.traderintelligence.ui.components.*
import com.haitham.traderintelligence.ui.i18n.tr
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch

class HistoryVm(private val repo: TraderRepository) : ViewModel() {
    val history = MutableStateFlow<Load<List<Signal>>>(Load.Loading)
    val perf = MutableStateFlow<Load<Performance>>(Load.Loading)
    val assetClass = MutableStateFlow<String?>(null)
    val days = MutableStateFlow<Int?>(30)
    val symbol = MutableStateFlow<String?>(null)

    init { load() }

    fun load() = viewModelScope.launch {
        perf.value = repo.performance(days.value, assetClass.value, symbol.value)
        history.value = repo.history(days.value ?: 3650)
    }
}

private val CLASSES = listOf(null to ("الكل" to "All"), "metal" to ("المعادن" to "Metals"), "fx" to ("العملات" to "FX"),
                             "index" to ("المؤشرات" to "Indices"), "crypto" to ("الكريبتو" to "Crypto"))

@Composable
fun HistoryScreen(onOpenSignal: (Long) -> Unit) {
    val vm = appViewModel { HistoryVm(it.repository) }
    val history by vm.history.collectAsState()
    val perf by vm.perf.collectAsState()
    val cls by vm.assetClass.collectAsState()
    val days by vm.days.collectAsState()
    val symbol by vm.symbol.collectAsState()
    LazyColumn(contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item {
            Text(tr("الإحصائيات", "Statistics"), style = MaterialTheme.typography.titleLarge)
            FilterRow {
                listOf(null to tr("الكل", "All"), "XAUUSD" to tr("الذهب", "Gold"), "BTCUSD" to tr("البيتكوين", "Bitcoin"), "USOIL" to tr("النفط", "Oil")).forEach { (key, name) ->
                    FilterRowItem(name, symbol == key) { vm.symbol.value = key; vm.load() }
                }
            }
            FilterRow {
                listOf(7, 30, 90, null).forEach { d ->
                    FilterRowItem(if (d == null) tr("الكل", "All") else tr("$d يوم", "${d}d"), days == d) { vm.days.value = d; vm.load() }
                }
            }
        }
        item { LoadView(perf, onRetry = { vm.load() }) { p -> PerformanceTiles(p) } }
        item { SectionTitle(tr("كل التوصيات", "All signals")) }
        item { LoadView(history, onRetry = { vm.load() }) { if (it.isEmpty()) EmptyState(tr("لا يوجد سجل بعد", "No history yet")) } }
        items((history as? Load.Ready)?.data.orEmpty().filter { symbol == null || it.symbol == symbol }, key = { it.id }) { s -> SignalCard(s) { onOpenSignal(s.id) } }
    }
}
