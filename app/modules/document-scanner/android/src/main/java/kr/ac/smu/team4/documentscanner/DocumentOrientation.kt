package kr.ac.smu.team4.documentscanner

import android.graphics.Bitmap
import android.graphics.Matrix
import com.google.android.gms.tasks.Task
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.Text
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.korean.KoreanTextRecognizerOptions
import java.util.concurrent.TimeUnit
import kotlin.math.*

internal object DocumentOrientation {
  fun detect(image: Bitmap): OrientationDecision {
    val owned = mutableListOf<Bitmap>()
    val recognizer = TextRecognition.getClient(KoreanTextRecognizerOptions.Builder().build())
    var pending: Task<Text>? = null
    fun cleanup() { recognizer.close(); owned.forEach { it.recycle() } }
    try {
      val scale = min(1.0, 1600.0 / max(image.width, image.height))
      val scaled = Bitmap.createScaledBitmap(image, max(1, (image.width * scale).roundToInt()),
        max(1, (image.height * scale).roundToInt()), true)
      val probe = if (scaled === image) image.copy(Bitmap.Config.ARGB_8888, false) else scaled
      owned.add(probe)
      val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(20)
      val scores = mutableListOf<OrientationScore>()
      for (degrees in listOf(0, 90, 180, 270)) {
        val remaining = TimeUnit.NANOSECONDS.toMillis(deadline - System.nanoTime())
        if (remaining <= 0) break
        val rotated = rotate(probe, degrees)
        if (rotated !== probe) owned.add(rotated)
        val task = recognizer.process(InputImage.fromBitmap(rotated, 0))
        pending = task
        val result = Tasks.await(task, remaining, TimeUnit.MILLISECONDS)
        pending = null
        var weight = 0.0; var lines = 0; var characters = 0
        for (line in result.textBlocks.flatMap { it.lines }) {
          val count = min(80, line.text.count { it.isLetterOrDigit() })
          if (count < 3 || line.confidence < 0.55 || !line.angle.isFinite() || abs(line.angle) > 20) continue
          lines++; characters += count; weight += count * line.confidence
        }
        scores.add(OrientationScore(degrees, weight, lines, characters))
        if (rotated !== probe) { owned.remove(rotated); rotated.recycle() }
      }
      return OrientationScores.choose(scores)
    } catch (_: Exception) {
      return OrientationDecision(0, "uncertain")
    } finally {
      val task = pending
      // ML Kit may still hold the bitmap after a timeout.
      if (task != null && !task.isComplete) task.addOnCompleteListener { cleanup() } else cleanup()
    }
  }

  fun rotate(image: Bitmap, degrees: Int): Bitmap {
    if (degrees == 0) return image
    return Bitmap.createBitmap(image, 0, 0, image.width, image.height,
      Matrix().apply { postRotate(degrees.toFloat()) }, false)
  }
}
