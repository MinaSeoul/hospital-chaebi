package kr.ac.smu.team4.documentbarcodes

import kotlin.math.*

internal data class CodeRegion(val x: Double, val y: Double, val width: Double, val height: Double)

internal object BarcodeLocator {
  fun detect(sourceWidth: Int, sourceHeight: Int, pixels: IntArray): List<CodeRegion> {
    require(sourceWidth > 0 && sourceHeight > 0 && pixels.size == sourceWidth * sourceHeight)
    val scale = min(1.0, 1400.0 / max(sourceWidth, sourceHeight))
    val width = max(1, (sourceWidth * scale).roundToInt())
    val height = max(1, (sourceHeight * scale).roundToInt())
    if (width <= 52 || height <= 8) return emptyList()
    val small = IntArray(width * height) { i ->
      BarcodeStripes.gray(pixels[(i / width * sourceHeight / height) * sourceWidth + i % width * sourceWidth / width])
    }
    val stride = width + 1
    val sums = IntArray(stride * (height + 1))
    for (y in 0 until height) {
      var row = 0
      for (x in 0 until width) {
        if (x in 1 until width - 1 && y in 1 until height - 1) {
          val i = y * width + x
          row += max(0, abs(small[i + 1] - small[i - 1]) - abs(small[i + width] - small[i - width]))
        }
        sums[(y + 1) * stride + x + 1] = sums[y * stride + x + 1] + row
      }
    }
    val mask = ByteArray(width * height)
    for (y in 2 until height - 2) for (x in 10 until width - 10) {
      val left = x - 10; val right = x + 11; val top = y - 2; val bottom = y + 3
      val sum = sums[bottom * stride + right] - sums[top * stride + right] -
        sums[bottom * stride + left] + sums[top * stride + left]
      if (sum > 28 * 105) mask[y * width + x] = 1
    }
    val regions = mutableListOf<CodeRegion>()
    val queue = IntArray(mask.size)
    for (start in mask.indices) {
      if (mask[start] != 1.toByte()) continue
      var size = 1; var position = 0
      queue[0] = start; mask[start] = 0
      var left = start % width; var right = left; var top = start / width; var bottom = top
      while (position < size) {
        val i = queue[position++]; val x = i % width; val y = i / width
        left = min(left, x); right = max(right, x); top = min(top, y); bottom = max(bottom, y)
        fun visit(n: Int) {
          if (n >= 0 && mask[n] == 1.toByte()) { mask[n] = 0; queue[size++] = n }
        }
        visit(if (x > 0) i - 1 else -1); visit(if (x + 1 < width) i + 1 else -1)
        visit(if (y > 0) i - width else -1); visit(if (y + 1 < height) i + width else -1)
      }
      if (right - left <= 50 || bottom - top <= 4 || size <= 300 ||
        (right - left).toDouble() / (bottom - top) <= 2.5) continue
      val sx = sourceWidth.toDouble() / width; val sy = sourceHeight.toDouble() / height
      val fullLeft = (left * sx).roundToInt(); val fullTop = (top * sy).roundToInt()
      val fullRight = min(sourceWidth - 1, (right * sx).roundToInt())
      val fullBottom = min(sourceHeight - 1, (bottom * sy).roundToInt())
      // Localize at reduced size; verify matching bars at source resolution.
      if (!BarcodeStripes.repeated(fullRight - fullLeft + 1, fullBottom - fullTop + 1) { x, y ->
          BarcodeStripes.gray(pixels[(fullTop + y) * sourceWidth + fullLeft + x])
        }) continue
      val x = max(0, left - 8).toDouble() / width; val y = max(0, top - 3).toDouble() / height
      regions.add(CodeRegion(x, y, min(width, right + 8).toDouble() / width - x,
        min(height, bottom + 3).toDouble() / height - y))
    }
    return regions
  }
}
