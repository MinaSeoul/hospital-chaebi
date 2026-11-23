package kr.ac.smu.team4.documentscanner

import org.junit.Assert.*
import org.junit.Test

class OrientationScoresTest {
  private fun scores(best: Int) = listOf(0, 90, 180, 270).map {
    OrientationScore(it, if (it == best) 200.0 else 15.0, 6, 220)
  }
  @Test fun choosesReadingDirectionWithoutUsingPageDimensions() {
    for (degrees in listOf(0, 90, 180, 270)) {
      assertEquals(degrees, OrientationScores.choose(scores(degrees)).degrees)
      assertEquals(if (degrees == 0) "upright" else "rotated", OrientationScores.choose(scores(degrees)).status)
    }
  }
  @Test fun keepsAmbiguousSparseAndIncompleteResultsUnrotated() {
    val cases = listOf(
      listOf(0, 90, 180, 270).map { OrientationScore(it, 100.0, 6, 150) },
      scores(90).map { it.copy(lines = 1) },
      scores(180).map { it.copy(characters = 10) },
      scores(270).take(2), emptyList())
    for (scores in cases) assertEquals(OrientationDecision(0, "uncertain"), OrientationScores.choose(scores))
  }
}
