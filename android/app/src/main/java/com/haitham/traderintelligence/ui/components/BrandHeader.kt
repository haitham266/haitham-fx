package com.haitham.traderintelligence.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.Alignment
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun BrandHeader(compact: Boolean = false) {
    val gold = Color(0xFFD8B56A)
    val navy = Color(0xFF081426)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        Box(Modifier.size(if (compact) 42.dp else 60.dp).background(gold, RoundedCornerShape(if (compact) 12.dp else 18.dp)), contentAlignment = Alignment.Center) {
            Text("H", color = navy, fontSize = if (compact) 30.sp else 43.sp, fontWeight = FontWeight.Bold)
        }
        Column {
            Text("HAITHAM FX", style = if (compact) MaterialTheme.typography.titleLarge else MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Text("SIGNALS PRO", color = gold, fontSize = if (compact) 10.sp else 13.sp, letterSpacing = 3.sp)
        }
    }
}
