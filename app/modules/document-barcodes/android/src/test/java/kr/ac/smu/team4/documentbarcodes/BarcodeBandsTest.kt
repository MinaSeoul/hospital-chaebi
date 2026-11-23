package kr.ac.smu.team4.documentbarcodes

import org.junit.Assert.*
import org.junit.Test

class BarcodeBandsTest {
  @Test fun bandsCoverTheWholePageWithOverlapAndBoundedMemory() {
    for ((width, height) in listOf(1405 to 1860, 2400 to 3200, 3200 to 2400, 1000 to 100, 300 to 8000)) {
      val bands = BarcodeBands.create(width, height)
      assertEquals(0, bands.first().top)
      assertEquals(height, bands.last().top + bands.last().height)
      assertTrue(bands.size <= 12)
      for (band in bands) {
        assertTrue(band.top >= 0 && band.top + band.height <= height)
        assertTrue(band.outputWidth in 1..2400 && band.outputHeight in 1..2400)
      }
      for (pair in bands.zipWithNext()) assertTrue(pair.second.top < pair.first.top + pair.first.height)
    }
  }
}
