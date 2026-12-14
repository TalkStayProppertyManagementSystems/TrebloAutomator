package com.copacabana.treblocompanion.player

import android.content.Context
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.exoplayer.ExoPlayer
import com.copacabana.treblocompanion.data.PlayMode
import com.copacabana.treblocompanion.data.PlaybackRules
import com.copacabana.treblocompanion.data.Track
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlin.random.Random

class AudioController(context: Context) {
    private val appContext = context.applicationContext
    private val player: ExoPlayer = PlayerHub.ensurePlayer(appContext)

    private val _playing = MutableStateFlow(false)
    val playing: StateFlow<Boolean> = _playing.asStateFlow()

    private val _positionMs = MutableStateFlow(0L)
    val positionMs: StateFlow<Long> = _positionMs.asStateFlow()

    private val _durationMs = MutableStateFlow(0L)
    val durationMs: StateFlow<Long> = _durationMs.asStateFlow()

    private val _currentIndex = MutableStateFlow(-1)
    val currentIndex: StateFlow<Int> = _currentIndex.asStateFlow()

    private var tracks: List<Track> = emptyList()
    var playMode: PlayMode = PlayMode.SEQUENCE
    var advancePct: Int = 50
    private var advanceFiredTrackId: String = ""
    private var advanceArmed: Boolean = false
    private var playingMediaId: String = ""

    private val listener = object : Player.Listener {
        override fun onIsPlayingChanged(isPlaying: Boolean) {
            _playing.value = isPlaying
        }

        override fun onPlaybackStateChanged(playbackState: Int) {
            when (playbackState) {
                Player.STATE_READY -> {
                    val duration = player.duration
                    _durationMs.value = if (duration == C.TIME_UNSET) 0L else duration.coerceAtLeast(0L)
                    _positionMs.value = player.currentPosition.coerceAtLeast(0L)
                    // Só arma o auto-avanço com mídia pronta e duração conhecida.
                    advanceArmed = _durationMs.value > 1_000L &&
                        player.currentMediaItem?.mediaId == playingMediaId
                }
                Player.STATE_ENDED -> {
                    advanceArmed = false
                    playNext()
                }
                Player.STATE_BUFFERING, Player.STATE_IDLE -> {
                    advanceArmed = false
                }
            }
        }

        override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
            playingMediaId = mediaItem?.mediaId.orEmpty()
            advanceFiredTrackId = ""
            advanceArmed = false
            _positionMs.value = 0L
            _durationMs.value = 0L
        }

        override fun onEvents(player: Player, events: Player.Events) {
            if (!events.containsAny(
                    Player.EVENT_PLAYBACK_STATE_CHANGED,
                    Player.EVENT_IS_PLAYING_CHANGED,
                    Player.EVENT_MEDIA_ITEM_TRANSITION,
                )
            ) {
                val duration = player.duration
                if (duration != C.TIME_UNSET && duration > 0) {
                    _durationMs.value = duration
                }
                _positionMs.value = player.currentPosition.coerceAtLeast(0L)
            }
        }
    }

    init {
        player.addListener(listener)
        player.volume = 0.85f
    }

    fun setTracks(newTracks: List<Track>) {
        val currentId = currentTrack()?.id
        tracks = newTracks
        _currentIndex.value = if (currentId != null) {
            newTracks.indexOfFirst { it.id == currentId }
        } else {
            -1
        }
    }

    fun currentTrack(): Track? = tracks.getOrNull(_currentIndex.value)

    fun playIndex(index: Int, autoplay: Boolean = true) {
        if (index !in tracks.indices) return
        _currentIndex.value = index
        advanceFiredTrackId = ""
        advanceArmed = false
        _positionMs.value = 0L
        _durationMs.value = 0L
        val track = tracks[index]
        playingMediaId = track.id
        val metadata = MediaMetadata.Builder()
            .setTitle(track.title)
            .setArtist("Treblo")
            .setAlbumTitle("Treblo Companion")
            .build()
        val item = MediaItem.Builder()
            .setUri(track.source)
            .setMediaId(track.id)
            .setMediaMetadata(metadata)
            .build()
        player.setMediaItem(item)
        player.prepare()
        if (autoplay) player.play() else player.pause()
    }

    fun toggle() {
        if (player.isPlaying) {
            player.pause()
        } else if (_currentIndex.value >= 0) {
            player.play()
        } else if (tracks.isNotEmpty()) {
            playIndex(0)
        }
    }

    fun playPrevious() {
        if (tracks.isEmpty()) return
        val index = if (_currentIndex.value >= 0) _currentIndex.value - 1 else 0
        playIndex(((index % tracks.size) + tracks.size) % tracks.size)
    }

    fun playNext() {
        if (tracks.isEmpty()) return
        val index = when (playMode) {
            PlayMode.REPEAT -> _currentIndex.value.coerceAtLeast(0)
            PlayMode.SHUFFLE -> {
                if (tracks.size <= 1) 0
                else {
                    val choices = tracks.indices.filter { it != _currentIndex.value }
                    choices[Random.nextInt(choices.size)]
                }
            }
            PlayMode.SEQUENCE -> {
                if (_currentIndex.value < 0) 0
                else (_currentIndex.value + 1) % tracks.size
            }
        }
        playIndex(index)
    }

    fun playNextUnheard(): Boolean {
        val index = PlaybackRules.nextUnheardIndex(tracks, _currentIndex.value)
        if (index < 0) return false
        playIndex(index)
        return true
    }

    fun seek(positionMs: Long) {
        player.seekTo(positionMs.coerceAtLeast(0L))
        _positionMs.value = player.currentPosition
    }

    fun setVolumePct(pct: Int) {
        val value = pct.coerceIn(0, 100)
        player.volume = value / 100f
    }

    fun volumePct(): Int = (player.volume * 100f).toInt().coerceIn(0, 100)

    fun pollPosition() {
        if (player.playbackState == Player.STATE_READY || player.isPlaying) {
            val duration = player.duration
            if (duration != C.TIME_UNSET && duration > 0) {
                _durationMs.value = duration
            }
            _positionMs.value = player.currentPosition.coerceAtLeast(0L)
        }
        maybeAutoAdvance()
    }

    private fun maybeAutoAdvance() {
        if (!advanceArmed || !_playing.value) return
        val track = currentTrack() ?: return
        if (track.id != playingMediaId) return
        val duration = _durationMs.value
        val position = _positionMs.value
        // Evita disparo com buffer/glitch no início da faixa.
        if (duration < 2_000L || position < 800L) return
        if (
            PlaybackRules.shouldAutoAdvance(
                positionMs = position,
                durationMs = duration,
                advancePct = advancePct,
                alreadyFired = advanceFiredTrackId == track.id,
            )
        ) {
            advanceFiredTrackId = track.id
            advanceArmed = false
            playNext()
        }
    }

    fun stop() {
        advanceArmed = false
        playingMediaId = ""
        player.stop()
        _currentIndex.value = -1
        _playing.value = false
        _positionMs.value = 0L
        _durationMs.value = 0L
        advanceFiredTrackId = ""
    }

    fun release() {
        player.removeListener(listener)
    }
}
