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
    init { load() }
    fun load() = viewModelScope.launch {
        current.value = repo.strategyProviderCurrent(IRON_STOPS_ID)
    }
}

/** Fail closed on wrong provider, unrecognized state or malformed one-target levels. */
fun validIronTrade(current: IronStopsCurrent): IronStopsSignal? {
    if(current.provider_id != IRON_STOPS_ID || current.state != "signal_emitted" || current.symbol != "XAUUSD") return null
    val s=current.signal ?: return null
    if(s.strategy != IRON_STOPS_ID || s.timeframe != "M30" || current.strategy_timeframe != "M15_M30" ||
       s.take_profits.size != 1 || s.risk_reward.size != 1 || s.direction !in listOf("BUY","SELL")) return null
    if(listOf(s.entry,s.stop_loss,s.take_profits[0],s.risk_reward[0]).any { !it.isFinite() || it <= 0 }) return null
    if(s.is_default_buy && s.direction != "BUY") return null
    val target=s.take_profits[0]
    return s.takeIf { if(s.direction=="BUY") s.stop_loss<s.entry && target>s.entry else target<s.entry && s.stop_loss>s.entry }
}

@Composable
fun IronStopsScreen() {
    val vm=appViewModel(key=IRON_STOPS_ID) { IronStopsVm(it.repository) }
    val current by vm.current.collectAsState()
    IronStopsContent(current) { vm.load() }
}

@Composable
fun IronStopsContent(result: Result<IronStopsCurrent>?, retry: () -> Unit) {
    val tc=LocalTrade.current
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(18.dp),verticalArrangement=Arrangement.spacedBy(14.dp)) {
        Text("Haitham Iron Stops",style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.Bold)
        Text(tr("الذهب · استراتيجية واحدة · وقف واحد · هدف واحد", "Gold · One strategy · One stop · One target"),color=tc.muted,style=MaterialTheme.typography.bodySmall)
        Text("M15 MACD/SAR · M30 execution",style=MaterialTheme.typography.labelSmall,color=tc.gold)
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
                if(signal!=null) IronTradeCard(signal)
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
                current.scheduled_at?.let { TimeLabel(tr("الموعد المجدول", "Scheduled"),it) }
                current.window_ends_at?.let { TimeLabel(tr("نهاية نافذة الإصدار", "Window ends"),it) }
                current.next_scheduled_at?.let { TimeLabel(tr("الموعد القادم", "Next slot"),it) }
            }
        }
        HorizontalDivider(color=tc.border)
        Text(tr("نتائج هذه الاستراتيجية فقط", "This strategy's results only"),style=MaterialTheme.typography.titleSmall)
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
    if(s.is_default_buy) Banner("لم يتحقق شرط المؤشر، شراء افتراضي",tc.warn)
    TCard(Modifier.fillMaxWidth(),accent=if(s.direction=="BUY")tc.buy else tc.sell) {
        Text(if(s.direction=="BUY")tr("شراء · XAUUSD", "BUY · XAUUSD") else tr("بيع · XAUUSD", "SELL · XAUUSD"),style=MaterialTheme.typography.titleLarge,color=if(s.direction=="BUY")tc.buy else tc.sell)
        Spacer(Modifier.height(10.dp))
        KeyValue(tr("الدخول", "Entry"),Fmt.price(s.entry))
        KeyValue(tr("وقف الخسارة", "Stop loss"),Fmt.price(s.stop_loss))
        KeyValue(tr("الهدف", "Take profit"),Fmt.price(s.take_profits.single())+if(s.targets_hit.firstOrNull()==true) " ✓" else "")
        KeyValue(tr("العائد إلى المخاطرة", "Reward / risk"),Fmt.num(s.risk_reward.single(),2))
        Spacer(Modifier.height(8.dp))
        Text(tr("مصدر الاتجاه: ", "Direction source: ")+when(s.direction_source) {
            "macd_sar" -> "MACD + SAR"; "macd" -> "MACD"; "sar" -> "SAR"
            "default_buy" -> tr("شراء افتراضي", "Default buy"); else -> tr("غير محدد", "Unspecified")
        },color=tc.muted,style=MaterialTheme.typography.labelSmall)
        s.warnings.forEach { warning ->
            val message=when {
                warning.contains("Review fixtures") -> tr("بيانات اختبار فقط، لم يُتحقق من المصدر المباشر أو مطابقة MT5.", warning)
                warning.contains("account risk") -> tr("لا يشمل العرض حدود مخاطر الحساب أو حجم اللوت أو إدارة المراكز.", warning)
                warning.contains("truncation") -> tr("المستويات غير مقربة، ولا تحاكي اختصار الأسعار الخاص بالمنصة.", warning)
                else -> warning
            }
            Text(message,color=tc.warn,style=MaterialTheme.typography.bodySmall)
        }
        TimeLabel(tr("وقت الإصدار", "Issued"),s.issued_at)
        TimeLabel(tr("توقيت البيانات", "Data as of"),s.data_as_of)
        Text(tr("المصدر: ", "Source: ")+s.data_source,color=tc.muted,style=MaterialTheme.typography.labelSmall)
    }
}
