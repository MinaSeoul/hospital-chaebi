package kr.ac.smu.team4.documentbarcodes

import kotlin.math.*

internal data class QrTile(val left: Int, val top: Int, val width: Int, val height: Int)

internal object QrTiles {
  fun create(width: Int, height: Int): List<QrTile> {
    require(width > 0 && height > 0)
    val side = max(512, ceil(max(width, height) / 4.0).toInt())
    val w = min(width, side); val h = min(height, side)
    fun starts(length: Int, size: Int): List<Int> {
      val last = length - size
      val values = (0..last step max(1, size * 3 / 4)).toMutableList()
      if (values.last() != last) values.add(last)
      return values
    }
    return starts(height, h).flatMap { top -> starts(width, w).map { left -> QrTile(left, top, w, h) } }
  }
}
