import CoreImage
import Foundation
import ImageIO
import Vision

struct OrientationDecision {
  let degrees: Int
  let status: String
  var metadata: [String: Any] { ["degrees": degrees, "status": status] }
}

enum DocumentOrientation {
  static func detect(_ image: CGImage) -> OrientationDecision {
    let uncertain = OrientationDecision(degrees: 0, status: "uncertain")
    let context = CIContext(options: [.cacheIntermediates: false])
    let scale = min(1, 1600 / CGFloat(max(image.width, image.height)))
    let reduced = CIImage(cgImage: image).transformed(by: CGAffineTransform(scaleX: scale, y: scale))
    guard let probe = context.createCGImage(reduced, from: reduced.extent) else { return uncertain }
    let deadline = ProcessInfo.processInfo.systemUptime + 20
    var scores: [(degrees: Int, weight: Double, lines: Int, characters: Int)] = []
    do {
      for degrees in [0, 90, 180, 270] {
        guard ProcessInfo.processInfo.systemUptime < deadline else { return uncertain }
        let score = try autoreleasepool { () throws -> (degrees: Int, weight: Double, lines: Int, characters: Int) in
          guard let rotated = rotate(probe, degrees: degrees) else { throw NSError(domain: "DocumentOrientation", code: 1) }
          let request = VNRecognizeTextRequest()
          request.recognitionLevel = .accurate
          request.usesLanguageCorrection = false
          let supported = try request.supportedRecognitionLanguages()
          guard supported.contains("ko-KR") else { throw NSError(domain: "DocumentOrientation", code: 2) }
          request.recognitionLanguages = ["ko-KR", "en-US"].filter { supported.contains($0) }
          try VNImageRequestHandler(cgImage: rotated, orientation: .up, options: [:]).perform([request])
          var weight = 0.0, lines = 0, characters = 0
          for observation in request.results ?? [] {
            guard let text = observation.topCandidates(1).first, text.confidence >= 0.55 else { continue }
            let count = min(80, text.string.unicodeScalars.filter { CharacterSet.alphanumerics.contains($0) }.count)
            let angle = atan2(observation.topRight.y - observation.topLeft.y,
              observation.topRight.x - observation.topLeft.x) * 180 / .pi
            guard count >= 3, abs(angle) <= 20 else { continue }
            lines += 1; characters += count; weight += Double(count) * Double(text.confidence)
          }
          return (degrees, weight, lines, characters)
        }
        scores.append(score)
      }
    } catch { return uncertain }
    let ranked = scores.sorted { $0.weight > $1.weight }
    guard ranked.count == 4, let best = ranked.first, best.lines >= 3, best.characters >= 30,
          best.weight >= 20, best.weight >= ranked[1].weight * 1.35,
          best.weight - ranked[1].weight >= 12 else { return uncertain }
    return OrientationDecision(degrees: best.degrees, status: best.degrees == 0 ? "upright" : "rotated")
  }

  static func rotate(_ image: CGImage, degrees: Int) -> CGImage? {
    if degrees == 0 { return image }
    let orientation: CGImagePropertyOrientation
    switch degrees {
    case 90: orientation = .right
    case 180: orientation = .down
    case 270: orientation = .left
    default: return nil
    }
    let transformed = CIImage(cgImage: image).oriented(orientation)
    return CIContext(options: [.cacheIntermediates: false]).createCGImage(transformed, from: transformed.extent)
  }
}
