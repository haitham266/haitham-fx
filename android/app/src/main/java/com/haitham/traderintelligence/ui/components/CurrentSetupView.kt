package com.haitham.traderintelligence.ui.components

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.ui.screens.FilterRow
import com.haitham.traderintelligence.ui.Fmt
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade

@Composable
fun CurrentSetupView(result: Result<CurrentSetups>?, networkChart: Boolean = true, retry: () -> Unit) {
    val tc=LocalTrade.current
    var tf by remember { mutableStateOf("M15") }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement=Arrangement.spacedBy(10.dp)) {
        Text(tr("الصفقة الحالية للمؤشر · الذهب", "Current indicator setup · Gold"),style=MaterialTheme.typography.titleLarge)
        Text(tr("آخر إشارة حتى الإشارة العكسية. ليست توصية جديدة ولا صفقة منفذة.", "Latest signal until an opposite flip. Not a new recommendation or an executed trade."),color=tc.warn,style=MaterialTheme.typography.bodySmall)
        FilterRow { listOf("M15","H1","H4").forEach { t -> FilterRowItem(t,t==tf) { tf=t } } }
        when {
            result==null -> LinearProgressIndicator(Modifier.fillMaxWidth())
            result.isFailure -> { Text(tr("تعذر تحميل الصفقة الحالية", "Could not load current setup"));TextButton(onClick=retry) {Text(tr("إعادة المحاولة","Retry"))} }
            else -> {
                val setup=result.getOrThrow().setups.firstOrNull { it.timeframe==tf }
                if(setup==null) Text(tr("لا توجد إشارة محفوظة لهذا الفريم بعد.", "No indicator setup saved for this timeframe yet."),color=tc.muted)
                else CurrentSetupContent(setup,networkChart)
            }
        }
    }
}

@Composable
fun CurrentSetupContent(s: CurrentSetup, networkChart: Boolean = true) {
    val tc=LocalTrade.current
    Text((if(s.direction=="BUY") tr("شراء", "BUY") else tr("بيع", "SELL"))+" · XAUUSD · ${s.timeframe}",color=if(s.direction=="BUY")tc.buy else tc.sell,style=MaterialTheme.typography.titleLarge)
    Text(tr("لمسات تاريخية منذ شمعة الإشارة، وليست أرباحاً مسجلة للتطبيق.", "Historical touches since the signal candle, not app-tracked profit."),color=tc.warn,style=MaterialTheme.typography.bodySmall)
    Text(tr("الدخول ","Entry ")+Fmt.price(s.entry)+tr(" · الوقف "," · Stop ")+Fmt.price(s.stop_loss))
    s.take_profits.take(3).forEachIndexed { i,p ->
        Text("TP${i+1}  ${Fmt.price(p)}  "+if(s.targets_touched.getOrElse(i){false}) tr("✓ لُمِس تاريخياً", "✓ historically touched") else tr("لم يُلمس", "not touched"),color=if(s.targets_touched.getOrElse(i){false})tc.buy else tc.muted)
    }
    Text(if(s.stop_touched) tr("الوقف: لُمِس تاريخياً، يبقى العرض حتى إشارة عكسية", "Stop: historically touched, shown until opposite signal") else tr("الوقف: لم يُلمس تاريخياً", "Stop: not historically touched"),color=if(s.stop_touched)tc.sell else tc.muted,style=MaterialTheme.typography.bodySmall)
    val signal=Signal(0,"XAUUSD",s.direction,s.timeframe,"WATCH","B",0.0,s.entry,s.entry,s.stop_loss,
        take_profits=s.take_profits,issued_at=s.as_of,expires_at=s.as_of,targets_hit=s.targets_touched)
    if(s.stale) Text(tr("تنبيه: بيانات قديمة", "Warning: stale data"),color=tc.warn)
    if(networkChart) ClosedCandleTradeChart(signal) else SignalSnapshotCanvas(signal,s.chart)
    Text(tr("آخر شمعة: ","Latest candle: ")+"\u200E"+s.as_of.replace("T"," ").replace("+00:00"," UTC"),style=MaterialTheme.typography.labelSmall,color=tc.muted)
    Text(tr("المصدر: ","Source: ")+s.source,style=MaterialTheme.typography.labelSmall,color=tc.muted)
}
