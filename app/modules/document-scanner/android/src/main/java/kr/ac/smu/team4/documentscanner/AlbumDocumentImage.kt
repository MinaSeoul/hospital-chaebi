package kr.ac.smu.team4.documentscanner

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.media.ExifInterface
import android.net.Uri
import org.opencv.android.OpenCVLoader
import org.opencv.android.Utils
import org.opencv.core.*
import org.opencv.imgproc.Imgproc
import java.io.File
import kotlin.math.*
import kotlin.random.Random

internal class AlbumDocumentImage(private val cacheDir: File) {
  private val root get() = File(cacheDir, "redaction-work").canonicalFile

  private fun read(uri: String, maxSide: Int): Bitmap {
    val parsed = Uri.parse(uri)
    require(parsed.scheme == "file" && parsed.authority.isNullOrEmpty() && parsed.query == null && parsed.fragment == null)
    val file = File(requireNotNull(parsed.path)).canonicalFile
    require(file.parentFile == root && file.name.matches(Regex("source-[0-9]+-[0-9]+\\.jpg")))
    require(file.isFile && file.length() <= 50_000_000)
    val orientation = ExifInterface(file.path).getAttributeInt(ExifInterface.TAG_ORIENTATION, 1)
    require(orientation == 1 || orientation == 0)
    val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeFile(file.path, options)
    require(options.outWidth in 1..16000 && options.outHeight in 1..16000
      && options.outWidth.toLong() * options.outHeight <= 100_000_000)
    options.inJustDecodeBounds = false
    options.inSampleSize = 1
    options.inPreferredConfig = Bitmap.Config.ARGB_8888
    while (max(options.outWidth, options.outHeight) / options.inSampleSize > maxSide) options.inSampleSize *= 2
    return requireNotNull(BitmapFactory.decodeFile(file.path, options))
  }

  fun detect(uri: String): List<List<Double>>? {
    check(OpenCVLoader.initLocal())
    val bitmap = read(uri, 1600)
    val rgba = Mat(); val gray = Mat()
    try {
      Utils.bitmapToMat(bitmap, rgba)
      Imgproc.cvtColor(rgba, gray, Imgproc.COLOR_RGBA2GRAY)
      Imgproc.GaussianBlur(gray, gray, Size(5.0, 5.0), 0.0)
      val strong = findOutline(gray, bitmap.width, bitmap.height, false)
      if (strong != null && strong.first >= 0.65) return strong.second
      // Pale paper edges can be weaker than the printed table borders.
      val faint = findOutline(gray, bitmap.width, bitmap.height, true)
      return faint?.second ?: strong?.second
    } finally { gray.release(); rgba.release(); bitmap.recycle() }
  }

  private fun findOutline(gray: Mat, width: Int, height: Int, faint: Boolean): Pair<Double, List<List<Double>>>? {
    val edges = Mat(); val hierarchy = Mat()
    val kernelSize = if (faint) 3.0 else 5.0
    val kernel = Imgproc.getStructuringElement(Imgproc.MORPH_RECT, Size(kernelSize, kernelSize))
    val contours = mutableListOf<MatOfPoint>()
    var best: Pair<Double, List<List<Double>>>? = null
    try {
      Imgproc.Canny(gray, edges, if (faint) 5.0 else 50.0, if (faint) 15.0 else 150.0)
      Imgproc.morphologyEx(edges, edges, Imgproc.MORPH_CLOSE, kernel)
      Imgproc.findContours(edges, contours, hierarchy, Imgproc.RETR_LIST, Imgproc.CHAIN_APPROX_SIMPLE)
      val imageArea = width.toDouble() * height
      for (contour in contours.sortedByDescending { Imgproc.contourArea(it) }.take(30)) {
        val curve = MatOfPoint2f(); val approx = MatOfPoint2f(); val polygon = MatOfPoint(); val indices = MatOfInt()
        try {
          val source = contour.toArray()
          if (faint) {
            Imgproc.convexHull(contour, indices)
            curve.fromArray(*indices.toArray().map { source[it] }.toTypedArray())
          } else curve.fromArray(*source)
          Imgproc.approxPolyDP(curve, approx, Imgproc.arcLength(curve, true) * 0.02, true)
          if (approx.total() != 4L) continue
          polygon.fromArray(*approx.toArray())
          val area = abs(Imgproc.contourArea(polygon)) / imageArea
          if (area < (if (faint) 0.65 else 0.15) || area > 0.995 || !Imgproc.isContourConvex(polygon)) continue
          if (faint && abs(Imgproc.contourArea(contour)) / (area * imageArea) < 0.85) continue
          val points = order(approx.toArray().toList()).map { listOf(
            (it.x / (width - 1).coerceAtLeast(1)).coerceIn(0.0, 1.0),
            (it.y / (height - 1).coerceAtLeast(1)).coerceIn(0.0, 1.0)) }
          if (faint && points.count { p -> p.any { it < 0.01 || it > 0.99 } } >= 2) continue
          if (valid(points) && area > (best?.first ?: 0.0)) best = area to points
        } finally { curve.release(); approx.release(); polygon.release(); indices.release() }
      }
      return best
    } finally {
      contours.forEach { it.release() }; kernel.release(); hierarchy.release()
      edges.release()
    }
  }

  private fun order(points: List<Point>): List<Point> {
    val cx = points.sumOf { it.x } / 4; val cy = points.sumOf { it.y } / 4
    val ordered = points.sortedBy { atan2(it.y - cy, it.x - cx) }
    val first = ordered.indices.minBy { ordered[it].x + ordered[it].y }
    return List(4) { ordered[(first + it) % 4] }
  }

  fun rectify(uri: String, corners: List<List<Double>>): Map<String, Any> {
    require(valid(corners))
    check(OpenCVLoader.initLocal())
    val bitmap = read(uri, 3200)
    val source = Mat(); val result = Mat(); val from = MatOfPoint2f(); val to = MatOfPoint2f()
    var transform: Mat? = null
    var encoded: Bitmap? = null
    var rotated: Bitmap? = null
    try {
      val points = corners.map { Point(it[0] * (bitmap.width - 1), it[1] * (bitmap.height - 1)) }
      fun distance(a: Point, b: Point) = hypot(a.x - b.x, a.y - b.y)
      val w = max(distance(points[0], points[1]), distance(points[3], points[2]))
      val h = max(distance(points[0], points[3]), distance(points[1], points[2]))
      val scale = min(1.0, 3200.0 / max(w, h))
      val fullFrame = corners == listOf(listOf(0.0, 0.0), listOf(1.0, 0.0), listOf(1.0, 1.0), listOf(0.0, 1.0))
      val width = if (fullFrame) bitmap.width else (w * scale).roundToInt().coerceAtLeast(2)
      val height = if (fullFrame) bitmap.height else (h * scale).roundToInt().coerceAtLeast(2)
      Utils.bitmapToMat(bitmap, source)
      from.fromArray(*points.toTypedArray())
      to.fromArray(Point(0.0, 0.0), Point((width - 1).toDouble(), 0.0),
        Point((width - 1).toDouble(), (height - 1).toDouble()), Point(0.0, (height - 1).toDouble()))
      if (fullFrame) source.copyTo(result) else {
        transform = Imgproc.getPerspectiveTransform(from, to)
        Imgproc.warpPerspective(source, result, transform, Size(width.toDouble(), height.toDouble()),
          Imgproc.INTER_LINEAR, Core.BORDER_REPLICATE)
      }
      val outputBitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
      encoded = outputBitmap
      Utils.matToBitmap(result, outputBitmap)
      val pixels = IntArray(width * height)
      outputBitmap.getPixels(pixels, 0, width, 0, 0, width, height)
      DocumentWhitening.apply(pixels, width, height)
      outputBitmap.setPixels(pixels, 0, width, 0, 0, width, height)
      val orientation = try { DocumentOrientation.detect(outputBitmap) } catch (_: Exception) { OrientationDecision(0, "uncertain") }
      val oriented = DocumentOrientation.rotate(outputBitmap, orientation.degrees)
      if (oriented !== outputBitmap) rotated = oriented
      return save(oriented, orientation)
    } finally {
      rotated?.recycle(); encoded?.recycle(); bitmap.recycle(); source.release(); result.release(); from.release(); to.release(); transform?.release()
    }
  }

  fun rotate(uri: String): Map<String, Any> {
    val bitmap = read(uri, 3200)
    var rotated: Bitmap? = null
    try {
      val result = DocumentOrientation.rotate(bitmap, 90)
      rotated = result
      return save(result, OrientationDecision(90, "manual"))
    } finally { rotated?.recycle(); bitmap.recycle() }
  }

  private fun save(bitmap: Bitmap, orientation: OrientationDecision): Map<String, Any> {
    check(root.isDirectory || root.mkdirs())
    val output = File(root, "source-${System.currentTimeMillis()}-${Random.nextLong(1, Long.MAX_VALUE)}.jpg")
    check(output.createNewFile())
    try {
      output.outputStream().use { check(bitmap.compress(Bitmap.CompressFormat.JPEG, 96, it)) }
      return mapOf("uri" to Uri.fromFile(output).toString(), "width" to bitmap.width, "height" to bitmap.height,
        "orientation" to orientation.metadata())
    } catch (error: Exception) { output.delete(); throw error }
  }

  companion object {
    internal fun valid(points: List<List<Double>>): Boolean {
      if (points.size != 4 || points.any { it.size != 2 || it.any { n -> !n.isFinite() || n !in 0.0..1.0 } }) return false
      var area = 0.0
      for (i in 0..3) {
        val a = points[i]; val b = points[(i + 1) % 4]; val c = points[(i + 2) % 4]
        if ((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) <= 0.0001) return false
        if (hypot(b[0] - a[0], b[1] - a[1]) < 0.03) return false
        area += a[0] * b[1] - b[0] * a[1]
      }
      return area / 2 >= 0.02
    }
  }
}
