package com.haitham.traderintelligence.ui

import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.ui.unit.dp
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.screens.*

private data class Tab(val route: String, val icon: ImageVector, val ar: String, val en: String)

private val TABS = listOf(
    Tab("opportunities", Icons.Default.TrendingUp, "التوصيات", "Signals"),
    Tab("history", Icons.Default.BarChart, "الإحصائيات", "Statistics"),
    Tab("more", Icons.Default.Person, "حسابي", "Account"),
)

@Composable
fun ProviderWorkspace(dark: Boolean, startOnSettings: Boolean, openSignalId: Long?, onSignalOpened: () -> Unit,
           nav: NavHostController = rememberNavController()) {
    val entry by nav.currentBackStackEntryAsState()
    val current = entry?.destination?.route
    LaunchedEffect(openSignalId) {
        if (openSignalId != null) { nav.navigate("signal/$openSignalId"); onSignalOpened() }
    }
    LaunchedEffect(startOnSettings) { if (startOnSettings) nav.navigate("settings") }
    Scaffold(bottomBar = {
        NavigationBar {
            TABS.forEach { t ->
                NavigationBarItem(
                    selected = current == t.route,
                    onClick = {
                        nav.navigate(t.route) {
                            popUpTo(nav.graph.findStartDestination().id) { saveState = true }
                            launchSingleTop = true; restoreState = true
                        }
                    },
                    icon = { Icon(t.icon, null) },
                    label = { Text(tr(t.ar, t.en)) },
                )
            }
        }
    }) { pad ->
        val open: (Long) -> Unit = { nav.navigate("signal/$it") }
        NavHost(nav, startDestination = "opportunities", modifier = Modifier.padding(pad)) {
            composable("dashboard") { DashboardScreen(open) { nav.navigate("history") } }
            composable("opportunities") { OpportunitiesScreen(open) }
            composable("chart") { ChartScreen(dark) }
            composable("news") { NewsScreen() }
            composable("more") { MoreScreen { nav.navigate(it) } }
            composable("analysis") { AnalysisScreen() }
            composable("ai") { AiAnalystScreen() }
            composable("report") { ReportScreen() }
            composable("risk") { RiskScreen() }
            composable("history") { HistoryScreen(open) }
            composable("assets") { AssetsScreen { nav.popBackStack() } }
            composable("settings") { SettingsScreen { nav.navigate("assets") } }
            composable("signal/{id}", arguments = listOf(navArgument("id") { type = NavType.LongType })) {
                SignalDetailScreen(it.arguments?.getLong("id") ?: 0L) { nav.popBackStack() }
            }
        }
    }
}


/** Provider selection is intentionally not persisted across cold launches. */
@Composable
fun AppNav(dark: Boolean, startOnSettings: Boolean, openSignalId: Long?, openProviderId: String? = null, onSignalOpened: () -> Unit) {
    var providerId by rememberSaveable { mutableStateOf<String?>(null) }
    // Existing notification links belong to the original provider. Future notification
    // formats must carry a provider ID before another provider can receive deep links.
    LaunchedEffect(openSignalId,openProviderId) {
        val route=com.haitham.traderintelligence.work.notificationDestination(openProviderId,openSignalId)
        if(route.providerId!=null) { providerId=route.providerId; if(route.signalId==null) onSignalOpened() }
    }
    val provider=SIGNAL_PROVIDERS.firstOrNull { it.id==providerId }
    if(provider==null) SignalProvidersScreen(SIGNAL_PROVIDERS) { providerId=it }
    else key(provider.id) {
        androidx.activity.compose.BackHandler { providerId=null }
        Column {
            Row(Modifier.fillMaxWidth().padding(horizontal=12.dp),horizontalArrangement=Arrangement.SpaceBetween) {
                TextButton(onClick={providerId=null}) { Text(tr("‹ مزودو الإشارات", "‹ Signal providers")) }
                Text(provider.name,modifier=Modifier.padding(top=18.dp),style=MaterialTheme.typography.labelSmall)
            }
            androidx.compose.foundation.layout.Box(Modifier.weight(1f)) {
                provider.workspace(dark,openSignalId,onSignalOpened)
            }
        }
    }
}
