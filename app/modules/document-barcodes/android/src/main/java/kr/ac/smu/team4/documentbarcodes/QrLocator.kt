package kr.ac.smu.team4.documentbarcodes

import android.graphics.Bitmap
import android.graphics.Rect
import org.opencv.android.OpenCVLoader
import org.opencv.android.Utils
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.Size
import org.opencv.imgproc.Imgproc
import org.opencv.objdetect.QRCodeDetectorAruco
import kotlin.math.*

internal object QrLocator {
  private val detector by lazy {
    check(OpenCVLoader.initLocal())
    QRCodeDetectorAruco()
  }

  // Called on the barcode worker. Detect geometry without decoding the payload.
  fun detect(bitmap: Bitmap, candidate: Rect): CodeRegion? {
    if (candidate.width() < 20 || candidate.height() < 20 ||
      candidate.width().toDouble() / candidate.height() !in .6..1.65) return null
    val qr = detector
    val margin = max(12, (max(candidate.width(), candidate.height()) * .2).roundToInt())
    val left = max(0, candidate.left - margin); val top = max(0, candidate.top - margin)
    val right = min(bitmap.width, candidate.right + margin); val bottom = min(bitmap.height, candidate.bottom + margin)
    val crop = Bitmap.createBitmap(bitmap, left, top, right - left, bottom - top)
    val rgba = Mat(); val gray = Mat(); val scaled = Mat(); val points = Mat(); val coordinates = Mat()
    try {
      Utils.bitmapToMat(crop, rgba)
      Imgproc.cvtColor(rgba, gray, Imgproc.COLOR_RGBA2GRAY)
      val scale = max(1.0, 480.0 / max(crop.width, crop.height))
      Imgproc.resize(gray, scaled, Size(), scale, scale, Imgproc.INTER_CUBIC)
      if (!qr.detect(scaled, points)) return null
      points.convertTo(coordinates, CvType.CV_32F)
      val values = FloatArray((coordinates.total() * coordinates.channels()).toInt())
      require(values.size == 8)
      coordinates.get(0, 0, values)
      if (values.any { !it.isFinite() }) return null
      val xs = (0..3).map { (left + values[it * 2] / scale).coerceIn(0.0, bitmap.width.toDouble()) }
      val ys = (0..3).map { (top + values[it * 2 + 1] / scale).coerceIn(0.0, bitmap.height.toDouble()) }
      val x = xs.min(); val y = ys.min(); val width = xs.max() - x; val height = ys.max() - y
      if (width <= 0 || height <= 0 || !candidate.contains((x + width / 2).roundToInt(), (y + height / 2).roundToInt())) return null
      return CodeRegion(x / bitmap.width, y / bitmap.height, width / bitmap.width, height / bitmap.height)
    } finally {
      rgba.release(); gray.release(); scaled.release(); points.release(); coordinates.release()
      if (crop !== bitmap) crop.recycle()
    }
  }
}
