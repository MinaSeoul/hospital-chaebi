package kr.ac.smu.team4.documentocr

import android.app.Activity
import android.app.ActivityManager
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.graphics.Rect
import android.net.Uri
import android.os.Handler
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.exifinterface.media.ExifInterface
import com.google.android.gms.common.ConnectionResult
import com.google.android.gms.common.GoogleApiAvailability
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.documentscanner.GmsDocumentScannerOptions
import com.google.mlkit.vision.documentscanner.GmsDocumentScanning
import com.google.mlkit.vision.documentscanner.GmsDocumentScanningResult
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.korean.KoreanTextRecognizerOptions
import expo.modules.kotlin.Promise
import expo.modules.kotlin.functions.Queues
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors

class DocumentOcrModule : Module() {
  private val workQueue = Executors.newSingleThreadExecutor()
  private var scanPromise: Promise? = null
  private var scanLauncher: ActivityResultLauncher<IntentSenderRequest>? = null
  private val context: Context
    get() = requireNotNull(appContext.reactContext) { "앱을 다시 실행해 주세요." }

  override fun definition() = ModuleDefinition {
    Name("DocumentOcr")

    AsyncFunction("getCapabilities") {
      val reason = unavailableReason()
      mapOf(
        "canScan" to (reason == null),
        "cameraPermission" to "notRequired",
        "languages" to listOf("ko-KR"),
        "unavailableReason" to reason
      )
    }

    AsyncFunction("scanDocument") { maxPages: Int, promise: Promise ->
      startScan(maxPages, promise)
    }.runOnQueue(Queues.MAIN)

    AsyncFunction("recognize") { uri: String, promise: Promise ->
      enqueue(promise) { recognize(uri) }
    }

    AsyncFunction("releasePage") { pageId: String, promise: Promise ->
      enqueue(promise) { DocumentFiles(context.cacheDir).releasePage(pageId); null }
    }

    AsyncFunction("removeScanFile") { uri: String, promise: Promise ->
      enqueue(promise) { DocumentFiles(context.cacheDir).removeScan(uri); null }
    }

    AsyncFunction("clearExpiredFiles") { promise: Promise ->
      enqueue(promise) { DocumentFiles(context.cacheDir).clearExpired(); null }
    }

    OnActivityDestroys {
      failScan("앱 화면이 닫혀 촬영을 종료했습니다. 다시 시도해 주세요.")
    }

    OnDestroy {
      Handler(Looper.getMainLooper()).post {
        scanLauncher?.unregister()
        scanLauncher = null
        scanPromise?.reject("ERR_SCAN_CLOSED", "앱 화면이 닫혀 촬영을 종료했습니다.", null)
        scanPromise = null
      }
      workQueue.shutdown()
    }
  }

  private fun unavailableReason(): String? {
    if (GoogleApiAvailability.getInstance().isGooglePlayServicesAvailable(context) != ConnectionResult.SUCCESS) {
      return "Google Play 서비스를 설치하거나 업데이트한 뒤 다시 시도해 주세요."
    }
    val memory = ActivityManager.MemoryInfo()
    (context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager).getMemoryInfo(memory)
    if (memory.totalMem < 1_700_000_000L) return "이 기기는 문서 스캐너의 메모리 요구사항을 충족하지 않습니다."
    if (!context.packageManager.hasSystemFeature(PackageManager.FEATURE_CAMERA_ANY)) {
      return "카메라가 있는 안드로이드 기기에서 실행해 주세요."
    }
    return null
  }

  private fun startScan(maxPages: Int, promise: Promise) {
    if (scanPromise != null) {
      promise.reject("ERR_SCAN_BUSY", "이미 문서를 촬영하고 있습니다.", null)
      return
    }
    require(maxPages in 1..5) { "한 번에 1~5장까지 스캔할 수 있습니다." }
    val activity = appContext.currentActivity as? ComponentActivity
    if (activity == null) {
      promise.reject("ERR_SCAN_ACTIVITY", "앱 화면을 연 뒤 다시 시도해 주세요.", null)
      return
    }
    unavailableReason()?.let {
      promise.reject("ERR_SCAN_UNAVAILABLE", it, null)
      return
    }
    scanPromise = promise
    try {
      scanLauncher = activity.activityResultRegistry.register(
        "document-ocr-${UUID.randomUUID()}", ActivityResultContracts.StartIntentSenderForResult()
      ) { result ->
        val pending = takeScanPromise() ?: return@register
        when (result.resultCode) {
          Activity.RESULT_CANCELED -> pending.resolve(mapOf("status" to "cancel", "images" to emptyList<String>()))
          Activity.RESULT_OK -> {
            val pages = GmsDocumentScanningResult.fromActivityResultIntent(result.data)?.pages
            enqueue(pending) {
              require(!pages.isNullOrEmpty() && pages.size <= maxPages) { "스캔한 페이지를 확인하지 못했습니다." }
              mapOf("status" to "success", "images" to importScans(pages.map { it.imageUri }))
            }
          }
          else -> pending.reject("ERR_SCAN_RESULT", "스캔을 완료하지 못했습니다. 다시 시도해 주세요.", null)
        }
      }
      val options = GmsDocumentScannerOptions.Builder()
        .setGalleryImportAllowed(false)
        .setPageLimit(maxPages)
        .setResultFormats(GmsDocumentScannerOptions.RESULT_FORMAT_JPEG)
        // 필기·체크표시 보존을 위해 이미지 정리와 필터 기능을 사용하지 않는다.
        .setScannerMode(GmsDocumentScannerOptions.SCANNER_MODE_BASE)
        .build()
      GmsDocumentScanning.getClient(options).getStartScanIntent(activity)
        .addOnSuccessListener { sender ->
          if (scanPromise !== promise) return@addOnSuccessListener
          try {
            scanLauncher?.launch(IntentSenderRequest.Builder(sender).build())
          } catch (_: Exception) {
            failScan("카메라 화면을 열지 못했습니다. 다시 시도해 주세요.")
          }
        }
        .addOnFailureListener {
          if (scanPromise === promise) failScan("문서 스캐너를 준비하지 못했습니다. 인터넷 연결과 Google Play 서비스 업데이트를 확인해 주세요.")
        }
    } catch (_: Exception) {
      failScan("문서 스캐너를 열지 못했습니다. 앱을 다시 실행해 주세요.")
    }
  }

  private fun takeScanPromise(): Promise? {
    val pending = scanPromise
    scanPromise = null
    scanLauncher?.unregister()
    scanLauncher = null
    return pending
  }

  private fun failScan(message: String) {
    takeScanPromise()?.reject("ERR_DOCUMENT_SCAN", message, null)
  }

  private fun enqueue(promise: Promise, action: () -> Any?) {
    try {
      workQueue.execute {
        try {
          promise.resolve(action())
        } catch (_: Exception) {
          promise.reject("ERR_DOCUMENT_OCR", "문서를 처리하지 못했습니다. 다시 스캔해 주세요.", null)
        }
      }
    } catch (_: java.util.concurrent.RejectedExecutionException) {
      promise.reject("ERR_OCR_CLOSED", "앱을 다시 실행해 주세요.", null)
    }
  }

  private fun importScans(uris: List<Uri>): List<String> {
    val files = DocumentFiles(context.cacheDir)
    val imported = mutableListOf<File>()
    try {
      for (uri in uris) {
        require(uri.scheme == "content" || uri.scheme == "file")
        val target = files.newScan()
        imported.add(target)
        val input = checkNotNull(context.contentResolver.openInputStream(uri))
        input.use { source ->
          target.outputStream().use { output ->
            val buffer = ByteArray(8192)
            var total = 0L
            while (true) {
              val count = source.read(buffer)
              if (count == -1) break
              total += count
              require(total <= 50_000_000L) { "스캔 파일이 너무 큽니다." }
              output.write(buffer, 0, count)
            }
          }
        }
      }
      return imported.map { Uri.fromFile(it).toString() }
    } catch (error: Exception) {
      imported.forEach { runCatching { files.removeScan(it.toURI().toString()) } }
      throw error
    }
  }

  private fun recognize(uri: String): Map<String, Any> {
    val files = DocumentFiles(context.cacheDir)
    val source = files.scanFile(uri)
    val bitmap = normalizedBitmap(source)
    val recognizer = TextRecognition.getClient(KoreanTextRecognizerOptions.Builder().build())
    val pageId = UUID.randomUUID().toString()
    val directory = files.pageDirectory(pageId)
    try {
      val text = Tasks.await(recognizer.process(InputImage.fromBitmap(bitmap, 0)))
      val lines = text.textBlocks.flatMap { it.lines }.mapIndexedNotNull { index, line ->
        val bounds = line.boundingBox?.let { Rect(it) } ?: return@mapIndexedNotNull null
        if (line.text.isBlank() || !bounds.intersect(0, 0, bitmap.width, bitmap.height)) return@mapIndexedNotNull null
        mapOf(
          "id" to "line-${index + 1}", "text" to line.text,
          "confidence" to line.confidence.toDouble().coerceIn(0.0, 1.0),
          "box" to mapOf(
            "x" to bounds.left.toDouble() / bitmap.width,
            "y" to bounds.top.toDouble() / bitmap.height,
            "width" to bounds.width().toDouble() / bitmap.width,
            "height" to bounds.height().toDouble() / bitmap.height
          )
        )
      }
      check(directory.mkdirs())
      val output = File(directory, "page.png")
      output.outputStream().use { check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
      return mapOf(
        "schemaVersion" to "1.0", "pageId" to pageId, "origin" to "device",
        "privacyStatus" to "unredacted", "coordinateSpace" to "normalized-top-left",
        "image" to mapOf("uri" to Uri.fromFile(output).toString(), "width" to bitmap.width,
          "height" to bitmap.height, "mimeType" to "image/png"),
        "languages" to listOf("ko-KR"), "lines" to lines
      )
    } catch (error: Exception) {
      runCatching { files.releasePage(pageId) }
      throw error
    } finally {
      recognizer.close()
      bitmap.recycle()
    }
  }

  private fun normalizedBitmap(file: File): Bitmap {
    val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeFile(file.path, options)
    require(options.outWidth > 0 && options.outHeight > 0) { "사진을 읽을 수 없습니다." }
    var sample = 1
    while ((options.outWidth.toLong() / sample) * (options.outHeight.toLong() / sample) > 16_000_000L) sample *= 2
    options.inJustDecodeBounds = false
    options.inSampleSize = sample
    options.inPreferredConfig = Bitmap.Config.ARGB_8888
    val bitmap = checkNotNull(BitmapFactory.decodeFile(file.path, options))
    try {
      val exif = ExifInterface(file)
      val matrix = Matrix()
      if (exif.isFlipped) matrix.postScale(-1f, 1f)
      matrix.postRotate(exif.rotationDegrees.toFloat())
      if (matrix.isIdentity) return bitmap
      val upright = Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
      if (upright !== bitmap) bitmap.recycle()
      return upright
    } catch (error: Exception) {
      bitmap.recycle()
      throw error
    }
  }
}
