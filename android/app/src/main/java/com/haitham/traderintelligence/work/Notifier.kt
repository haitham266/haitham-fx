package com.haitham.traderintelligence.work

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.haitham.traderintelligence.MainActivity
import com.haitham.traderintelligence.R
import com.haitham.traderintelligence.data.remote.AppNotification

object Notifier {
    const val CH_SIGNALS = "signals"
    const val CH_TRADES = "trades"
    const val CH_NEWS = "news"
    const val EXTRA_SIGNAL_ID = "signal_id"
    const val EXTRA_PROVIDER_ID = "provider_id"

    fun createChannels(context: Context) {
        val nm = context.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH_SIGNALS, "فرص التداول / Trade ideas", NotificationManager.IMPORTANCE_HIGH))
        nm.createNotificationChannel(NotificationChannel(CH_TRADES, "متابعة الصفقات / Trade updates", NotificationManager.IMPORTANCE_HIGH))
        nm.createNotificationChannel(NotificationChannel(CH_NEWS, "الأخبار الاقتصادية / Economic news", NotificationManager.IMPORTANCE_DEFAULT))
    }

    fun channelFor(kind: String) = when (kind) {
        "NEW_SIGNAL", "CONFIRMED" -> CH_SIGNALS
        "NEWS" -> CH_NEWS
        else -> CH_TRADES
    }

    fun canPost(context: Context) = Build.VERSION.SDK_INT < 33 ||
        ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    fun show(context: Context, n: AppNotification) {
        if (!canPost(context)) return
        val intent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            val route=notificationDestination(n.provider_id,n.signal_id)
            route.providerId?.let { putExtra(EXTRA_PROVIDER_ID,it) }
            route.signalId?.let { putExtra(EXTRA_SIGNAL_ID,it) }
        }
        val pi = PendingIntent.getActivity(context, n.id.toInt(), intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val notif = NotificationCompat.Builder(context, channelFor(n.kind))
            .setSmallIcon(R.drawable.ic_stat_notify)
            .setContentTitle(n.title)
            .setContentText(n.body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(n.body))
            .setAutoCancel(true)
            .setContentIntent(pi)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .build()
        try {
            NotificationManagerCompat.from(context).notify(n.id.toInt(), notif)
        } catch (_: SecurityException) { /* permission revoked meanwhile */ }
    }
}

/** Explicit unknown providers fail closed; a missing provider retains legacy Target links. */
data class NotificationDestination(val providerId:String?,val signalId:Long?)
fun notificationDestination(providerId:String?,signalId:Long?):NotificationDestination = when(providerId) {
    "haitham_iron_stops" -> NotificationDestination("haitham_iron_stops",null)
    "trend_targets", "haitham-target-trend" -> NotificationDestination("haitham-target-trend",signalId?.takeIf {it>0})
    null -> if(signalId!=null && signalId>0) NotificationDestination("haitham-target-trend",signalId) else NotificationDestination(null,null)
    else -> NotificationDestination(null,null)
}
