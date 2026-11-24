package com.haitham.traderintelligence.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.*
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.ui.Fmt
import com.haitham.traderintelligence.ui.i18n.tr
import com.haitham.traderintelligence.ui.theme.LocalTrade
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import kotlin.math.abs

@Composable
fun SignalChartPanel(signal: Signal, result: Result<SignalChartSnapshot>?, onRetry: () -> Unit) {
    val tc = LocalTrade.current
    Column(Modifier.fillMaxWidth()) {
        Text(tr("شارت الإشارة", "Signal chart"), style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(8.dp))
        when {
            result == null -> LinearProgressIndicator(Modifier.fillMaxWidth())
            result.isFailure -> {
                Text(tr("تعذر تحميل الشارت", "Chart could not load"), color = tc.muted)
                TextButton(onClick = onRetry) { Text(tr("إعادة المحاولة", "Retry")) }
            }
            else -> {
                val chart = result.getOrThrow()
                if (!chart.available || chart.candles.isEmpty()) {
                    Text(tr("الشارت غير متاح لهذه الإشارة القديمة. يُحفظ مع الإشارات الجديدة فقط.", "No saved chart for this signal. Snapshots are saved with new signals only."), color = tc.muted)
                } else {
                    Text("${chart.symbol}  ·  ${chart.timeframe}  ·  ${chart.source}", style = MaterialTheme.typography.labelSmall, color = tc.muted)
                    if (chart.stale) Text(tr("بيانات قديمة وقت الحفظ", "Data was stale when captured"), color = tc.warn)
                    Text(tr("لقطة محفوظة، ليست أسعاراً مباشرة", "Saved snapshot, not live prices"), style = MaterialTheme.typography.labelSmall, color = tc.muted)
                    Spacer(Modifier.height(10.dp))
                    SignalSnapshotCanvas(signal, chart)
                    Spacer(Modifier.height(6.dp))
                    Text(tr("شمعة الإشارة", "Signal candle"), style = MaterialTheme.typography.labelSmall, color = tc.muted)
                    Text("\u200E" + utc(chart.signal_time) + " UTC", style = MaterialTheme.typography.labelSmall, color = tc.muted)
                    Text(tr("ENTRY الدخول · SL وقف الخسارة · TP الأهداف", "ENTRY · SL stop loss · TP targets"), style = MaterialTheme.typography.labelSmall, color = tc.muted)
                }
            }
        }
    }
}
private fun utc(t: Long) = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm").withZone(ZoneOffset.UTC).format(Instant.ofEpochSecond(t))

@Composable
fun SignalSnapshotCanvas(signal: Signal, chart: SignalChartSnapshot, previewMid: Double? = null) {
    val tc = LocalTrade.current
    val levels = listOf(ChartLine(signal.entry, "ENTRY", tc.info, false), ChartLine(signal.stop_loss, "SL", tc.sell, false)) +
        signal.take_profits.take(3).mapIndexed { i, p -> ChartLine(p, "${i+1}" + if (signal.targets_hit.getOrElse(i) { false }) " ✓" else "", tc.buy, false) }
    val displayLevels=levels + listOfNotNull(previewMid?.let { ChartLine(it,"MID",tc.warn,true) })
    Canvas(Modifier.fillMaxWidth().height(470.dp).background(Color(0xFF090F18))) {
        val bars = chart.candles
        val top = 15.dp.toPx(); val bottom = size.height - 27.dp.toPx()
        val right = size.width - 104.dp.toPx(); val left = 8.dp.toPx()
        val prices = bars.flatMap { listOfNotNull(it.l, it.h, it.band) } + displayLevels.map { it.price }
        val range = (prices.max() - prices.min()).coerceAtLeast(0.01)
        val low = prices.min() - range * .09; val high = prices.max() + range * .09
        fun y(p: Double) = top + ((high-p)/(high-low)*(bottom-top)).toFloat()
        val step = (right-left) / (bars.size + 20)
        fun x(i: Int) = left + (i+.5f)*step
        val paint = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { textSize=9.dp.toPx(); typeface=android.graphics.Typeface.MONOSPACE }
        fun label(s: String, x: Float, y: Float, color: Color) { paint.color=color.toArgb(); drawContext.canvas.nativeCanvas.drawText(s,x,y,paint) }
        repeat(6) { i ->
            val yy = top + (bottom-top)*i/5
            drawLine(Color(0xFF1A2635), Offset(left,yy), Offset(size.width,yy), 1f)
        }
        val signalIndex=bars.indexOfFirst { it.t==chart.signal_time }
        val zoneStart=if(signalIndex>=0) x(signalIndex) else if(bars.isNotEmpty()) x((bars.size*.6f).toInt()) else left
        fun zone(a: Double,b: Double,color: Color) {
            val yy=minOf(y(a),y(b));val hh=abs(y(a)-y(b))
            drawRect(color.copy(alpha=.10f),Offset(zoneStart,yy),Size((right-zoneStart).coerceAtLeast(0f),hh))
        }
        zone(signal.entry,signal.stop_loss,tc.sell)
        signal.take_profits.take(3).lastOrNull()?.let { zone(signal.entry,it,tc.buy) }
        // Direction-specific filled ribbon from the trailing band to the candle close.
        for (i in 1 until bars.size) {
            val a=bars[i-1]; val b=bars[i]
            val av=a.band; val bv=b.band
            if (av != null && bv != null && a.up == b.up) {
                val color=if (b.up == true) tc.buy else tc.sell
                val path=Path().apply { moveTo(x(i-1),y(av)); lineTo(x(i),y(bv)); lineTo(x(i),y(b.c)); lineTo(x(i-1),y(a.c)); close() }
                drawPath(path,color.copy(alpha=.10f))
                drawLine(color.copy(alpha=.65f),Offset(x(i-1),y(av)),Offset(x(i),y(bv)),1.5.dp.toPx())
            }
        }
        bars.forEachIndexed { i,b ->
            val color=if(b.c>=b.o) tc.buy else tc.sell
            drawLine(color,Offset(x(i),y(b.h)),Offset(x(i),y(b.l)),1f)
            drawRect(color,Offset(x(i)-step*.30f,y(maxOf(b.o,b.c))),Size((step*.60f).coerceAtLeast(1f),abs(y(b.o)-y(b.c)).coerceAtLeast(1.4f)))
        }
        chart.markers.forEach { marker ->
            val i=bars.indexOfFirst { it.t==marker.t }
            if(i>=0) {
                val buy=marker.direction=="BUY"; val yy=if(buy) y(bars[i].l)+10.dp.toPx() else y(bars[i].h)-10.dp.toPx()
                val d=4.dp.toPx();val xx=x(i)
                drawPath(Path().apply { moveTo(xx,yy + if(buy) -d else d); lineTo(xx-d,yy + if(buy) d else -d); lineTo(xx+d,yy + if(buy) d else -d);close() },if(buy)tc.buy else tc.sell)
            }
        }
        val si=bars.indexOfFirst { it.t==chart.signal_time }
        if(si>=0) drawLine(tc.info.copy(alpha=.4f),Offset(x(si),top),Offset(x(si),bottom),1f,pathEffect=PathEffect.dashPathEffect(floatArrayOf(5f,5f)))
        // Keep price badges from colliding, while connector strokes retain exact prices.
        val sorted=displayLevels.sortedBy { y(it.price) }
        var previous=top-24.dp.toPx()
        val positions=sorted.map { l -> val yy=maxOf(y(l.price),previous+23.dp.toPx());previous=yy;yy }.toMutableList()
        val overflow=(positions.lastOrNull()?:bottom)-bottom
        if(overflow>0) positions.indices.forEach { positions[it]-=overflow }
        sorted.forEachIndexed { i,l ->
            val yy=y(l.price);val ly=positions[i]
            val sx=if(si>=0)x(si) else left
            drawLine(l.color.copy(alpha=.8f),Offset(sx,yy),Offset(right,yy),1.2.dp.toPx())
            drawLine(l.color.copy(alpha=.6f),Offset(right,yy),Offset(right+5.dp.toPx(),ly),1f)
            val bx=right+5.dp.toPx();val by=ly-12.dp.toPx()
            drawRoundRect(l.color.copy(alpha=.95f),Offset(bx,by),Size(96.dp.toPx(),25.dp.toPx()),CornerRadius(3.dp.toPx()))
            val text=when(l.label) { "ENTRY" -> "E";"SL" -> "SL";"MID" -> "";else -> l.label }
            label((if(text.isEmpty()) "" else text+"  ")+String.format(java.util.Locale.US,"%.2f",l.price),bx+4.dp.toPx(),ly+4.dp.toPx(),Color(0xFF07121B))
        }
        if(bars.isNotEmpty()) listOf(0,bars.lastIndex/2,bars.lastIndex).forEach { i ->
            label(DateTimeFormatter.ofPattern("HH:mm").withZone(ZoneOffset.UTC).format(Instant.ofEpochSecond(bars[i].t)),x(i).coerceAtMost(right-30.dp.toPx()),size.height-7.dp.toPx(),tc.muted)
        }
    }
}
