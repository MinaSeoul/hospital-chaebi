package kr.ac.smu.team4.documentbarcodes

import kotlin.math.*

internal data class BarcodeBand(val top: Int, val height: Int, val outputWidth: Int, val outputHeight: Int)

internal object BarcodeBands {
  fun create(width: Int, height: Int): List<BarcodeBand> {
    require(width > 0 && height > 0)
    val bandHeight = max(width / 3, ceil(height / 8.0).toInt()).coerceIn(1, height)
    val outputWidth = min(width, 2400)
    val outputHeight = (bandHeight * 3.0 * outputWidth / width).roundToInt().coerceIn(1, 2400)
    val step = max(1, bandHeight * 3 / 4)
    val last = height - bandHeight
    val tops = (0..last step step).toMutableList()
    if (tops.last() != last) tops.add(last)
    return tops.map { BarcodeBand(it, bandHeight, outputWidth, outputHeight) }
  }
}
