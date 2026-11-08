package com.haitham.traderintelligence.data.local

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.Upsert

/** Offline cache of the last server responses so screens open instantly and work without network.
 *  Every cached blob keeps the time it was fetched; the UI shows it as "last update". */
@Entity(tableName = "cache")
data class CacheEntity(
    @PrimaryKey val key: String,
    val json: String,
    val fetchedAt: Long,
)

/** Notification ids already shown on this device — guarantees no duplicate Android notifications. */
@Entity(tableName = "seen_notifications")
data class SeenNotification(@PrimaryKey val id: Long, val shownAt: Long)

@Dao
interface CacheDao {
    @Upsert suspend fun put(e: CacheEntity)
    @Query("SELECT * FROM cache WHERE `key` = :key") suspend fun get(key: String): CacheEntity?
    @Query("DELETE FROM cache") suspend fun clear()
}

@Dao
interface SeenDao {
    @Insert(onConflict = OnConflictStrategy.IGNORE) suspend fun markSeen(e: SeenNotification): Long
    @Query("DELETE FROM seen_notifications WHERE shownAt < :before") suspend fun prune(before: Long)
}

@Database(entities = [CacheEntity::class, SeenNotification::class], version = 1, exportSchema = true)
abstract class AppDatabase : RoomDatabase() {
    abstract fun cache(): CacheDao
    abstract fun seen(): SeenDao

    companion object {
        fun build(context: Context) =
            Room.databaseBuilder(context, AppDatabase::class.java, "trader.db")
                .fallbackToDestructiveMigration()
                .build()
    }
}
