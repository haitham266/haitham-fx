package com.haitham.traderintelligence.data

import com.haitham.traderintelligence.data.local.AppDatabase
import com.haitham.traderintelligence.data.local.CacheEntity
import com.haitham.traderintelligence.data.prefs.SettingsStore
import com.haitham.traderintelligence.data.remote.*
import com.haitham.traderintelligence.domain.Load
import com.haitham.traderintelligence.domain.OpportunityFilter
import com.haitham.traderintelligence.domain.TraderRepository
import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive
import retrofit2.HttpException
import java.io.IOException

class NotConfiguredException : IllegalStateException("not configured")

class TraderRepositoryImpl(
    private val settings: SettingsStore,
    private val db: AppDatabase,
    private val clock: () -> Long = System::currentTimeMillis,
) : TraderRepository {

    @Volatile private var cached: Triple<String, String, TraderApi>? = null

    private suspend fun api(): TraderApi {
        val p = settings.current()
        if (!p.configured) throw NotConfiguredException()
        val base = ApiFactory.normalizeBaseUrl(p.serverUrl) ?: throw NotConfiguredException()
        cached?.let { (u, k, a) -> if (u == base && k == p.apiKey) return a }
        return ApiFactory.create(base, p.apiKey).also { cached = Triple(base, p.apiKey, it) }
    }

    /** Fetch from server; on failure fall back to the last cached copy (clearly flagged). */
    private suspend fun <T> cachedLoad(key: String, ser: KSerializer<T>, fetch: suspend TraderApi.() -> T): Load<T> {
        return try {
            val data = api().fetch()
            val now = clock()
            db.cache().put(CacheEntity(key, AppJson.encodeToString(ser, data), now))
            Load.Ready(data, now, fromCache = false)
        } catch (e: Exception) {
            if (e is HttpException && e.code() == 401) { settings.clearSession(); kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { db.clearAllTables() }; return Load.Failed("UNAUTHORIZED") }
            val msg = errorMessage(e)
            val c = runCatching { db.cache().get(key) }.getOrNull()
            if (c != null) {
                runCatching { AppJson.decodeFromString(ser, c.json) }.getOrNull()
                    ?.let { return Load.Ready(it, c.fetchedAt, fromCache = true, error = msg) }
            }
            Load.Failed(msg)
        }
    }

    private suspend fun <T> call(block: suspend TraderApi.() -> T): Result<T> =
        try { Result.success(api().block()) } catch (e: Exception) {
            if (e is HttpException && e.code() == 401) { settings.clearSession(); db.cache().clear() }
            Result.failure(RuntimeException(errorMessage(e), e))
        }

    override suspend fun strategies() = cachedLoad("strategies", StrategyMethods.serializer()) { strategies() }
    override suspend fun health() = call { health() }
    override suspend fun dashboard(force: Boolean) = cachedLoad("dashboard", Dashboard.serializer()) { dashboard() }

    override suspend fun opportunities(filter: OpportunityFilter) =
        cachedLoad("opps:${filter.hashCode()}", ListSerializer(Signal.serializer())) {
            opportunities(
                symbol = filter.symbol, direction = filter.direction,
                grade = filter.grades.takeIf { it.isNotEmpty() }?.joinToString(","),
                timeframe = filter.timeframe, status = filter.statuses.joinToString(","),
            )
        }

    override suspend fun opportunity(id: Long) = cachedLoad("opp:$id", Signal.serializer()) { opportunity(id) }
    override suspend fun history(days: Int) = cachedLoad("history:$days", ListSerializer(Signal.serializer())) { history(days = days) }
    override suspend fun performance(days: Int?, assetClass: String?, symbol: String?) =
        cachedLoad("perf:$days:$assetClass:$symbol", Performance.serializer()) { performance(days, symbol, assetClass) }
    override suspend fun analyses() = cachedLoad("analyses", ListSerializer(Analysis.serializer())) { analyses() }
    override suspend fun strategyProviders() = call { strategyProviders() }
    override suspend fun strategyProviderHistory(id: String) = call { strategyProviderHistory(id) }
    override suspend fun strategyProviderCurrent(id: String) = call { strategyProviderCurrent(id) }
    override suspend fun currentSetups() = call { currentSetups() }
    override suspend fun signalChart(id: Long) = call { signalChart(id) }
    override suspend fun candles(symbol: String, tf: String, limit: Int) = call { candles(symbol, tf, limit) }
    override suspend fun news(days: Int) = cachedLoad("news:$days", ListSerializer(NewsEvent.serializer())) { news(days) }
    override suspend fun assets() = cachedLoad("assets", AssetList.serializer()) { assets() }
    override suspend fun saveAsset(patch: JsonObject) = call { putAsset(patch) }
    override suspend fun deleteAsset(symbol: String) = call { deleteAsset(symbol); Unit }
    override suspend fun serverSettings() = cachedLoad("settings", JsonObject.serializer()) { settings() }
    override suspend fun patchSettings(patch: JsonObject) = call { patchSettings(patch) }
    override suspend fun riskCalc(req: RiskRequest) = call { riskCalc(req) }
    override suspend fun journal() = call { journal() }
    override suspend fun addJournal(e: JournalEntry) = call { addJournal(e).id }
    override suspend fun closeJournal(id: Long, pnl: Double) = call { closeJournal(id, ClosePnl(pnl)); Unit }
    override suspend fun latestReport() = cachedLoad("report", Report.serializer()) { latestReport() }
    override suspend fun generateReport() = call { generateReport(true) }.onSuccess {
        db.cache().put(CacheEntity("report", AppJson.encodeToString(Report.serializer(), it), clock()))
    }
    override suspend fun scan() = call { scan() }
    override suspend fun macro() = cachedLoad("macro", MacroSnapshot.serializer()) { macro() }
    override suspend fun aiBrief(symbol: String) = cachedLoad("brief:$symbol", AiBrief.serializer()) { aiBrief(symbol) }
    override suspend fun refreshAiBrief(symbol: String) = call { refreshAiBrief(symbol) }.onSuccess {
        db.cache().put(CacheEntity("brief:$symbol", AppJson.encodeToString(AiBrief.serializer(), it), clock()))
    }
    override suspend fun newNotifications(afterId: Long) = call { notifications(afterId) }

    companion object {
        fun errorMessage(e: Throwable): String = when (e) {
            is NotConfiguredException -> "NOT_CONFIGURED"
            is HttpException -> {
                val detail = runCatching {
                    val body = e.response()?.errorBody()?.string().orEmpty()
                    AppJson.parseToJsonElement(body).let { (it as JsonObject)["detail"]?.jsonPrimitive?.content }
                }.getOrNull()
                when (e.code()) {
                    401 -> "UNAUTHORIZED"
                    404 -> detail ?: "NOT_FOUND"
                    else -> detail ?: "HTTP ${e.code()}"
                }
            }
            is IOException -> "OFFLINE"
            else -> e.message ?: e.javaClass.simpleName
        }
    }
}
