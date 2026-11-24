package kr.ac.smu.team4.documentscanner

import android.app.Activity
import android.app.ActivityManager
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Handler
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
import com.google.android.gms.common.ConnectionResult
import com.google.android.gms.common.GoogleApiAvailability
import com.google.mlkit.vision.documentscanner.GmsDocumentScannerOptions
import com.google.mlkit.vision.documentscanner.GmsDocumentScanning
import com.google.mlkit.vision.documentscanner.GmsDocumentScanningResult
import expo.modules.kotlin.Promise
import expo.modules.kotlin.functions.Queues
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors

class DocumentScannerModule : Module() {
  private val workQueue = Executors.newSingleThreadExecutor()
  private var scanPromise: Promise? = null
  private var scanLauncher: ActivityResultLauncher<IntentSenderRequest>? = null
  private val context: Context
    get() = requireNotNull(appContext.reactContext) { "앱을 다시 실행해 주세요." }

  override fun definition() = ModuleDefinition {
    Name("LocalDocumentScanner")

    AsyncFunction("getCapabilities") {
      val reason = unavailableReason()
      mapOf(
        "canScan" to (reason == null),
        "cameraPermission" to "notRequired",
        "unavailableReason" to reason
      )
    }

    AsyncFunction("scanDocument") { maxPages: Int, promise: Promise ->
      startScan(maxPages, promise)
    }.runOnQueue(Queues.MAIN)

    AsyncFunction("detectDocument") { uri: String, promise: Promise ->
      enqueue(promise) { AlbumDocumentImage(context.cacheDir).detect(uri) }
    }

    AsyncFunction("rectifyDocument") { uri: String, corners: List<List<Double>>, promise: Promise ->
      enqueue(promise) { AlbumDocumentImage(context.cacheDir).rectify(uri, corners) }
    }

    AsyncFunction("rotateDocument") { uri: String, promise: Promise ->
      enqueue(promise) { AlbumDocumentImage(context.cacheDir).rotate(uri) }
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
        // 필터는 제공하고 얼룩·손가락 제거 기능은 제외한다.
        .setScannerMode(GmsDocumentScannerOptions.SCANNER_MODE_BASE_WITH_FILTER)
        .build()
      GmsDocumentScanning.getClient(options).getStartScanIntent(activity)
        .addOnSuccessListener { sender ->
          if (scanPromise !== promise) return@addOnSuccessListener
          try {
            scanLauncher?.launch(IntentSenderRequest.Builder(sender).build())
          } catch (_: Exception) {
            failScan("스캔 화면을 열지 못했습니다. 다시 시도해 주세요.")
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
          promise.reject("ERR_DOCUMENT_SCAN", "문서를 처리하지 못했습니다. 다시 스캔해 주세요.", null)
        }
      }
    } catch (_: java.util.concurrent.RejectedExecutionException) {
      promise.reject("ERR_SCAN_CLOSED", "앱을 다시 실행해 주세요.", null)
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

}
