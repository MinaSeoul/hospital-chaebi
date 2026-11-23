import ExpoModulesCore
import AVFoundation
import UIKit
import VisionKit

public class DocumentScannerModule: Module {
  private let workQueue = DispatchQueue(label: "hospitalchaebi.document-ocr", qos: .userInitiated)

  public func definition() -> ModuleDefinition {
    Name("LocalDocumentScanner")

    AsyncFunction("detectDocument") { (uri: String) throws -> [[Double]]? in
      try autoreleasepool { try AlbumDocumentImage().detect(uri) }
    }.runOnQueue(workQueue)

    AsyncFunction("rectifyDocument") { (uri: String, corners: [[Double]]) throws -> [String: Any] in
      try autoreleasepool { try AlbumDocumentImage().rectify(uri, corners: corners) }
    }.runOnQueue(workQueue)

    AsyncFunction("rotateDocument") { (uri: String) throws -> [String: Any] in
      try autoreleasepool { try AlbumDocumentImage().rotate(uri) }
    }.runOnQueue(workQueue)

    AsyncFunction("getCapabilities") { () throws -> [String: Any] in
      return [
        "canScan": VNDocumentCameraViewController.isSupported,
        "cameraPermission": self.cameraPermission()
      ]
    }.runOnQueue(.main)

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
    NSError(domain: "DocumentScanner", code: 1, userInfo: [NSLocalizedDescriptionKey: message])
  }
}
