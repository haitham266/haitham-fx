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
    val events: List<SignalEvent> = emptyList(),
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
