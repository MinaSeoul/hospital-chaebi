import ExpoModulesCore
import KakaoSDKCommon
import KakaoSDKShare
import KakaoSDKTemplate
import UIKit

public final class KakaoShareModule: Module {
  private var initializedKey: String?

  public func definition() -> ModuleDefinition {
    Name("LocalKakaoShare")

    AsyncFunction("openChatPicker") { (appKey: String, text: String, introductionUrl: String, promise: Promise) in
      self.openChatPicker(appKey: appKey, text: text, introductionUrl: introductionUrl, promise: promise)
    }.runOnQueue(.main)

    AsyncFunction("copyMessage") { (text: String) in
      UIPasteboard.general.setItems(
        [["public.utf8-plain-text": text]],
        options: [.localOnly: true]
      )
    }.runOnQueue(.main)
  }

  private func openChatPicker(appKey: String, text: String, introductionUrl: String, promise: Promise) {
    guard let url = URL(string: introductionUrl) else {
      promise.resolve("failed")
      return
    }
    if initializedKey != appKey {
      KakaoSDK.initSDK(appKey: appKey)
      initializedKey = appKey
    }
    guard ShareApi.isKakaoTalkSharingAvailable() else {
      promise.resolve("unavailable")
      return
    }

    let template = TextTemplate(
      text: text,
      link: Link(webUrl: url, mobileWebUrl: url),
      buttonTitle: "병원채비 소개"
    )
    ShareApi.shared.shareDefault(templatable: template, pickerExtras: nil) { result, error in
      guard error == nil, let result else {
        promise.resolve("failed")
        return
      }
      DispatchQueue.main.async {
        UIApplication.shared.open(result.url, options: [:]) { opened in
          promise.resolve(opened ? "opened" : "failed")
        }
      }
    }
  }
}
