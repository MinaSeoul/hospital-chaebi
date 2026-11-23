package kr.ac.smu.team4.documentscanner

import org.junit.Assert.*
import org.junit.Test
import kotlin.math.abs

class DocumentWhiteningTest {
  private fun rgb(r: Int, g: Int = r, b: Int = r) = (255 shl 24) or (r shl 16) or (g shl 8) or b
  private fun channels(p: Int) = intArrayOf((p ushr 16) and 255, (p ushr 8) and 255, p and 255)

  @Test fun grayPaperBrightensWithoutErasingPencilOrBlackChecks() {
    val pixels = IntArray(1000) { rgb(180) }
    pixels[0] = rgb(160); pixels[1] = rgb(175); pixels[2] = rgb(0)
    DocumentWhitening.apply(pixels, 100, 10)
    val paper = channels(pixels[999])[0]
    assertTrue(paper >= 245)
    assertTrue(paper - channels(pixels[0])[0] >= 20)
    assertTrue(paper - channels(pixels[1])[0] >= 5)
    assertEquals(rgb(0), pixels[2])
  }

  @Test fun coloredPenAndHighlighterKeepChannelRatiosEvenAtTheWhiteLimit() {
    val inks = intArrayOf(rgb(180, 180, 60), rgb(65, 160, 220), rgb(240, 110, 160))
    val pixels = IntArray(1000) { rgb(180) }
    inks.copyInto(pixels)
    DocumentWhitening.apply(pixels, 100, 10)
    for (i in inks.indices) {
      val before = channels(inks[i]); val after = channels(pixels[i])
      for (channel in 0..2) {
        val beforeRatio = before[channel].toDouble() / before.max()
        val afterRatio = after[channel].toDouble() / after.max()
        assertTrue(abs(beforeRatio - afterRatio) <= 0.01)
      }
      assertTrue(after.max() - after.min() >= before.max() - before.min())
    }
  }

  @Test fun alreadyWhiteScansKeepTheirOriginalPixels() {
    val pixels = IntArray(1000) { rgb(255) }
    pixels[0] = rgb(230); pixels[1] = rgb(255, 255, 160); pixels[2] = rgb(25)
    val original = pixels.clone()
    DocumentWhitening.apply(pixels, 100, 10)
    assertArrayEquals(original, pixels)
  }

  @Test fun darkOrPredominantlyColoredPhotosAreNotForcedToWhite() {
    for (color in intArrayOf(rgb(70), rgb(30, 120, 190))) {
      val pixels = IntArray(1000) { color }
      val original = pixels.clone()
      DocumentWhitening.apply(pixels, 100, 10)
      assertArrayEquals(original, pixels)
    }
  }

  @Test fun isolatedWhiteGlareDoesNotPreventPaperCorrection() {
    val pixels = IntArray(1000) { if (it < 20) rgb(255) else rgb(200) }
    DocumentWhitening.apply(pixels, 100, 10)
    assertTrue(channels(pixels.last())[0] >= 245)
    assertEquals(rgb(255), pixels.first())
  }

  @Test fun deepShadowsHaveABoundedGain() {
    val pixels = IntArray(1000) { rgb(90) }
    DocumentWhitening.apply(pixels, 100, 10)
    assertTrue(channels(pixels.last())[0] <= 198)
  }

  @Test fun unevenPaperLightingIsCorrectedLocallyWithoutRemovingFaintWriting() {
    val width = 512; val height = 384
    val pixels = IntArray(width * height) { i -> rgb(150 + 90 * (i % width) / (width - 1)) }
    val annotations = listOf(64, 192, 320, 448)
    for (x in annotations) {
      val background = channels(pixels[height / 2 * width + x])[0]
      pixels[height / 2 * width + x] = rgb(background - 10)
    }
    DocumentWhitening.apply(pixels, width, height)
    for (x in annotations) {
      val paper = channels(pixels[(height / 2 + 1) * width + x])[0]
      val pencil = channels(pixels[height / 2 * width + x])[0]
      assertTrue("Dark paper at $x: $paper", paper >= 235)
      assertTrue("Lost pencil at $x", paper - pencil >= 9)
    }
    // Adjacent pixels across tile boundaries should not reveal the processing grid.
    for (x in 1 until width) {
      val left = channels(pixels[width * 20 + x - 1])[0]
      val right = channels(pixels[width * 20 + x])[0]
      assertTrue(abs(right - left) <= 3)
    }
  }
}
