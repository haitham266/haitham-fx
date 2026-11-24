package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.domain.TraderRepository
import com.haitham.traderintelligence.ui.Fmt
import com.haitham.traderintelligence.ui.appViewModel
import com.haitham.traderintelligence.ui.components.*
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch

const val IRON_STOPS_ID = "haitham_iron_stops"
class IronStopsVm(private val repo: TraderRepository): ViewModel() {
    val current = MutableStateFlow<Result<IronStopsCurrent>?>(null)
    val history = MutableStateFlow<Result<IronStopsHistory>?>(null)
    init { load(); loadHistory() }
    fun loadHistory() = viewModelScope.launch { history.value = repo.strategyProviderHistory(IRON_STOPS_ID) }
    fun load() = viewModelScope.launch {
        current.value = repo.strategyProviderCurrent(IRON_STOPS_ID)
    }
}

/** Fail closed on wrong provider, unrecognized state or malformed one-target levels. */
fun validIronTrade(current: IronStopsCurrent): IronStopsSignal? {
    if(current.provider_id != IRON_STOPS_ID || current.state != "signal_emitted" || current.symbol != "XAUUSD") return null
    val s=current.signal ?: return null
    if(s.strategy != IRON_STOPS_ID || s.timeframe != "M30" || current.strategy_timeframe != "M15_M30" ||
       s.take_profits.size != 1 || (!isChannelTrade(s) && s.risk_reward.size != 1) || s.direction !in listOf("BUY","SELL")) return null
    if((listOf(s.entry,s.stop_loss,s.take_profits[0])+s.risk_reward).any { !it.isFinite() || it <= 0 }) return null
    if(s.is_default_buy == true && s.direction != "BUY") return null
    val target=s.take_profits[0]
    if(isChannelTrade(s) && s.status != "OPEN") return null
    return s.takeIf { if(s.direction=="BUY") s.stop_loss<s.entry && target>s.entry else target<s.entry && s.stop_loss>s.entry }
}

@Composable
fun IronStopsScreen() {
    val vm=appViewModel(key=IRON_STOPS_ID) { IronStopsVm(it.repository) }
    val current by vm.current.collectAsState()
    val history by vm.history.collectAsState()
    IronStopsContent(current, history, showChart=true) { vm.load(); vm.loadHistory() }
}

@Composable
fun IronStopsContent(result: Result<IronStopsCurrent>?, history: Result<IronStopsHistory>? = null, showChart: Boolean = false, retry: () -> Unit) {
    val tc=LocalTrade.current
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(18.dp),verticalArrangement=Arrangement.spacedBy(14.dp)) {
        Text("Haitham Iron Stops",style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.Bold)
        Text(tr("الذهب · استراتيجية واحدة · وقف واحد · هدف واحد", "Gold · One strategy · One stop · One target"),color=tc.muted,style=MaterialTheme.typography.bodySmall)
        Text("من الروبوت عبر Telegram",style=MaterialTheme.typography.labelSmall,color=tc.gold)
        Text(tr("معاينة للمراجعة، ليست أوامر تداول منفذة.", "Review preview, not executed trading orders."),color=tc.warn,style=MaterialTheme.typography.bodySmall)
        when {
            result==null -> LinearProgressIndicator(Modifier.fillMaxWidth())
            result.isFailure -> {
                TCard(Modifier.fillMaxWidth()) {
                    Text(tr("البيانات غير متاحة حالياً", "Data currently unavailable"),style=MaterialTheme.typography.titleMedium)
                    Text(tr("تعذر الاتصال ببيانات هذا المزود. لم يتم إنشاء صفقة.", "Could not load this provider. No trade has been created."),color=tc.muted)
                    TextButton(onClick=retry) { Text(tr("إعادة المحاولة", "Retry")) }
                }
            }
            else -> {
                val current=result.getOrThrow()
                val signal=validIronTrade(current)
                val invalid=current.provider_id!=IRON_STOPS_ID || (current.state=="signal_emitted" && signal==null)
                if(signal!=null) {
                    IronTradeCard(signal)
                    if(showChart) ClosedCandleTradeChart(Signal(0,"XAUUSD",signal.direction,signal.timeframe,"WATCH","",0.0,signal.entry,signal.entry,signal.stop_loss,
                        take_profits=signal.take_profits,issued_at=signal.issued_at ?: "",expires_at="",strategy=IRON_STOPS_ID))
                }
                else {
                    val state=if(invalid) "rejected_invalid_levels" else current.state
                    val title=when(state) {
                        "waiting_for_slot" -> tr("بانتظار الموعد", "Waiting for scheduled slot")
                        "blocked_gap" -> tr("لم تصدر صفقة: شرط الفجوة غير مستوفٍ", "No trade: gap condition not met")
                        "missed_slot" -> tr("فاتت نافذة الإصدار", "Issuance window missed")
                        "rejected_invalid_levels" -> tr("لم تصدر صفقة: مستويات غير صالحة", "No trade: invalid levels")
                        else -> tr("البيانات غير متاحة", "Data unavailable")
                    }
                    TCard(Modifier.fillMaxWidth(),accent=tc.muted) {
                        Text(title,style=MaterialTheme.typography.titleMedium)
                        Spacer(Modifier.height(8.dp))
                        Text(tr("لا توجد صفقة جديدة. عدم الإصدار لا يُحسب خسارة.", "No new trade. No issuance is not counted as a loss."),color=tc.muted)
                    }
                }
                if(current.source_kind == null && current.signal?.let { isChannelTrade(it) } != true) {
                current.scheduled_at?.let { TimeLabel(tr("الموعد المجدول", "Scheduled"),it) }
                current.window_ends_at?.let { TimeLabel(tr("نهاية نافذة الإصدار", "Window ends"),it) }
                current.next_scheduled_at?.let { TimeLabel(tr("الموعد القادم", "Next slot"),it) }
                }
            }
        }
        HorizontalDivider(color=tc.border)
        Text(tr("سجل هذه الاستراتيجية", "This strategy's history"),style=MaterialTheme.typography.titleSmall)
        val h=history?.getOrNull()
        if(h?.provider_id==IRON_STOPS_ID) {
            h.trades.filter { validHistoryTrade(it) }.forEach { IronTradeCard(it) }
        } else Text(tr("السجل غير متاح حالياً", "History currently unavailable"),color=tc.muted)
        Text(tr("أرقام القناة ليست أداء حساب مستقلاً تم التحقق منه.", "Channel-reported figures are not independently verified account performance."),color=tc.warn,style=MaterialTheme.typography.bodySmall)
        Text(tr("الإحصائيات غير متاحة بعد لهذا المزود. لا نعرض نتائج مزود آخر أو نعتبر الأيام الفائتة خسائر.", "Statistics are not available for this provider yet. Other providers' results and missed days are not shown as losses."),style=MaterialTheme.typography.bodySmall,color=tc.muted)
    }
}

@Composable
private fun TimeLabel(label: String, time: String) {
    val tc=LocalTrade.current
    Column {
        Text(label,color=tc.muted,style=MaterialTheme.typography.labelSmall)
        Text("\u200E"+time.replace("T"," ").replace("+00:00"," UTC").replace("Z"," UTC"),style=MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun IronTradeCard(s: IronStopsSignal) {
    val tc=LocalTrade.current
    if(s.is_default_buy == true) Banner("لم يتحقق شرط المؤشر، شراء افتراضي",tc.warn)
    TCard(Modifier.fillMaxWidth(),accent=if(s.direction=="BUY")tc.buy else tc.sell) {
        s.recommendation_number?.let { Text(tr("التوصية #", "Recommendation #")+it,style=MaterialTheme.typography.titleMedium) }
        if(isChannelTrade(s)) {
            Text("من الروبوت عبر Telegram",color=tc.gold)
            Text(if(s.status=="OPEN") tr("مفتوحة حسب المصدر", "Open according to source")
                else if(s.reported_close?.reported_outcome=="profit") tr("أغلقت بربح حسب القناة", "Closed in profit according to channel")
                else tr("مغلقة حسب المصدر", "Closed according to source"),color=tc.muted)
            if(s.source_kind=="owner_channel_seed") Text(tr("سجل أُدخل من قناة المالك، ليس بثاً آلياً مؤكداً.", "Record entered from the owner's channel, not confirmed automatic streaming."),style=MaterialTheme.typography.bodySmall,color=tc.warn)
        }
        Text(if(s.direction=="BUY")tr("شراء · XAUUSD", "BUY · XAUUSD") else tr("بيع · XAUUSD", "SELL · XAUUSD"),style=MaterialTheme.typography.titleLarge,color=if(s.direction=="BUY")tc.buy else tc.sell)
        Spacer(Modifier.height(10.dp))
        KeyValue(tr("الدخول", "Entry"),Fmt.price(s.entry))
        KeyValue(tr("وقف الخسارة", "Stop loss"),Fmt.price(s.stop_loss))
        KeyValue(tr("الهدف", "Take profit"),Fmt.price(s.take_profits.single())+if(s.targets_hit.firstOrNull()==true) " ✓" else "")
        s.risk_reward.singleOrNull()?.let { KeyValue(tr("العائد إلى المخاطرة", "Reward / risk"),Fmt.num(it,2)) }
        Spacer(Modifier.height(8.dp))
        if(!isChannelTrade(s)) Text(tr("مصدر الاتجاه: ", "Direction source: ")+when(s.direction_source) {
            "macd_sar" -> "MACD + SAR"; "macd" -> "MACD"; "sar" -> "SAR"
            "default_buy" -> tr("شراء افتراضي", "Default buy"); else -> tr("غير محدد", "Unspecified")
        },color=tc.muted,style=MaterialTheme.typography.labelSmall)
        s.warnings.forEach { warning ->
            val message=when {
                warning.contains("Historical owner-provided") -> tr("سجل من قناة المالك، المنطقة الزمنية غير مؤكدة.", warning)
                warning.contains("Source-reported status") -> tr("الحالة والأرقام حسب القناة، وليست أداء حساب تم التحقق منه مستقلاً.", warning)
                warning.contains("Review fixtures") -> tr("بيانات اختبار فقط، لم يُتحقق من المصدر المباشر أو مطابقة MT5.", warning)
                warning.contains("account risk") -> tr("لا يشمل العرض حدود مخاطر الحساب أو حجم اللوت أو إدارة المراكز.", warning)
                warning.contains("truncation") -> tr("المستويات غير مقربة، ولا تحاكي اختصار الأسعار الخاص بالمنصة.", warning)
                else -> warning
            }
            Text(message,color=tc.warn,style=MaterialTheme.typography.bodySmall)
        }
        s.issued_at?.let { TimeLabel(tr("وقت الإصدار", "Issued"),it) }
        s.data_as_of?.let { TimeLabel(tr("توقيت البيانات", "Data as of"),it) }
        s.posted_open_local?.let { TimeLabel(tr("وقت القناة، المنطقة الزمنية غير مؤكدة", "Channel time, timezone unconfirmed"),it) }
        s.reported_close?.posted_close_local?.let { TimeLabel(tr("وقت الإغلاق بالقناة، المنطقة الزمنية غير مؤكدة", "Channel close time, timezone unconfirmed"),it) }
        (s.reported_points ?: s.reported_close?.reported_points)?.let { KeyValue(tr("النقاط حسب القناة", "Channel-reported points"),Fmt.num(it,1)) }
        (s.reported_money ?: s.reported_close?.reported_money)?.let { KeyValue(tr("المبلغ حسب القناة", "Channel-reported amount"),(s.reported_currency_symbol ?: s.reported_close?.reported_currency_symbol ?: "")+Fmt.num(it,2)) }
        Text(tr("المصدر: ", "Source: ")+if(isChannelTrade(s)) "EA/Telegram" else s.data_source,color=tc.muted,style=MaterialTheme.typography.labelSmall)
    }
}

fun isChannelTrade(s: IronStopsSignal) = s.source_kind in listOf("owner_channel_seed","telegram") || s.direction_source=="ea_telegram"
fun validHistoryTrade(s: IronStopsSignal): Boolean {
    if(s.status !in listOf("OPEN","CLOSED")) return false
    return validIronTrade(IronStopsCurrent(IRON_STOPS_ID,"XAUUSD","M15_M30","signal_emitted",signal=s.copy(status="OPEN"))) != null
}
