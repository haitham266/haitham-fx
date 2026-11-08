package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.haitham.traderintelligence.data.remote.Report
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

class ReportVm(private val repo: TraderRepository) : ViewModel() {
    val state = MutableStateFlow<Load<Report>>(Load.Loading)
    val generating = MutableStateFlow(false)
    val error = MutableStateFlow<String?>(null)
    init { load() }
    fun load() = viewModelScope.launch { state.value = repo.latestReport() }
    fun regenerate() = viewModelScope.launch {
        generating.value = true; error.value = null
        repo.generateReport().fold({ state.value = Load.Ready(it, System.currentTimeMillis(), false) }, { error.value = it.message })
        generating.value = false
    }
}

@Composable
fun ReportScreen() {
    val vm = appViewModel { ReportVm(it.repository) }
    val state by vm.state.collectAsState()
    val generating by vm.generating.collectAsState()
    val err by vm.error.collectAsState()
    val ar = LocalArabic.current
    val tc = LocalTrade.current
    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(tr("التقرير اليومي", "Daily report"), style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
            FilledTonalButton(onClick = { vm.regenerate() }, enabled = !generating) {
                if (generating) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                else Icon(Icons.Default.Refresh, null)
                Spacer(Modifier.width(6.dp)); Text(tr("تحديث الآن", "Refresh now"))
            }
        }
        err?.let { Spacer(Modifier.height(8.dp)); Banner(Labels.error(it, ar), tc.sell) }
        Spacer(Modifier.height(10.dp))
        if (state is Load.Failed && (state as Load.Failed).message == "no report yet") {
            EmptyState(tr("لم يُنشأ تقرير بعد — اضغط تحديث الآن", "No report yet — tap Refresh now"))
        } else LoadView(state, onRetry = { vm.load() }) { r ->
            TCard(Modifier.fillMaxWidth()) {
                Text(tr("أُنشئ: ", "Created: ") + Fmt.fullTime(r.created_at) + " · " +
                     (if (r.generator == "claude" || r.generator.startsWith("ai")) tr("صياغة بالذكاء الاصطناعي", "AI-written") else tr("قالب آلي", "template")),
                     color = tc.muted, style = MaterialTheme.typography.labelSmall)
                Text(tr("بيانات حتى: ", "Data as of: ") + Fmt.fullTime(r.data_as_of) + " · " + r.sources.joinToString(),
                     color = tc.muted, style = MaterialTheme.typography.labelSmall)
                Spacer(Modifier.height(8.dp))
                MarkdownText(r.content)
            }
        }
    }
}
