package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.AiBrief
import com.haitham.traderintelligence.data.remote.AiReview
import com.haitham.traderintelligence.data.remote.MacroSnapshot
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

class AiAnalystVm(private val repo: TraderRepository) : ViewModel() {
    val macro = MutableStateFlow<Load<MacroSnapshot>>(Load.Loading)
    val brief = MutableStateFlow<Load<AiBrief>>(Load.Loading)
    val busy = MutableStateFlow(false)
    val error = MutableStateFlow<String?>(null)
    var symbol = "XAUUSD"

    init { load() }

    fun load() = viewModelScope.launch {
        macro.value = repo.macro()
        brief.value = repo.aiBrief(symbol)
    }

    fun select(s: String) { symbol = s; brief.value = Load.Loading; viewModelScope.launch { brief.value = repo.aiBrief(s) } }

    fun refresh() = viewModelScope.launch {
        busy.value = true; error.value = null
        repo.refreshAiBrief(symbol).fold({ brief.value = Load.Ready(it, System.currentTimeMillis(), false) },
                                         { error.value = it.message })
        macro.value = repo.macro()
        busy.value = false
    }
}

@Composable
fun AiAnalystScreen() {
    val vm = appViewModel { AiAnalystVm(it.repository) }
    val macro by vm.macro.collectAsState()
    val brief by vm.brief.collectAsState()
    val busy by vm.busy.collectAsState()
    val err by vm.error.collectAsState()
    var sym by rememberSaveable { mutableStateOf("XAUUSD") }
    val tc = LocalTrade.current
    val ar = LocalArabic.current

    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Default.AutoAwesome, null, tint = MaterialTheme.colorScheme.primary)
            Spacer(Modifier.width(8.dp))
            Text(tr("المحلل الذكي", "AI analyst"), style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
            FilledTonalButton(onClick = { vm.refresh() }, enabled = !busy) {
                if (busy) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                else Text(tr("حلّل الآن", "Analyse now"))
            }
        }
        FilterRow {
            listOf("XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY", "NAS100", "BTCUSD").forEach { s ->
                FilterRowItem(s, s == sym) { sym = s; vm.select(s) }
            }
        }
        err?.let { Spacer(Modifier.height(8.dp)); Banner(Labels.error(it, ar), tc.sell) }

        SectionTitle(tr("رأي المحلل", "Analyst view"))
        if (brief is Load.Failed) {
            val msg = (brief as Load.Failed).message
            EmptyState(if (msg.contains("AI_NOT_CONFIGURED")) tr("أضف مفتاح ذكاء اصطناعي (AI_PROVIDER و AI_API_KEY) في ملف .env على اللابتوب لتفعيل المحلل الذكي — Groq مجاني.",
                                                          "Add AI_PROVIDER and AI_API_KEY to the laptop's .env (Groq is free).")
                       else tr("لا يوجد رأي بعد — اضغط حلّل الآن", "No view yet — tap Analyse now"))
        } else LoadView(brief, onRetry = { vm.load() }) { b -> BriefCard(b) }

        SectionTitle(tr("لوحة الماكرو", "Macro dashboard"))
        LoadView(macro, onRetry = { vm.load() }) { m -> MacroPanel(m, sym) }
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
private fun biasColor(b: String?): Color {
    val tc = LocalTrade.current
    return when (b) { "BULLISH", "BUY", "UP" -> tc.buy; "BEARISH", "SELL", "DOWN" -> tc.sell; else -> tc.muted }
}

@Composable
private fun BriefCard(b: AiBrief) {
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    TCard(Modifier.fillMaxWidth(), accent = biasColor(b.bias)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(b.symbol, style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
            Pill(when (b.bias) { "BULLISH" -> tr("صاعد", "Bullish"); "BEARISH" -> tr("هابط", "Bearish"); else -> tr("محايد", "Neutral") },
                 biasColor(b.bias), filled = true)
            Spacer(Modifier.width(6.dp))
            Pill(tr("ثقة ", "Conf. ") + confidence(b.confidence, ar), tc.info)
        }
        if (b.headline.isNotBlank()) Text(b.headline, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 8.dp))
        Text(b.summary, modifier = Modifier.padding(top = 6.dp))
        if (b.technical.isNotBlank()) Labeled(tr("الفني", "Technical"), b.technical)
        if (b.macro.isNotBlank()) Labeled(tr("الماكرو", "Macro"), b.macro)
        if (b.levels_to_watch.isNotEmpty()) {
            Text(tr("مستويات للمراقبة", "Levels to watch"), color = tc.info, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 8.dp))
            b.levels_to_watch.forEach { Text("• $it") }
        }
        b.scenarios.bullish?.let { Labeled(tr("السيناريو الصاعد", "Bullish case"), it, tc.buy) }
        b.scenarios.bearish?.let { Labeled(tr("السيناريو الهابط", "Bearish case"), it, tc.sell) }
        if (b.risks.isNotEmpty()) {
            Text(tr("المخاطر", "Risks"), color = tc.warn, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 8.dp))
            b.risks.forEach { Text("• $it", color = tc.warn) }
        }
        Text(tr("أُنشئ ", "Created ") + Fmt.fullTime(b.created_at) + tr(" · بيانات حتى ", " · data as of ") + Fmt.fullTime(b.data_as_of) +
             " · " + (b.model ?: ""), color = tc.muted, style = MaterialTheme.typography.labelSmall, modifier = Modifier.padding(top = 8.dp))
        Text(tr("رأي آلي مبني على البيانات المعروضة فقط، وليس نصيحة استثمارية.", "Automated view from the shown data only — not financial advice."),
             color = tc.muted, style = MaterialTheme.typography.labelSmall)
    }
}

@Composable
private fun Labeled(title: String, body: String, color: Color = MaterialTheme.colorScheme.primary) {
    Text(title, color = color, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 8.dp))
    Text(body)
}

fun confidence(c: String, ar: Boolean) = when (c) {
    "HIGH" -> if (ar) "عالية" else "high"; "LOW" -> if (ar) "منخفضة" else "low"; else -> if (ar) "متوسطة" else "medium"
}

fun sessionName(s: String?, ar: Boolean) = when (s) {
    "ASIA" -> if (ar) "آسيا" else "Asia"
    "LONDON" -> if (ar) "لندن" else "London"
    "NEW_YORK" -> if (ar) "نيويورك" else "New York"
    "LONDON_NY_OVERLAP" -> if (ar) "تداخل لندن ونيويورك" else "London–NY overlap"
    else -> if (ar) "خارج الجلسات" else "Off hours"
}

@Composable
private fun MacroPanel(m: MacroSnapshot, sym: String) {
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (!m.configured.alphavantage && !m.configured.fmp)
            Banner(tr("أضف ALPHAVANTAGE_API_KEY وFMP_API_KEY في .env لتفعيل بيانات الماكرو", "Add ALPHAVANTAGE_API_KEY / FMP_API_KEY to .env"), tc.warn)
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            StatTile(tr("عائد 10 سنوات", "US 10Y"), m.us10y?.let { Fmt.num(it.value, 2) + "%" } ?: "—",
                     m.us10y?.change_20d?.let { Fmt.signed(it, 2) + tr(" / 20 يوم", " / 20d") }, biasColor(m.us10y?.trend), Modifier.weight(1f))
            StatTile(tr("مؤشر الدولار", "Dollar (DXY)"), m.dollar?.let { Fmt.num(it.value, 2) } ?: "—",
                     m.dollar?.let { Fmt.signed(it.change_pct_24, 2) + "%" }, biasColor(m.dollar?.trend), Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            StatTile(tr("الفائدة الأمريكية", "Fed funds"), m.fed_funds?.let { Fmt.num(it.value, 2) + "%" } ?: "—", m.fed_funds?.date,
                     tc.info, Modifier.weight(1f))
            StatTile(tr("التضخم السنوي", "CPI YoY"), m.cpi_yoy?.let { Fmt.num(it.value, 2) + "%" } ?: "—", m.cpi_yoy?.date,
                     tc.warn, Modifier.weight(1f))
        }
        TCard(Modifier.fillMaxWidth()) {
            KeyValue(tr("الجلسة الآن", "Session now"), sessionName(m.session.name, ar), mono = false)
            m.session.kill_zone?.let { KeyValue("Kill Zone", if (it == "LONDON_KZ") tr("لندن", "London") else tr("نيويورك", "New York"), tc.buy, mono = false) }
            KeyValue(tr("التغير القادم", "Next change"), Fmt.time(m.session.next_change))
            m.usd_sentiment?.let {
                KeyValue(tr("مزاج أخبار الدولار", "USD news mood"),
                         when (it.label) { "BULLISH" -> tr("إيجابي", "bullish"); "BEARISH" -> tr("سلبي", "bearish"); else -> tr("محايد", "neutral") } +
                         " (${it.articles})", biasColor(it.label), mono = false)
            }
            val b = m.bias[sym]
            KeyValue(tr("انحياز الماكرو لـ ", "Macro bias for ") + sym,
                     when (b) { "BUY" -> tr("داعم للشراء", "supports buys"); "SELL" -> tr("داعم للبيع", "supports sells"); else -> tr("محايد", "neutral") },
                     biasColor(b), mono = false)
            m.notes[sym]?.forEach { Text("• $it", color = tc.muted, style = MaterialTheme.typography.bodySmall) }
        }
        if (m.headlines.isNotEmpty()) {
            SectionTitle(tr("أحدث العناوين", "Latest headlines"))
            TCard(Modifier.fillMaxWidth()) {
                m.headlines.take(12).forEach { h ->
                    Row(Modifier.padding(vertical = 4.dp), verticalAlignment = Alignment.Top) {
                        Text(Fmt.time(h.time), fontFamily = Mono, color = tc.muted, style = MaterialTheme.typography.labelSmall,
                             modifier = Modifier.width(76.dp))
                        Column(Modifier.weight(1f)) {
                            Text(h.title, style = MaterialTheme.typography.bodySmall)
                            Text((h.source ?: "") + (h.label?.takeIf { it.isNotBlank() }?.let { " · $it" } ?: ""),
                                 color = tc.muted, style = MaterialTheme.typography.labelSmall)
                        }
                    }
                }
            }
        }
        m.errors.filterValues { !it.isNullOrBlank() }.takeIf { it.isNotEmpty() }?.let { errs ->
            Text(tr("مصادر بها مشكلة: ", "Sources with issues: ") + errs.keys.joinToString(), color = tc.warn, style = MaterialTheme.typography.labelSmall)
        }
    }
}

@Composable
fun AiReviewCard(r: AiReview) {
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    val color = when (r.verdict) { "CONFIRM" -> tc.buy; "REJECT" -> tc.sell; else -> tc.warn }
    TCard(Modifier.fillMaxWidth(), accent = color) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Default.AutoAwesome, null, tint = color)
            Spacer(Modifier.width(8.dp))
            Text(when (r.verdict) { "CONFIRM" -> tr("المحلل الذكي يؤكد", "AI confirms"); "REJECT" -> tr("المحلل الذكي يرفض", "AI rejects")
                                    else -> tr("المحلل الذكي يخفّض التقييم", "AI downgrades") },
                 color = color, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            Text(Fmt.signed(r.adjustment, 0), fontFamily = Mono, color = color)
        }
        Text(r.summary, modifier = Modifier.padding(top = 6.dp))
        r.drivers.forEach { Text("✓ $it", color = tc.buy, style = MaterialTheme.typography.bodySmall) }
        r.risks.forEach { Text("! $it", color = tc.warn, style = MaterialTheme.typography.bodySmall) }
        if (r.watch.isNotBlank()) Text(tr("راقب: ", "Watch: ") + r.watch, color = tc.info, style = MaterialTheme.typography.bodySmall)
        Text(tr("ثقة ", "Confidence ") + confidence(r.confidence, ar) + " · " + (r.model ?: ""), color = tc.muted,
             style = MaterialTheme.typography.labelSmall)
    }
}
