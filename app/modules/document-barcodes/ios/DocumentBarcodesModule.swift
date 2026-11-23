import ExpoModulesCore
import CoreGraphics
import ImageIO
import Vision

public class DocumentBarcodesModule: Module {
  private let workQueue = DispatchQueue(label: "hospitalchaebi.document-barcodes", qos: .userInitiated)

  public func definition() -> ModuleDefinition {
    Name("LocalDocumentBarcodes")

    AsyncFunction("detect") { (uri: String) throws -> [String: Any] in
      try autoreleasepool { try self.detect(uri) }
    }.runOnQueue(workQueue)
  }

  private func detect(_ uri: String) throws -> [String: Any] {
    guard let url = URL(string: uri), url.isFileURL, url.host == nil || url.host == "",
          url.query == nil, url.fragment == nil else { throw failure("ERR_BARCODE_IMAGE") }
    let resolved = url.resolvingSymlinksInPath().standardizedFileURL
    let home = URL(fileURLWithPath: NSHomeDirectory()).resolvingSymlinksInPath().path + "/"
    guard resolved.path.hasPrefix(home),
          let source = CGImageSourceCreateWithURL(resolved as CFURL, nil),
          let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
          let width = (properties[kCGImagePropertyPixelWidth] as? NSNumber)?.intValue,
          let height = (properties[kCGImagePropertyPixelHeight] as? NSNumber)?.intValue,
          width > 0, height > 0, width <= 8000, height <= 8000, width * height <= 24_000_000,
          ((properties[kCGImagePropertyOrientation] as? NSNumber)?.intValue ?? 1) == 1,
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
      throw failure("ERR_BARCODE_IMAGE")
    }
    let deadline = ProcessInfo.processInfo.systemUptime + 20
    var boxes = try scan(image, top: 0, sourceHeight: height, pageHeight: height)
    let bandHeight = min(height, max(1, max(width / 3, Int(ceil(Double(height) / 8)))))
    let outputWidth = min(width, 2400)
    let outputHeight = min(2400, max(1, Int((Double(bandHeight) * 3 * Double(outputWidth) / Double(width)).rounded())))
    let step = max(1, bandHeight * 3 / 4)
    let last = height - bandHeight
    var tops = Array(stride(from: 0, through: last, by: step))
    if tops.last != last { tops.append(last) }
    for top in tops {
      guard ProcessInfo.processInfo.systemUptime < deadline else { throw failure("ERR_BARCODE_DETECTION") }
      let found = try autoreleasepool { () throws -> [[String: Any]] in
        guard let cropped = image.cropping(to: CGRect(x: 0, y: CGFloat(top), width: CGFloat(width), height: CGFloat(bandHeight))),
              let context = CGContext(data: nil, width: outputWidth, height: outputHeight, bitsPerComponent: 8,
                bytesPerRow: outputWidth * 4, space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { throw failure("ERR_BARCODE_DETECTION") }
        context.interpolationQuality = .high
        context.draw(cropped, in: CGRect(x: 0, y: 0, width: CGFloat(outputWidth), height: CGFloat(outputHeight)))
        guard let stretched = context.makeImage() else { throw failure("ERR_BARCODE_DETECTION") }
        return try scan(stretched, top: top, sourceHeight: bandHeight, pageHeight: height)
      }
      boxes.append(contentsOf: found)
    }
    for tile in qrTiles(width: width, height: height) {
      guard ProcessInfo.processInfo.systemUptime < deadline else { throw failure("ERR_BARCODE_DETECTION") }
      let found = try autoreleasepool { () throws -> [[String: Any]] in
        let scale = min(2.0, 2048.0 / max(tile.width, tile.height))
        let tileWidth = Int(tile.width * scale)
        let tileHeight = Int(tile.height * scale)
        guard let cropped = image.cropping(to: tile),
              let context = CGContext(data: nil, width: tileWidth, height: tileHeight, bitsPerComponent: 8,
                bytesPerRow: tileWidth * 4, space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { throw failure("ERR_BARCODE_DETECTION") }
        context.interpolationQuality = .high
        context.draw(cropped, in: CGRect(x: 0, y: 0, width: CGFloat(tileWidth), height: CGFloat(tileHeight)))
        guard let enlarged = context.makeImage() else { throw failure("ERR_BARCODE_DETECTION") }
        return try scan(enlarged, top: Int(tile.minY), sourceHeight: Int(tile.height), pageHeight: height,
          left: Int(tile.minX), sourceWidth: Int(tile.width), pageWidth: width, qrOnly: true)
      }
      boxes.append(contentsOf: found)
    }
    boxes.append(contentsOf: BarcodeStripes.detect(in: image).map { rect in
      ["x": Double(rect.minX), "y": Double(rect.minY), "width": Double(rect.width),
       "height": Double(rect.height), "format": "barcode"]
    })
    return ["width": width, "height": height, "boxes": boxes]
  }

  private func qrTiles(width: Int, height: Int) -> [CGRect] {
    let side = max(512, Int(ceil(Double(max(width, height)) / 4)))
    let tileWidth = min(width, side)
    let tileHeight = min(height, side)
    func starts(_ length: Int, _ size: Int) -> [Int] {
      let last = length - size
      var values = Array(stride(from: 0, through: last, by: max(1, size * 3 / 4)))
      if values.last != last { values.append(last) }
      return values
    }
    return starts(height, tileHeight).flatMap { top in
      starts(width, tileWidth).map { left in
        CGRect(x: CGFloat(left), y: CGFloat(top), width: CGFloat(tileWidth), height: CGFloat(tileHeight))
      }
    }
  }

  private func scan(_ image: CGImage, top: Int, sourceHeight: Int, pageHeight: Int,
    left: Int = 0, sourceWidth: Int? = nil, pageWidth: Int? = nil, qrOnly: Bool = false) throws -> [[String: Any]] {
    let request = VNDetectBarcodesRequest()
    if qrOnly { request.symbologies = [.qr] }
    do { try VNImageRequestHandler(cgImage: image, orientation: .up, options: [:]).perform([request]) }
    catch { throw failure("ERR_BARCODE_DETECTION") }
    return (request.results ?? []).map { observation in
      let rect = observation.boundingBox
      return [
        "x": (Double(left) + Double(rect.minX) * Double(sourceWidth ?? image.width)) / Double(pageWidth ?? image.width),
        "y": (Double(top) + Double(1 - rect.maxY) * Double(sourceHeight)) / Double(pageHeight),
        "width": Double(rect.width) * Double(sourceWidth ?? image.width) / Double(pageWidth ?? image.width),
        "height": Double(rect.height) * Double(sourceHeight) / Double(pageHeight),
        "format": observation.symbology == .qr ? "qr" : "barcode"
      ]
    }
  }

  private func failure(_ code: String) -> NSError {
    NSError(domain: code, code: 1, userInfo: [NSLocalizedDescriptionKey: code])
  }
}
