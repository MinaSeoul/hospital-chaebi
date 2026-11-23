package kr.ac.smu.team4.documentbarcodes

import org.junit.Assert.*
import org.junit.Test

class QrTilesTest {
  @Test fun overlappingTilesCoverPageEdgesWithoutChangingShape() {
    for ((width, height) in listOf(2142 to 2856, 2856 to 2142, 3200 to 3200, 300 to 8000, 200 to 300)) {
      val tiles = QrTiles.create(width, height)
      assertTrue(tiles.size <= 25)
      for (tile in tiles) {
        assertTrue(tile.left >= 0 && tile.top >= 0)
        assertTrue(tile.left + tile.width <= width && tile.top + tile.height <= height)
      }
      for (y in 0 until height step 31) for (x in 0 until width step 31) {
        assertTrue(tiles.any { x in it.left until it.left + it.width && y in it.top until it.top + it.height })
      }
      val columns = tiles.filter { it.top == 0 }
      for ((a, b) in columns.zipWithNext()) assertTrue(b.left < a.left + a.width)
      assertEquals(width, tiles.maxOf { it.left + it.width })
      assertEquals(height, tiles.maxOf { it.top + it.height })
    }
  }
}
