package com.copacabana.treblocompanion.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin

/** Knob circular (~270°) para escolher um percentual. */
@Composable
fun ValueKnob(
    value: Int,
    valueRange: IntRange,
    onValueChange: (Int) -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    knobSize: Dp = 96.dp,
    activeColor: Color = MaterialTheme.colorScheme.primary,
    trackColor: Color = MaterialTheme.colorScheme.outline,
) {
    val minV = valueRange.first
    val maxV = valueRange.last
    val span = (maxV - minV).coerceAtLeast(1)
    val fraction = ((value - minV).toFloat() / span).coerceIn(0f, 1f)
    val startAngle = 135f
    val sweepMax = 270f
    val sweep = sweepMax * fraction

    Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = modifier) {
        Text(label, style = MaterialTheme.typography.labelMedium)
        Box(contentAlignment = Alignment.Center) {
            Canvas(
                modifier = Modifier
                    .size(knobSize)
                    .pointerInput(minV, maxV) {
                        detectDragGestures { change, _ ->
                            change.consume()
                            val center = Offset(this.size.width / 2f, this.size.height / 2f)
                            val dx = change.position.x - center.x
                            val dy = change.position.y - center.y
                            var deg = Math.toDegrees(atan2(dy.toDouble(), dx.toDouble())).toFloat()
                            deg = (deg + 360f) % 360f
                            var relative = deg - startAngle
                            if (relative < 0f) relative += 360f
                            if (relative > sweepMax) {
                                relative = if (relative < (360f + sweepMax) / 2f) sweepMax else 0f
                            }
                            val next = (minV + (relative / sweepMax) * span).roundToInt()
                                .coerceIn(minV, maxV)
                            onValueChange(next)
                        }
                    },
            ) {
                val canvasW = this.size.width
                val canvasH = this.size.height
                val minDim = min(canvasW, canvasH)
                val stroke = minDim * 0.08f
                val pad = stroke
                val diameter = minDim - pad * 2f
                val topLeft = Offset(pad, pad)
                val arcSize = Size(diameter, diameter)
                drawArc(
                    color = trackColor,
                    startAngle = startAngle,
                    sweepAngle = sweepMax,
                    useCenter = false,
                    topLeft = topLeft,
                    size = arcSize,
                    style = Stroke(width = stroke, cap = StrokeCap.Round),
                )
                drawArc(
                    color = activeColor,
                    startAngle = startAngle,
                    sweepAngle = sweep,
                    useCenter = false,
                    topLeft = topLeft,
                    size = arcSize,
                    style = Stroke(width = stroke, cap = StrokeCap.Round),
                )
                val radius = diameter / 2f
                val center = Offset(canvasW / 2f, canvasH / 2f)
                val angleRad = Math.toRadians((startAngle + sweep).toDouble())
                val knobX = center.x + radius * cos(angleRad).toFloat()
                val knobY = center.y + radius * sin(angleRad).toFloat()
                drawCircle(color = activeColor, radius = stroke * 0.9f, center = Offset(knobX, knobY))
                drawCircle(
                    color = trackColor.copy(alpha = 0.35f),
                    radius = min(radius * 0.55f, minDim * 0.22f),
                    center = center,
                )
            }
            Text(
                text = "$value%",
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurface,
            )
        }
    }
}

@Composable
fun RememberedValueKnob(
    value: Int,
    valueRange: IntRange,
    onValueChange: (Int) -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    size: Dp = 96.dp,
) {
    var local by remember(value) { mutableFloatStateOf(value.toFloat()) }
    ValueKnob(
        value = local.roundToInt().coerceIn(valueRange),
        valueRange = valueRange,
        onValueChange = {
            local = it.toFloat()
            onValueChange(it)
        },
        label = label,
        modifier = modifier,
        knobSize = size,
    )
}
