package com.haitham.traderintelligence.domain

import com.haitham.traderintelligence.data.remote.*
import kotlinx.serialization.json.JsonObject

interface TraderRepository {
    suspend fun strategies(): Load<StrategyMethods>
    suspend fun health(): Result<Health>
    suspend fun dashboard(force: Boolean = false): Load<Dashboard>
    suspend fun opportunities(filter: OpportunityFilter): Load<List<Signal>>
    suspend fun opportunity(id: Long): Load<Signal>
    suspend fun history(days: Int): Load<List<Signal>>
    suspend fun performance(days: Int?, assetClass: String?, symbol: String? = null): Load<Performance>
    suspend fun analyses(): Load<List<Analysis>>
    suspend fun strategyProviders(): Result<StrategyProviderList>
    suspend fun strategyProviderHistory(id: String): Result<IronStopsHistory>
    suspend fun strategyProviderCurrent(id: String): Result<IronStopsCurrent>
    suspend fun currentSetups(): Result<CurrentSetups>
    suspend fun signalChart(id: Long): Result<SignalChartSnapshot>
    suspend fun candles(symbol: String, tf: String, limit: Int = 200): Result<CandleSeries>
    suspend fun news(days: Int): Load<List<NewsEvent>>
    suspend fun assets(): Load<AssetList>
    suspend fun saveAsset(patch: JsonObject): Result<Asset>
    suspend fun deleteAsset(symbol: String): Result<Unit>
    suspend fun serverSettings(): Load<JsonObject>
    suspend fun patchSettings(patch: JsonObject): Result<JsonObject>
    suspend fun riskCalc(req: RiskRequest): Result<RiskResult>
    suspend fun journal(): Result<List<JournalEntry>>
    suspend fun addJournal(e: JournalEntry): Result<Long>
    suspend fun closeJournal(id: Long, pnl: Double): Result<Unit>
    suspend fun latestReport(): Load<Report>
    suspend fun generateReport(): Result<Report>
    suspend fun scan(): Result<ScanSummary>
    suspend fun macro(): Load<MacroSnapshot>
    suspend fun aiBrief(symbol: String): Load<AiBrief>
    suspend fun refreshAiBrief(symbol: String): Result<AiBrief>
    suspend fun newNotifications(afterId: Long): Result<List<AppNotification>>
}
