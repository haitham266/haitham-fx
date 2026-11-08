package com.haitham.traderintelligence.work

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.haitham.traderintelligence.TraderApp
import com.haitham.traderintelligence.data.local.SeenNotification
import java.util.concurrent.TimeUnit

/** Pulls new notifications from the server (every 15 min — Android's minimum for background work)
 *  and shows each one exactly once. While the app is open, the same sync runs every 30 s. */
class NotificationWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result {
        val app = applicationContext as TraderApp
        return if (sync(app)) Result.success() else Result.retry()
    }

    companion object {
        private const val NAME = "notification-sync"

        fun schedule(context: Context) {
            val req = PeriodicWorkRequestBuilder<NotificationWorker>(15, TimeUnit.MINUTES)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(NAME, ExistingPeriodicWorkPolicy.KEEP, req)
        }

        /** Returns false on a transient failure. Safe to call concurrently: ids are de-duplicated in Room. */
        suspend fun sync(app: TraderApp): Boolean {
            val c = app.container
            val prefs = c.settings.current()
            if (!prefs.configured) return true
            val list = c.repository.newNotifications(prefs.lastNotificationId).getOrElse { return false }
            val now = System.currentTimeMillis()
            // first sync after connecting a server: mark history as seen instead of flooding the user
            val firstSync = prefs.lastNotificationId == 0L
            for (n in list.sortedBy { it.id }) {
                val inserted = c.database.seen().markSeen(SeenNotification(n.id, now))
                if (inserted != -1L && prefs.notificationsEnabled && !firstSync) Notifier.show(app, n)
                c.settings.setLastNotificationId(n.id)
            }
            c.database.seen().prune(now - TimeUnit.DAYS.toMillis(30))
            return true
        }
    }
}
