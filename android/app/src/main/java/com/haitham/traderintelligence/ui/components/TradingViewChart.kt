package com.haitham.traderintelligence.ui.components

import android.annotation.SuppressLint
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.viewinterop.AndroidView

/** Official TradingView "Advanced Chart" embed widget (free, display-only).
 *  Prices shown come from the chosen TradingView feed (e.g. OANDA:XAUUSD or FOREXCOM:XAUUSD).
 *  The app never reads data out of this widget — analysis uses the backend's licensed feed. */
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun TradingViewChart(symbol: String, interval: String, dark: Boolean, arabic: Boolean, modifier: Modifier = Modifier) {
    val html = widgetHtml(symbol, interval, dark, arabic)
    AndroidView(
        modifier = modifier,
        factory = { ctx ->
            WebView(ctx).apply {
                settings.javaScriptEnabled = true
                settings.domStorageEnabled = true
                webViewClient = WebViewClient()
                webChromeClient = WebChromeClient()
                loadDataWithBaseURL("https://www.tradingview.com", html, "text/html", "utf-8", null)
                tag = html
            }
        },
        update = { wv ->
            if (wv.tag != html) {
                wv.tag = html
                wv.loadDataWithBaseURL("https://www.tradingview.com", html, "text/html", "utf-8", null)
            }
        },
    )
}

/** Maps our timeframes to TradingView interval codes. */
fun tvInterval(tf: String) = when (tf) {
    "M5" -> "5"; "M15" -> "15"; "M30" -> "30"; "H1" -> "60"; "H4" -> "240"
    "D1" -> "D"; "W1" -> "W"; "MN" -> "M"; else -> "60"
}

internal fun widgetHtml(symbol: String, interval: String, dark: Boolean, arabic: Boolean): String {
    val bg = if (dark) "#0B0B12" else "#FFFFFF"
    val config = """
        {"autosize": true, "symbol": "$symbol", "interval": "$interval", "timezone": "Etc/UTC",
         "theme": "${if (dark) "dark" else "light"}", "style": "1", "locale": "${if (arabic) "ar_AE" else "en"}",
         "backgroundColor": "$bg", "allow_symbol_change": true, "hide_side_toolbar": false,
         "studies": ["STD;EMA", "STD;RSI", "STD;MACD"], "support_host": "https://www.tradingview.com"}
    """.trimIndent()
    return """
        <!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
        <style>html,body{margin:0;height:100%;background:$bg}.tradingview-widget-container{height:100%;width:100%}</style>
        </head><body>
        <div class="tradingview-widget-container"><div class="tradingview-widget-container__widget" style="height:100%;width:100%"></div></div>
        <script type="text/javascript" src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>
        $config
        </script></body></html>
    """.trimIndent()
}
