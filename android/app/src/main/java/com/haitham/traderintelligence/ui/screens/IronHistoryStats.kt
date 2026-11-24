package com.haitham.traderintelligence.ui.screens
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.ui.components.*
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import com.haitham.traderintelligence.ui.Fmt

data class IronSummary(val total:Int,val open:Int,val closed:Int,val profits:Int,val losses:Int,val unknown:Int,
    val points:Double?,val money:Map<String,Double>)
fun summarizeIron(h:IronStopsHistory):IronSummary {
    val rows=if(h.provider_id==IRON_STOPS_ID) h.trades.filter {validHistoryTrade(it)}.distinctBy {it.setup_key} else emptyList()
    val closed=rows.filter {it.status=="CLOSED"}
    val profit=closed.count {it.reported_close?.reported_outcome=="profit"}
    val losses=closed.count {it.reported_close?.reported_outcome=="loss"}
    val points=closed.mapNotNull { (it.reported_points ?: it.reported_close?.reported_points)?.takeIf { p -> p.isFinite() } }
    val money=closed.mapNotNull { s ->
        val amount=(s.reported_money ?: s.reported_close?.reported_money)?.takeIf {it.isFinite()} ?: return@mapNotNull null
        val currency=s.reported_close?.currency_code ?: s.reported_currency_symbol ?: s.reported_close?.reported_currency_symbol ?: return@mapNotNull null
        currency to amount
    }.groupBy({it.first},{it.second}).mapValues {it.value.sum()}
    return IronSummary(rows.size,rows.count {it.status=="OPEN"},closed.size,profit,losses,closed.size-profit-losses,
        points.takeIf {it.isNotEmpty()}?.sum(),money)
}
@Composable
fun IronHistoryStats(h:IronStopsHistory) {
    val s=summarizeIron(h);val tc=LocalTrade.current
    TCard(Modifier.fillMaxWidth()) {
        Text(tr("ملخص سجل القناة", "Channel history summary"),style=MaterialTheme.typography.titleLarge)
        Text("Haitham Iron Stops",color=tc.gold)
        Spacer(Modifier.height(10.dp))
        KeyValue(tr("التوصيات المسجلة", "Recorded recommendations"),s.total.toString())
        KeyValue(tr("مفتوحة حسب المصدر", "Open according to source"),s.open.toString())
        KeyValue(tr("مغلقة حسب المصدر", "Closed according to source"),s.closed.toString())
        KeyValue(tr("إغلاق بربح مُبلّغ", "Reported profitable closes"),s.profits.toString())
        KeyValue(tr("إغلاق بخسارة مُبلّغ", "Reported loss closes"),s.losses.toString())
        if(s.unknown>0) KeyValue(tr("نتيجة غير محددة", "Unspecified outcome"),s.unknown.toString())
        s.points?.let {KeyValue(tr("النقاط المُبلّغة للإغلاقات", "Reported closed points"),Fmt.num(it,1))}
        s.money.forEach { (currency,value) -> KeyValue(tr("المبلغ المُبلّغ", "Reported amount"),"\u200E"+currency+" "+Fmt.num(value,2)) }
        Text(tr("حسب السجلات المتاحة فقط، ليس كشف حساب أو أداء تم التحقق منه. علامة $ لا تؤكد عملة ISO. لا تعني نتيجة الإغلاق إصابة الهدف.", "Available records only, not an account statement or verified performance. A $ symbol does not establish ISO currency. A close outcome does not establish a target hit."),style=MaterialTheme.typography.bodySmall,color=tc.warn)
    }
}
