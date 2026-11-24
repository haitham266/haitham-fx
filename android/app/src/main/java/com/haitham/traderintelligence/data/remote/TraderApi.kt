package com.haitham.traderintelligence.data.remote

import kotlinx.serialization.json.JsonObject
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Path
import retrofit2.http.Query

interface TraderApi {
    @POST("api/auth/forgot-password") suspend fun forgotPassword(@Body body: ResetEmail): JsonObject
    @POST("api/auth/reset-password") suspend fun resetPassword(@Body body: ResetPassword): JsonObject
    @POST("api/auth/login") suspend fun login(@Body body: AuthRequest): AuthResponse
    @POST("api/auth/register") suspend fun register(@Body body: AuthRequest): AuthResponse
    @POST("api/auth/logout") suspend fun logout(): JsonObject
    @GET("api/app/version") suspend fun appVersion(): AppVersion
    @GET("api/strategies") suspend fun strategies(): StrategyMethods
    @GET("api/health") suspend fun health(): Health
    @GET("api/dashboard") suspend fun dashboard(): Dashboard

    @GET("api/opportunities")
    suspend fun opportunities(
        @Query("symbol") symbol: String? = null,
        @Query("direction") direction: String? = null,
        @Query("grade") grade: String? = null,
        @Query("timeframe") timeframe: String? = null,
        @Query("status") status: String? = null,
        @Query("days") days: Int = 3,
    ): List<Signal>

    @GET("api/opportunities/{id}") suspend fun opportunity(@Path("id") id: Long): Signal
    @GET("api/history") suspend fun history(@Query("symbol") symbol: String? = null, @Query("days") days: Int = 90): List<Signal>

    @GET("api/performance")
    suspend fun performance(@Query("days") days: Int? = null, @Query("symbol") symbol: String? = null,
                            @Query("asset_class") assetClass: String? = null): Performance

    @GET("api/analysis") suspend fun analyses(): List<Analysis>
    @GET("api/analysis/{symbol}") suspend fun analysis(@Path("symbol") symbol: String): Analysis

    @GET("api/opportunities/{id}/chart")
    suspend fun signalChart(@Path("id") id: Long): SignalChartSnapshot

    @GET("api/strategy-providers") suspend fun strategyProviders(): StrategyProviderList
    @GET("api/strategy-providers/{id}/current")
    suspend fun strategyProviderCurrent(@Path("id") id: String): IronStopsCurrent

    @GET("api/strategy-providers/{id}/history")
    suspend fun strategyProviderHistory(@Path("id") id: String): IronStopsHistory

    @GET("api/current-setups") suspend fun currentSetups(): CurrentSetups

    @GET("api/candles/{symbol}")
    suspend fun candles(@Path("symbol") symbol: String, @Query("tf") tf: String, @Query("limit") limit: Int = 200): CandleSeries

    @GET("api/news") suspend fun news(@Query("days") days: Int = 7, @Query("impact") impact: String? = null): List<NewsEvent>

    @GET("api/assets") suspend fun assets(): AssetList
    @PUT("api/assets") suspend fun putAsset(@Body asset: JsonObject): Asset
    @DELETE("api/assets/{symbol}") suspend fun deleteAsset(@Path("symbol") symbol: String): JsonObject

    @GET("api/settings") suspend fun settings(): JsonObject
    @PATCH("api/settings") suspend fun patchSettings(@Body patch: JsonObject): JsonObject

    @POST("api/risk/calc") suspend fun riskCalc(@Body req: RiskRequest): RiskResult
    @GET("api/journal") suspend fun journal(@Query("open_only") openOnly: Boolean = false): List<JournalEntry>
    @POST("api/journal") suspend fun addJournal(@Body e: JournalEntry): IdResponse
    @POST("api/journal/{id}/close") suspend fun closeJournal(@Path("id") id: Long, @Body body: ClosePnl): JsonObject

    @GET("api/reports/latest") suspend fun latestReport(): Report
    @POST("api/reports/generate") suspend fun generateReport(@Query("refresh") refresh: Boolean = true): Report

    @GET("api/macro") suspend fun macro(): MacroSnapshot
    @GET("api/ai/brief") suspend fun aiBrief(@Query("symbol") symbol: String): AiBrief
    @POST("api/ai/brief/refresh") suspend fun refreshAiBrief(@Query("symbol") symbol: String): AiBrief

    @POST("api/scan") suspend fun scan(@Query("symbol") symbol: String? = null): ScanSummary
    @GET("api/notifications") suspend fun notifications(@Query("after_id") afterId: Long): List<AppNotification>
}
