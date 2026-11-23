package kr.ac.smu.team4.documentscanner

import kotlin.math.*

internal object DocumentWhitening {
  fun apply(pixels: IntArray, width: Int, height: Int) {
    require(width > 0 && height > 0 && pixels.size == width * height)
    if (pixels.isEmpty()) return
    val columns = ceil(width / 128.0).toInt().coerceIn(1, 24)
    val rows = ceil(height / 128.0).toInt().coerceIn(1, 24)
    val histograms = Array(columns * rows) { IntArray(256) }
    val samples = IntArray(columns * rows)
    val neutral = IntArray(columns * rows)
    val step = max(1, sqrt(pixels.size / 65536.0).toInt())
    for (y in 0 until height step step) for (x in 0 until width step step) {
      val cell = (y * rows / height) * columns + x * columns / width
      val p = pixels[y * width + x]
      val r = (p ushr 16) and 255; val g = (p ushr 8) and 255; val b = p and 255
      samples[cell]++
      if (maxOf(r, g, b) - minOf(r, g, b) > 48) continue
      val light = (77 * r + 150 * g + 29 * b + 128) ushr 8
      if (light < 72) continue
      histograms[cell][light]++; neutral[cell]++
    }
    if (neutral.sum() < max(32, samples.sum() / 4)) return
    val paper = DoubleArray(columns * rows) { Double.NaN }
    for (cell in paper.indices) {
      if (neutral[cell] < max(16, samples[cell] / 4)) continue
      var count = 0
      for (level in 72..255) {
        count += histograms[cell][level]
        if (count >= ceil(neutral[cell] * 0.85).toInt()) { paper[cell] = level.toDouble(); break }
      }
    }
    val known = paper.indices.filter { paper[it].isFinite() }
    if (known.isEmpty()) return
    for (cell in paper.indices) if (!paper[cell].isFinite()) {
      val nearest = known.minBy { (it % columns - cell % columns).toDouble().pow(2) + (it / columns - cell / columns).toDouble().pow(2) }
      paper[cell] = paper[nearest]
    }
    val positions = DoubleArray(width) { ((it + 0.5) * columns / width - 0.5).coerceIn(0.0, (columns - 1).toDouble()) }
    // Interpolate paper brightness to avoid seams between regions.
    for (y in 0 until height) {
      val fy = ((y + 0.5) * rows / height - 0.5).coerceIn(0.0, (rows - 1).toDouble())
      val top = fy.toInt(); val bottom = min(top + 1, rows - 1); val dy = fy - top
      for (x in 0 until width) {
        val fx = positions[x]; val left = fx.toInt(); val right = min(left + 1, columns - 1); val dx = fx - left
        val a = paper[top * columns + left] * (1 - dx) + paper[top * columns + right] * dx
        val b = paper[bottom * columns + left] * (1 - dx) + paper[bottom * columns + right] * dx
        val background = a * (1 - dy) + b * dy
        if (background >= 255) continue
        val i = y * width + x; val p = pixels[i]
        val red = (p ushr 16) and 255; val green = (p ushr 8) and 255; val blue = p and 255
        // A common RGB scale preserves ink hue even at the white limit.
        val gain = min(2.2, min(255.0 / background, 255.0 / max(1, maxOf(red, green, blue))))
        pixels[i] = (p and -0x1000000) or ((red * gain).roundToInt() shl 16) or
          ((green * gain).roundToInt() shl 8) or (blue * gain).roundToInt()
      }
    }
  }
}
