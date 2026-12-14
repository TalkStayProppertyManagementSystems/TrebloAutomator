package com.copacabana.treblocompanion.data

data class Project(
    val id: String,
    val title: String,
    val favorite: Boolean = false,
)

data class Track(
    val id: String,
    val title: String,
    val source: String,
    val favorite: Boolean = false,
    val duration: Double = 0.0,
    val createdAt: String = "",
    val apiIndex: Int = 0,
)

enum class TrackSort {
    NEWEST,
    OLDEST,
    ALPHA,
}

enum class PlayMode {
    SEQUENCE,
    SHUFFLE,
    REPEAT,
}

object ScoreRules {
    val SCORES = listOf("0", "1", "3", "5", "7", "9", "9.3", "9.5", "9.7", "10")

    private val scorePrefix =
        Regex("""^\++\s*(?:0|1|3|5|7|9(?:[.,][357])?|10)\s+""", RegexOption.IGNORE_CASE)
    private val strayPlus = Regex("""^\++\s*""")
    private val heardSuffix = Regex("""\s*\(heard\)\s*$""", RegexOption.IGNORE_CASE)

    fun scoreValue(score: String): Double =
        score.replace(',', '.').toDoubleOrNull() ?: 0.0

    fun stripScorePrefix(title: String): String {
        var base = title.trim()
        repeat(6) {
            val cleaned = strayPlus.replace(scorePrefix.replace(base, "").trim(), "").trim()
            if (cleaned == base) return base
            base = cleaned
        }
        return base
    }

    fun titleWithScore(title: String, score: String): String {
        val heard = heardSuffix.containsMatchIn(title)
        var base = heardSuffix.replace(title, "").trim()
        base = stripScorePrefix(base)
        if (scoreValue(score) <= 0) {
            return base + if (heard) " (heard)" else ""
        }
        return "+$score $base" + if (heard) " (heard)" else ""
    }

    fun withHeard(title: String): String {
        val clean = heardSuffix.replace(title, "").trim()
        return "$clean (heard)"
    }
}
