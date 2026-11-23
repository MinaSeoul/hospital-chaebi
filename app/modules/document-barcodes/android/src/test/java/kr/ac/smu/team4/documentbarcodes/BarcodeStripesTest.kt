package kr.ac.smu.team4.documentbarcodes

import org.junit.Assert.*
import org.junit.Test

class BarcodeStripesTest {
  private val dark = 0xff202020.toInt()
  private val paper = 0xffdddddd.toInt()

  @Test fun acceptsThinVerticalBarsWithoutDecodingTheirContents() {
    assertTrue(BarcodeStripes.matches(360, 32) { x, _ -> if (x % 7 < 3) dark else paper })
  }

  @Test fun rejectsBlankPagesBordersAndTextLikePatterns() {
    assertFalse(BarcodeStripes.matches(360, 32) { _, _ -> paper })
    assertFalse(BarcodeStripes.matches(360, 32) { _, y -> if (y < 10) dark else paper })
    assertFalse(BarcodeStripes.matches(360, 32) { x, y -> if ((x / 3 + y / 3) % 2 == 0) dark else paper })
    assertFalse(BarcodeStripes.matches(360, 32) { x, _ -> if (x < 180) dark else paper })
    assertFalse(BarcodeStripes.matches(150, 32) { x, _ -> if (x % 10 < 5) dark else paper })
  }

  @Test fun rejectsLowContrastAndTinyRegions() {
    assertFalse(BarcodeStripes.matches(360, 32) { x, _ -> if (x % 7 < 3) 0xffcccccc.toInt() else paper })
    assertFalse(BarcodeStripes.matches(20, 6) { x, _ -> if (x % 4 < 2) dark else paper })
  }

  @Test fun acceptsFaintBarsOnlyWhenRowsAgree() {
    val ink = 0xffbdbdbd.toInt()
    assertTrue(BarcodeStripes.matches(360, 48) { x, _ -> if (x % 7 < 3) ink else paper })
    assertFalse(BarcodeStripes.matches(360, 48) { x, y -> if ((x / 3 + y / 3) % 2 == 0) ink else paper })
  }
}
