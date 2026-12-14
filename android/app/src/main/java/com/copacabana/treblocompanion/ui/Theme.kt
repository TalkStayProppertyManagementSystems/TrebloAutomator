package com.copacabana.treblocompanion.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val Ink = Color(0xFF0B1220)
private val Panel = Color(0xFF152033)
private val Accent = Color(0xFF7DFFA8)
private val Text = Color(0xFFE8EEF7)
private val Muted = Color(0xFF9AA8BC)

private val colors = darkColorScheme(
    primary = Accent,
    onPrimary = Ink,
    secondary = Accent,
    background = Ink,
    surface = Panel,
    onBackground = Text,
    onSurface = Text,
    onSurfaceVariant = Muted,
    outline = Color(0xFF2A3A52),
)

@Composable
fun TrebloTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = colors,
        content = content,
    )
}
