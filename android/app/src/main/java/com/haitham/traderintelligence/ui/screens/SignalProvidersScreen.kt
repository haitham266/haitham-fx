package com.haitham.traderintelligence.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.ShowChart
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.ui.SignalProvider
import com.haitham.traderintelligence.ui.components.BrandHeader
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade

@Composable
fun SignalProvidersScreen(providers: List<SignalProvider>, onOpen: (String) -> Unit) {
    val tc=LocalTrade.current
    LazyColumn(Modifier.fillMaxSize(),contentPadding=PaddingValues(20.dp),verticalArrangement=Arrangement.spacedBy(20.dp)) {
        item { Spacer(Modifier.height(12.dp)); BrandHeader(compact=true) }
        item {
            Column(verticalArrangement=Arrangement.spacedBy(8.dp)) {
                Text(tr("مزودو الإشارات", "Signal providers"),style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.Bold)
                Text(tr("اختر المزود لعرض صفقته الحالية وتوصياته وشارتاته.", "Choose a provider to view its current setup, recommendations and charts."),color=tc.muted)
            }
        }
        items(providers,key={it.id}) { provider ->
            Card(onClick={onOpen(provider.id)},modifier=Modifier.fillMaxWidth(),colors=CardDefaults.cardColors(containerColor=tc.card)) {
                Column(Modifier.padding(20.dp),verticalArrangement=Arrangement.spacedBy(16.dp)) {
                    Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                        Surface(color=tc.gold.copy(alpha=.12f),shape=MaterialTheme.shapes.medium) {
                            Icon(Icons.Default.ShowChart,null,tint=tc.gold,modifier=Modifier.padding(12.dp).size(28.dp))
                        }
                        Column(Modifier.weight(1f),verticalArrangement=Arrangement.spacedBy(5.dp)) {
                            Text(provider.name,style=MaterialTheme.typography.titleMedium,fontWeight=FontWeight.Bold)
                            Text(tr(provider.subtitleAr,provider.subtitleEn),color=tc.muted,style=MaterialTheme.typography.labelSmall)
                        }
                    }
                    HorizontalDivider(color=tc.border)
                    Text(tr(provider.descriptionAr,provider.descriptionEn),style=MaterialTheme.typography.bodyMedium,color=tc.muted)
                    Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.SpaceBetween) {
                        Text(tr("فتح المزود", "Open provider"),color=tc.gold,fontWeight=FontWeight.SemiBold)
                        Icon(Icons.AutoMirrored.Filled.ArrowForward,null,tint=tc.gold)
                    }
                }
            }
        }
        item { Text(tr("كل مزود له قسمه الخاص، اختر بطاقة للدخول.", "Each provider has its own workspace. Open a card to enter."),style=MaterialTheme.typography.labelSmall,color=tc.muted) }
    }
}
