package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.NewsEvent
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
import kotlinx.coroutines.launch
import java.time.Instant

class NewsVm(private val repo: TraderRepository) : ViewModel() {
    val state = MutableStateFlow<Load<List<NewsEvent>>>(Load.Loading)
    init { load() }
    fun load() = viewModelScope.launch { state.value = repo.news(7) }
}

@Composable
fun NewsScreen() {
    val vm = appViewModel { NewsVm(it.repository) }
    val state by vm.state.collectAsState()
    var impact by remember { mutableStateOf(setOf("HIGH", "MEDIUM")) }
    val ar = LocalArabic.current
    val tc = LocalTrade.current
    LazyColumn(contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item {
            Text(tr("التقويم الاقتصادي", "Economic calendar"), style = MaterialTheme.typography.titleLarge)
            Spacer(Modifier.height(6.dp))
            FilterRow {
                listOf("HIGH", "MEDIUM", "LOW").forEach { i ->
                    FilterRowItem(Labels.impact(i, ar), i in impact) {
                        impact = if (i in impact && impact.size > 1) impact - i else impact + i
                    }
                }
            }
        }
        item { LoadView(state, onRetry = { vm.load() }) { list ->
            if (list.none { it.impact in impact }) EmptyState(tr("لا توجد أخبار", "No events"))
        } }
        val list = (state as? Load.Ready)?.data.orEmpty().filter { it.impact in impact }
        list.groupBy { Fmt.fullTime(it.time).take(10) }.forEach { (day, events) ->
        item(key = "day-$day") { Text(day, color = tc.muted, modifier = Modifier.padding(top = 8.dp)) }
        items(events, key = { it.time + it.currency + it.title }) { e ->
            val color = when (e.impact) { "HIGH" -> tc.sell; "MEDIUM" -> tc.warn; else -> tc.muted }
            val past = Fmt.parse(e.time)?.isBefore(Instant.now()) == true
            TCard(Modifier.fillMaxWidth(), accent = color) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(Fmt.time(e.time).takeLast(5), fontWeight = FontWeight.Bold, modifier = Modifier.width(56.dp))
                    Pill(e.currency, MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(6.dp))
                    Pill(Labels.impact(e.impact, ar), color)
                    if (past) { Spacer(Modifier.width(6.dp)); Pill(tr("صدر", "released"), tc.muted) }
                }
                Text(e.title, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 6.dp))
                Row(Modifier.padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    e.actual?.let { Text(tr("الفعلي: ", "Actual: ") + it, color = tc.info) }
                    e.forecast?.let { Text(tr("المتوقع: ", "Forecast: ") + it, color = tc.muted) }
                    e.previous?.let { Text(tr("السابق: ", "Prev: ") + it, color = tc.muted) }
                }
                if (e.affects.isNotEmpty()) Text(tr("يؤثر على: ", "Affects: ") + e.affects.joinToString(),
                                                 color = tc.muted, style = MaterialTheme.typography.labelSmall)
                Text(tr("المصدر: ", "Source: ") + e.source, color = tc.muted, style = MaterialTheme.typography.labelSmall)
            }
        }
        }
    }
}
