package com.haitham.traderintelligence.ui.components

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.haitham.traderintelligence.ui.theme.LocalTrade

/** Minimal Markdown renderer for reports: headings, bullets, quotes, **bold**, *italic*. */
@Composable
fun MarkdownText(md: String) {
    val muted = LocalTrade.current.muted
    Column {
        md.lines().forEach { raw ->
            val line = raw.trimEnd()
            when {
                line.isBlank() -> Spacer(Modifier.height(6.dp))
                line.startsWith("# ") -> Text(inline(line.drop(2)), style = MaterialTheme.typography.titleLarge)
                line.startsWith("## ") -> Text(inline(line.drop(3)), style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.primary, modifier = Modifier.padding(top = 10.dp, bottom = 4.dp))
                line.startsWith("### ") -> Text(inline(line.drop(4)), style = MaterialTheme.typography.titleSmall)
                line.startsWith("> ") -> Text(inline(line.drop(2)), color = muted, style = MaterialTheme.typography.bodySmall)
                line.trimStart().startsWith("- ") || line.trimStart().startsWith("* ") -> {
                    val indent = (line.length - line.trimStart().length) / 2
                    Text(inline("• " + line.trimStart().drop(2)), modifier = Modifier.padding(start = (8 + indent * 14).dp))
                }
                else -> Text(inline(line))
            }
        }
    }
}

internal fun inline(s: String): AnnotatedString = buildAnnotatedString {
    var i = 0
    while (i < s.length) {
        when {
            s.startsWith("**", i) -> {
                val end = s.indexOf("**", i + 2)
                if (end < 0) { append(s.substring(i)); return@buildAnnotatedString }
                pushStyle(SpanStyle(fontWeight = FontWeight.Bold)); append(s.substring(i + 2, end)); pop()
                i = end + 2
            }
            s[i] == '*' -> {
                val end = s.indexOf('*', i + 1)
                if (end < 0) { append(s.substring(i)); return@buildAnnotatedString }
                pushStyle(SpanStyle(fontStyle = FontStyle.Italic)); append(s.substring(i + 1, end)); pop()
                i = end + 1
            }
            else -> { append(s[i]); i++ }
        }
    }
}
