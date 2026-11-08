package com.haitham.traderintelligence

import com.haitham.traderintelligence.data.TraderRepositoryImpl
import com.haitham.traderintelligence.data.remote.ApiFactory
import com.haitham.traderintelligence.data.remote.AppJson
import com.haitham.traderintelligence.data.remote.Dashboard
import com.haitham.traderintelligence.data.remote.Signal
import com.haitham.traderintelligence.ui.Fmt
import com.haitham.traderintelligence.ui.components.inline
import com.haitham.traderintelligence.ui.components.tvInterval
import com.haitham.traderintelligence.ui.components.widgetHtml
import com.haitham.traderintelligence.ui.screens.defaultTvSymbol
import com.haitham.traderintelligence.ui.screens.parseNumber
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException
import java.time.Instant

class FormatTest {
    @Test fun priceDecimalsFollowScale() {
        assertEquals("3,932.68", Fmt.price(3932.68))
        assertEquals("150.123", Fmt.price(150.1234))
        assertEquals("1.08455", Fmt.price(1.084553))
        assertEquals("—", Fmt.price(null))
    }

    @Test fun signedNumbers() {
        assertEquals("+1.50", Fmt.signed(1.5))
        assertEquals("-2.00", Fmt.signed(-2.0))
    }

    @Test fun agoIsLocalised() {
        val now = Instant.parse("2026-11-08T12:00:00Z")
        assertEquals("منذ 5 د", Fmt.ago(Instant.parse("2026-11-08T11:55:00Z"), true, now))
        assertEquals("2h ago", Fmt.ago(Instant.parse("2026-11-08T10:00:00Z"), false, now))
    }
}

class InputTest {
    @Test fun parsesArabicDigitsAndComma() {
        assertEquals(3932.68, parseNumber("٣٩٣٢٫٦٨")!!, 1e-9)
        assertEquals(1.5, parseNumber("1,5")!!, 1e-9)
        assertNull(parseNumber("abc"))
    }

    @Test fun normalisesServerUrl() {
        assertEquals("http://192.168.1.10:8000/", ApiFactory.normalizeBaseUrl("192.168.1.10:8000"))
        assertEquals("https://x.ts.net/", ApiFactory.normalizeBaseUrl("https://x.ts.net"))
        assertNull(ApiFactory.normalizeBaseUrl("   "))
    }

    @Test fun errorCodes() {
        assertEquals("OFFLINE", TraderRepositoryImpl.errorMessage(IOException("x")))
    }
}

class JsonTest {
    @Test fun parsesBackendSignalAndIgnoresUnknownFields() {
        val json = """{"id":7,"symbol":"XAUUSD","direction":"BUY","timeframe":"H1","status":"PENDING","grade":"A",
          "score":78.5,"market_price":3940.1,"entry":3932.68,"stop_loss":3898.96,"take_profits":[3950,3970,4000],
          "risk_reward":[0.51,1.1,2.0],"score_breakdown":{"total":78.5,"grade":"A","parts":{"structure":{"score":14,"max":20}},"notes":[]},
          "issued_at":"2026-11-08T10:00:00+00:00","expires_at":"2026-11-09T10:00:00+00:00","data_source":"oanda",
          "filled_at":null,"result_r":null,"brand_new_field":123}"""
        val s = AppJson.decodeFromString(Signal.serializer(), json)
        assertTrue(s.isBuy)
        assertEquals(3, s.take_profits.size)
        assertEquals(20.0, s.score_breakdown!!.parts["structure"]!!.max, 0.0)
        assertNull(s.result_r)
    }

    @Test fun emptyDashboard() {
        val d = AppJson.decodeFromString(Dashboard.serializer(),
            """{"market":{"fx_open":true},"today":{"total":0,"buy":0,"sell":0,"watch":0},"strongest":null,
               "performance_30d":{"signals":0,"filled":0,"profit_factor":null},"biases":[]}""")
        assertNull(d.strongest)
        assertTrue(d.market.fx_open)
    }
}

class ChartTest {
    @Test fun tradingViewWidgetUsesChosenFeed() {
        assertEquals("OANDA:XAUUSD", defaultTvSymbol("XAUUSD", "tv_oanda"))
        assertEquals("FOREXCOM:NSXUSD", defaultTvSymbol("NAS100", "tv_forexcom"))
        assertEquals("240", tvInterval("H4"))
        val html = widgetHtml("FOREXCOM:XAUUSD", "60", dark = true, arabic = true)
        assertTrue(html.contains("\"symbol\": \"FOREXCOM:XAUUSD\""))
        assertTrue(html.contains("ar_AE"))
    }

    @Test fun markdownInline() {
        assertEquals("a bold c", inline("a **bold** c").text)
        assertEquals("x *y", inline("x *y").text)
    }
}
