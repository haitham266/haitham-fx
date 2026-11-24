package com.haitham.traderintelligence.data.remote

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

@Serializable
data class ScorePart(val score: Double = 0.0, val max: Double = 0.0)

@Serializable
data class ScoreBreakdown(
    val total: Double = 0.0,
    val grade: String = "C",
    val parts: Map<String, ScorePart> = emptyMap(),
    val engine_total: Double? = null,
    val ai_adjustment: Double = 0.0,
    val notes: List<String> = emptyList(),
)

@Serializable
data class SignalEvent(val kind: String, val price: Double? = null, val at: String)

@Serializable
data class Signal(
    val id: Long,
    val symbol: String,
    val direction: String,
    val timeframe: String,
    val status: String,
    val grade: String,
    val score: Double,
    val market_price: Double,
    val entry: Double,
    val stop_loss: Double,
    val take_profits: List<Double> = emptyList(),
    val tp_sources: List<String> = emptyList(),
    val risk_reward: List<Double> = emptyList(),
    val score_breakdown: ScoreBreakdown? = null,
    val reasons: List<String> = emptyList(),
    val confirmation_conditions: List<String> = emptyList(),
    val invalidation_conditions: List<String> = emptyList(),
    val warnings: List<String> = emptyList(),
    val zone: List<Double>? = null,
    val issued_at: String,
    val expires_at: String,
    val updated_at: String? = null,
    val data_as_of: String? = null,
    val data_source: String = "",
    val filled_at: String? = null,
    val closed_at: String? = null,
    val result_r: Double? = null,
    val result_money: Double? = null,
    val tps_hit: Int = 0,
    val strategy: String = "",
    val targets_hit: List<Boolean> = emptyList(),
    val events: List<SignalEvent> = emptyList(),
    val ai_review: AiReview? = null,
) {
    val isBuy get() = direction == "BUY"
}

@Serializable
data class Performance(
    val signals: Int = 0,
    val filled: Int = 0,
    val wins: Int = 0,
    val losses: Int = 0,
    val breakeven: Int = 0,
    val win_rate: Double = 0.0,
    val total_r: Double = 0.0,
    val expectancy_r: Double = 0.0,
    val profit_factor: Double? = null,
    val max_drawdown_r: Double = 0.0,
    val net_money: Double? = null,
    val max_drawdown_money: Double? = null,
    val cancelled_or_expired: Int = 0,
    val note: String? = null,
    val by_grade: Map<String, Performance> = emptyMap(),
)

@Serializable
data class MarketState(val fx_open: Boolean = false, val crypto_open: Boolean = true, val time: String = "")

@Serializable
data class TodayCounts(val total: Int = 0, val buy: Int = 0, val sell: Int = 0, val watch: Int = 0)

@Serializable
data class Bias(val symbol: String, val bias: String? = null, val stale: List<String> = emptyList())

@Serializable
data class Dashboard(
    val market: MarketState = MarketState(),
    val today: TodayCounts = TodayCounts(),
    val strongest: Signal? = null,
    val performance_30d: Performance = Performance(),
    val last_update: String? = null,
    val data_as_of: String? = null,
    val biases: List<Bias> = emptyList(),
)

@Serializable
data class Candle(val t: Long, val o: Double, val h: Double, val l: Double, val c: Double)

@Serializable
data class CandleSeries(
    val symbol: String,
    val timeframe: String,
    val source: String,
    val stale: Boolean,
    val fetched_at: String,
    val candles: List<Candle>,
)

@Serializable
data class TfSummary(
    val timeframe: String,
    val trend: String,
    val close: Double,
    val ema20: Double? = null,
    val ema50: Double? = null,
    val ema200: Double? = null,
    val rsi: Double? = null,
    val macd_hist: Double? = null,
    val atr: Double? = null,
    val vwap: Double? = null,
    val premium_discount: Double? = null,
    val last_break: JsonElement? = null,
    val last_swing_high: Double? = null,
    val last_swing_low: Double? = null,
)

@Serializable
data class Level(val price: Double, val kind: String, val strength: Int = 1)

@Serializable
data class LiquidityPool(val price: Double, val side: String, val touches: Int = 1)

@Serializable
data class Zone(
    val kind: String, val direction: String, val low: Double, val high: Double,
    val touched: Boolean = false, val tags: List<String> = emptyList(),
)

@Serializable
data class NewsEvent(
    val time: String,
    val currency: String,
    val title: String,
    val impact: String,
    val source: String = "",
    val actual: String? = null,
    val forecast: String? = null,
    val previous: String? = null,
    val affects: List<String> = emptyList(),
)

@Serializable
data class NewsBlock(val blackout: Boolean = false, val notes: List<String> = emptyList(),
                     val events: List<NewsEvent> = emptyList())

@Serializable
data class DataMeta(val stale_timeframes: List<String> = emptyList(), val errors: List<String> = emptyList(),
                    val sources: List<String> = emptyList())

@Serializable
data class Analysis(
    val symbol: String,
    val as_of: String,
    val updated_at: String? = null,
    val bias: String? = null,
    val bias_strength: Double = 0.0,
    val timeframes: Map<String, TfSummary> = emptyMap(),
    val levels: List<Level> = emptyList(),
    val liquidity: List<LiquidityPool> = emptyList(),
    val zones: List<Zone> = emptyList(),
    val news: NewsBlock? = null,
    val data_meta: DataMeta? = null,
    val session: String? = null,
    val kill_zone: String? = null,
    val asian_range: AsianRange? = null,
    val round_levels: List<Double> = emptyList(),
    val dollar: DollarState? = null,
)

@Serializable
data class Report(
    val id: Long = 0,
    val created_at: String = "",
    val kind: String = "",
    val generator: String = "",
    val content: String = "",
    val data_as_of: String? = null,
    val sources: List<String> = emptyList(),
)

@Serializable
data class Asset(
    val symbol: String,
    val display_name: String = symbol,
    val asset_class: String = "fx",
    val enabled: Boolean = true,
    val favorite: Boolean = false,
    val priority: Int = 0,
    val timeframes: List<String> = emptyList(),
    val setup_timeframes: List<String> = emptyList(),
    val provider_symbols: Map<String, String?> = emptyMap(),
    val contract_size: Double = 0.0,
    val tick_size: Double = 0.0,
    val pip_size: Double = 0.0,
    val quote_currency: String = "USD",
    val min_lot: Double = 0.01,
    val lot_step: Double = 0.01,
    val max_lot: Double = 100.0,
    val commission_per_lot: Double = 0.0,
    val typical_spread: Double = 0.0,
    val spec_verified: Boolean = false,
    val data_sources: List<String> = emptyList(),
)

@Serializable
data class AssetList(val all_timeframes: List<String> = emptyList(), val assets: List<Asset> = emptyList())

@Serializable
data class RiskRequest(val symbol: String, val direction: String, val entry: Double, val stop_loss: Double,
                       val risk_amount: Double? = null)

@Serializable
data class RiskResult(
    val lots: Double,
    val risk_amount: Double,
    val loss_per_lot: Double = 0.0,
    val stop_distance: Double = 0.0,
    val stop_pips: Double = 0.0,
    val pip_value_per_lot: Double = 0.0,
    val allowed: Boolean = true,
    val warnings: List<String> = emptyList(),
    val account_currency: String = "USD",
    val risk_percent: Double = 0.0,
    val correlations: Map<String, Double> = emptyMap(),
)

@Serializable
data class JournalEntry(
    val id: Long = 0,
    val signal_id: Long? = null,
    val symbol: String,
    val direction: String,
    val lots: Double,
    val entry: Double,
    val stop_loss: Double,
    val risk_amount: Double,
    val opened_at: String? = null,
    val closed_at: String? = null,
    val pnl: Double? = null,
    val note: String? = null,
)

@Serializable
data class ClosePnl(val pnl: Double)

@Serializable
data class IdResponse(val id: Long)

@Serializable
data class AppNotification(
    val id: Long,
    val dedupe_key: String,
    val kind: String,
    val title: String,
    val body: String,
    val signal_id: Long? = null,
    val created_at: String,
    val provider_id: String? = null,
    val source_trade_key: String? = null,
    val event_type: String? = null,
)

@Serializable
data class ScanSummary(val started_at: String = "", val assets: Int = 0, val analysed: Int = 0,
                       val new_signals: Int = 0, val skipped: List<String> = emptyList())

@Serializable
data class ProviderHealth(val provider: String, val ok: Int = 0, val last_success: String? = null,
                          val last_error: String? = null, val last_error_at: String? = null,
                          val calls_today: Int = 0)

@Serializable
data class Health(
    val ok: Boolean = false,
    val time: String = "",
    val providers: List<ProviderHealth> = emptyList(),
    val configured_providers: List<String> = emptyList(),
    val execution: String = "",
)

@Serializable
data class AiReview(
    val verdict: String = "",
    val adjustment: Double = 0.0,
    val confidence: String = "",
    val summary: String = "",
    val drivers: List<String> = emptyList(),
    val risks: List<String> = emptyList(),
    val watch: String = "",
    val model: String? = null,
    val created_at: String? = null,
)

@Serializable
data class AiScenarios(val bullish: String? = null, val bearish: String? = null)

@Serializable
data class AiBrief(
    val symbol: String,
    val bias: String = "NEUTRAL",
    val confidence: String = "",
    val headline: String = "",
    val summary: String = "",
    val technical: String = "",
    val macro: String = "",
    val levels_to_watch: List<String> = emptyList(),
    val scenarios: AiScenarios = AiScenarios(),
    val risks: List<String> = emptyList(),
    val data_as_of: String? = null,
    val model: String? = null,
    val created_at: String = "",
)

@Serializable
data class AsianRange(val day: String = "", val high: Double = 0.0, val low: Double = 0.0, val swept_high: Boolean = false,
                      val swept_low: Boolean = false, val reclaimed: Boolean = false, val implies: String? = null)

@Serializable
data class DollarState(val value: Double = 0.0, val change_pct_24: Double = 0.0, val trend: String = "FLAT",
                       val ema20: Double = 0.0, val ema50: Double = 0.0)

@Serializable
data class SeriesPoint(val value: Double = 0.0, val date: String = "", val change_20d: Double? = null, val trend: String? = null)

@Serializable
data class UsdSentiment(val value: Double = 0.0, val articles: Int = 0, val label: String = "NEUTRAL")

@Serializable
data class Headline(val time: String = "", val title: String = "", val source: String? = null, val url: String? = null,
                    val sentiment: Double? = null, val label: String? = null)

@Serializable
data class SessionInfo(val name: String = "", val kill_zone: String? = null, val next_change: String? = null)

@Serializable
data class MacroConfigured(val alphavantage: Boolean = false, val fmp: Boolean = false, val claude: Boolean = false)

@Serializable
data class MacroSnapshot(
    val us10y: SeriesPoint? = null,
    val fed_funds: SeriesPoint? = null,
    val cpi_yoy: SeriesPoint? = null,
    val usd_sentiment: UsdSentiment? = null,
    val headlines: List<Headline> = emptyList(),
    val bias: Map<String, String> = emptyMap(),
    val notes: Map<String, List<String>> = emptyMap(),
    val updated: Map<String, String?> = emptyMap(),
    val errors: Map<String, String?> = emptyMap(),
    val session: SessionInfo = SessionInfo(),
    val dollar: DollarState? = null,
    val configured: MacroConfigured = MacroConfigured(),
)

@Serializable
data class StrategyMethod(val key: String, val name: String, val enabled: Boolean = false)
@Serializable
data class StrategyMethods(val methods: List<StrategyMethod> = emptyList())

@Serializable
data class AuthRequest(val email: String, val password: String)
@Serializable
data class AccountUser(val id: Long, val email: String, val role: String = "user", val created_at: String = "")
@Serializable
data class AuthResponse(val access_token: String, val user: AccountUser)
@Serializable
data class AppVersion(val version_code: Int = 0, val version_name: String = "", val apk_url: String = "", val sha256: String = "", val min_supported_code: Int = 0)

@Serializable
data class ResetEmail(val email: String)
@Serializable
data class ResetPassword(val email: String, val code: String, val new_password: String)

@Serializable
data class SignalChartBar(val t: Long, val o: Double, val h: Double, val l: Double, val c: Double,
                          val band: Double? = null, val up: Boolean? = null)
@Serializable
data class SignalChartMarker(val t: Long, val direction: String)
@Serializable
data class SignalChartSnapshot(val available: Boolean = false, val reason: String? = null,
    val schema_version: Int = 1, val symbol: String = "", val timeframe: String = "",
    val source: String = "", val captured_at: String = "", val stale: Boolean = false,
    val signal_time: Long = 0, val candles: List<SignalChartBar> = emptyList(),
    val markers: List<SignalChartMarker> = emptyList())

@Serializable
data class CurrentSetup(val timeframe: String, val signal_time: Long, val direction: String,
    val entry: Double, val stop_loss: Double, val take_profits: List<Double>,
    val targets_touched: List<Boolean> = emptyList(), val stop_touched: Boolean = false,
    val as_of: String, val source: String, val stale: Boolean = false, val chart: SignalChartSnapshot)
@Serializable
data class CurrentSetups(val symbol: String = "XAUUSD", val setups: List<CurrentSetup> = emptyList())

@Serializable
data class StrategyProviderDescriptor(val id: String, val name: String, val mode: String,
    val strategy_timeframe: String, val indicator_timeframe: String, val execution_timeframe: String,
    val target_count: Int, val review_only: Boolean = true)
@Serializable
data class StrategyProviderList(val providers: List<StrategyProviderDescriptor> = emptyList())
@Serializable
data class IronStopsSignal(val setup_key: String, val strategy: String, val timeframe: String,
    val timeframe_label: String, val direction: String, val entry: Double, val stop_loss: Double,
    val take_profits: List<Double>, val targets_hit: List<Boolean?> = emptyList(),
    val risk_reward: List<Double> = emptyList(), val issued_at: String? = null, val data_as_of: String? = null,
    val data_source: String, val direction_source: String, val is_default_buy: Boolean? = null,
    val reference_bar_open: Double? = null, val range_mean: Double? = null, val sl_multiple: Double? = null,
    val tp_multiple: Double? = null, val warnings: List<String> = emptyList(),
    val source_kind: String? = null, val source_label: String? = null,
    val recommendation_number: String? = null, val status: String? = null,
    val status_provenance: String? = null, val posted_open_local: String? = null,
    val source_timezone: String? = null, val source_event_at: String? = null, val received_at: String? = null,
    val reported_close: IronReportedClose? = null, val reported_points: Double? = null,
    val reported_money: Double? = null, val reported_currency_symbol: String? = null)
@Serializable
data class IronReportedClose(val posted_close_local: String? = null, val reported_outcome: String? = null,
    val reported_points: Double? = null, val reported_money: Double? = null,
    val reported_currency_symbol: String? = null, val currency_code: String? = null,
    val exit_price: Double? = null, val target_hit: Boolean? = null, val evidence_note: String? = null)
@Serializable
data class IronStopsHistory(val provider_id: String, val source_label: String? = null,
    val trades: List<IronStopsSignal> = emptyList())
@Serializable
data class IronStopsCurrent(val provider_id: String, val symbol: String, val strategy_timeframe: String,
    val state: String, val scheduled_at: String? = null, val window_ends_at: String? = null,
    val next_scheduled_at: String? = null, val signal: IronStopsSignal? = null,
    val source_kind: String? = null, val source_label: String? = null, val automation_status: String? = null)
