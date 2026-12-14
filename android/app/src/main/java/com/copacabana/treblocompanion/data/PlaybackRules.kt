package com.copacabana.treblocompanion.data

object PlaybackRules {
    private val heardSuffix = Regex("""\s*\(heard\)\s*$""", RegexOption.IGNORE_CASE)

    fun titleIsHeard(title: String): Boolean = heardSuffix.containsMatchIn(title)

    fun nextUnheardIndex(tracks: List<Track>, currentIndex: Int): Int {
        if (tracks.isEmpty()) return -1
        val start = if (currentIndex >= 0) currentIndex + 1 else 0
        for (offset in tracks.indices) {
            val index = (start + offset) % tracks.size
            if (!titleIsHeard(tracks[index].title)) return index
        }
        return -1
    }

    fun shouldAutoAdvance(
        positionMs: Long,
        durationMs: Long,
        advancePct: Int,
        alreadyFired: Boolean,
    ): Boolean {
        if (alreadyFired || durationMs <= 0L) return false
        val pct = advancePct.coerceIn(5, 100)
        val threshold = (durationMs * (pct / 100.0)).toLong()
        return positionMs >= threshold
    }
}
