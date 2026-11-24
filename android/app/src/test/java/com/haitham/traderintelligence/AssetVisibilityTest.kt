package com.haitham.traderintelligence
import com.haitham.traderintelligence.ui.screens.visibleAppAsset
import org.junit.Test
import org.junit.Assert.*
class AssetVisibilityTest {
 @Test fun hidesOnlyRequestedAssetFamilies() {
  listOf("BTCUSD","btcusdt","XBTUSD","USOIL","UKOIL","WTI","BRENT","XTIUSD","XBRUSD").forEach { assertFalse(it,visibleAppAsset(it)) }
  listOf("XAUUSD","XAGUSD","EURUSD","GBPUSD","NAS100","US500","ETHUSD").forEach { assertTrue(it,visibleAppAsset(it)) }
 }
}
