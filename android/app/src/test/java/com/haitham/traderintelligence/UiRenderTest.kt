package com.haitham.traderintelligence

import android.graphics.Bitmap
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.ui.components.*
import com.haitham.traderintelligence.ui.screens.PerformanceTiles
import com.haitham.traderintelligence.ui.i18n.LocalArabic
import com.haitham.traderintelligence.ui.theme.TraderTheme
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [28], qualifiers = "w411dp-h891dp-420dpi", application = android.app.Application::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@org.robolectric.annotation.LooperMode(org.robolectric.annotation.LooperMode.Mode.PAUSED)
class UiRenderTest {
    @get:Rule val compose = createAndroidComposeRule<androidx.activity.ComponentActivity>()
    private fun save(name: String) {
        compose.waitForIdle()
        val view = compose.activity.window.decorView
        val bitmap = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
        compose.runOnUiThread { view.draw(android.graphics.Canvas(bitmap)) }
        File(System.getenv("TI_RENDER_DIR") ?: "build/visual-tests").apply { mkdirs() }.resolve(name + ".png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }
    @Test fun signalCard() {
        compose.setContent {
            CompositionLocalProvider(LocalArabic provides true, LocalLayoutDirection provides LayoutDirection.Rtl) {
                TraderTheme(true) { Surface {
                    Column(Modifier.width(411.dp).padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                        Text("التوصيات", style = MaterialTheme.typography.headlineSmall)
                        FilterChip(true, {}, { Text("Haitham Target Trend") })
                        Text("بيانات تجريبية لمعاينة التصميم", style = MaterialTheme.typography.labelSmall)
                        SignalCard(Signal(1,"XAUUSD","BUY","M15","ACTIVE","A",73.0,3945.0,3932.68,3898.96,
                            take_profits=listOf(3942.796,3956.284,3966.4),issued_at="2026-11-24T08:00:00Z",expires_at="2026-11-25T08:00:00Z",
                            strategy="trend_targets",targets_hit=listOf(true,false,false))) {}
                    }
                } }
            }
        }
        compose.onNodeWithText("TP1  ✔").assertExists()
        compose.onNodeWithText("TP3").assertExists()
        save("verified-signal-card")
    }
    @Test fun statistics() {
        compose.setContent {
            CompositionLocalProvider(LocalArabic provides true, LocalLayoutDirection provides LayoutDirection.Rtl) {
                TraderTheme(true) { Surface {
                    Column(Modifier.width(411.dp).padding(16.dp), verticalArrangement=Arrangement.spacedBy(12.dp)) {
                        Text("الإحصائيات", style=MaterialTheme.typography.headlineSmall)
                        Row(horizontalArrangement=Arrangement.spacedBy(6.dp)) {
                            listOf("الكل", "الذهب", "البيتكوين", "النفط").forEach { label -> FilterChip(label=="الذهب", {}, {Text(label)}) }
                        }
                        Text("بيانات تجريبية لمعاينة التصميم", style=MaterialTheme.typography.labelSmall)
                        PerformanceTiles(Performance(filled=17,wins=14,losses=3,win_rate=82.35,total_r=16.08,net_money=1608.0,expectancy_r=0.946,max_drawdown_r=2.14))
                    }
                } }
            }
        }
        compose.onNodeWithText("\u200E82.35%").assertExists()
        save("verified-statistics")
    }
    @Test fun login() {
        compose.setContent {
            CompositionLocalProvider(LocalArabic provides true, LocalLayoutDirection provides LayoutDirection.Rtl) {
                TraderTheme(true) { Surface { com.haitham.traderintelligence.ui.screens.LoginScreen(com.haitham.traderintelligence.data.prefs.SettingsStore(compose.activity)) } }
            }
        }
        compose.onNodeWithText("تسجيل الدخول").assertExists()
        save("verified-login")
    }

    @org.junit.Ignore("Robolectric dialog-window idle loop; validate on device before release")
    @Test fun passwordReset() {
        compose.setContent {
            CompositionLocalProvider(LocalArabic provides true, LocalLayoutDirection provides LayoutDirection.Rtl) {
                TraderTheme(true) { PasswordResetDialog("https://trader-intelligence.onrender.com/", "") {} }
            }
        }
        compose.onNodeWithText("استعادة كلمة المرور").assertExists()
        save("verified-password-reset")
    }

    private fun chartPreview(direction: String) {
        val data = kotlinx.serialization.json.Json { ignoreUnknownKeys = true }
        val raw = javaClass.classLoader!!.getResourceAsStream("chart-$direction.json")!!.bufferedReader().readText()
        val obj = data.parseToJsonElement(raw) as kotlinx.serialization.json.JsonObject
        val signal = data.decodeFromJsonElement(Signal.serializer(), obj.getValue("signal"))
        val chart = data.decodeFromJsonElement(SignalChartSnapshot.serializer(), obj.getValue("chart"))
        compose.setContent {
            CompositionLocalProvider(LocalArabic provides true, LocalLayoutDirection provides LayoutDirection.Rtl) {
                TraderTheme(true) { Surface {
                    Column(Modifier.width(411.dp).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        BrandHeader(compact = true)
                        Text("تفاصيل الصفقة · " + if(direction == "buy") "شراء" else "بيع", style = MaterialTheme.typography.headlineSmall)
                        Text("بيانات تجريبية لمعاينة التصميم، ليست توصية تداول", style = MaterialTheme.typography.labelSmall)
                        SignalChartPanel(signal, Result.success(chart)) {}
                        Text("Haitham Target Trend · TP1 / TP2 / TP3", style = MaterialTheme.typography.labelSmall)
                    }
                } }
            }
        }
        compose.onNodeWithText("شارت الإشارة").assertExists()
        save("signal-chart-$direction")
    }
    @Test fun chartBuy() = chartPreview("buy")
    @Test fun chartSell() = chartPreview("sell")

    @Test fun chartOldSignal() {
        val signal = Signal(1,"XAUUSD","BUY","H1","ACTIVE","A",75.0,200.0,199.0,195.0,
            take_profits=listOf(203.0,207.0,211.0),issued_at="2026-11-24T08:00:00Z",expires_at="2026-11-25T08:00:00Z")
        compose.setContent { CompositionLocalProvider(LocalArabic provides true, LocalLayoutDirection provides LayoutDirection.Rtl) {
            TraderTheme(true) { Surface { Column(Modifier.width(411.dp).padding(16.dp)) {
                SignalChartPanel(signal, Result.success(SignalChartSnapshot())) {}
            } } }
        } }
        compose.onNodeWithText("الشارت غير متاح لهذه الإشارة القديمة. يُحفظ مع الإشارات الجديدة فقط.").assertExists()
        save("signal-chart-unavailable")
    }

    @Test fun currentSetup() {
        val json = kotlinx.serialization.json.Json { ignoreUnknownKeys = true }
        val raw=javaClass.classLoader!!.getResourceAsStream("current-setup.json")!!.bufferedReader().readText()
        val setup=json.decodeFromString(CurrentSetup.serializer(),raw)
        compose.setContent { CompositionLocalProvider(LocalArabic provides true, LocalLayoutDirection provides LayoutDirection.Rtl) {
            TraderTheme(true) { Surface { Column(Modifier.width(411.dp)) {
                Text("بيانات تجريبية لمعاينة التصميم، ليست توصية تداول",Modifier.padding(16.dp),style=MaterialTheme.typography.labelSmall)
                CurrentSetupView(Result.success(CurrentSetups(setups=listOf(setup))),networkChart=false) {}
            } } }
        } }
        compose.onNodeWithText("الصفقة الحالية للمؤشر · الذهب").assertExists()
        save("current-setup")
    }

    @Test fun providersPicker() {
        var selected: String? = null
        compose.setContent { CompositionLocalProvider(LocalArabic provides true, LocalLayoutDirection provides LayoutDirection.Rtl) {
            TraderTheme(true) { Surface {
                com.haitham.traderintelligence.ui.screens.SignalProvidersScreen(com.haitham.traderintelligence.ui.SIGNAL_PROVIDERS) { selected=it }
            } }
        } }
        compose.onNodeWithText("مزودو الإشارات").assertExists()
        compose.onNodeWithText("Haitham Target Trend").assertExists()
        save("signal-providers")
        compose.onAllNodesWithText("فتح المزود")[0].performClick()
        org.junit.Assert.assertEquals("haitham-target-trend",selected)
    }
    @Test fun providerRegistryIsExtensible() {
        val first=com.haitham.traderintelligence.ui.SIGNAL_PROVIDERS.first()
        val second=first.copy(id="test-only-second-provider",name="TEST FIXTURE SECOND",methodKeys=setOf("fixture"))
        var selected: String?=null
        compose.setContent { TraderTheme(true) { Surface {
            com.haitham.traderintelligence.ui.screens.SignalProvidersScreen(listOf(first,second)) { selected=it }
        } } }
        compose.onNodeWithText("TEST FIXTURE SECOND").performClick()
        org.junit.Assert.assertEquals(second.id,selected)
    }

    private fun targetOverlayPreview(buy: Boolean) {
        val entry=3615.15;val stop=if(buy)3585.47 else 3644.83
        val targets=if(buy) listOf(3660.53,3705.91,3751.29) else listOf(3569.77,3524.39,3479.01)
        val bars=(0..46).map { i ->
            val base=3634.0-i*.40+kotlin.math.sin(i*.8)*3.8
            SignalChartBar(1795520400L+i*900,base,base+3.5,base-4,base+kotlin.math.cos(i*1.7)*3)
        }
        val signal=Signal(1,"XAUUSD",if(buy)"BUY" else "SELL","M15","ACTIVE","A",75.0,3614.91,entry,stop,
            take_profits=targets,issued_at="2026-11-24T12:00:00Z",expires_at="2026-11-25T12:00:00Z",strategy="trend_targets")
        val chart=SignalChartSnapshot(available=true,symbol="XAUUSD",timeframe="M15",source="synthetic preview",signal_time=bars[39].t,candles=bars)
        compose.setContent { CompositionLocalProvider(LocalArabic provides true,LocalLayoutDirection provides LayoutDirection.Rtl) {
            TraderTheme(true) {Surface {Column(Modifier.width(411.dp).padding(12.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
                Text("Haitham Target Trend",style=MaterialTheme.typography.titleLarge)
                Text("معاينة تصميم فقط، شموع وأسعار تجريبية",color=MaterialTheme.colorScheme.error)
                Row(horizontalArrangement=Arrangement.spacedBy(5.dp)) {
                    listOf("M5","M15","M30","H1","H4").forEach { tf -> FilterChip(tf=="M15",{},{Text(tf)}) }
                }
                Text("XAUUSD · M15 · "+if(buy)"BUY" else "SELL")
                Text("السعر الحالي التجريبي: 3614.91 · 18:04:00 UTC+3")
                Text(if(buy) "خسارة سعرية عائمة: 0.24 = 24 نقطة*" else "ربح سعري عائم: 0.24 = 24 نقطة*")
                Text("* افتراض للمعاينة: النقطة 0.01، ليست أرباح حساب أو نتيجة مغلقة.",style=MaterialTheme.typography.labelSmall)
                SignalSnapshotCanvas(signal,chart,previewMid=3614.91)
                Text("E الدخول · SL وقف الخسارة · 1 / 2 / 3 الأهداف")
                Text("أحمر: منطقة المخاطرة · أخضر: منطقة العائد")
                Text("الخطوط ثابتة للتوصية، وليست أوامر تداول.")
                Text("المعاينة ليست مباشرة.",style=MaterialTheme.typography.labelSmall)
            }}}
        }}
        save(if(buy)"target-overlay-buy" else "target-overlay-sell")
    }
    @Test fun targetOverlaySell()=targetOverlayPreview(false)
    @Test fun targetOverlayBuy()=targetOverlayPreview(true)

    @Test fun ironOverlayPreview() {
        val bars=(0..46).map { i ->
            val p=3604.0-i*.25+kotlin.math.sin(i*.6)*5
            SignalChartBar(1795520400L+i*1800,p,p+4,p-4,p+kotlin.math.cos(i.toDouble())*2)
        }
        val signal=Signal(1,"XAUUSD","SELL","M30","ACTIVE","",0.0,3591.56,3591.56,3695.05,
            take_profits=listOf(3539.81),issued_at="",expires_at="",strategy="haitham_iron_stops")
        val chart=SignalChartSnapshot(available=true,symbol="XAUUSD",timeframe="M30",source="synthetic preview",signal_time=bars[39].t,candles=bars)
        compose.setContent { CompositionLocalProvider(LocalArabic provides true,LocalLayoutDirection provides LayoutDirection.Rtl) {
            TraderTheme(true) {Surface {Column(Modifier.width(411.dp).padding(12.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
                Text("Haitham Iron Stops",style=MaterialTheme.typography.titleLarge)
                Text("معاينة تصميم، الشموع تجريبية وليست مباشرة",color=MaterialTheme.colorScheme.error)
                Text("من الروبوت عبر Telegram")
                Text("التوصية #1 · مفتوحة حسب المصدر · SELL")
                Text("المستويات من قناة المالك، وليست حساباً مباشراً.")
                Text("السعر الحالي والربح العائم غير متاحين دون مصدر موثق.")
                SignalSnapshotCanvas(signal,chart)
                Text("E الدخول · SL وقف الخسارة · 1 الهدف")
                Text("وقت القناة، المنطقة الزمنية غير مؤكدة")
                Text("2026-11-23 05:00:00")
                Text("الحالة حسب المالك، وليست أداء حساب مستقلاً تم التحقق منه.",style=MaterialTheme.typography.labelSmall)
            }}}
        }}
        save("iron-overlay-preview")
    }

    private fun productionChart(iron:Boolean) {
        fun raw(n:String)=javaClass.classLoader!!.getResourceAsStream(n)!!.bufferedReader().readText()
        val setup=AppJson.decodeFromString(CurrentSetup.serializer(),raw("production-current-M15.json"))
        val seed=AppJson.decodeFromString(IronStopsCurrent.serializer(),raw("production-iron.json")).signal!!
        val signal=if(iron) Signal(0,"XAUUSD",seed.direction,"M30","WATCH","",0.0,seed.entry,seed.entry,seed.stop_loss,
            take_profits=seed.take_profits,issued_at="",expires_at="",strategy="haitham_iron_stops")
            else Signal(0,"XAUUSD",setup.direction,setup.timeframe,"WATCH","",0.0,setup.entry,setup.entry,setup.stop_loss,
            take_profits=setup.take_profits,issued_at=setup.as_of,expires_at="",strategy="trend_targets")
        val series=CandleSeries("XAUUSD",setup.timeframe,setup.source,setup.stale,"2026-11-24T16:01:06.163609Z",
            setup.chart.candles.map { Candle(it.t,it.o,it.h,it.l,it.c) })
        org.junit.Assert.assertTrue(validClosedSeries(signal.copy(timeframe="M15"),series))
        org.junit.Assert.assertFalse(validClosedSeries(signal.copy(timeframe="M30"),series))
        compose.setContent { CompositionLocalProvider(LocalArabic provides true,LocalLayoutDirection provides LayoutDirection.Rtl) {
            TraderTheme(true) {Surface {Column(Modifier.width(411.dp).padding(12.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
                Text(if(iron)"Haitham Iron Stops" else "Haitham Target Trend",style=MaterialTheme.typography.titleLarge)
                Text("فحص عرض من بيانات الإنتاج المخزنة، ليس التقاطاً مباشراً",style=MaterialTheme.typography.labelSmall)
                if(iron) {
                    Text("من الروبوت عبر Telegram · التوصية #1")
                    Text("مفتوحة حسب المصدر، مستويات من سجل المالك.")
                }
                ClosedCandleChartContent(signal,if(iron)Result.failure(Exception()) else Result.success(series)) {}
            }}}
        }}
        save(if(iron)"production-iron-levels" else "production-target-chart")
    }
    @Test fun productionTargetChart()=productionChart(false)
    @Test fun productionIronLevels()=productionChart(true)

    @Test fun aboutUpdatesPreview() {
        compose.setContent { CompositionLocalProvider(LocalArabic provides true,LocalLayoutDirection provides LayoutDirection.Rtl) {
            TraderTheme(true) {Surface {Column(Modifier.width(411.dp).padding(16.dp)) {
                Text("حول التطبيق والتحديثات",style=MaterialTheme.typography.labelSmall)
                AboutUpdateContent(Result.success(AppVersion(BuildConfig.VERSION_CODE,BuildConfig.VERSION_NAME)),false,{},{})
            }}}
        }}
        compose.onNodeWithText("التحقق من التحديثات").assertExists()
        compose.onNodeWithText("أنت على أحدث إصدار منشور").assertExists()
        save("about-updates-review")
    }
    @Test fun ironStatsPreview() {
        val raw=javaClass.classLoader!!.getResourceAsStream("iron-stops/channel_history.json")!!.bufferedReader().readText()
        val h=AppJson.decodeFromString(IronStopsHistory.serializer(),raw)
        val summary=com.haitham.traderintelligence.ui.screens.summarizeIron(h)
        org.junit.Assert.assertEquals(2,summary.total)
        org.junit.Assert.assertEquals(1,summary.open)
        org.junit.Assert.assertEquals(1,summary.closed)
        org.junit.Assert.assertEquals(194.9,summary.points!!,0.001)
        org.junit.Assert.assertEquals(2,com.haitham.traderintelligence.ui.screens.summarizeIron(h.copy(trades=h.trades+h.trades)).total)
        org.junit.Assert.assertEquals(0,com.haitham.traderintelligence.ui.screens.summarizeIron(h.copy(provider_id="other")).total)
        compose.setContent { CompositionLocalProvider(LocalArabic provides true,LocalLayoutDirection provides LayoutDirection.Rtl) {
            TraderTheme(true) {Surface {Column(Modifier.width(411.dp).padding(16.dp)) {
                Text("معاينة من سجل القناة المتاح، ليست أداء حساب",style=MaterialTheme.typography.labelSmall)
                com.haitham.traderintelligence.ui.screens.IronHistoryStats(h)
            }}}
        }}
        compose.onNodeWithText("ملخص سجل القناة").assertExists()
        save("iron-stats-review")
    }

}
