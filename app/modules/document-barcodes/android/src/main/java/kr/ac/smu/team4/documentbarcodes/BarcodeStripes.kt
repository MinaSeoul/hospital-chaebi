package kr.ac.smu.team4.documentbarcodes

import kotlin.math.*

internal object BarcodeStripes {
  fun gray(color: Int): Int = ((color shr 16 and 255) * 77 +
    (color shr 8 and 255) * 150 + (color and 255) * 29) shr 8

  fun matches(width: Int, height: Int, pixel: (Int, Int) -> Int): Boolean =
    if (width >= height) repeated(width, height) { x, y -> gray(pixel(x, y)) }
    else repeated(height, width) { x, y -> gray(pixel(y, x)) }

  fun repeated(width: Int, height: Int, gray: (Int, Int) -> Int): Boolean {
    if (width < 52 || height < 8 || width.toDouble() / height < 2.5) return false
    val columns = min(width, 1024)
    val sampleY = IntArray(11) { ((.3 + .04 * it) * (height - 1)).roundToInt() }
    if (sampleY.distinct().size < 8) return false
    val rows = sampleY.map { y ->
      IntArray(columns) { x -> gray(x * (width - 1) / (columns - 1), y) }
    }
    val values = rows.flatMap { it.asIterable() }.sorted()
    val low = values[values.size / 10]
    val high = values[values.size * 9 / 10]
    if (high - low < 28) return false
    val patterns = rows.map { row -> BooleanArray(columns) { row[it] * 2 < low + high } }
    if (patterns.any { row -> (1 until columns).count { row[it] != row[it - 1] } < 32 }) return false
    val reference = patterns[5]
    if (reference.count { it }.toDouble() / columns !in 0.18..0.82) return false
    val margin = max(1, ceil(height * .3 * .25 * columns / width).toInt())
    for (slope in -25..25) for (phase in -4..4) {
      var total = 0.0
      var valid = true
      for ((index, row) in patterns.withIndex()) {
        val shift = ((sampleY[index] - sampleY[5]) * slope / 100.0 * columns / width + phase / 10.0).roundToInt()
        val matches = (margin until columns - margin).count { reference[it] == row[it + shift] }
        val agreement = matches.toDouble() / (columns - 2 * margin)
        if (agreement < .85) { valid = false; break }
        total += agreement
      }
      if (valid && total / patterns.size >= .91) return true
    }
    // Interpolated gray rows preserve subpixel shifts in thin, blurred bars.
    val edge = margin + 1
    val count = columns - 2 * edge
    for (slope in -25..25) {
      var total = 0.0
      var valid = true
      for ((index, row) in rows.withIndex()) {
        val shift = (sampleY[index] - sampleY[5]) * slope / 100.0 * columns / width
        var a = 0.0; var b = 0.0; var aa = 0.0; var bb = 0.0; var ab = 0.0
        for (x in edge until columns - edge) {
          val source = x + shift; val left = floor(source).toInt(); val fraction = source - left
          val v = rows[5][x].toDouble()
          val u = row[left] * (1 - fraction) + row[left + 1] * fraction
          a += v; b += u; aa += v * v; bb += u * u; ab += v * u
        }
        val denominator = sqrt(max(0.0, (count * aa - a * a) * (count * bb - b * b)))
        val correlation = if (denominator > 0) (count * ab - a * b) / denominator else 0.0
        if (correlation < .90) { valid = false; break }
        total += correlation
      }
      if (valid && total / rows.size >= .95) return true
    }
    return false
  }
}
