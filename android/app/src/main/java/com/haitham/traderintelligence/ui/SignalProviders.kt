package com.haitham.traderintelligence.ui

import androidx.compose.runtime.*

/** Add a provider with its own stable ID, method keys and workspace factory.
 * The picker never assumes which screens or data sources a provider uses. */
data class SignalProvider(
    val id: String,
    val name: String,
    val methodKeys: Set<String>,
    val subtitleAr: String,
    val subtitleEn: String,
    val descriptionAr: String,
    val descriptionEn: String,
    val workspace: @Composable (Boolean, Long?, () -> Unit) -> Unit,
)

val SIGNAL_PROVIDERS = listOf(
    SignalProvider(
        id="haitham-target-trend", name="Haitham Target Trend", methodKeys=setOf("trend_targets"),
        subtitleAr="الذهب · M15 / H1 / H4", subtitleEn="Gold · M15 / H1 / H4",
        descriptionAr="الصفقة الحالية للمؤشر، التوصيات الجديدة، الشارت والإحصائيات.",
        descriptionEn="Current indicator setup, new recommendations, charts and statistics.",
        workspace={ dark, signalId, handled -> ProviderWorkspace(dark,false,signalId,handled) },
    ),
)
