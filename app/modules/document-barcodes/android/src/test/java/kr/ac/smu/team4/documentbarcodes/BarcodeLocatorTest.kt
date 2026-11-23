package kr.ac.smu.team4.documentbarcodes

import org.junit.Assert.*
import org.junit.Test

class BarcodeLocatorTest {
  private val ink = 0xff181818.toInt()
  private val paper = 0xffeeeeee.toInt()
  private val width = 900
  private val height = 700

  private fun page(draw: (Int, Int) -> Boolean) = IntArray(width * height) { i ->
    if (draw(i % width, i / width)) ink else paper
  }

  @Test fun locatesSmallBarsWithoutAnMlKitCandidate() {
    val pixels = page { x, y -> x in 200..370 && y in 100..125 && (x - 200) % 5 < 2 }
    val boxes = BarcodeLocator.detect(width, height, pixels)
    assertEquals(1, boxes.size)
    val box = boxes.single()
    assertTrue(box.x * width <= 200 && (box.x + box.width) * width >= 370)
    assertTrue(box.y * height <= 100 && (box.y + box.height) * height >= 125)
  }

  @Test fun findsSeparateCodesAndKeepsCoordinatesOnPage() {
    val pixels = page { x, y ->
      ((x in 100..360 && y in 100..135) || (x in 500..800 && y in 500..535)) && x % 7 < 3
    }
    val boxes = BarcodeLocator.detect(width, height, pixels)
    assertEquals(2, boxes.size)
    boxes.forEach { assertTrue(it.x >= 0 && it.y >= 0 && it.x + it.width <= 1 && it.y + it.height <= 1) }
  }

  @Test fun rejectsParagraphsTablesAndBlankPaper() {
    val paragraph = page { x, y ->
      x in 60..800 && y in 80..600 && y % 28 < 14 &&
        ((x / 3 + y / 3) % 4 == 0 || (x % 16 < 2 && y % 7 < 5))
    }
    val table = page { x, y -> x in 60..800 && y in 80..600 && (x % 80 < 2 || y % 60 < 2) }
    for (pixels in listOf(paragraph, table, page { _, _ -> false })) {
      assertTrue(BarcodeLocator.detect(width, height, pixels).isEmpty())
    }
  }

  @Test fun acceptsSlightlySlantedStripesAndRejectsTextRows() {
    assertTrue(BarcodeStripes.matches(360, 32) { x, y -> if ((x - y / 5 + 100) % 7 < 3) ink else paper })
    assertTrue(BarcodeStripes.matches(32, 360) { _, y -> if (y % 7 < 3) ink else paper })
    assertFalse(BarcodeStripes.matches(360, 160) { x, y -> if (y % 28 < 14 && (x / 3 + y / 3) % 2 == 0) ink else paper })
  }

  @Test fun acceptsAntialiasedThinBarsAtTheEdgeOfAnImage() {
    val pixels = IntArray(width * height) { i ->
      val x = i % width; val y = i / width
      if (x > 230 || y > 45) paper else {
        val position = x - y * .03
        val left = kotlin.math.floor(position).toInt(); val fraction = position - left
        fun value(at: Int) = if (Math.floorMod(at, 5) < 2) 35 else 225
        val gray = (value(left) * (1 - fraction) + value(left + 1) * fraction).toInt()
        0xff000000.toInt() or (gray shl 16) or (gray shl 8) or gray
      }
    }
    assertEquals(1, BarcodeLocator.detect(width, height, pixels).size)
  }

  @Test fun acceptsShortSkewedBarcodeWithUnevenTopAndBottom() {
    val pixels = page { x, y ->
      val localX = x - 200
      val localY = y - 100 - localX / 12
      localX in 0..175 && localY in 0..35 && (localX + localY / 20) % 10 < 4
    }
    assertEquals(1, BarcodeLocator.detect(width, height, pixels).size)
  }

  @Test fun rejectsTinyTextWithTooFewDistinctScanRows() {
    assertFalse(BarcodeStripes.matches(200, 11) { x, _ -> if (x % 7 < 3) ink else paper })
  }
}
