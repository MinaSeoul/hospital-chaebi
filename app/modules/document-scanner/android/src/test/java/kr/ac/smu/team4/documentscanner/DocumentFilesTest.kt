package kr.ac.smu.team4.documentscanner

import java.io.File
import java.util.UUID
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class DocumentFilesTest {
  @get:Rule val temporary = TemporaryFolder()

  @Test fun scanFileRejectsExternalPathsAndProviderUris() {
    val files = DocumentFiles(temporary.root)
    val external = temporary.newFile("scan-${UUID.randomUUID()}.jpg")
    assertThrows(IllegalArgumentException::class.java) { files.scanFile(external.toURI().toString()) }
    assertThrows(IllegalArgumentException::class.java) { files.scanFile("content://example/photo") }
    val traversal = File(temporary.root, "document-ocr/../${external.name}").toURI().toString()
    assertThrows(IllegalArgumentException::class.java) { files.scanFile(traversal) }
    assertTrue(external.exists())
  }

  @Test fun removesOnlyOwnedScans() {
    val files = DocumentFiles(temporary.root)
    val scan = files.newScan().apply { writeText("scan") }
    val unrelated = File(scan.parentFile, "other.jpg").apply { writeText("keep") }
    files.removeScan(scan.toURI().toString())
    files.removeScan(scan.toURI().toString())
    assertFalse(scan.exists())
    assertThrows(IllegalArgumentException::class.java) { files.removeScan(unrelated.toURI().toString()) }
    assertTrue(unrelated.exists())
  }

  @Test fun pageIdsCannotEscapeTheCache() {
    val files = DocumentFiles(temporary.root)
    assertThrows(IllegalArgumentException::class.java) { files.pageDirectory("../other") }
    assertThrows(IllegalArgumentException::class.java) { files.pageDirectory("1-1-1-1-1") }
    val id = UUID.randomUUID().toString()
    val page = files.pageDirectory(id).apply { mkdirs() }
    File(page, "page.png").writeText("image")
    files.releasePage(id)
    assertFalse(page.exists())
  }

  @Test fun expirationPreservesRecentAndUnrelatedFiles() {
    val files = DocumentFiles(temporary.root)
    val now = System.currentTimeMillis()
    val old = now - 25 * 60 * 60 * 1000L
    val expired = files.newScan().apply { writeText("scan"); setLastModified(old) }
    val recent = files.newScan().apply { writeText("scan") }
    val page = files.pageDirectory(UUID.randomUUID().toString()).apply {
      mkdirs(); File(this, "page.png").writeText("image"); setLastModified(old)
    }
    val unrelated = File(recent.parentFile, "other.jpg").apply { writeText("keep"); setLastModified(old) }
    files.clearExpired(now)
    assertFalse(expired.exists())
    assertFalse(page.exists())
    assertTrue(recent.exists())
    assertTrue(unrelated.exists())
  }
}
