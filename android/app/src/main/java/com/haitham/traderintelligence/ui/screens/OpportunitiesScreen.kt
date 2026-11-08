package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.Signal
import com.haitham.traderintelligence.domain.Grades
import com.haitham.traderintelligence.domain.Load
import com.haitham.traderintelligence.domain.OpportunityFilter
import com.haitham.traderintelligence.domain.TraderRepository
import com.haitham.traderintelligence.ui.appViewModel
import com.haitham.traderintelligence.ui.components.*
import com.haitham.traderintelligence.ui.i18n.Labels
import com.haitham.traderintelligence.ui.i18n.LocalArabic
import com.haitham.traderintelligence.ui.i18n.tr
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

class OpportunitiesVm(private val repo: TraderRepository) : ViewModel() {
    val filter = MutableStateFlow(OpportunityFilter())
    private val _state = MutableStateFlow<Load<List<Signal>>>(Load.Loading)
    val state = _state.asStateFlow()
    val refreshing = MutableStateFlow(false)

    init { load() }

    fun update(f: OpportunityFilter) { filter.value = f; load() }

    fun load() = viewModelScope.launch {
        refreshing.value = true
        _state.value = repo.opportunities(filter.value)
        refreshing.value = false
    }
}

val SYMBOLS = listOf("XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY", "GBPJPY", "AUDUSD", "USDCAD", "NAS100", "US500", "BTCUSD")
val SETUP_TFS = listOf("M15", "M30", "H1", "H4")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OpportunitiesScreen(onOpenSignal: (Long) -> Unit) {
    val vm = appViewModel { OpportunitiesVm(it.repository) }
    val state by vm.state.collectAsState()
    val f by vm.filter.collectAsState()
    val refreshing by vm.refreshing.collectAsState()
    val ar = LocalArabic.current

    Column(Modifier.fillMaxSize()) {
        Text(tr("الفرص اليومية", "Daily opportunities"), style = MaterialTheme.typography.titleLarge,
             modifier = Modifier.padding(start = 16.dp, end = 16.dp, top = 16.dp))
        FilterRow {
            FilterChip(f.direction == null, { vm.update(f.copy(direction = null)) }, { Text(tr("الكل", "All")) })
            FilterChip(f.direction == "BUY", { vm.update(f.copy(direction = "BUY")) }, { Text(Labels.direction("BUY", ar)) })
            FilterChip(f.direction == "SELL", { vm.update(f.copy(direction = "SELL")) }, { Text(Labels.direction("SELL", ar)) })
            Grades.all.forEach { g ->
                FilterChip(g in f.grades, {
                    vm.update(f.copy(grades = if (g in f.grades) f.grades - g else f.grades + g))
                }, { Text(g) })
            }
        }
        FilterRow {
            FilterChip(f.symbol == null, { vm.update(f.copy(symbol = null)) }, { Text(tr("كل الأصول", "All assets")) })
            SYMBOLS.forEach { s -> FilterChip(f.symbol == s, { vm.update(f.copy(symbol = if (f.symbol == s) null else s)) }, { Text(s) }) }
        }
        FilterRow {
            FilterChip(f.timeframe == null, { vm.update(f.copy(timeframe = null)) }, { Text(tr("كل الأطر", "All TFs")) })
            SETUP_TFS.forEach { t -> FilterChip(f.timeframe == t, { vm.update(f.copy(timeframe = if (f.timeframe == t) null else t)) }, { Text(t) }) }
            listOf("CONFIRMED", "PENDING", "WATCH", "ACTIVE").forEach { st ->
                FilterChip(st in f.statuses, {
                    val next = if (st in f.statuses) f.statuses - st else f.statuses + st
                    if (next.isNotEmpty()) vm.update(f.copy(statuses = next))
                }, { Text(Labels.status(st, ar)) })
            }
        }
        PullToRefreshBox(isRefreshing = refreshing, onRefresh = { vm.load() }, modifier = Modifier.fillMaxSize()) {
            LazyColumn(contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp),
                       modifier = Modifier.fillMaxSize()) {
                item {
                    LoadView(state, onRetry = { vm.load() }) { list ->
                        if (list.isEmpty()) EmptyState(tr("لا توجد فرص بهذه الفلاتر.", "No opportunities for these filters."))
                    }
                }
                val list = (state as? Load.Ready)?.data.orEmpty()
                items(list, key = { it.id }) { s -> SignalCard(s) { onOpenSignal(s.id) } }
            }
        }
    }
}

@Composable
fun FilterRow(content: @Composable RowScope.() -> Unit) {
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp), content = content)
}
