package kr.ac.smu.team4.documentbarcodes

import kotlin.math.*

internal object BarcodeStripes {
  fun matches(width: Int, height: Int, pixel: (Int, Int) -> Int): Boolean {
    if (width < 32 || height < 8) return false
    val columns = min(width, 1024)
    val rows = 12
    val samples = IntArray(columns * rows)
    val histogram = IntArray(256)
    for (x in 0 until columns) {
      for (y in 0 until rows) {
        val color = pixel(x * (width - 1) / (columns - 1), ((0.25 + 0.5 * y / (rows - 1)) * (height - 1)).roundToInt())
        val gray = ((color shr 16 and 255) * 77 + (color shr 8 and 255) * 150 + (color and 255) * 29) shr 8
        samples[x * rows + y] = gray
        histogram[gray]++
      }
    }
    fun percentile(fraction: Double): Int {
      val target = ceil(samples.size * fraction).toInt()
      var count = 0
      for (i in histogram.indices) { count += histogram[i]; if (count >= target) return i }
      return 255
    }
    val low = percentile(0.1)
    val high = percentile(0.9)
    if (high - low < 50) return false
    val threshold = (low + high) / 2
    var stable = 0
    var darkTotal = 0
    var transitions = 0
    var previous = false
    for (x in 0 until columns) {
      var dark = 0
      for (y in 0 until rows) if (samples[x * rows + y] < threshold) dark++
      if (dark <= 1 || dark >= rows - 1) stable++
      val bar = dark * 2 >= rows
      if (x > 0 && bar != previous) transitions++
      previous = bar
      darkTotal += dark
    }
    val density = darkTotal.toDouble() / samples.size
    return stable.toDouble() / columns >= 0.65 && transitions >= 40 && density in 0.15..0.85
  }
}
