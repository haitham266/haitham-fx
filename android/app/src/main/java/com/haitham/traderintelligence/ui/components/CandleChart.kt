package com.haitham.traderintelligence.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.data.remote.Candle
import com.haitham.traderintelligence.ui.Fmt
import com.haitham.traderintelligence.ui.theme.LocalTrade

data class ChartLine(val price: Double, val label: String, val color: Color, val dashed: Boolean = true)
data class ChartBand(val low: Double, val high: Double, val color: Color)

/** Lightweight native candlestick chart drawn from the server's real candles,
 *  used to show entry / stop / targets precisely on the trade-detail page. */
@Composable
fun CandleChart(
    candles: List<Candle>,
    lines: List<ChartLine> = emptyList(),
    bands: List<ChartBand> = emptyList(),
    height: Dp = 280.dp,
    modifier: Modifier = Modifier,
) {
    val tc = LocalTrade.current
    val gridColor = tc.border
    val textColor = tc.muted
    Canvas(modifier.fillMaxWidth().height(height)) {
        if (candles.isEmpty()) return@Canvas
        val axisW = 64.dp.toPx()
        val plotW = size.width - axisW
        var lo = candles.minOf { it.l }
        var hi = candles.maxOf { it.h }
        lines.forEach { lo = minOf(lo, it.price); hi = maxOf(hi, it.price) }
        val pad = (hi - lo) * 0.06
        lo -= pad; hi += pad
        fun y(p: Double) = ((hi - p) / (hi - lo) * size.height).toFloat()

        // grid
        repeat(5) { i ->
            val p = lo + (hi - lo) * i / 4
            drawLine(gridColor, Offset(0f, y(p)), Offset(plotW, y(p)), strokeWidth = 1f)
            label(Fmt.price(p), plotW + 4.dp.toPx(), y(p), textColor)
        }
        bands.forEach { b ->
            drawRect(b.color.copy(alpha = 0.15f), Offset(0f, y(b.high)), Size(plotW, y(b.low) - y(b.high)))
        }
        val step = plotW / candles.size
        val bodyW = (step * 0.65f).coerceAtLeast(1f)
        candles.forEachIndexed { i, c ->
            val x = i * step + step / 2
            val col = if (c.c >= c.o) tc.buy else tc.sell
            drawLine(col, Offset(x, y(c.h)), Offset(x, y(c.l)), strokeWidth = 1.2f)
            val top = y(maxOf(c.o, c.c)); val bot = y(minOf(c.o, c.c))
            drawRect(col, Offset(x - bodyW / 2, top), Size(bodyW, (bot - top).coerceAtLeast(1f)))
        }
        lines.forEach { l ->
            drawLine(l.color, Offset(0f, y(l.price)), Offset(plotW, y(l.price)), strokeWidth = 2f,
                     pathEffect = if (l.dashed) PathEffect.dashPathEffect(floatArrayOf(12f, 8f)) else null)
            label("${l.label} ${Fmt.price(l.price)}", 4.dp.toPx(), y(l.price) - 4.dp.toPx(), l.color)
        }
    }
}

private fun DrawScope.label(text: String, x: Float, y: Float, color: Color) {
    drawContext.canvas.nativeCanvas.drawText(text, x, y, android.graphics.Paint().apply {
        this.color = color.toArgb(); textSize = 10.dp.toPx(); isAntiAlias = true
    })
}
