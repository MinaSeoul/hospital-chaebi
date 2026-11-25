package kr.ac.smu.team4.kakaoshare

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.os.Build
import android.os.PersistableBundle
import com.kakao.sdk.common.KakaoSdk
import com.kakao.sdk.share.ShareClient
import com.kakao.sdk.template.model.Link
import com.kakao.sdk.template.model.TextTemplate
import expo.modules.kotlin.Promise
import expo.modules.kotlin.functions.Queues
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

class KakaoShareModule : Module() {
  private var initializedKey: String? = null

  override fun definition() = ModuleDefinition {
    Name("LocalKakaoShare")

    AsyncFunction("openChatPicker") { appKey: String, text: String, introductionUrl: String, promise: Promise ->
      openChatPicker(appKey, text, introductionUrl, promise)
    }.runOnQueue(Queues.MAIN)

    AsyncFunction("copyMessage") { text: String ->
      val context = checkNotNull(appContext.reactContext)
      val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
      val clip = ClipData.newPlainText("병원 일정", text)
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        clip.description.extras = PersistableBundle().apply {
          putBoolean("android.content.extra.IS_SENSITIVE", true)
        }
      }
      clipboard.setPrimaryClip(clip)
    }.runOnQueue(Queues.MAIN)
  }

  private fun openChatPicker(appKey: String, text: String, introductionUrl: String, promise: Promise) {
    val activity = appContext.currentActivity
    if (activity == null || activity.isFinishing || activity.isDestroyed) {
      promise.resolve("failed")
      return
    }

    if (initializedKey != appKey) {
      KakaoSdk.init(activity.applicationContext, appKey, loggingEnabled = false)
      initializedKey = appKey
    }
    val client = ShareClient.instance
    if (!client.isKakaoTalkSharingAvailable(activity)) {
      promise.resolve("unavailable")
      return
    }

    val template = TextTemplate(
      text = text,
      link = Link(webUrl = introductionUrl, mobileWebUrl = introductionUrl),
      buttonTitle = "병원채비 소개"
    )
    client.shareDefault(context = activity, defaultTemplate = template) { result, error ->
      if (error != null || result == null) {
        promise.resolve("failed")
      } else {
        activity.runOnUiThread {
          try {
            check(!activity.isFinishing && !activity.isDestroyed)
            activity.startActivity(result.intent)
            promise.resolve("opened")
          } catch (_: RuntimeException) {
            promise.resolve("failed")
          }
        }
      }
    }
  }
}
