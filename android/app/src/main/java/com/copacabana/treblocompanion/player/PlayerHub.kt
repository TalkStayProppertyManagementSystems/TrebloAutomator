package com.copacabana.treblocompanion.player

import android.content.Context
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.session.MediaSession

/** Player + sessão únicos (UI, serviço e Galaxy Watch). */
object PlayerHub {
    @Volatile
    private var player: ExoPlayer? = null

    @Volatile
    var mediaSession: MediaSession? = null
        private set

    fun ensurePlayer(context: Context): ExoPlayer {
        player?.let { return it }
        synchronized(this) {
            player?.let { return it }
            val created = ExoPlayer.Builder(context.applicationContext).build()
            player = created
            return created
        }
    }

    fun attachSession(session: MediaSession) {
        mediaSession = session
    }

    fun clearSession(session: MediaSession) {
        if (mediaSession === session) {
            mediaSession = null
        }
    }

    fun releaseAll() {
        mediaSession?.release()
        mediaSession = null
        player?.release()
        player = null
    }
}
