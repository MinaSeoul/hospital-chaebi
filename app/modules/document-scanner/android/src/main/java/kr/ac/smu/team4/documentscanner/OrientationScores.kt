package kr.ac.smu.team4.documentscanner

internal data class OrientationScore(val degrees: Int, val weight: Double, val lines: Int, val characters: Int)
internal data class OrientationDecision(val degrees: Int, val status: String) {
  fun metadata() = mapOf("degrees" to degrees, "status" to status)
}

internal object OrientationScores {
  fun choose(scores: List<OrientationScore>): OrientationDecision {
    val ranked = scores.sortedByDescending { it.weight }
    val best = ranked.firstOrNull() ?: return OrientationDecision(0, "uncertain")
    val second = ranked.getOrNull(1)?.weight ?: 0.0
    if (scores.size != 4 || best.lines < 3 || best.characters < 30 || best.weight < 20 ||
      best.weight < second * 1.35 || best.weight - second < 12) return OrientationDecision(0, "uncertain")
    return OrientationDecision(best.degrees, if (best.degrees == 0) "upright" else "rotated")
  }
}
