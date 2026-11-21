import ExpoModulesCore
import AVFoundation
import UIKit
import Vision
import VisionKit

public class DocumentOcrModule: Module {
  private let workQueue = DispatchQueue(label: "hospitalchaebi.document-ocr", qos: .userInitiated)

  public func definition() -> ModuleDefinition {
    Name("DocumentOcr")

    AsyncFunction("getCapabilities") { () throws -> [String: Any] in
      let request = VNRecognizeTextRequest()
      request.recognitionLevel = .accurate
      return [
        "canScan": VNDocumentCameraViewController.isSupported,
        "cameraPermission": self.cameraPermission(),
        "languages": try request.supportedRecognitionLanguages()
      ]
    }.runOnQueue(.main)

    AsyncFunction("recognize") { (imageUri: String) throws -> [String: Any] in
      try self.recognize(imageUri)
    }.runOnQueue(workQueue)

    AsyncFunction("releasePage") { (pageId: String) throws in
      guard let uuid = UUID(uuidString: pageId) else {
        throw self.error("잘못된 페이지 ID입니다.")
      }
      let directory = try self.cacheRoot().appendingPathComponent(uuid.uuidString)
      if FileManager.default.fileExists(atPath: directory.path) {
        try FileManager.default.removeItem(at: directory)
      }
    }.runOnQueue(workQueue)

    AsyncFunction("removeScanFile") { (imageUri: String) throws in
      let url = try self.localImageURL(imageUri)
      let documents = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        .resolvingSymlinksInPath()
      guard url.deletingLastPathComponent().path == documents.path,
            url.lastPathComponent.hasPrefix("DOCUMENT_SCAN_"),
            url.pathExtension.lowercased() == "jpg" else {
        throw self.error("스캐너가 생성한 파일만 삭제할 수 있습니다.")
      }
      if FileManager.default.fileExists(atPath: url.path) {
        try FileManager.default.removeItem(at: url)
      }
    }.runOnQueue(workQueue)

    AsyncFunction("clearExpiredFiles") { () throws in
      let manager = FileManager.default
      let cutoff = Date().addingTimeInterval(-24 * 60 * 60)
      let documents = manager.urls(for: .documentDirectory, in: .userDomainMask)[0]
      for root in [try self.cacheRoot(), documents] {
        let entries = try manager.contentsOfDirectory(at: root,
          includingPropertiesForKeys: [.contentModificationDateKey], options: [.skipsHiddenFiles])
        for entry in entries {
          let name = entry.lastPathComponent
          let owned = root == documents
            ? name.range(of: "^DOCUMENT_SCAN_[0-9]+_[0-9]{8}_[0-9]{6}\\.jpg$", options: .regularExpression) != nil
            : UUID(uuidString: name) != nil
          guard owned, let modified = try entry.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate,
                modified < cutoff else { continue }
          try manager.removeItem(at: entry)
        }
      }
    }.runOnQueue(workQueue)
  }

  private func cameraPermission() -> String {
    switch AVCaptureDevice.authorizationStatus(for: .video) {
    case .authorized: return "authorized"
    case .denied: return "denied"
    case .restricted: return "restricted"
    case .notDetermined: return "notDetermined"
    @unknown default: return "restricted"
    }
  }

  private func recognize(_ imageUri: String) throws -> [String: Any] {
    try autoreleasepool {
      let sourceURL = try localImageURL(imageUri)
      guard let source = UIImage(contentsOfFile: sourceURL.path), let sourceCG = source.cgImage else {
        throw error("사진을 읽을 수 없습니다. 다시 스캔해 주세요.")
      }
      guard sourceCG.width * sourceCG.height <= 40_000_000 else {
        throw error("사진 크기가 너무 큽니다. 페이지를 나누어 스캔해 주세요.")
      }

      let rotated = [UIImage.Orientation.left, .leftMirrored, .right, .rightMirrored].contains(source.imageOrientation)
      let size = CGSize(
        width: CGFloat(rotated ? sourceCG.height : sourceCG.width),
        height: CGFloat(rotated ? sourceCG.width : sourceCG.height)
      )
      let format = UIGraphicsImageRendererFormat()
      format.scale = 1
      format.opaque = true
      let image = UIGraphicsImageRenderer(size: size, format: format).image { context in
        UIColor.white.setFill()
        context.fill(CGRect(origin: .zero, size: size))
        source.draw(in: CGRect(origin: .zero, size: size))
      }
      guard let cgImage = image.cgImage, let png = image.pngData() else {
        throw error("사진 방향을 정리하지 못했습니다.")
      }

      let request = VNRecognizeTextRequest()
      request.recognitionLevel = .accurate
      request.usesLanguageCorrection = false
      let supported = try request.supportedRecognitionLanguages()
      guard let korean = supported.first(where: { $0.hasPrefix("ko") }) else {
        throw error("이 기기의 OCR은 한국어를 지원하지 않습니다. iOS를 업데이트해 주세요.")
      }
      let languages = [korean] + supported.filter { $0 == "en-US" }
      request.recognitionLanguages = languages
      try VNImageRequestHandler(cgImage: cgImage, orientation: .up).perform([request])

      let lines: [[String: Any]] = (request.results ?? []).enumerated().compactMap { index, observation in
        guard let candidate = observation.topCandidates(1).first, !candidate.string.isEmpty else { return nil }
        let bounds = observation.boundingBox.intersection(CGRect(x: 0, y: 0, width: 1, height: 1))
        guard !bounds.isNull, bounds.width > 0, bounds.height > 0 else { return nil }
        return [
          "id": "line-\(index + 1)",
          "text": candidate.string,
          "confidence": Double(candidate.confidence),
          // Vision의 왼쪽 아래 원점을 화면의 왼쪽 위 원점으로 변환한다.
          "box": ["x": bounds.minX, "y": 1 - bounds.maxY,
                  "width": bounds.width, "height": bounds.height]
        ]
      }

      let pageId = UUID().uuidString
      let directory = try cacheRoot().appendingPathComponent(pageId, isDirectory: true)
      try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
      let imageURL = directory.appendingPathComponent("page.png")
      do {
        try png.write(to: imageURL, options: [.atomic, .completeFileProtection])
      } catch {
        try? FileManager.default.removeItem(at: directory)
        throw error
      }
      return [
        "schemaVersion": "1.0",
        "pageId": pageId,
        "origin": "device",
        "privacyStatus": "unredacted",
        "coordinateSpace": "normalized-top-left",
        "image": ["uri": imageURL.absoluteString, "width": cgImage.width,
                  "height": cgImage.height, "mimeType": "image/png"],
        "languages": languages,
        "lines": lines
      ]
    }
  }

  private func localImageURL(_ uri: String) throws -> URL {
    guard let url = URL(string: uri), url.isFileURL else {
      throw error("기기 내부의 사진 파일만 읽을 수 있습니다.")
    }
    let resolved = url.resolvingSymlinksInPath().standardizedFileURL
    let home = URL(fileURLWithPath: NSHomeDirectory()).resolvingSymlinksInPath().path + "/"
    guard resolved.path.hasPrefix(home) else {
      throw error("앱 저장소 밖의 파일에는 접근할 수 없습니다.")
    }
    return resolved
  }

  private func cacheRoot() throws -> URL {
    let root = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
      .appendingPathComponent("document-ocr", isDirectory: true)
    try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    return root
  }

  private func error(_ message: String) -> NSError {
    NSError(domain: "DocumentOcr", code: 1, userInfo: [NSLocalizedDescriptionKey: message])
  }
}
