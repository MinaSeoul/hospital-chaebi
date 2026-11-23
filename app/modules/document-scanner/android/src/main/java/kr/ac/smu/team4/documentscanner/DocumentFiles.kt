package kr.ac.smu.team4.documentscanner

import java.io.File
import java.net.URI
import java.util.UUID

internal class DocumentFiles(cacheDirectory: File) {
  private val root = File(cacheDirectory, "document-ocr").canonicalFile
  private val scanName = Regex("scan-[0-9a-f-]{36}\\.jpg")

  init {
    check(root.isDirectory || root.mkdirs()) { "문서 임시 폴더를 만들지 못했습니다." }
  }

  fun newScan(): File = File(root, "scan-${UUID.randomUUID()}.jpg")

  fun scanFile(uri: String): File {
    val parsed = URI(uri)
    require(parsed.scheme == "file") { "앱에 저장한 스캔 파일만 읽을 수 있습니다." }
    val file = File(parsed).canonicalFile
    require(file.parentFile == root && scanName.matches(file.name)) {
      "앱에 저장한 스캔 파일만 읽을 수 있습니다."
    }
    return file
  }

  fun pageDirectory(id: String): File {
    require(UUID.fromString(id).toString().equals(id, ignoreCase = true)) { "잘못된 페이지 ID입니다." }
    val directory = File(root, id).canonicalFile
    require(directory.parentFile == root) { "잘못된 페이지 경로입니다." }
    return directory
  }

  fun removeScan(uri: String) {
    val file = scanFile(uri)
    check(!file.exists() || file.delete()) { "스캔 임시 파일을 삭제하지 못했습니다." }
  }

  fun releasePage(id: String) {
    val directory = pageDirectory(id)
    check(!directory.exists() || directory.deleteRecursively()) { "문서 임시 파일을 삭제하지 못했습니다." }
  }

  fun clearExpired(now: Long = System.currentTimeMillis()) {
    val cutoff = now - 24 * 60 * 60 * 1000L
    val entries = checkNotNull(root.listFiles()) { "문서 임시 폴더를 읽지 못했습니다." }
    for (entry in entries) {
      if (entry.canonicalFile.parentFile != root || entry.lastModified() >= cutoff) continue
      if (entry.isFile && scanName.matches(entry.name)) {
        removeScan(entry.toURI().toString())
      } else if (entry.isDirectory && runCatching { UUID.fromString(entry.name).toString() == entry.name }.getOrDefault(false)) {
        releasePage(entry.name)
      }
    }
  }
}
