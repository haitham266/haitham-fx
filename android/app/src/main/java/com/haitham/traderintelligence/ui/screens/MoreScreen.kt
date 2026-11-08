package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.ui.components.TCard
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade

@Composable
fun MoreScreen(navigate: (String) -> Unit) {
    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(tr("المزيد", "More"), style = MaterialTheme.typography.titleLarge)
        Entry(Icons.Default.AutoAwesome, tr("المحلل الذكي والماكرو", "AI analyst & macro")) { navigate("ai") }
        Entry(Icons.Default.Insights, tr("التحليل اليومي لكل أصل", "Daily analysis per asset")) { navigate("analysis") }
        Entry(Icons.Default.Description, tr("التقرير اليومي", "Daily report")) { navigate("report") }
        Entry(Icons.Default.Calculate, tr("إدارة المخاطر وحاسبة اللوت", "Risk & lot calculator")) { navigate("risk") }
        Entry(Icons.Default.History, tr("سجل التوصيات والأداء", "Track record")) { navigate("history") }
        Entry(Icons.AutoMirrored.Filled.List, tr("إدارة الأصول", "Watch-list")) { navigate("assets") }
        Entry(Icons.Default.Settings, tr("الإعدادات", "Settings")) { navigate("settings") }
        Text(tr("هذا التطبيق للتحليل والتوصيات فقط ولا ينفذ أي صفقات. التداول بالرافعة عالي المخاطر.",
                "Analysis only — no orders are ever placed. Leveraged trading is high risk."),
             color = LocalTrade.current.muted, style = MaterialTheme.typography.labelSmall, modifier = Modifier.padding(top = 12.dp))
    }
}

@Composable
private fun Entry(icon: ImageVector, text: String, onClick: () -> Unit) {
    TCard(Modifier.fillMaxWidth(), onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, tint = MaterialTheme.colorScheme.primary)
            Spacer(Modifier.width(12.dp))
            Text(text, style = MaterialTheme.typography.titleMedium)
        }
    }
}
