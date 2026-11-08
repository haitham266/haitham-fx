package com.haitham.traderintelligence.ui.i18n

import androidx.compose.runtime.Composable
import androidx.compose.runtime.staticCompositionLocalOf

/** Language is chosen in Settings (Arabic default). Layout direction follows it (RTL for Arabic). */
val LocalArabic = staticCompositionLocalOf { true }

@Composable
fun tr(ar: String, en: String): String = if (LocalArabic.current) ar else en

object Labels {
    fun status(s: String, ar: Boolean) = when (s) {
        "CONFIRMED" -> if (ar) "مؤكدة" else "Confirmed"
        "PENDING" -> if (ar) "تنتظر التأكيد" else "Awaiting confirmation"
        "WATCH" -> if (ar) "مراقبة" else "Watch only"
        "ACTIVE" -> if (ar) "مفعّلة" else "Active"
        "CLOSED" -> if (ar) "مغلقة" else "Closed"
        "CANCELLED" -> if (ar) "ملغاة" else "Cancelled"
        "EXPIRED" -> if (ar) "منتهية" else "Expired"
        else -> s
    }

    fun direction(d: String, ar: Boolean) = when (d) {
        "BUY" -> if (ar) "شراء" else "BUY"
        "SELL" -> if (ar) "بيع" else "SELL"
        else -> d
    }

    fun trend(t: String?, ar: Boolean) = when (t) {
        "UP" -> if (ar) "صاعد" else "Up"
        "DOWN" -> if (ar) "هابط" else "Down"
        "RANGE" -> if (ar) "عرضي" else "Range"
        else -> if (ar) "غير محدد" else "n/a"
    }

    fun impact(i: String, ar: Boolean) = when (i) {
        "HIGH" -> if (ar) "عالي" else "High"
        "MEDIUM" -> if (ar) "متوسط" else "Medium"
        else -> if (ar) "منخفض" else "Low"
    }

    fun scorePart(k: String, ar: Boolean) = when (k) {
        "mtf_alignment" -> if (ar) "توافق الأطر الزمنية" else "Timeframe alignment"
        "structure" -> if (ar) "هيكل السوق" else "Market structure"
        "liquidity_zones" -> if (ar) "السيولة والعرض والطلب" else "Liquidity & zones"
        "indicators" -> if (ar) "المؤشرات الفنية" else "Indicators"
        "fundamentals" -> if (ar) "الأخبار والأساسيات" else "News & fundamentals"
        "risk_reward" -> if (ar) "العائد إلى المخاطرة" else "Risk / reward"
        else -> k
    }

    fun event(k: String, ar: Boolean) = when (k) {
        "ENTRY_ZONE" -> if (ar) "وصل لمنطقة الدخول" else "Reached entry zone"
        "FILLED" -> if (ar) "تم الدخول" else "Filled"
        "NEAR_STOP" -> if (ar) "اقترب من الوقف" else "Near stop"
        "TP1", "TP2", "TP3" -> if (ar) "تحقق $k" else "$k hit"
        "STOP" -> if (ar) "ضرب الوقف" else "Stopped out"
        "BREAKEVEN" -> if (ar) "خروج على الدخول" else "Breakeven exit"
        "CANCELLED" -> if (ar) "أُلغيت" else "Cancelled"
        "EXPIRED" -> if (ar) "انتهت" else "Expired"
        "MARKET_CLOSE" -> if (ar) "إغلاق بالسوق" else "Closed at market"
        else -> k
    }

    fun error(code: String, ar: Boolean) = when (code) {
        "NOT_CONFIGURED" -> if (ar) "أدخل عنوان الخادم ومفتاح التطبيق من الإعدادات" else "Set the server URL and app key in Settings"
        "UNAUTHORIZED" -> if (ar) "مفتاح التطبيق غير صحيح" else "Wrong app key"
        "OFFLINE" -> if (ar) "تعذر الاتصال بالخادم — تأكد أن اللابتوب يعمل وعلى نفس الشبكة" else "Cannot reach the server"
        else -> code
    }
}
