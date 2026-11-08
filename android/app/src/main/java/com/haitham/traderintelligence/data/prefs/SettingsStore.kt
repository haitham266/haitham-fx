package com.haitham.traderintelligence.data.prefs

import android.content.Context
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map

private val Context.dataStore by preferencesDataStore(name = "app_prefs")

data class LocalPrefs(
    val serverUrl: String = "",
    val apiKey: String = "",
    val language: String = "ar",      // ar | en
    val theme: String = "dark",       // dark | light | system
    val chartSource: String = "tv_oanda",
    val lastNotificationId: Long = 0,
    val notificationsEnabled: Boolean = true,
) {
    val configured get() = serverUrl.isNotBlank() && apiKey.isNotBlank()
}

/** Device-only preferences. Broker keys never live here — only the URL + app token of YOUR server. */
class SettingsStore(private val context: Context) {
    private object K {
        val url = stringPreferencesKey("server_url")
        val key = stringPreferencesKey("api_key")
        val lang = stringPreferencesKey("language")
        val theme = stringPreferencesKey("theme")
        val chart = stringPreferencesKey("chart_source")
        val lastNotif = longPreferencesKey("last_notification_id")
        val notifOn = booleanPreferencesKey("notifications_enabled")
    }

    val prefs: Flow<LocalPrefs> = context.dataStore.data.map { it.toPrefs() }

    suspend fun current(): LocalPrefs = prefs.first()

    private fun Preferences.toPrefs() = LocalPrefs(
        serverUrl = this[K.url] ?: "",
        apiKey = this[K.key] ?: "",
        language = this[K.lang] ?: "ar",
        theme = this[K.theme] ?: "dark",
        chartSource = this[K.chart] ?: "tv_oanda",
        lastNotificationId = this[K.lastNotif] ?: 0,
        notificationsEnabled = this[K.notifOn] ?: true,
    )

    suspend fun setServer(url: String, key: String) = context.dataStore.edit {
        it[K.url] = url; it[K.key] = key
    }
    suspend fun setLanguage(v: String) = context.dataStore.edit { it[K.lang] = v }
    suspend fun setTheme(v: String) = context.dataStore.edit { it[K.theme] = v }
    suspend fun setChartSource(v: String) = context.dataStore.edit { it[K.chart] = v }
    suspend fun setNotificationsEnabled(v: Boolean) = context.dataStore.edit { it[K.notifOn] = v }
    suspend fun setLastNotificationId(v: Long) = context.dataStore.edit {
        if (v > (it[K.lastNotif] ?: 0)) it[K.lastNotif] = v
    }
}
