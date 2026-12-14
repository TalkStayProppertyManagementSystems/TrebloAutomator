package com.copacabana.treblocompanion

import android.app.Application
import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.copacabana.treblocompanion.data.PlayMode
import com.copacabana.treblocompanion.data.PlaybackRules
import com.copacabana.treblocompanion.data.Project
import com.copacabana.treblocompanion.data.ScoreRules
import com.copacabana.treblocompanion.data.Track
import com.copacabana.treblocompanion.data.TrackSort
import com.copacabana.treblocompanion.data.TrebloApi
import com.copacabana.treblocompanion.player.AudioController
import com.copacabana.treblocompanion.player.PlaybackService
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

data class PlayerUiState(
    val loggedIn: Boolean = false,
    val checkingSession: Boolean = true,
    val loading: Boolean = false,
    val status: String = "",
    val projects: List<Project> = emptyList(),
    val selectedProjectId: String = "",
    /** Lista completa do projeto (sem filtro). */
    val tracks: List<Track> = emptyList(),
    val selectedTrackId: String = "",
    val sort: TrackSort = TrackSort.NEWEST,
    val playMode: PlayMode = PlayMode.SEQUENCE,
    val unheardOnly: Boolean = false,
    val playing: Boolean = false,
    val positionMs: Long = 0L,
    val durationMs: Long = 0L,
    val currentTrackId: String = "",
    val volumePct: Int = 85,
    val advancePct: Int = 50,
    val confirmTrashTrackId: String? = null,
    val showLogin: Boolean = false,
) {
    val visibleTracks: List<Track>
        get() = if (unheardOnly) {
            tracks.filterNot { PlaybackRules.titleIsHeard(it.title) }
        } else {
            tracks
        }
}

class PlayerViewModel(app: Application) : AndroidViewModel(app) {
    private val api = TrebloApi()
    private val audio = AudioController(app)
    private val prefs = app.getSharedPreferences("treblo_companion", Context.MODE_PRIVATE)

    private val _state = MutableStateFlow(
        PlayerUiState(
            volumePct = prefs.getInt(KEY_VOLUME, 85),
            advancePct = prefs.getInt(KEY_ADVANCE, 50),
            unheardOnly = prefs.getBoolean(KEY_UNHEARD, false),
        ),
    )
    val state: StateFlow<PlayerUiState> = _state.asStateFlow()

    private val heardMarked = mutableSetOf<String>()
    private var pollJob: Job? = null

    init {
        audio.setVolumePct(_state.value.volumePct)
        audio.advancePct = _state.value.advancePct
        pollJob = viewModelScope.launch {
            while (isActive) {
                audio.pollPosition()
                val current = audio.currentTrack()
                _state.update {
                    it.copy(
                        playing = audio.playing.value,
                        positionMs = audio.positionMs.value,
                        durationMs = audio.durationMs.value,
                        currentTrackId = current?.id.orEmpty(),
                        selectedTrackId = current?.id?.ifBlank { null } ?: it.selectedTrackId,
                        volumePct = audio.volumePct(),
                    )
                }
                maybeMarkHeard()
                delay(400)
            }
        }
        checkSession()
    }

    fun checkSession() {
        viewModelScope.launch {
            _state.update { it.copy(checkingSession = true, status = "Verificando sessão…") }
            val ok = api.hasSession()
            _state.update {
                it.copy(
                    loggedIn = ok,
                    checkingSession = false,
                    showLogin = !ok,
                    status = if (ok) "Sessão ativa" else "Faça login no Treblo",
                )
            }
            if (ok) refreshProjects()
        }
    }

    fun onLoginCompleted() {
        _state.update { it.copy(showLogin = false) }
        checkSession()
    }

    fun openLogin() {
        _state.update { it.copy(showLogin = true) }
    }

    fun refreshProjects() {
        viewModelScope.launch {
            _state.update { it.copy(loading = true, status = "Atualizando projetos…") }
            try {
                val projects = api.listProjects()
                val keepId = _state.value.selectedProjectId
                val selected = when {
                    projects.any { it.id == keepId } -> keepId
                    projects.isNotEmpty() -> projects.first().id
                    else -> ""
                }
                _state.update {
                    it.copy(
                        projects = projects,
                        selectedProjectId = selected,
                        loading = false,
                        status = if (projects.isEmpty()) "Nenhum projeto" else "${projects.size} projetos",
                        loggedIn = true,
                    )
                }
                if (selected.isNotBlank()) loadTracks(selected)
            } catch (e: Exception) {
                _state.update {
                    it.copy(
                        loading = false,
                        loggedIn = false,
                        showLogin = true,
                        status = "Sessão inválida: ${e.message}",
                    )
                }
            }
        }
    }

    fun selectProject(projectId: String) {
        if (projectId == _state.value.selectedProjectId) return
        audio.stop()
        _state.update {
            it.copy(
                selectedProjectId = projectId,
                tracks = emptyList(),
                selectedTrackId = "",
                currentTrackId = "",
                status = "Carregando músicas…",
            )
        }
        loadTracks(projectId)
    }

    fun setSort(sort: TrackSort) {
        val sorted = sortTracks(_state.value.tracks, sort)
        _state.update { it.copy(sort = sort, tracks = sorted) }
        syncPlaylist(preferTrackId = _state.value.currentTrackId.ifBlank { _state.value.selectedTrackId })
    }

    fun setPlayMode(mode: PlayMode) {
        audio.playMode = mode
        _state.update { it.copy(playMode = mode) }
    }

    fun setUnheardOnly(enabled: Boolean) {
        prefs.edit().putBoolean(KEY_UNHEARD, enabled).apply()
        _state.update { it.copy(unheardOnly = enabled) }
        val prefer = _state.value.currentTrackId.ifBlank { _state.value.selectedTrackId }
        syncPlaylist(preferTrackId = prefer)
        val visible = _state.value.visibleTracks
        _state.update {
            it.copy(
                status = if (enabled) {
                    "Só sem (heard): ${visible.size}"
                } else {
                    "Todas: ${it.tracks.size}"
                },
                selectedTrackId = when {
                    visible.any { t -> t.id == it.selectedTrackId } -> it.selectedTrackId
                    visible.isNotEmpty() -> visible.first().id
                    else -> ""
                },
            )
        }
    }

    fun selectTrack(trackId: String) {
        _state.update { it.copy(selectedTrackId = trackId) }
    }

    fun playTrack(trackId: String) {
        val playlist = _state.value.visibleTracks
        val index = playlist.indexOfFirst { it.id == trackId }
        if (index < 0) return
        audio.setTracks(playlist)
        _state.update { it.copy(selectedTrackId = trackId) }
        audio.playIndex(index)
        startPlaybackService()
    }

    fun togglePlay() {
        if (audio.currentTrack() == null) {
            val selected = _state.value.selectedTrackId
            val visible = _state.value.visibleTracks
            when {
                selected.isNotBlank() && visible.any { it.id == selected } -> playTrack(selected)
                visible.isNotEmpty() -> playTrack(visible.first().id)
            }
            return
        }
        audio.toggle()
        if (audio.playing.value) startPlaybackService()
    }

    fun playPrevious() {
        audio.playPrevious()
        startPlaybackService()
    }

    fun playNext() {
        audio.playNext()
        startPlaybackService()
    }

    fun seek(positionMs: Long) = audio.seek(positionMs)

    fun setVolumePct(pct: Int) {
        val value = pct.coerceIn(0, 100)
        audio.setVolumePct(value)
        prefs.edit().putInt(KEY_VOLUME, value).apply()
        _state.update { it.copy(volumePct = value) }
    }

    fun setAdvancePct(pct: Int) {
        val value = pct.coerceIn(5, 100)
        audio.advancePct = value
        prefs.edit().putInt(KEY_ADVANCE, value).apply()
        _state.update { it.copy(advancePct = value) }
    }

    fun toggleFavorite() {
        val track = selectedOrCurrentTrack() ?: return
        viewModelScope.launch {
            val desired = !track.favorite
            try {
                api.setFavorite(track.id, desired)
                updateTrack(track.id) { it.copy(favorite = desired) }
                _state.update {
                    it.copy(status = if (desired) "♥ Favoritada" else "♡ Desfavoritada")
                }
            } catch (e: Exception) {
                _state.update { it.copy(status = "Falha no favorito: ${e.message}") }
            }
        }
    }

    fun rate(score: String) {
        val track = selectedOrCurrentTrack() ?: return
        if (ScoreRules.scoreValue(score) <= 0) {
            _state.update { it.copy(confirmTrashTrackId = track.id) }
            return
        }
        viewModelScope.launch {
            val newTitle = ScoreRules.titleWithScore(track.title, score)
            try {
                api.renameTrack(track.id, newTitle)
                updateTrack(track.id) { it.copy(title = newTitle) }
                if (!track.favorite) {
                    api.setFavorite(track.id, true)
                    updateTrack(track.id) { it.copy(favorite = true) }
                }
                _state.update { it.copy(status = "Nota $score aplicada") }
            } catch (e: Exception) {
                _state.update { it.copy(status = "Falha na nota: ${e.message}") }
            }
        }
    }

    fun confirmTrash() {
        val trackId = _state.value.confirmTrashTrackId ?: return
        _state.update { it.copy(confirmTrashTrackId = null) }
        viewModelScope.launch {
            try {
                api.trashTrack(trackId)
                val remaining = _state.value.tracks.filterNot { it.id == trackId }
                _state.update {
                    it.copy(
                        tracks = remaining,
                        selectedTrackId = remaining.firstOrNull()?.id.orEmpty(),
                        status = "Enviada à lixeira",
                    )
                }
                syncPlaylist(preferTrackId = _state.value.selectedTrackId)
                if (_state.value.visibleTracks.isEmpty()) audio.stop()
            } catch (e: Exception) {
                _state.update { it.copy(status = "Falha na lixeira: ${e.message}") }
            }
        }
    }

    fun dismissTrash() {
        _state.update { it.copy(confirmTrashTrackId = null) }
    }

    private fun loadTracks(projectId: String) {
        viewModelScope.launch {
            _state.update { it.copy(loading = true) }
            try {
                val tracks = sortTracks(api.listTracks(projectId), _state.value.sort)
                _state.update {
                    it.copy(
                        tracks = tracks,
                        loading = false,
                        selectedTrackId = tracks.firstOrNull()?.id.orEmpty(),
                        status = "${tracks.size} músicas",
                    )
                }
                syncPlaylist(preferTrackId = _state.value.selectedTrackId)
            } catch (e: Exception) {
                _state.update {
                    it.copy(loading = false, status = "Erro ao listar músicas: ${e.message}")
                }
            }
        }
    }

    private fun syncPlaylist(preferTrackId: String) {
        val playlist = _state.value.visibleTracks
        val wasPlaying = audio.playing.value
        val currentId = audio.currentTrack()?.id.orEmpty().ifBlank { preferTrackId }
        audio.setTracks(playlist)
        val index = playlist.indexOfFirst { it.id == currentId }
        when {
            index >= 0 -> {
                // Índice remapeado em setTracks; só reinicia se a faixa atual mudou.
                if (audio.currentTrack()?.id != currentId) {
                    audio.playIndex(index, autoplay = wasPlaying)
                }
            }
            playlist.isEmpty() -> audio.stop()
            wasPlaying -> {
                // Faixa saiu do filtro (ex.: ganhou (heard)) — segue para a próxima visível.
                audio.playIndex(0, autoplay = true)
            }
        }
    }

    private fun sortTracks(tracks: List<Track>, sort: TrackSort): List<Track> =
        when (sort) {
            TrackSort.NEWEST -> tracks.sortedWith(
                compareByDescending<Track> { it.createdAt }.thenByDescending { it.apiIndex },
            )
            TrackSort.OLDEST -> tracks.sortedWith(
                compareBy<Track> { it.createdAt }.thenBy { it.apiIndex },
            )
            TrackSort.ALPHA -> tracks.sortedBy { it.title.lowercase() }
        }

    private fun selectedOrCurrentTrack(): Track? {
        val state = _state.value
        val id = state.selectedTrackId.ifBlank { state.currentTrackId }
        return state.tracks.firstOrNull { it.id == id }
            ?: state.visibleTracks.firstOrNull()
    }

    private fun updateTrack(trackId: String, transform: (Track) -> Track) {
        _state.update { ui ->
            ui.copy(tracks = ui.tracks.map { if (it.id == trackId) transform(it) else it })
        }
        syncPlaylist(preferTrackId = trackId)
    }

    private suspend fun maybeMarkHeard() {
        val track = audio.currentTrack() ?: return
        val full = _state.value.tracks.firstOrNull { it.id == track.id } ?: track
        if (!audio.playing.value) return
        if (audio.positionMs.value < 10_000) return
        if (full.id in heardMarked) return
        if (PlaybackRules.titleIsHeard(full.title)) {
            heardMarked += full.id
            return
        }
        heardMarked += full.id
        val newTitle = ScoreRules.withHeard(full.title)
        try {
            api.renameTrack(full.id, newTitle)
            updateTrack(full.id) { it.copy(title = newTitle) }
        } catch (_: Exception) {
            heardMarked.remove(full.id)
        }
    }

    private fun startPlaybackService() {
        val context = getApplication<Application>()
        ContextCompat.startForegroundService(
            context,
            Intent(context, PlaybackService::class.java),
        )
    }

    override fun onCleared() {
        pollJob?.cancel()
        audio.release()
        super.onCleared()
    }

    companion object {
        private const val KEY_VOLUME = "volume_pct"
        private const val KEY_ADVANCE = "advance_pct"
        private const val KEY_UNHEARD = "unheard_only"
    }
}
