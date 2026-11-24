package com.haitham.traderintelligence.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

@Immutable
data class TradeColors(
    val buy: Color, val sell: Color, val warn: Color, val info: Color, val gold: Color,
    val buyBg: Color, val sellBg: Color, val card: Color, val border: Color, val muted: Color,
)

val DarkTrade = TradeColors(
    buy = Color(0xFF22C55E), sell = Color(0xFFEF4444), warn = Color(0xFFF59E0B), info = Color(0xFF38BDF8),
    gold = Color(0xFFFACC15), buyBg = Color(0xFF0E1F14), sellBg = Color(0xFF221012),
    card = Color(0xFF15141F), border = Color(0xFF2C2840), muted = Color(0xFF9A96B0),
)
val LightTrade = TradeColors(
    buy = Color(0xFF15803D), sell = Color(0xFFDC2626), warn = Color(0xFFB45309), info = Color(0xFF0369A1),
    gold = Color(0xFFA16207), buyBg = Color(0xFFE9F8EE), sellBg = Color(0xFFFDECEC),
    card = Color(0xFFFFFFFF), border = Color(0xFFE2DEF0), muted = Color(0xFF6B6880),
)
val LocalTrade = staticCompositionLocalOf { DarkTrade }

private val Brand = Color(0xFF8B5CF6)

private val DarkScheme = darkColorScheme(
    primary = Brand, onPrimary = Color.White, secondary = Color(0xFFB388FF),
    background = Color(0xFF081426), surface = Color(0xFF111019), surfaceVariant = Color(0xFF1B1928),
    onBackground = Color(0xFFECEAF5), onSurface = Color(0xFFECEAF5), onSurfaceVariant = Color(0xFFB9B5CC),
    outline = Color(0xFF2C2840), error = Color(0xFFEF4444),
)
private val LightScheme = lightColorScheme(
    primary = Color(0xFF6D28D9), onPrimary = Color.White, secondary = Color(0xFF7C3AED),
    background = Color(0xFFF7F6FB), surface = Color.White, surfaceVariant = Color(0xFFF0EEF8),
    onBackground = Color(0xFF15131F), onSurface = Color(0xFF15131F), onSurfaceVariant = Color(0xFF4B4860),
    outline = Color(0xFFE2DEF0),
)

private val Type = Typography(
    headlineSmall = TextStyle(fontWeight = FontWeight.Bold, fontSize = 22.sp),
    titleLarge = TextStyle(fontWeight = FontWeight.Bold, fontSize = 20.sp),
    titleMedium = TextStyle(fontWeight = FontWeight.SemiBold, fontSize = 16.sp),
    bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 21.sp),
    labelSmall = TextStyle(fontSize = 11.sp, fontWeight = FontWeight.Medium),
)

val Mono = FontFamily.Monospace

@Composable
fun TraderTheme(dark: Boolean, content: @Composable () -> Unit) {
    androidx.compose.runtime.CompositionLocalProvider(LocalTrade provides if (dark) DarkTrade else LightTrade) {
        MaterialTheme(colorScheme = if (dark) DarkScheme else LightScheme, typography = Type, content = content)
    }
}
