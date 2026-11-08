package com.haitham.traderintelligence.ui

import androidx.compose.foundation.layout.padding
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
    Tab("dashboard", Icons.Default.Dashboard, "الرئيسية", "Home"),
    Tab("opportunities", Icons.Default.TrendingUp, "الفرص", "Ideas"),
    Tab("chart", Icons.Default.CandlestickChart, "الشارت", "Chart"),
    Tab("news", Icons.Default.Event, "الأخبار", "News"),
    Tab("more", Icons.Default.Menu, "المزيد", "More"),
)

@Composable
fun AppNav(dark: Boolean, startOnSettings: Boolean, openSignalId: Long?, onSignalOpened: () -> Unit,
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
        NavHost(nav, startDestination = "dashboard", modifier = Modifier.padding(pad)) {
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
