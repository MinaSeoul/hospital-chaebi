import UIKit
import Vision
import CoreImage
import ImageIO

final class AlbumDocumentImage {
  private var root: URL {
    FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
      .appendingPathComponent("redaction-work", isDirectory: true).resolvingSymlinksInPath().standardizedFileURL
  }

  private func read(_ uri: String, maxSide: Int) throws -> CGImage {
    guard let url = URL(string: uri), url.isFileURL, (url.host == nil || url.host == ""),
          url.query == nil, url.fragment == nil else { throw failure() }
    let file = url.resolvingSymlinksInPath().standardizedFileURL
    guard file.deletingLastPathComponent().path == root.path,
          file.lastPathComponent.range(of: "^source-[0-9]+-[0-9]+\\.jpg$", options: .regularExpression) != nil,
          let size = try file.resourceValues(forKeys: [.fileSizeKey]).fileSize, size <= 50_000_000,
          let source = CGImageSourceCreateWithURL(file as CFURL, nil),
          let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
          let width = (properties[kCGImagePropertyPixelWidth] as? NSNumber)?.intValue,
          let height = (properties[kCGImagePropertyPixelHeight] as? NSNumber)?.intValue,
          width > 0, height > 0, width <= 16000, height <= 16000, width * height <= 100_000_000,
          ((properties[kCGImagePropertyOrientation] as? NSNumber)?.intValue ?? 1) == 1,
          let image = CGImageSourceCreateThumbnailAtIndex(source, 0, [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: false,
            kCGImageSourceThumbnailMaxPixelSize: maxSide,
          ] as CFDictionary) else { throw failure() }
    return image
  }

  func detect(_ uri: String) throws -> [[Double]]? {
    let image = try read(uri, maxSide: 1600)
    let request = VNDetectDocumentSegmentationRequest()
    try VNImageRequestHandler(cgImage: image, orientation: .up, options: [:]).perform([request])
    guard let observation = request.results?.first, observation.confidence >= 0.5 else { return nil }
    let points = [observation.topLeft, observation.topRight, observation.bottomRight, observation.bottomLeft]
      .map { [Double($0.x), Double(1 - $0.y)] }
    return valid(points) ? points : nil
  }

  func rectify(_ uri: String, corners: [[Double]]) throws -> [String: Any] {
    guard valid(corners) else { throw failure() }
    let image = try read(uri, maxSide: 3200)
    let input = CIImage(cgImage: image)
    let vectors = corners.map { CIVector(x: $0[0] * Double(image.width), y: (1 - $0[1]) * Double(image.height)) }
    guard let filter = CIFilter(name: "CIPerspectiveCorrection", parameters: [
      kCIInputImageKey: input,
      "inputTopLeft": vectors[0], "inputTopRight": vectors[1],
      "inputBottomRight": vectors[2], "inputBottomLeft": vectors[3],
    ]), let corrected = filter.outputImage else { throw failure() }
    let extent = corrected.extent
    guard extent.width.isFinite, extent.height.isFinite, extent.width >= 2, extent.height >= 2 else { throw failure() }
    let scale = min(1, 3200 / max(extent.width, extent.height))
    let resized = corrected.transformed(by: CGAffineTransform(translationX: -extent.minX, y: -extent.minY))
      .transformed(by: CGAffineTransform(scaleX: scale, y: scale))
    let bounds = CGRect(x: 0, y: 0, width: floor(resized.extent.width), height: floor(resized.extent.height))
    let context = CIContext(options: [.cacheIntermediates: false])
    guard bounds.width >= 2, bounds.height >= 2,
          let output = context.createCGImage(resized, from: bounds),
          let whitened = DocumentWhitening.apply(to: output) else { throw failure() }
    let orientation = DocumentOrientation.detect(whitened)
    guard let rotated = DocumentOrientation.rotate(whitened, degrees: orientation.degrees) else { throw failure() }
    return try save(rotated, orientation: orientation)
  }

  func rotate(_ uri: String) throws -> [String: Any] {
    let image = try read(uri, maxSide: 3200)
    guard let rotated = DocumentOrientation.rotate(image, degrees: 90) else { throw failure() }
    return try save(rotated, orientation: OrientationDecision(degrees: 90, status: "manual"))
  }

  private func save(_ image: CGImage, orientation: OrientationDecision) throws -> [String: Any] {
    guard let data = UIImage(cgImage: image).jpegData(compressionQuality: 0.96) else { throw failure() }
    try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    let filename = "source-\(Int64(Date().timeIntervalSince1970 * 1000))-\(UInt64.random(in: 1...UInt64.max)).jpg"
    let target = root.appendingPathComponent(filename)
    do { try data.write(to: target, options: .withoutOverwriting) }
    catch {
      if (error as NSError).code != NSFileWriteFileExistsError { try? FileManager.default.removeItem(at: target) }
      throw failure()
    }
    return ["uri": target.absoluteString, "width": image.width, "height": image.height, "orientation": orientation.metadata]
  }

  private func valid(_ points: [[Double]]) -> Bool {
    guard points.count == 4, points.allSatisfy({ $0.count == 2 && $0.allSatisfy({ $0.isFinite && $0 >= 0 && $0 <= 1 }) }) else { return false }
    var area = 0.0
    for i in 0..<4 {
      let a = points[i], b = points[(i + 1) % 4], c = points[(i + 2) % 4]
      if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) <= 0.0001 { return false }
      if hypot(b[0] - a[0], b[1] - a[1]) < 0.03 { return false }
      area += a[0] * b[1] - b[0] * a[1]
    }
    return area / 2 >= 0.02
  }

  private func failure() -> NSError {
    NSError(domain: "DocumentImage", code: 1, userInfo: [NSLocalizedDescriptionKey: "사진을 보정하지 못했어요. 다시 시도하거나 원본을 사용해 주세요."])
  }
}
