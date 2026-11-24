package com.haitham.traderintelligence.data.remote

import com.haitham.traderintelligence.BuildConfig
import kotlinx.serialization.json.Json
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import java.util.concurrent.TimeUnit

val AppJson = Json {
    ignoreUnknownKeys = true
    explicitNulls = false
    coerceInputValues = true
    encodeDefaults = true
}

object ApiFactory {
    /** Normalises what the user typed: "192.168.1.5:8000" -> "http://192.168.1.5:8000/". */
    fun normalizeBaseUrl(raw: String): String? {
        var u = raw.trim()
        if (u.isEmpty()) return null
        if (!u.startsWith("http://") && !u.startsWith("https://")) u = "http://$u"
        if (!u.endsWith("/")) u += "/"
        return u.toHttpUrlOrNull()?.toString()
    }

    fun create(baseUrl: String, apiKey: String): TraderApi {
        val client = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(120, TimeUnit.SECONDS) // manual scan / AI report can take a while
            .addInterceptor { chain ->
                chain.proceed(chain.request().newBuilder().apply { if (apiKey.startsWith("session:")) header("Authorization", "Bearer " + apiKey.removePrefix("session:")) else if (apiKey.isNotBlank()) header("X-API-Key", apiKey) }.build())
            }
            .apply {
                if (BuildConfig.DEBUG) addInterceptor(HttpLoggingInterceptor().apply {
                    level = HttpLoggingInterceptor.Level.BASIC
                    redactHeader("X-API-Key")
                    redactHeader("Authorization")
                })
            }
            .build()
        return Retrofit.Builder()
            .baseUrl(baseUrl)
            .client(client)
            .addConverterFactory(AppJson.asConverterFactory("application/json".toMediaType()))
            .build()
            .create(TraderApi::class.java)
    }
}
