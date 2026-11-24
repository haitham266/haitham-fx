package com.haitham.traderintelligence.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CloudOff
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.haitham.traderintelligence.data.remote.Signal
import com.haitham.traderintelligence.domain.Load
import com.haitham.traderintelligence.ui.Fmt
import com.haitham.traderintelligence.ui.i18n.Labels
import com.haitham.traderintelligence.ui.i18n.LocalArabic
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import com.haitham.traderintelligence.ui.theme.Mono

@Composable
fun TCard(
    modifier: Modifier = Modifier,
    accent: Color? = null,
    background: Color? = null,
    onClick: (() -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    val tc = LocalTrade.current
    val shape = RoundedCornerShape(18.dp)
    Column(
        modifier
            .clip(shape)
            .background(background ?: tc.card)
            .border(BorderStroke(1.2.dp, accent?.copy(alpha = 0.55f) ?: tc.border), shape)
            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
            .padding(14.dp),
        content = content,
    )
}

@Composable
fun StatTile(label: String, value: String, sub: String? = null, color: Color, modifier: Modifier = Modifier,
             background: Color? = null) {
    TCard(modifier, accent = color, background = background) {
        Text(label, color = color, style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(6.dp))
        Text("\u200E" + value, style = MaterialTheme.typography.headlineSmall, fontFamily = Mono,
             modifier = Modifier.fillMaxWidth(), textAlign = TextAlign.Center)
        if (sub != null) Text(sub, style = MaterialTheme.typography.labelSmall, color = LocalTrade.current.muted,
                              modifier = Modifier.fillMaxWidth(), textAlign = TextAlign.Center)
    }
}

@Composable
fun Pill(text: String, color: Color, filled: Boolean = false) {
    Box(
        Modifier.clip(RoundedCornerShape(50))
            .background(if (filled) color else color.copy(alpha = 0.14f))
            .border(1.dp, color.copy(alpha = 0.6f), RoundedCornerShape(50))
            .padding(horizontal = 10.dp, vertical = 3.dp),
    ) { Text(text, color = if (filled) Color.White else color, fontSize = 12.sp, fontWeight = FontWeight.SemiBold) }
}

@Composable
fun gradeColor(g: String): Color {
    val tc = LocalTrade.current
    return when (g) { "A+" -> tc.buy; "A" -> tc.info; "B" -> tc.warn; else -> tc.muted }
}

@Composable
fun statusColor(s: String): Color {
    val tc = LocalTrade.current
    return when (s) {
        "CONFIRMED", "ACTIVE" -> tc.buy
        "PENDING" -> tc.warn
        "WATCH" -> tc.info
        "CLOSED" -> MaterialTheme.colorScheme.secondary
        else -> tc.muted
    }
}

@Composable
fun DirectionPill(direction: String) {
    val tc = LocalTrade.current
    Pill(Labels.direction(direction, LocalArabic.current), if (direction == "BUY") tc.buy else tc.sell, filled = true)
}

@Composable
fun ScoreDots(score: Double, modifier: Modifier = Modifier) {
    val tc = LocalTrade.current
    val on = (score / 10).toInt().coerceIn(0, 10)
    Row(modifier, horizontalArrangement = Arrangement.spacedBy(3.dp)) {
        repeat(10) { i ->
            Box(Modifier.size(7.dp).clip(CircleShape).background(if (i < on) tc.buy else tc.border))
        }
    }
}

@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier, action: (@Composable () -> Unit)? = null) {
    Row(modifier.fillMaxWidth().padding(top = 14.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(text, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
        action?.invoke()
    }
}

@Composable
fun KeyValue(label: String, value: String, valueColor: Color = MaterialTheme.colorScheme.onSurface, mono: Boolean = true) {
    Row(Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
        Text(label, color = LocalTrade.current.muted, modifier = Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
        Text(value, color = valueColor, fontFamily = if (mono) Mono else null, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
fun Banner(text: String, color: Color, icon: androidx.compose.ui.graphics.vector.ImageVector = Icons.Default.Warning) {
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(color.copy(alpha = 0.12f))
            .border(1.dp, color.copy(alpha = 0.4f), RoundedCornerShape(12.dp)).padding(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, null, tint = color, modifier = Modifier.size(18.dp))
        Spacer(Modifier.width(8.dp))
        Text(text, color = color, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
fun EmptyState(text: String) {
    Box(Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
        Text(text, color = LocalTrade.current.muted, textAlign = TextAlign.Center)
    }
}

/** Renders Loading / Failed / Ready, and always tells the user when data comes from the offline cache. */
@Composable
fun <T> LoadView(state: Load<T>, onRetry: () -> Unit, content: @Composable (T) -> Unit) {
    val ar = LocalArabic.current
    when (state) {
        is Load.Loading -> Box(Modifier.fillMaxWidth().padding(48.dp), contentAlignment = Alignment.Center) {
            CircularProgressIndicator()
        }
        is Load.Failed -> Column(Modifier.fillMaxWidth().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Icon(Icons.Default.CloudOff, null, tint = LocalTrade.current.muted, modifier = Modifier.size(40.dp))
            Spacer(Modifier.height(8.dp))
            Text(Labels.error(state.message, ar), textAlign = TextAlign.Center)
            Spacer(Modifier.height(12.dp))
            OutlinedButton(onClick = onRetry) {
                Icon(Icons.Default.Refresh, null); Spacer(Modifier.width(6.dp)); Text(tr("إعادة المحاولة", "Retry"))
            }
        }
        is Load.Ready -> Column {
            if (state.fromCache) {
                Banner(
                    tr("عرض آخر نسخة محفوظة (", "Showing cached data (") + Fmt.fullTime(state.fetchedAt) + ") — " +
                        Labels.error(state.error ?: "", ar),
                    LocalTrade.current.warn, Icons.Default.CloudOff,
                )
                Spacer(Modifier.height(8.dp))
            }
            content(state.data)
        }
    }
}

@Composable
fun SignalCard(s: Signal, onClick: () -> Unit) {
    val tc = LocalTrade.current
    val ar = LocalArabic.current
    val hitCount = (0..2).count { s.targets_hit.getOrNull(it) ?: (it < s.tps_hit) }
    TCard(Modifier.fillMaxWidth(), accent = MaterialTheme.colorScheme.primary, onClick = onClick) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Column(Modifier.weight(1f)) {
                Text(s.symbol, style = MaterialTheme.typography.headlineSmall, fontFamily = Mono)
                Text(if (s.strategy == "trend_targets") "Haitham Target Trend" else tr("طريقة مستقلة", "Independent method"),
                    style = MaterialTheme.typography.labelSmall, color = tc.muted)
            }
            Pill(s.timeframe, MaterialTheme.colorScheme.secondary)
            Pill(if (s.isBuy) tr("شراء ↗", "BUY ↗") else tr("بيع ↘", "SELL ↘"), if (s.isBuy) tc.buy else tc.sell)
        }
        Spacer(Modifier.height(8.dp))
        Text(Labels.status(s.status, ar) + " · " + Fmt.time(s.issued_at), color = statusColor(s.status), style = MaterialTheme.typography.labelSmall)
        Spacer(Modifier.height(14.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            MiniBox(tr("سعر الدخول", "Entry price"), Fmt.price(s.entry), MaterialTheme.colorScheme.onSurface, Modifier.weight(1f))
            MiniBox(tr("وقف الخسارة", "Stop loss"), Fmt.price(s.stop_loss), tc.sell, Modifier.weight(1f))
        }
        Spacer(Modifier.height(10.dp))
        TCard(Modifier.fillMaxWidth(), accent = MaterialTheme.colorScheme.secondary) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(tr("قوة الإشارة", "Signal strength"), modifier = Modifier.weight(1f), color = tc.muted, style = MaterialTheme.typography.labelMedium)
                Text("\u200E${s.score.toInt()} / 100", color = tc.gold, fontFamily = Mono, fontWeight = FontWeight.Bold)
                Spacer(Modifier.width(8.dp))
                Pill(s.grade, gradeColor(s.grade))
            }
            Spacer(Modifier.height(8.dp))
            LinearProgressIndicator(progress = { (s.score / 100).toFloat().coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth().height(5.dp), color = tc.buy)
        }
        Spacer(Modifier.height(14.dp))
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(tr("أهداف الصفقة", "Trade targets"), modifier = Modifier.weight(1f), fontWeight = FontWeight.Bold)
            Text("\u200E$hitCount / 3", color = tc.buy, fontFamily = Mono)
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            repeat(3) { i ->
                val hit = s.targets_hit.getOrNull(i) ?: (i < s.tps_hit)
                val color = if (hit) tc.buy else tc.muted
                Column(Modifier.weight(1f).clip(RoundedCornerShape(14.dp))
                    .background(if (hit) tc.buy.copy(alpha = 0.12f) else MaterialTheme.colorScheme.surfaceVariant)
                    .border(1.dp, color.copy(alpha = 0.5f), RoundedCornerShape(14.dp)).padding(vertical = 12.dp, horizontal = 4.dp),
                    horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("TP${i + 1}" + if (hit) "  ✔" else "", color = color, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(10.dp))
                    Text(Fmt.price(s.take_profits.getOrNull(i)), fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 13.sp, maxLines = 1)
                    Spacer(Modifier.height(8.dp))
                    Text(if (hit) tr("تم تحقيقه", "Achieved") else tr("قيد الانتظار", "Pending"), color = color, fontSize = 10.sp)
                }
            }
        }
        if (s.result_r != null) {
            Spacer(Modifier.height(10.dp))
            Text(tr("النتيجة: ", "Result: ") + Fmt.signed(s.result_r) + " R", color = if (s.result_r >= 0) tc.buy else tc.sell, fontFamily = Mono)
        }
    }
}

@Composable
fun MiniBox(label: String, value: String, color: Color, modifier: Modifier = Modifier) {
    val tc = LocalTrade.current
    Column(
        modifier.clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surfaceVariant)
            .border(1.dp, color.copy(alpha = 0.35f), RoundedCornerShape(12.dp)).padding(8.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(label, color = tc.muted, style = MaterialTheme.typography.labelSmall)
        Text(value, color = color, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 14.sp)
    }
}

@Composable
fun FilterRowItem(text: String, selected: Boolean, onClick: () -> Unit) {
    FilterChip(selected = selected, onClick = onClick, label = { Text(text) })
}
