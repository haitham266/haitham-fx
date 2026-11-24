package com.haitham.traderintelligence
import com.haitham.traderintelligence.work.*
import com.haitham.traderintelligence.data.remote.*
import org.junit.Test
import org.junit.Assert.*
class NotificationRoutingTest {
 @Test fun ironCannotOpenTargetSignal() {
  assertEquals(NotificationDestination("haitham_iron_stops",null),notificationDestination("haitham_iron_stops",35))
 }
 @Test fun legacyTargetStillWorks() {
  assertEquals(NotificationDestination("haitham-target-trend",35),notificationDestination(null,35))
  assertEquals(NotificationDestination("haitham-target-trend",35),notificationDestination("trend_targets",35))
 }
 @Test fun unknownProviderNeverGuessedFromId() {
  assertEquals(NotificationDestination(null,null),notificationDestination("unknown",35))
  assertEquals(NotificationDestination(null,null),notificationDestination(null,-1))
 }
 @Test fun additivePayloadDecodes() {
  val n=AppJson.decodeFromString(AppNotification.serializer(),"""{"id":101,"dedupe_key":"telegram:channel:840:close","kind":"IRON_CLOSE","title":"Haitham Iron Stops | إغلاق","body":"حسب القناة","signal_id":null,"created_at":"2026-11-24T15:30:00Z","provider_id":"haitham_iron_stops","source_trade_key":"test-only:1","event_type":"CLOSE_UNKNOWN"}""")
  assertEquals("haitham_iron_stops",notificationDestination(n.provider_id,n.signal_id).providerId)
  assertEquals("CLOSE_UNKNOWN",n.event_type)
 }
}
