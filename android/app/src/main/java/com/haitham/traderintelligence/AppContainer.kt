package com.haitham.traderintelligence

import android.content.Context
import com.haitham.traderintelligence.data.TraderRepositoryImpl
import com.haitham.traderintelligence.data.local.AppDatabase
import com.haitham.traderintelligence.data.prefs.SettingsStore
import com.haitham.traderintelligence.domain.TraderRepository

/** Manual dependency injection: one place that wires data sources to the domain interface. */
class AppContainer(context: Context) {
    val settings = SettingsStore(context)
    val database = AppDatabase.build(context)
    val repository: TraderRepository = TraderRepositoryImpl(settings, database)
}
