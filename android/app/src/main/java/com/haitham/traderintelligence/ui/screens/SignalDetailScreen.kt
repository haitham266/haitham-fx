package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.RadioButtonUnchecked
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.*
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

class SignalDetailVm(private val repo: TraderRepository, private val id: Long) : ViewModel() {
    val state = MutableStateFlow<Load<Signal>>(Load.Loading)
    val candles = MutableStateFlow<CandleSeries?>(null)
    val risk = MutableStateFlow<Result<RiskResult>?>(null)
    val journalMsg = MutableStateFlow<String?>(null)

    init { load() }

    fun load() = viewModelScope.launch {
        val s = repo.opportunity(id)
        state.value = s
        if (s is Load.Ready) {
            candles.value = repo.candles(s.data.symbol, s.data.timeframe, 120).getOrNull()
            risk.value = repo.riskCalc(RiskRequest(s.data.symbol, s.data.direction, s.data.entry, s.data.stop_loss))
        }
    }

    fun addToJournal(s: Signal, r: RiskResult) = viewModelScope.launch {
        journalMsg.value = repo.addJournal(JournalEntry(signal_id = s.id, symbol = s.symbol, direction = s.direction,
            lots = r.lots, entry = s.entry, stop_loss = s.stop_loss, risk_amount = r.risk_amount))
            .fold({ "OK" }, { it.message })
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SignalDetailScreen(id: Long, onBack: () -> Unit) {
    val vm = appViewModel(key = "signal-$id") { SignalDetailVm(it.repository, id) }
    val state by vm.state.collectAsState()
    Scaffold(topBar = {
        TopAppBar(title = { Text(tr("تفاصيل الصفقة", "Trade details")) },
                  navigationIcon = { IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null) } })
    }) { pad ->
        Column(Modifier.padding(pad).verticalScroll(rememberScrollState()).padding(16.dp)) {
            LoadView(state, onRetry = { vm.load() }) { s -> Detail(s, vm) }
        }
    }
}

@Composable
private fun Detail(s: Signal, vm: SignalDetailVm) {
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    val candles by vm.candles.collectAsState()
    val risk by vm.risk.collectAsState()
    val jmsg by vm.journalMsg.collectAsState()

    TCard(Modifier.fillMaxWidth(), accent = if (s.isBuy) tc.buy else tc.sell) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(s.symbol, style = MaterialTheme.typography.headlineSmall)
                Text(Labels.status(s.status, ar), color = statusColor(s.status), fontWeight = FontWeight.SemiBold)
            }
            Pill(s.timeframe, MaterialTheme.colorScheme.primary); Spacer(Modifier.width(6.dp)); DirectionPill(s.direction)
        }
        Spacer(Modifier.height(12.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            MiniBox(tr("سعر السوق", "Market"), Fmt.price(s.market_price), tc.info, Modifier.weight(1f))
            MiniBox(tr("الدخول", "Entry"), Fmt.price(s.entry), MaterialTheme.colorScheme.onSurface, Modifier.weight(1f))
            MiniBox(tr("وقف الخسارة", "Stop loss"), Fmt.price(s.stop_loss), tc.sell, Modifier.weight(1f))
        }
        Spacer(Modifier.height(12.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(tr("قوة الإشارة", "Signal strength"), color = tc.muted, modifier = Modifier.weight(1f))
            Text(s.grade, color = gradeColor(s.grade), fontWeight = FontWeight.Bold)
            Spacer(Modifier.width(8.dp)); Text("${s.score.toInt()}/100", fontFamily = Mono)
        }
        ScoreDots(s.score, Modifier.padding(top = 6.dp))
    }

    SectionTitle(tr("أهداف الصفقة", "Targets"))
    TCard(Modifier.fillMaxWidth()) {
        s.take_profits.forEachIndexed { i, tp ->
            val hit = i < s.tps_hit
            Row(Modifier.fillMaxWidth().padding(vertical = 5.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(if (hit) Icons.Default.CheckCircle else Icons.Default.RadioButtonUnchecked, null,
                     tint = if (hit) tc.buy else tc.muted, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Column(Modifier.weight(1f)) {
                    Text("TP${i + 1}  ${Fmt.price(tp)}", fontFamily = Mono, fontWeight = FontWeight.Bold, color = tc.buy)
                    s.tp_sources.getOrNull(i)?.let { Text(it, color = tc.muted, style = MaterialTheme.typography.labelSmall) }
                }
                s.risk_reward.getOrNull(i)?.let { Text("${Fmt.num(it, 2)}R", fontFamily = Mono, color = tc.info) }
            }
        }
    }

    SectionTitle(tr("الشارت مع المستويات", "Chart with levels"))
    TCard(Modifier.fillMaxWidth()) {
        val c = candles
        if (c == null) Text(tr("جاري تحميل الشموع...", "Loading candles..."), color = tc.muted)
        else {
            val lines = buildList {
                add(ChartLine(s.entry, tr("دخول", "Entry"), MaterialTheme.colorScheme.onSurface))
                add(ChartLine(s.stop_loss, "SL", tc.sell))
                s.take_profits.forEachIndexed { i, t -> add(ChartLine(t, "TP${i + 1}", tc.buy)) }
            }
            val bands = s.zone?.takeIf { it.size == 2 }?.let { listOf(ChartBand(it[0], it[1], if (s.isBuy) tc.buy else tc.sell)) }.orEmpty()
            CandleChart(c.candles, lines, bands)
            Text("${c.symbol} ${c.timeframe} · ${c.source}" + if (c.stale) tr(" · بيانات قديمة", " · stale") else "",
                 color = if (c.stale) tc.warn else tc.muted, style = MaterialTheme.typography.labelSmall)
        }
    }

    s.score_breakdown?.let { sb ->
        SectionTitle(tr("تفسير التقييم", "Why this score"))
        TCard(Modifier.fillMaxWidth()) {
            sb.parts.forEach { (k, p) ->
                Row(Modifier.fillMaxWidth().padding(top = 6.dp)) {
                    Text(Labels.scorePart(k, ar), modifier = Modifier.weight(1f))
                    Text("${Fmt.num(p.score, 0)}/${p.max.toInt()}", fontFamily = Mono)
                }
                LinearProgressIndicator(progress = { (p.score / p.max).toFloat().coerceIn(0f, 1f) },
                    modifier = Modifier.fillMaxWidth().padding(top = 4.dp))
            }
            if (sb.ai_adjustment != 0.0) Row(Modifier.fillMaxWidth().padding(top = 6.dp)) {
                Text(tr("تعديل المحلل الذكي", "AI adjustment"), modifier = Modifier.weight(1f))
                Text(Fmt.signed(sb.ai_adjustment, 0), fontFamily = Mono, color = if (sb.ai_adjustment >= 0) tc.buy else tc.sell)
            }
            sb.notes.forEach { Text("• $it", color = tc.warn, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 6.dp)) }
            Text(tr("التقييم داخلي وليس احتمال ربح مضمون.", "The score is internal, not a probability of profit."),
                 color = tc.muted, style = MaterialTheme.typography.labelSmall, modifier = Modifier.padding(top = 8.dp))
        }
    }

    s.ai_review?.let { SectionTitle(tr("رأي المحلل الذكي", "AI analyst verdict")); AiReviewCard(it) }
    BulletSection(tr("سبب الإشارة", "Why this signal"), s.reasons, MaterialTheme.colorScheme.onSurface)
    BulletSection(tr("شروط تأكيد الدخول", "Entry confirmation"), s.confirmation_conditions, tc.buy)
    BulletSection(tr("شروط إلغاء الصفقة", "Invalidation"), s.invalidation_conditions, tc.sell)
    if (s.warnings.isNotEmpty()) {
        Spacer(Modifier.height(10.dp))
        s.warnings.forEach { Banner(it, tc.warn); Spacer(Modifier.height(6.dp)) }
    }

    SectionTitle(tr("حجم العقد المقترح", "Suggested position size"))
    TCard(Modifier.fillMaxWidth()) {
        when (val r = risk) {
            null -> Text(tr("جاري الحساب...", "Calculating..."), color = tc.muted)
            else -> r.fold({ rr ->
                KeyValue(tr("اللوت", "Lots"), Fmt.num(rr.lots, 2), tc.info)
                KeyValue(tr("المخاطرة الفعلية", "Actual risk"), "${Fmt.num(rr.risk_amount)} ${rr.account_currency} (${Fmt.num(rr.risk_percent, 2)}%)")
                KeyValue(tr("مسافة الوقف", "Stop distance"), "${Fmt.num(rr.stop_pips, 1)} pips")
                KeyValue(tr("قيمة النقطة / لوت", "Pip value / lot"), Fmt.num(rr.pip_value_per_lot))
                rr.warnings.forEach { Text("• $it", color = tc.warn, style = MaterialTheme.typography.bodySmall) }
                Spacer(Modifier.height(8.dp))
                OutlinedButton(onClick = { vm.addToJournal(s, rr) }, enabled = rr.lots > 0) {
                    Text(tr("سجّلتها في دفتر صفقاتي", "I took it — add to journal"))
                }
                jmsg?.let { Text(if (it == "OK") tr("تمت الإضافة", "Added") else Labels.error(it, ar),
                                 color = if (it == "OK") tc.buy else tc.sell) }
            }, { e -> Text(Labels.error(e.message ?: "", ar), color = tc.sell) })
        }
    }

    SectionTitle(tr("التوقيت والمصدر", "Timing & source"))
    TCard(Modifier.fillMaxWidth()) {
        KeyValue(tr("وقت الإصدار", "Issued"), Fmt.fullTime(s.issued_at))
        KeyValue(tr("تنتهي صلاحيتها", "Expires"), Fmt.fullTime(s.expires_at))
        KeyValue(tr("بيانات الأسعار حتى", "Data as of"), Fmt.fullTime(s.data_as_of))
        KeyValue(tr("المصدر", "Source"), s.data_source.ifBlank { "—" }, mono = false)
        s.filled_at?.let { KeyValue(tr("وقت الدخول", "Filled"), Fmt.fullTime(it)) }
        s.result_r?.let { KeyValue(tr("النتيجة", "Result"), "${Fmt.signed(it)}R / ${Fmt.signed(s.result_money)}$",
                                    if (it >= 0) tc.buy else tc.sell) }
    }
    if (s.events.isNotEmpty()) {
        SectionTitle(tr("سجل الأحداث", "Event log"))
        TCard(Modifier.fillMaxWidth()) {
            s.events.forEach { e -> KeyValue(Labels.event(e.kind, ar), "${Fmt.price(e.price)} · ${Fmt.time(e.at)}") }
        }
    }
    Spacer(Modifier.height(24.dp))
}

@Composable
fun BulletSection(title: String, items: List<String>, color: androidx.compose.ui.graphics.Color) {
    if (items.isEmpty()) return
    SectionTitle(title)
    TCard(Modifier.fillMaxWidth()) {
        items.forEach { Text("• $it", color = color, modifier = Modifier.padding(vertical = 2.dp)) }
    }
}
