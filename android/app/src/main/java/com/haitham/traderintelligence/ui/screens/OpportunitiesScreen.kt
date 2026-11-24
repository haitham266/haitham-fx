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
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.Signal
import com.haitham.traderintelligence.data.remote.StrategyMethods
import androidx.compose.ui.text.font.FontWeight
import com.haitham.traderintelligence.ui.theme.LocalTrade
import kotlinx.coroutines.delay
import androidx.lifecycle.compose.LifecycleResumeEffect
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
    val methods = MutableStateFlow<Load<StrategyMethods>>(Load.Loading)
    val current = MutableStateFlow<Result<com.haitham.traderintelligence.data.remote.CurrentSetups>?>(null)
    val selectedMethod = MutableStateFlow<String?>(null)

    init { load() }

    fun update(f: OpportunityFilter) { filter.value = f; load() }

    fun load() = viewModelScope.launch {
        refreshing.value = true
        current.value = repo.currentSetups()
        methods.value = repo.strategies()
        val available = (methods.value as? Load.Ready)?.data?.methods.orEmpty()
        if (selectedMethod.value == null) selectedMethod.value = available.firstOrNull { it.enabled }?.key
        _state.value = repo.opportunities(filter.value)
        refreshing.value = false
    }
}

val SYMBOLS = listOf("XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY", "GBPJPY", "AUDUSD", "USDCAD", "NAS100", "US500")
fun visibleAppAsset(symbol: String): Boolean = symbol.uppercase() !in setOf("BTCUSD", "BTCUSDT", "XBTUSD", "USOIL", "UKOIL", "WTI", "BRENT", "XTIUSD", "XBRUSD")

val SETUP_TFS = listOf("M15", "M30", "H1", "H4")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OpportunitiesScreen(onOpenSignal: (Long) -> Unit) {
    val vm = appViewModel { OpportunitiesVm(it.repository) }
    val state by vm.state.collectAsState()
    val f by vm.filter.collectAsState()
    val refreshing by vm.refreshing.collectAsState()
    val ar = LocalArabic.current

    val methods by vm.methods.collectAsState()
    val selected by vm.selectedMethod.collectAsState()
    val current by vm.current.collectAsState()
    var showCurrent by remember { mutableStateOf(true) }
    // Poll only while this screen is visible, so active target checks stay fresh.
    val lifecycle = androidx.lifecycle.compose.LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(androidx.lifecycle.Lifecycle.State.RESUMED) {
            while (true) { delay(30_000); vm.load().join() }
        }
    }
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(16.dp), verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(tr("التوصيات", "Recommendations"), style = MaterialTheme.typography.headlineSmall)
                BrandHeader(compact = true)
            }
            TextButton(onClick = { vm.load() }) { Text(tr("تحديث ↻", "Refresh ↻")) }
        }
        FilterRow {
            FilterRowItem(tr("الصفقة الحالية", "Current setup"), showCurrent) { showCurrent = true }
            FilterRowItem(tr("التوصيات الجديدة", "New recommendations"), !showCurrent) { showCurrent = false }
        }
        if (showCurrent) {
            CurrentSetupView(current) { vm.load() }
            return@Column
        }
        FilterRow {
            (methods as? Load.Ready)?.data?.methods.orEmpty().forEach { method ->
                FilterChip(selected == method.key, { vm.selectedMethod.value = method.key }, {
                    Text(method.name + if (!method.enabled) tr(" · متوقفة", " · disabled") else "")
                })
            }
        }
        if (methods is Load.Failed) {
            LoadView(methods, onRetry = { vm.load() }) { }
        }
        FilterRow {
            FilterChip(f.symbol == null, { vm.update(f.copy(symbol = null)) }, { Text(tr("الكل", "All")) })
            listOf("XAUUSD" to tr("الذهب", "Gold")).forEach { (symbol, label) ->
                FilterChip(f.symbol == symbol, { vm.update(f.copy(symbol = symbol)) }, { Text(label) })
            }
            FilterChip(f.direction == "BUY", { vm.update(f.copy(direction = if (f.direction == "BUY") null else "BUY")) }, { Text(tr("شراء", "Buy")) })
            FilterChip(f.direction == "SELL", { vm.update(f.copy(direction = if (f.direction == "SELL") null else "SELL")) }, { Text(tr("بيع", "Sell")) })
        }
        FilterRow {
            FilterChip(f.timeframe == null, { vm.update(f.copy(timeframe = null)) }, { Text(tr("كل الفريمات", "All timeframes")) })
            listOf("M15" to tr("15 دقيقة", "15 minutes"), "H1" to tr("ساعة", "1 hour"), "H4" to tr("4 ساعات", "4 hours")).forEach { (timeframe, label) ->
                FilterChip(f.timeframe == timeframe, { vm.update(f.copy(timeframe = timeframe)) }, { Text("$label · $timeframe") })
            }
        }
        PullToRefreshBox(isRefreshing = refreshing, onRefresh = { vm.load() }, modifier = Modifier.fillMaxSize()) {
            LazyColumn(contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp),
                       modifier = Modifier.fillMaxSize()) {
                item {
                    LoadView(state, onRetry = { vm.load() }) { list ->
                        if (list.none { it.strategy == selected && visibleAppAsset(it.symbol) }) EmptyState(tr("لا توجد فرص بهذه الفلاتر.", "No opportunities for these filters."))
                    }
                }
                val list = (state as? Load.Ready)?.data.orEmpty().filter { it.strategy == selected && visibleAppAsset(it.symbol) }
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
