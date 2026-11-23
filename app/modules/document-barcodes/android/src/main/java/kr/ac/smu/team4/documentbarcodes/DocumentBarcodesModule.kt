package kr.ac.smu.team4.documentbarcodes

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Rect
import android.media.ExifInterface
import android.net.Uri
import com.google.android.gms.tasks.Tasks
import com.google.android.gms.tasks.Task
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import expo.modules.kotlin.Promise
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.max
import kotlin.math.floor
import kotlin.math.ceil

class DocumentBarcodesModule : Module() {
  private val workQueue = Executors.newSingleThreadExecutor()
  private val busy = AtomicBoolean(false)

  override fun definition() = ModuleDefinition {
    Name("LocalDocumentBarcodes")

    AsyncFunction("detect") { uri: String, promise: Promise ->
      if (!busy.compareAndSet(false, true)) {
        promise.reject("ERR_BARCODE_BUSY", "코드 탐지가 진행 중입니다.", null)
      } else {
        try {
          workQueue.execute { detect(uri, promise) }
        } catch (_: java.util.concurrent.RejectedExecutionException) {
          busy.set(false)
          promise.reject("ERR_BARCODE_CLOSED", "앱을 다시 실행해 주세요.", null)
        }
      }
    }

    OnDestroy { workQueue.shutdown() }
  }

  private fun detect(uri: String, promise: Promise) {
    val bitmap = try {
      val context = requireNotNull(appContext.reactContext)
      val parsed = Uri.parse(uri)
      require(parsed.scheme == "file" && parsed.authority.isNullOrEmpty() && parsed.query == null && parsed.fragment == null)
      val file = File(requireNotNull(parsed.path)).canonicalFile
      val roots = listOf(context.filesDir, context.cacheDir).map { it.canonicalFile.path + File.separator }
      require(roots.any { file.path.startsWith(it) } && file.isFile && file.length() <= 50_000_000)
      val orientation = ExifInterface(file.path).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)
      require(orientation == ExifInterface.ORIENTATION_NORMAL || orientation == ExifInterface.ORIENTATION_UNDEFINED)
      val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
      BitmapFactory.decodeFile(file.path, bounds)
      require(bounds.outWidth in 1..8000 && bounds.outHeight in 1..8000 && bounds.outWidth.toLong() * bounds.outHeight <= 24_000_000)
      requireNotNull(BitmapFactory.decodeFile(file.path))
    } catch (_: Exception) {
      busy.set(false)
      promise.reject("ERR_BARCODE_IMAGE", "사진을 읽지 못했습니다.", null)
      return
    }

    val scanner = try {
      BarcodeScanning.getClient(BarcodeScannerOptions.Builder().enableAllPotentialBarcodes().build())
    } catch (_: Exception) {
      bitmap.recycle()
      busy.set(false)
      promise.reject("ERR_BARCODE_DETECTION", "코드를 확인하지 못했습니다.", null)
      return
    }
    val owned = mutableListOf(bitmap)
    var runningTask: Task<List<Barcode>>? = null
    fun cleanup() {
      scanner.close()
      owned.forEach { it.recycle() }
      busy.set(false)
    }
    try {
      val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(20)
      val boxes = mutableListOf<Map<String, Any>>()
      fun scan(input: Bitmap, top: Int, sourceHeight: Int, left: Int = 0, sourceWidth: Int = bitmap.width, qrOnly: Boolean = false) {
        val task = scanner.process(InputImage.fromBitmap(input, 0))
        runningTask = task
        val remaining = max(1, TimeUnit.NANOSECONDS.toMillis(deadline - System.nanoTime()))
        val barcodes = Tasks.await(task, remaining, TimeUnit.MILLISECONDS)
        runningTask = null
        boxes.addAll(barcodes.mapNotNull { barcode ->
          val rect = barcode.boundingBox?.let { Rect(it) } ?: return@mapNotNull null
          if (!rect.intersect(0, 0, input.width, input.height)) return@mapNotNull null
          val original = Rect(
            left + floor(rect.left.toDouble() * sourceWidth / input.width).toInt(),
            top + floor(rect.top.toDouble() * sourceHeight / input.height).toInt(),
            left + ceil(rect.right.toDouble() * sourceWidth / input.width).toInt(),
            top + ceil(rect.bottom.toDouble() * sourceHeight / input.height).toInt())
          if (!original.intersect(0, 0, bitmap.width, bitmap.height)) return@mapNotNull null
          val decoded = barcode.format != Barcode.FORMAT_UNKNOWN &&
            (!barcode.rawValue.isNullOrEmpty() || barcode.rawBytes?.isNotEmpty() == true)
          if (qrOnly && decoded && barcode.format != Barcode.FORMAT_QR_CODE) return@mapNotNull null
          val qr = if (decoded) null else QrLocator.detect(bitmap, original)
          if (qrOnly && !decoded && qr == null) return@mapNotNull null
          if (!decoded && qr == null && !BarcodeStripes.matches(original.width(), original.height()) { x, y ->
              bitmap.getPixel(original.left + x, original.top + y)
            }) return@mapNotNull null
          mapOf(
            "x" to (qr?.x ?: (original.left.toDouble() / bitmap.width)),
            "y" to (qr?.y ?: (original.top.toDouble() / bitmap.height)),
            "width" to (qr?.width ?: (original.width().toDouble() / bitmap.width)),
            "height" to (qr?.height ?: (original.height().toDouble() / bitmap.height)),
            "format" to if (qr != null || barcode.format == Barcode.FORMAT_QR_CODE) "qr" else "barcode"
          )
        })
      }
      scan(bitmap, 0, bitmap.height)
      for (band in BarcodeBands.create(bitmap.width, bitmap.height)) {
        if (System.nanoTime() >= deadline) throw java.util.concurrent.TimeoutException()
        val cropped = Bitmap.createBitmap(bitmap, 0, band.top, bitmap.width, band.height)
        if (cropped !== bitmap) owned.add(cropped)
        val stretched = Bitmap.createScaledBitmap(cropped, band.outputWidth, band.outputHeight, true)
        if (stretched !== cropped && stretched !== bitmap) owned.add(stretched)
        scan(stretched, band.top, band.height)
        if (stretched !== bitmap) { owned.remove(stretched); stretched.recycle() }
        if (cropped !== stretched && cropped !== bitmap) { owned.remove(cropped); cropped.recycle() }
      }
      // QR tiles preserve the aspect ratio and keep small codes large enough for detection.
      for (tile in QrTiles.create(bitmap.width, bitmap.height)) {
        if (System.nanoTime() >= deadline) throw java.util.concurrent.TimeoutException()
        val cropped = Bitmap.createBitmap(bitmap, tile.left, tile.top, tile.width, tile.height)
        if (cropped !== bitmap) owned.add(cropped)
        val scale = kotlin.math.min(2.0, 2048.0 / max(tile.width, tile.height))
        val enlarged = Bitmap.createScaledBitmap(cropped, (tile.width * scale).toInt(), (tile.height * scale).toInt(), true)
        if (enlarged !== cropped && enlarged !== bitmap) owned.add(enlarged)
        scan(enlarged, tile.top, tile.height, tile.left, tile.width, qrOnly = true)
        if (enlarged !== bitmap) { owned.remove(enlarged); enlarged.recycle() }
        if (cropped !== enlarged && cropped !== bitmap) { owned.remove(cropped); cropped.recycle() }
      }
      val pixels = IntArray(bitmap.width * bitmap.height)
      bitmap.getPixels(pixels, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
      boxes.addAll(BarcodeLocator.detect(bitmap.width, bitmap.height, pixels).map { region ->
        mapOf("x" to region.x, "y" to region.y, "width" to region.width,
          "height" to region.height, "format" to "barcode")
      })
      promise.resolve(mapOf("width" to bitmap.width, "height" to bitmap.height, "boxes" to boxes))
    } catch (_: Exception) {
      promise.reject("ERR_BARCODE_DETECTION", "코드를 확인하지 못했습니다.", null)
    } finally {
      val pending = runningTask
      // Keep every input alive until ML Kit releases an unfinished request.
      if (pending != null && !pending.isComplete) pending.addOnCompleteListener { cleanup() }
      else cleanup()
    }
  }
}
