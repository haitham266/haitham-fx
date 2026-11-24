package com.haitham.traderintelligence

import android.graphics.Bitmap
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.unit.*
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.ui.screens.*
import com.haitham.traderintelligence.ui.i18n.LocalArabic
import com.haitham.traderintelligence.ui.theme.TraderTheme
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.*
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk=[28],qualifiers="w411dp-h1040dp-420dpi",application=android.app.Application::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class IronStopsUiTest {
 @get:Rule val compose=createAndroidComposeRule<androidx.activity.ComponentActivity>()
 private val json=kotlinx.serialization.json.Json {ignoreUnknownKeys=true}
 private fun fixture(state: String)=json.decodeFromString(IronStopsCurrent.serializer(),javaClass.classLoader!!.getResourceAsStream("iron-stops/$state.json")!!.bufferedReader().readText())
 private fun render(state: String, title: String) {
  val d=fixture(state)
  compose.setContent { CompositionLocalProvider(LocalArabic provides true,LocalLayoutDirection provides LayoutDirection.Rtl) {
   TraderTheme(true) {Surface {Column(Modifier.width(411.dp)) {
    Text("بيانات تجريبية للمعاينة فقط، ليست توصية تداول",Modifier.padding(12.dp),style=MaterialTheme.typography.labelSmall)
    IronStopsContent(Result.success(d)) {}
   }}}
  }}
  compose.onNodeWithText(title).assertExists()
  compose.onNodeWithText("TP2",substring=true).assertDoesNotExist()
  compose.onNodeWithText("TP3",substring=true).assertDoesNotExist()
  if(d.state!="signal_emitted") compose.onNodeWithText("الدخول").assertDoesNotExist()
  compose.waitForIdle()
  val v=compose.activity.window.decorView
  val b=Bitmap.createBitmap(v.width,v.height,Bitmap.Config.ARGB_8888)
  compose.runOnUiThread {v.draw(android.graphics.Canvas(b))}
  File("build/visual-tests/iron-stops").apply{mkdirs()}.resolve("$state.png").outputStream().use{b.compress(Bitmap.CompressFormat.PNG,100,it)}
 }
 @Test fun waiting()=render("waiting_for_slot","بانتظار الموعد")
 @Test fun missed()=render("missed_slot","فاتت نافذة الإصدار")
 @Test fun unavailable()=render("data_unavailable","البيانات غير متاحة")
 @Test fun blockedGap()=render("blocked_gap","لم تصدر صفقة: شرط الفجوة غير مستوفٍ")
 @Test fun rejected()=render("rejected_invalid_levels","لم تصدر صفقة: مستويات غير صالحة")
 @Test fun emitted()=render("signal_emitted","شراء · XAUUSD")
 @Test fun fallbackBuy()=render("default_buy","لم يتحقق شرط المؤشر، شراء افتراضي")
 @Test fun validateMalformedAndScopedData() {
  val good=fixture("signal_emitted");val s=good.signal!!
  assertNotNull(validIronTrade(good))
  assertNull(validIronTrade(good.copy(provider_id="trend_targets")))
  assertNull(validIronTrade(good.copy(state="missed_slot")))
  assertNull(validIronTrade(good.copy(signal=s.copy(take_profits=listOf(3330.0,3340.0)))))
  assertNull(validIronTrade(good.copy(signal=s.copy(stop_loss=3400.0))))
  assertNull(validIronTrade(good.copy(signal=s.copy(entry=Double.NaN))))
  assertNull(validIronTrade(good.copy(signal=s.copy(strategy="other"))))
 }
 @Test fun channelImportedCards() {
  fun resource(n:String)=javaClass.classLoader!!.getResourceAsStream("iron-stops/$n.json")!!.bufferedReader().readText()
  val c=AppJson.decodeFromString(IronStopsCurrent.serializer(),resource("channel_current"))
  val h=AppJson.decodeFromString(IronStopsHistory.serializer(),resource("channel_history"))
  assertNotNull(validIronTrade(c))
  assertEquals(null,c.signal!!.is_default_buy)
  assertEquals(null,c.signal!!.reference_bar_open)
  assertTrue(h.trades.all { validHistoryTrade(it) })
  assertNull(validIronTrade(c.copy(signal=h.trades[1])))
  assertEquals(null,h.trades[1].targets_hit.single())
  compose.setContent { CompositionLocalProvider(LocalArabic provides true,LocalLayoutDirection provides LayoutDirection.Rtl) {
   TraderTheme(true) {Surface { IronStopsContent(Result.success(c),Result.success(h)) {} }}
  }}
  compose.onAllNodesWithText("التوصية #1").assertCountEquals(2)
  compose.onNodeWithText("العائد إلى المخاطرة").assertDoesNotExist()
  compose.onNodeWithText("الموعد القادم").assertDoesNotExist()
  fun capture(name:String) {
   compose.waitForIdle()
   val v=compose.activity.window.decorView
   val b=Bitmap.createBitmap(v.width,v.height,Bitmap.Config.ARGB_8888)
   compose.runOnUiThread {v.draw(android.graphics.Canvas(b))}
   File("build/visual-tests/iron-stops").resolve("$name.png").outputStream().use{b.compress(Bitmap.CompressFormat.PNG,100,it)}
  }
  capture("channel_open")
  compose.onNodeWithText("التوصية #2").performScrollTo()
  compose.onNodeWithText("أغلقت بربح حسب القناة").assertExists()
  compose.onAllNodesWithText("19.49",substring=true).onLast().performScrollTo()
  capture("channel_closed")
 }

}
