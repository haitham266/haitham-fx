package com.haitham.traderintelligence.domain

/** Result of loading data: either fresh from the server, or cached (with the error that prevented a refresh). */
sealed interface Load<out T> {
    data object Loading : Load<Nothing>
    data class Ready<T>(val data: T, val fetchedAt: Long, val fromCache: Boolean, val error: String? = null) : Load<T>
    data class Failed(val message: String) : Load<Nothing>
}

data class OpportunityFilter(
    val symbol: String? = null,
    val direction: String? = null,
    val grades: Set<String> = emptySet(),
    val timeframe: String? = null,
    val statuses: Set<String> = setOf("CONFIRMED", "PENDING", "WATCH", "ACTIVE"),
)

object Grades {
    val all = listOf("A+", "A", "B", "C")
}

object Statuses {
    val all = listOf("CONFIRMED", "PENDING", "WATCH", "ACTIVE", "CLOSED", "CANCELLED", "EXPIRED")
}
