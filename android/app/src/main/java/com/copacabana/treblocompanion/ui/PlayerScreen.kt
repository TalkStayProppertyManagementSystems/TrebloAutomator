package com.copacabana.treblocompanion.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Login
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.FavoriteBorder
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MenuAnchorType
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.copacabana.treblocompanion.PlayerUiState
import com.copacabana.treblocompanion.data.PlayMode
import com.copacabana.treblocompanion.data.ScoreRules
import com.copacabana.treblocompanion.data.Track
import com.copacabana.treblocompanion.data.TrackSort

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun PlayerScreen(
    state: PlayerUiState,
    onRefresh: () -> Unit,
    onOpenLogin: () -> Unit,
    onSelectProject: (String) -> Unit,
    onSort: (TrackSort) -> Unit,
    onPlayMode: (PlayMode) -> Unit,
    onUnheardOnly: (Boolean) -> Unit,
    onSelectTrack: (String) -> Unit,
    onPlayTrack: (String) -> Unit,
    onTogglePlay: () -> Unit,
    onPrev: () -> Unit,
    onNext: () -> Unit,
    onSeek: (Long) -> Unit,
    onVolume: (Int) -> Unit,
    onAdvance: (Int) -> Unit,
    onFavorite: () -> Unit,
    onRate: (String) -> Unit,
    onConfirmTrash: () -> Unit,
    onDismissTrash: () -> Unit,
) {
    val visible = state.visibleTracks
    val selected = visible.firstOrNull { it.id == state.selectedTrackId }
        ?: visible.firstOrNull { it.id == state.currentTrackId }
        ?: state.tracks.firstOrNull { it.id == state.currentTrackId }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Treblo Companion") },
                actions = {
                    IconButton(onClick = onRefresh) {
                        Icon(Icons.Default.Refresh, contentDescription = "Atualizar")
                    }
                    IconButton(onClick = onOpenLogin) {
                        Icon(Icons.AutoMirrored.Filled.Login, contentDescription = "Login")
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                ),
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(horizontal = 12.dp),
        ) {
            if (state.loading) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            }
            Text(
                text = state.status,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )

            ProjectDropdown(state = state, onSelectProject = onSelectProject)

            Row(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                SortChip("Recentes", state.sort == TrackSort.NEWEST) {
                    onSort(TrackSort.NEWEST)
                }
                SortChip("Antigas", state.sort == TrackSort.OLDEST) {
                    onSort(TrackSort.OLDEST)
                }
                SortChip("A–Z", state.sort == TrackSort.ALPHA) {
                    onSort(TrackSort.ALPHA)
                }
                Spacer(modifier = Modifier.weight(1f))
                FilterChip(
                    selected = state.unheardOnly,
                    onClick = { onUnheardOnly(!state.unheardOnly) },
                    label = { Text(if (state.unheardOnly) "Só novas" else "Sem heard") },
                )
            }

            LazyColumn(
                modifier = Modifier
                    .weight(1f)
                    .heightIn(min = 140.dp)
                    .fillMaxWidth(),
                contentPadding = PaddingValues(vertical = 4.dp),
            ) {
                if (visible.isEmpty()) {
                    item {
                        Text(
                            text = if (state.unheardOnly) {
                                "Nenhuma música sem (heard)"
                            } else {
                                "Nenhuma música neste projeto"
                            },
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(vertical = 12.dp),
                        )
                    }
                } else {
                    items(visible, key = { it.id }) { track ->
                        TrackRow(
                            track = track,
                            selected = track.id == state.selectedTrackId,
                            playing = track.id == state.currentTrackId && state.playing,
                            onPlay = { onPlayTrack(track.id) },
                        )
                    }
                }
            }

            Text(
                text = selected?.title ?: "Selecione uma música",
                style = MaterialTheme.typography.titleSmall,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )

            val duration = state.durationMs.coerceAtLeast(1L).toFloat()
            Slider(
                value = state.positionMs.coerceIn(0L, state.durationMs).toFloat(),
                onValueChange = { onSeek(it.toLong()) },
                valueRange = 0f..duration,
                modifier = Modifier.fillMaxWidth(),
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(formatMs(state.positionMs), style = MaterialTheme.typography.labelSmall)
                Text(formatMs(state.durationMs), style = MaterialTheme.typography.labelSmall)
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceEvenly,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                IconButton(onClick = onPrev) {
                    Icon(Icons.Default.SkipPrevious, contentDescription = "Anterior")
                }
                IconButton(onClick = onTogglePlay) {
                    Icon(
                        if (state.playing) Icons.Default.Pause else Icons.Default.PlayArrow,
                        contentDescription = "Play/Pause",
                    )
                }
                IconButton(onClick = onNext) {
                    Icon(Icons.Default.SkipNext, contentDescription = "Próxima")
                }
                IconButton(onClick = onFavorite) {
                    Icon(
                        if (selected?.favorite == true) Icons.Default.Favorite
                        else Icons.Default.FavoriteBorder,
                        contentDescription = "Favorito",
                        tint = if (selected?.favorite == true) {
                            MaterialTheme.colorScheme.primary
                        } else {
                            MaterialTheme.colorScheme.onSurface
                        },
                    )
                }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 2.dp),
                horizontalArrangement = Arrangement.SpaceEvenly,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                RememberedValueKnob(
                    value = state.volumePct,
                    valueRange = 0..100,
                    onValueChange = onVolume,
                    label = "Vol",
                    size = 64.dp,
                )
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    ModeChip("Seq", state.playMode == PlayMode.SEQUENCE) {
                        onPlayMode(PlayMode.SEQUENCE)
                    }
                    ModeChip("Aleat", state.playMode == PlayMode.SHUFFLE) {
                        onPlayMode(PlayMode.SHUFFLE)
                    }
                    ModeChip("Repetir", state.playMode == PlayMode.REPEAT) {
                        onPlayMode(PlayMode.REPEAT)
                    }
                }
                RememberedValueKnob(
                    value = state.advancePct,
                    valueRange = 5..100,
                    onValueChange = onAdvance,
                    label = "Pular",
                    size = 64.dp,
                )
            }

            Text(
                text = "Nota · 0 = lixeira",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(4.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp),
                modifier = Modifier.padding(bottom = 4.dp),
            ) {
                ScoreRules.SCORES.forEach { score ->
                    AssistChip(
                        onClick = { onRate(score) },
                        label = { Text(score) },
                    )
                }
            }
        }
    }

    if (state.confirmTrashTrackId != null) {
        AlertDialog(
            onDismissRequest = onDismissTrash,
            title = { Text("Nota 0 → lixeira") },
            text = { Text("Enviar esta música para a lixeira?") },
            confirmButton = {
                TextButton(onClick = onConfirmTrash) { Text("Confirmar") }
            },
            dismissButton = {
                TextButton(onClick = onDismissTrash) { Text("Cancelar") }
            },
        )
    }
}

@Composable
private fun SortChip(label: String, selected: Boolean, onClick: () -> Unit) {
    FilterChip(selected = selected, onClick = onClick, label = { Text(label) })
}

@Composable
private fun ModeChip(label: String, selected: Boolean, onClick: () -> Unit) {
    FilterChip(selected = selected, onClick = onClick, label = { Text(label) })
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ProjectDropdown(
    state: PlayerUiState,
    onSelectProject: (String) -> Unit,
) {
    var expanded by remember { mutableStateOf(false) }
    val selectedTitle = state.projects.firstOrNull { it.id == state.selectedProjectId }
        ?.let { (if (it.favorite) "♥ " else "") + it.title }
        ?: "Projeto"

    ExposedDropdownMenuBox(
        expanded = expanded,
        onExpandedChange = { expanded = it },
    ) {
        TextField(
            value = selectedTitle,
            onValueChange = {},
            readOnly = true,
            label = { Text("Projeto") },
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded) },
            modifier = Modifier
                .menuAnchor(MenuAnchorType.PrimaryNotEditable)
                .fillMaxWidth(),
        )
        ExposedDropdownMenu(
            expanded = expanded,
            onDismissRequest = { expanded = false },
        ) {
            state.projects.forEach { project ->
                DropdownMenuItem(
                    text = {
                        Text((if (project.favorite) "♥ " else "") + project.title)
                    },
                    onClick = {
                        expanded = false
                        onSelectProject(project.id)
                    },
                )
            }
        }
    }
}

@Composable
private fun TrackRow(
    track: Track,
    selected: Boolean,
    playing: Boolean,
    onPlay: () -> Unit,
) {
    val prefix = when {
        playing -> "▶ "
        track.favorite -> "♥ "
        else -> ""
    }
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onPlay)
            .padding(vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = prefix + track.title,
            style = MaterialTheme.typography.bodyMedium,
            color = if (selected || playing) {
                MaterialTheme.colorScheme.primary
            } else {
                MaterialTheme.colorScheme.onSurface
            },
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

private fun formatMs(ms: Long): String {
    val totalSec = (ms / 1000).coerceAtLeast(0)
    val m = totalSec / 60
    val s = totalSec % 60
    return "%d:%02d".format(m, s)
}
