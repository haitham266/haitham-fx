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
    val serverUrl: String = "https://trader-intelligence.onrender.com/",
    val apiKey: String = "",
    val accountEmail: String = "",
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
    private val secure = SessionCipher(context)
    private object K {
        val session = stringPreferencesKey("session_encrypted")
        val email = stringPreferencesKey("account_email")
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
        serverUrl = this[K.url] ?: "https://trader-intelligence.onrender.com/",
        apiKey = this[K.session]?.let { runCatching { "session:" + secure.decrypt(it) }.getOrDefault("") } ?: this[K.key] ?: "",
        accountEmail = this[K.email] ?: "",
        language = this[K.lang] ?: "ar",
        theme = this[K.theme] ?: "dark",
        chartSource = this[K.chart] ?: "tv_oanda",
        lastNotificationId = this[K.lastNotif] ?: 0,
        notificationsEnabled = this[K.notifOn] ?: true,
    )

    suspend fun setSession(url: String, token: String, email: String) = context.dataStore.edit {
        it[K.url] = url; it[K.session] = secure.encrypt(token); it[K.email] = email; it.remove(K.key)
    }
    suspend fun clearSession() = context.dataStore.edit { it.remove(K.session); it.remove(K.key); it.remove(K.email) }
    suspend fun setServer(url: String, key: String) = context.dataStore.edit {
        it[K.url] = url
        if (!key.startsWith("session:")) { it[K.key] = key; it.remove(K.session); it.remove(K.email) }
    }
    suspend fun setLanguage(v: String) = context.dataStore.edit { it[K.lang] = v }
    suspend fun setTheme(v: String) = context.dataStore.edit { it[K.theme] = v }
    suspend fun setChartSource(v: String) = context.dataStore.edit { it[K.chart] = v }
    suspend fun setNotificationsEnabled(v: Boolean) = context.dataStore.edit { it[K.notifOn] = v }
    suspend fun setLastNotificationId(v: Long) = context.dataStore.edit {
        if (v > (it[K.lastNotif] ?: 0)) it[K.lastNotif] = v
    }
}
