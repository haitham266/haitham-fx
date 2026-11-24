package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.Dashboard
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
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

class DashboardVm(private val repo: TraderRepository) : ViewModel() {
    private val _state = MutableStateFlow<Load<Dashboard>>(Load.Loading)
    val state = _state.asStateFlow()
    val refreshing = MutableStateFlow(false)
    val scanMessage = MutableStateFlow<String?>(null)

    init { load() }

    fun load() = viewModelScope.launch {
        refreshing.value = true
        _state.value = repo.dashboard()
        refreshing.value = false
    }

    fun scanNow() = viewModelScope.launch {
        refreshing.value = true
        scanMessage.value = repo.scan().fold({ "SCAN_OK:${it.analysed}:${it.new_signals}" }, { it.message })
        _state.value = repo.dashboard()
        refreshing.value = false
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DashboardScreen(onOpenSignal: (Long) -> Unit, onOpenPerformance: () -> Unit) {
    val vm = appViewModel { DashboardVm(it.repository) }
    val state by vm.state.collectAsState()
    val refreshing by vm.refreshing.collectAsState()
    val msg by vm.scanMessage.collectAsState()
    val ar = LocalArabic.current
    val tc = LocalTrade.current

    PullToRefreshBox(isRefreshing = refreshing, onRefresh = { vm.load() }) {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("TRADER INTELLIGENCE", style = MaterialTheme.typography.titleLarge)
                        Text(tr("تحليل وتوصيات — بدون تنفيذ صفقات", "Analysis & ideas — no order execution"),
                             color = tc.muted, style = MaterialTheme.typography.labelMedium)
                    }
                    FilledTonalButton(onClick = { vm.scanNow() }, enabled = !refreshing) {
                        Icon(Icons.Default.Refresh, null); Spacer(Modifier.width(6.dp)); Text(tr("فحص الآن", "Scan now"))
                    }
                }
                msg?.let {
                    Spacer(Modifier.height(8.dp))
                    val parts = it.split(":")
                    Banner(if (parts[0] == "SCAN_OK") tr("تم تحليل ${parts[1]} أصل، فرص جديدة: ${parts[2]}",
                        "Analysed ${parts[1]} assets, new ideas: ${parts[2]}") else Labels.error(it, ar),
                        if (parts[0] == "SCAN_OK") tc.buy else tc.sell)
                }
            }
            item {
                LoadView(state, onRetry = { vm.load() }) { d -> DashboardBody(d, onOpenSignal, onOpenPerformance) }
            }
        }
    }
}

@Composable
private fun DashboardBody(d: Dashboard, onOpenSignal: (Long) -> Unit, onOpenPerformance: () -> Unit) {
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Pill(tr("الفوركس: ", "FX: ") + if (d.market.fx_open) tr("مفتوح", "open") else tr("مغلق", "closed"),
                 if (d.market.fx_open) tc.buy else tc.sell)
            Pill(tr("آخر تحديث ", "Updated ") + Fmt.ago(Fmt.parse(d.last_update), ar), tc.info)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            StatTile(tr("فرص اليوم", "Today's ideas"), "${d.today.total}", tr("قابلة للتنفيذ", "actionable"),
                     MaterialTheme.colorScheme.primary, Modifier.weight(1f))
            StatTile(tr("شراء", "Buy"), "${d.today.buy}", null, tc.buy, Modifier.weight(1f), tc.buyBg)
            StatTile(tr("بيع", "Sell"), "${d.today.sell}", null, tc.sell, Modifier.weight(1f), tc.sellBg)
        }
        SectionTitle(tr("أقوى فرصة حاليًا", "Strongest idea now"))
        if (d.strongest != null && visibleAppAsset(d.strongest.symbol)) SignalCard(d.strongest) { onOpenSignal(d.strongest.id) }
        else EmptyState(tr("لا توجد فرصة مستوفية للشروط الآن. هذا طبيعي — المحرك لا يُصدر إشارات بدون شروط كاملة.",
                           "No setup meets the rules right now — the engine doesn't force signals."))
        SectionTitle(tr("أداء التوصيات (30 يوم)", "Track record (30 days)")) {
            TextButton(onClick = onOpenPerformance) { Text(tr("التفاصيل", "Details")) }
        }
        PerformanceTiles(d.performance_30d)
        SectionTitle(tr("انحياز الأسواق", "Market bias"))
        TCard(Modifier.fillMaxWidth()) {
            if (d.biases.isEmpty()) Text(tr("لم يتم التحليل بعد — اضغط فحص الآن", "Not analysed yet — tap Scan now"), color = tc.muted)
            d.biases.filter { visibleAppAsset(it.symbol) }.forEach { b ->
                Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(b.symbol, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                    if (b.stale.isNotEmpty()) { Pill(tr("بيانات قديمة", "stale"), tc.warn); Spacer(Modifier.width(6.dp)) }
                    when (b.bias) {
                        "BUY" -> Pill(tr("ميل صاعد", "Bullish"), tc.buy)
                        "SELL" -> Pill(tr("ميل هابط", "Bearish"), tc.sell)
                        else -> Pill(tr("محايد", "Neutral"), tc.muted)
                    }
                }
            }
        }
        Text(tr("آخر بيانات أسعار: ", "Prices as of: ") + Fmt.fullTime(d.data_as_of) + " " + tr("(بتوقيت جهازك)", "(device time)"),
             color = tc.muted, style = MaterialTheme.typography.labelSmall)
    }
}

@Composable
fun PerformanceTiles(p: com.haitham.traderintelligence.data.remote.Performance) {
    val tc = LocalTrade.current
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            StatTile(tr("عدد الصفقات", "Closed trades"), "${p.filled}", tr("صفقات مغلقة", "closed trades"), tc.info, Modifier.weight(1f))
            StatTile(tr("نسبة النجاح", "Win rate"), Fmt.num(p.win_rate, 2) + "%", null, MaterialTheme.colorScheme.secondary, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            StatTile(tr("الصفقات الرابحة", "Winning trades"), "${p.wins}", tr("صفقات", "trades"), tc.buy, Modifier.weight(1f), tc.buyBg)
            StatTile(tr("الصفقات الخاسرة", "Losing trades"), "${p.losses}", tr("صفقات", "trades"), tc.sell, Modifier.weight(1f), tc.sellBg)
        }
        TCard(Modifier.fillMaxWidth(), accent = MaterialTheme.colorScheme.primary) {
            Text(tr("صافي الأرباح والخسائر", "Net profit / loss"), color = MaterialTheme.colorScheme.secondary, style = MaterialTheme.typography.titleMedium)
            Spacer(Modifier.height(8.dp))
            Text("\u200E" + Fmt.signed(p.net_money) + " $", color = if (p.total_r >= 0) tc.buy else tc.sell,
                style = MaterialTheme.typography.headlineLarge, fontWeight = FontWeight.Bold,
                modifier = Modifier.fillMaxWidth(), textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            Text(tr("مبلغ تقديري بعد التكاليف · ", "Estimated money after costs · ") + Fmt.signed(p.total_r) + " R",
                color = tc.muted, style = MaterialTheme.typography.labelSmall)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            StatTile(tr("التوقع لكل صفقة", "Expectancy"), Fmt.signed(p.expectancy_r) + " R", null, tc.info, Modifier.weight(1f))
            StatTile(tr("أقصى تراجع", "Max drawdown"), Fmt.num(p.max_drawdown_r, 2) + " R", null, tc.sell, Modifier.weight(1f))
        }
        Text(tr("تعادل: ${p.breakeven} · النتائج بعد السبريد والعمولة. الربح والخسارة مبالغ نقدية وليست نقاطاً.",
            "Breakeven: ${p.breakeven} · After spread and commission. Money is not points."), color = tc.muted, style = MaterialTheme.typography.labelSmall)
        if (p.by_grade.isNotEmpty()) {
            SectionTitle(tr("الأداء حسب قوة الإشارة", "Performance by grade"))
            TCard(Modifier.fillMaxWidth()) {
                p.by_grade.forEach { (grade, stats) ->
                    KeyValue(grade + " · ${stats.filled}", Fmt.num(stats.win_rate, 1) + "% · " + Fmt.signed(stats.total_r) + " R")
                }
            }
        }
    }
}
