package com.haitham.traderintelligence.ui

import java.time.Duration
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.abs

object Fmt {
    /** Decimals adapted to the instrument's price scale (gold 2, JPY 3, majors 5). */
    fun price(v: Double?): String {
        if (v == null || v.isNaN()) return "—"
        val a = abs(v)
        val d = when { a >= 1000 -> 2; a >= 50 -> 3; a >= 10 -> 4; else -> 5 }
        return String.format(Locale.US, "%,.${d}f", v)
    }

    fun num(v: Double?, d: Int = 2): String =
        if (v == null || v.isNaN()) "—" else String.format(Locale.US, "%,.${d}f", v)

    fun signed(v: Double?, d: Int = 2): String =
        if (v == null) "—" else (if (v > 0) "+" else "") + String.format(Locale.US, "%,.${d}f", v)

    fun parse(iso: String?): Instant? = runCatching { OffsetDateTime.parse(iso).toInstant() }.getOrNull()

    private val dt = DateTimeFormatter.ofPattern("dd/MM HH:mm", Locale.US)
    private val full = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm", Locale.US)

    fun time(iso: String?, zone: ZoneId = ZoneId.systemDefault()): String =
        parse(iso)?.atZone(zone)?.format(dt) ?: "—"

    fun fullTime(iso: String?, zone: ZoneId = ZoneId.systemDefault()): String =
        parse(iso)?.atZone(zone)?.format(full) ?: "—"

    fun fullTime(epochMs: Long, zone: ZoneId = ZoneId.systemDefault()): String =
        Instant.ofEpochMilli(epochMs).atZone(zone).format(full)

    fun ago(from: Instant?, ar: Boolean, now: Instant = Instant.now()): String {
        if (from == null) return "—"
        val m = Duration.between(from, now).toMinutes()
        return when {
            m < 1 -> if (ar) "الآن" else "just now"
            m < 60 -> if (ar) "منذ $m د" else "${m}m ago"
            m < 1440 -> if (ar) "منذ ${m / 60} س" else "${m / 60}h ago"
            else -> if (ar) "منذ ${m / 1440} يوم" else "${m / 1440}d ago"
        }
    }

    fun pipsBetween(a: Double, b: Double, pip: Double) = abs(a - b) / pip
}
