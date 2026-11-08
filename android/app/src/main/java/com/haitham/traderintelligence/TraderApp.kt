package com.haitham.traderintelligence

import android.app.Application
import com.haitham.traderintelligence.work.NotificationWorker
import com.haitham.traderintelligence.work.Notifier

class TraderApp : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
        Notifier.createChannels(this)
        NotificationWorker.schedule(this)
    }
}
