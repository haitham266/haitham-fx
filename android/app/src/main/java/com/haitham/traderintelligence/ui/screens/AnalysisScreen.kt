package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.Analysis
import com.haitham.traderintelligence.data.remote.TfSummary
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

class AnalysisVm(private val repo: TraderRepository) : ViewModel() {
    val state = MutableStateFlow<Load<List<Analysis>>>(Load.Loading)
    init { load() }
    fun load() = viewModelScope.launch { state.value = repo.analyses() }
}

private val TF_ORDER = listOf("MN", "W1", "D1", "H4", "H1", "M30", "M15", "M5")

@Composable
fun AnalysisScreen() {
    val vm = appViewModel { AnalysisVm(it.repository) }
    val state by vm.state.collectAsState()
    var selected by rememberSaveable { mutableStateOf<String?>(null) }
    LazyColumn(contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item { Text(tr("التحليل اليومي", "Daily analysis"), style = MaterialTheme.typography.titleLarge) }
        item {
            LoadView(state, onRetry = { vm.load() }) { all ->
                val list = all.filter { visibleAppAsset(it.symbol) }
                if (list.isEmpty()) EmptyState(tr("لا يوجد تحليل بعد — شغّل الفحص من الرئيسية", "No analysis yet — run a scan"))
                else {
                    val cur = list.firstOrNull { it.symbol == selected } ?: list.first()
                    FilterRow { list.forEach { a -> FilterRowItem(a.symbol, a.symbol == cur.symbol) { selected = a.symbol } } }
                    Spacer(Modifier.height(10.dp))
                    AssetAnalysis(cur)
                }
            }
        }
    }
}

@Composable
private fun AssetAnalysis(a: Analysis) {
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        TCard(Modifier.fillMaxWidth(), accent = when (a.bias) { "BUY" -> tc.buy; "SELL" -> tc.sell; else -> null }) {
            Text(a.symbol, style = MaterialTheme.typography.headlineSmall)
            Text(when (a.bias) {
                "BUY" -> tr("الاتجاه العام: صاعد", "Overall bias: bullish")
                "SELL" -> tr("الاتجاه العام: هابط", "Overall bias: bearish")
                else -> tr("الاتجاه العام: غير واضح / عرضي", "Overall bias: unclear / ranging")
            }, fontWeight = FontWeight.SemiBold)
            Text(tr("قوة التوافق: ", "Alignment strength: ") + Fmt.num(a.bias_strength * 100, 0) + "%", color = tc.muted)
            Text(tr("آخر تحديث: ", "Updated: ") + Fmt.fullTime(a.as_of) + " · " + (a.data_meta?.sources?.joinToString().orEmpty()),
                 color = tc.muted, style = MaterialTheme.typography.labelSmall)
            a.data_meta?.stale_timeframes?.takeIf { it.isNotEmpty() }?.let {
                Banner(tr("بيانات قديمة على: ", "Stale data on: ") + it.joinToString(), tc.warn)
            }
        }
        SectionTitle(tr("الاتجاه على الأطر الزمنية", "Trend by timeframe"))
        TCard(Modifier.fillMaxWidth()) {
            a.timeframes.values.sortedBy { TF_ORDER.indexOf(it.timeframe) }.forEach { TfRow(it, ar) }
        }
        SectionTitle(tr("السيناريوهات المشروطة", "Conditional scenarios"))
        Scenarios(a)
        SectionTitle(tr("مناطق السيولة", "Liquidity"))
        TCard(Modifier.fillMaxWidth()) {
            if (a.liquidity.isEmpty()) Text("—", color = tc.muted)
            val buySide = tr("سيولة شرائية فوق القمم", "Buy-side liquidity")
            val sellSide = tr("سيولة بيعية تحت القيعان", "Sell-side liquidity")
            a.liquidity.sortedByDescending { it.price }.forEach { p ->
                val name = if (p.side == "BSL") buySide else sellSide
                val count = if (p.touches > 1) " ×${p.touches}" else ""
                KeyValue(name + count, Fmt.price(p.price), if (p.side == "BSL") tc.buy else tc.sell)
            }
        }
        SectionTitle(tr("مناطق العرض والطلب", "Supply & demand zones"))
        TCard(Modifier.fillMaxWidth()) {
            if (a.zones.isEmpty()) Text("—", color = tc.muted)
            a.zones.forEach { z ->
                KeyValue((if (z.direction == "BUY") tr("طلب ", "Demand ") else tr("عرض ", "Supply ")) + z.kind +
                         (if (z.tags.isNotEmpty()) " (${z.tags.joinToString()})" else "") +
                         (if (z.touched) tr(" · تمت زيارتها", " · tested") else tr(" · جديدة", " · fresh")),
                         "${Fmt.price(z.low)} – ${Fmt.price(z.high)}", if (z.direction == "BUY") tc.buy else tc.sell)
            }
        }
        SectionTitle(tr("الدعم والمقاومة والمستويات", "Support, resistance & levels"))
        TCard(Modifier.fillMaxWidth()) {
            a.levels.sortedByDescending { it.price }.forEach { lv -> KeyValue(levelName(lv.kind, ar), Fmt.price(lv.price)) }
        }
        a.news?.let { n ->
            SectionTitle(tr("أهم الأخبار", "Key news"))
            TCard(Modifier.fillMaxWidth()) {
                if (n.blackout) Banner(tr("فترة حظر أخبار نشطة", "News blackout active"), tc.sell)
                if (n.events.isEmpty()) Text(tr("لا أخبار مؤثرة خلال 24 ساعة", "No relevant news in 24h"), color = tc.muted)
                n.events.forEach { e -> KeyValue("${e.currency} · ${e.title}", "${Labels.impact(e.impact, ar)} · ${Fmt.time(e.time)}", mono = false) }
            }
        }
    }
}

@Composable
private fun TfRow(t: TfSummary, ar: Boolean) {
    val tc = LocalTrade.current
    Row(Modifier.fillMaxWidth().padding(vertical = 5.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(t.timeframe, fontFamily = Mono, fontWeight = FontWeight.Bold, modifier = Modifier.width(44.dp))
        Pill(Labels.trend(t.trend, ar), when (t.trend) { "UP" -> tc.buy; "DOWN" -> tc.sell; else -> tc.muted })
        Spacer(Modifier.weight(1f))
        Text("RSI ${Fmt.num(t.rsi, 0)}", fontFamily = Mono, color = tc.muted, style = MaterialTheme.typography.labelMedium)
        Spacer(Modifier.width(8.dp))
        val emaUp = t.ema20 != null && t.ema50 != null && t.ema20 > t.ema50
        Text("EMA " + if (emaUp) "↑" else "↓", color = if (emaUp) tc.buy else tc.sell, style = MaterialTheme.typography.labelMedium)
    }
}

@Composable
private fun Scenarios(a: Analysis) {
    val tc = LocalTrade.current
    val main = a.timeframes["H1"] ?: a.timeframes.values.firstOrNull()
    val hi = main?.last_swing_high
    val lo = main?.last_swing_low
    // the target after a break is the NEXT pool beyond the broken level, not the level itself
    val tol = (main?.atr ?: 0.0) * 0.5
    val bsl = hi?.let { h -> a.liquidity.filter { it.side == "BSL" && it.price > h + tol }.minByOrNull { it.price }?.price }
    val ssl = lo?.let { l -> a.liquidity.filter { it.side == "SSL" && it.price < l - tol }.maxByOrNull { it.price }?.price }
    TCard(Modifier.fillMaxWidth(), accent = tc.buy) {
        Text(tr("السيناريو الصاعد", "Bullish scenario"), color = tc.buy, fontWeight = FontWeight.Bold)
        Text(tr("إذا أغلق السعر فوق آخر قمة ", "If price closes above the last swing high ") + Fmt.price(hi) +
             tr(" مع كسر هيكلي صاعد، فالهدف التالي سيولة القمم عند ", " with a bullish BOS, next target is buy-side liquidity at ") + Fmt.price(bsl))
    }
    Spacer(Modifier.height(8.dp))
    TCard(Modifier.fillMaxWidth(), accent = tc.sell) {
        Text(tr("السيناريو الهابط", "Bearish scenario"), color = tc.sell, fontWeight = FontWeight.Bold)
        Text(tr("إذا أغلق السعر تحت آخر قاع ", "If price closes below the last swing low ") + Fmt.price(lo) +
             tr(" مع كسر هيكلي هابط، فالهدف التالي سيولة القيعان عند ", " with a bearish BOS, next target is sell-side liquidity at ") + Fmt.price(ssl))
    }
    Text(tr("توقعات مشروطة مبنية على مستويات البيانات الحالية — ليست تنبؤًا مؤكدًا.",
            "Conditional outlooks from current levels — not a certain forecast."),
         color = tc.muted, style = MaterialTheme.typography.labelSmall, modifier = Modifier.padding(top = 6.dp))
}

fun levelName(kind: String, ar: Boolean): String = when {
    kind == "SUPPORT" -> if (ar) "دعم" else "Support"
    kind == "RESISTANCE" -> if (ar) "مقاومة" else "Resistance"
    kind == "PDH" -> if (ar) "قمة اليوم السابق" else "Prev. day high"
    kind == "PDL" -> if (ar) "قاع اليوم السابق" else "Prev. day low"
    kind == "PDC" -> if (ar) "إغلاق اليوم السابق" else "Prev. day close"
    kind == "PWH" -> if (ar) "قمة الأسبوع السابق" else "Prev. week high"
    kind == "PWL" -> if (ar) "قاع الأسبوع السابق" else "Prev. week low"
    kind.startsWith("FIB_") -> "Fibonacci " + kind.removePrefix("FIB_")
    else -> kind
}
