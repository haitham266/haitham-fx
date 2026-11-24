package com.haitham.traderintelligence.ui.components

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.domain.TraderRepository
import com.haitham.traderintelligence.ui.appViewModel
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch

class ClosedCandleChartVm(private val repo: TraderRepository): ViewModel() {
    val candles=MutableStateFlow<Result<CandleSeries>?>(null)
    fun load(symbol:String, tf:String)=viewModelScope.launch { candles.value=repo.candles(symbol,tf,90) }
}

@Composable
fun ClosedCandleTradeChart(signal: Signal) {
    val vm=appViewModel(key="closed-candles-${signal.symbol}-${signal.timeframe}") { ClosedCandleChartVm(it.repository) }
    val candles by vm.candles.collectAsState()
    LaunchedEffect(signal.symbol,signal.timeframe) { vm.load(signal.symbol,signal.timeframe) }
    ClosedCandleChartContent(signal,candles) { vm.load(signal.symbol,signal.timeframe) }
}

fun validClosedSeries(signal:Signal, series:CandleSeries): Boolean =
    series.symbol==signal.symbol && series.timeframe==signal.timeframe && series.candles.isNotEmpty() &&
    series.candles.all { b -> listOf(b.o,b.h,b.l,b.c).all { it.isFinite() && it>0 } && b.l<=minOf(b.o,b.c) && b.h>=maxOf(b.o,b.c) && b.l<=b.h }

@Composable
fun ClosedCandleChartContent(signal:Signal, result:Result<CandleSeries>?, retry:()->Unit) {
    val tc=LocalTrade.current
    Column(Modifier.fillMaxWidth(),verticalArrangement=Arrangement.spacedBy(6.dp)) {
        Text(tr("الرسم على مستويات التوصية المحفوظة", "Chart with saved recommendation levels"),style=MaterialTheme.typography.titleSmall)
        Text(tr("شموع مغلقة، ليست سعراً حياً أو أوامر تداول.", "Closed candles, not live prices or trading orders."),color=tc.warn,style=MaterialTheme.typography.bodySmall)
        val series=result?.getOrNull()
        when {
            result==null -> LinearProgressIndicator(Modifier.fillMaxWidth())
            series==null || !validClosedSeries(signal,series) -> {
                Text(tr("الشموع غير متاحة، عرض المستويات فقط دون شموع بديلة.", "Candles unavailable, levels only without replacement candles."),color=tc.muted)
                SignalSnapshotCanvas(signal,SignalChartSnapshot())
            }
            else -> {
                Text("${series.symbol} · ${series.timeframe} · ${series.source}",style=MaterialTheme.typography.labelSmall,color=tc.muted)
                if(series.stale) Text(tr("تنبيه: بيانات الشموع قديمة", "Warning: stale candle data"),color=tc.warn)
                val chart=SignalChartSnapshot(available=true,symbol=series.symbol,timeframe=series.timeframe,source=series.source,
                    captured_at=series.fetched_at,stale=series.stale,signal_time=0,
                    candles=series.candles.map { SignalChartBar(it.t,it.o,it.h,it.l,it.c) })
                SignalSnapshotCanvas(signal,chart)
                Text(tr("E الدخول · SL الوقف · الأرقام للأهداف", "E entry · SL stop · numbered targets"),style=MaterialTheme.typography.labelSmall,color=tc.muted)
                Text(tr("آخر إغلاق شمعة: ", "Last closed candle: ")+com.haitham.traderintelligence.ui.Fmt.price(series.candles.last().c),style=MaterialTheme.typography.bodySmall)
                Text(tr("وقت افتتاح آخر شمعة: ", "Last candle open time: ")+"\u200E"+java.time.Instant.ofEpochSecond(series.candles.last().t).toString(),style=MaterialTheme.typography.labelSmall,color=tc.muted)
                Text(tr("جلب البيانات: ", "Fetched: ")+"\u200E"+series.fetched_at,style=MaterialTheme.typography.labelSmall,color=tc.muted)
                Text(tr("الشموع الأحدث للسياق، وليست لقطة متزامنة مع وقت إصدار التوصية.", "Recent candles provide context, not a snapshot aligned to recommendation issuance."),style=MaterialTheme.typography.labelSmall,color=tc.muted)
            }
        }
        TextButton(onClick=retry) { Text(tr("تحديث الشموع", "Refresh candles")) }
    }
}
