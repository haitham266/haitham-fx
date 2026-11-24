package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import com.haitham.traderintelligence.TraderApp
import com.haitham.traderintelligence.data.remote.ApiFactory
import kotlinx.coroutines.launch
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.ui.components.TCard
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade

@Composable
fun MoreScreen(navigate: (String) -> Unit) {
    val app = LocalContext.current.applicationContext as TraderApp
    val scope = rememberCoroutineScope()
    Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(tr("المزيد", "More"), style = MaterialTheme.typography.titleLarge)
        Text("HAITHAM FX · SIGNALS PRO", style = MaterialTheme.typography.headlineSmall)
        com.haitham.traderintelligence.ui.components.AboutUpdateCard(app.container.settings)
        Text(tr("طرق التداول والتوصيات", "Trading methods and recommendations"), color = LocalTrade.current.muted)
        Entry(Icons.Default.BarChart, tr("الإحصائيات وسجل الصفقات", "Statistics and trade history")) { navigate("history") }
        Entry(Icons.Default.Calculate, tr("حاسبة المخاطر", "Risk calculator")) { navigate("risk") }
        Entry(Icons.Default.Settings, tr("الاتصال والمظهر", "Connection and appearance")) { navigate("settings") }
        Entry(Icons.Default.Logout, tr("تسجيل الخروج", "Sign out")) {
            scope.launch {
                val p = app.container.settings.current()
                runCatching { ApiFactory.create(p.serverUrl, p.apiKey).logout() }
                app.container.settings.clearSession()
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { app.container.database.clearAllTables() }
            }
        }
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
