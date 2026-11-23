import CoreGraphics
import Foundation

enum DocumentWhitening {
  static func apply(to image: CGImage) -> CGImage? {
    let width = image.width, height = image.height
    guard let colorSpace = CGColorSpace(name: CGColorSpace.sRGB),
          let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
            bytesPerRow: width * 4, space: colorSpace,
            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue),
          let data = context.data else { return nil }
    context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
    let pixels = data.bindMemory(to: UInt8.self, capacity: width * height * 4)
    let columns = min(24, max(1, Int(ceil(Double(width) / 128))))
    let rows = min(24, max(1, Int(ceil(Double(height) / 128))))
    var histograms = [[Int]](repeating: [Int](repeating: 0, count: 256), count: columns * rows)
    var samples = [Int](repeating: 0, count: columns * rows)
    var neutral = [Int](repeating: 0, count: columns * rows)
    let step = max(1, Int(sqrt(Double(width * height) / 65536)))
    for y in stride(from: 0, to: height, by: step) {
      for x in stride(from: 0, to: width, by: step) {
        let cell = (y * rows / height) * columns + x * columns / width
        let i = (y * width + x) * 4
        let r = Int(pixels[i]), g = Int(pixels[i + 1]), b = Int(pixels[i + 2])
        samples[cell] += 1
        if max(r, max(g, b)) - min(r, min(g, b)) > 48 { continue }
        let light = (77 * r + 150 * g + 29 * b + 128) >> 8
        if light < 72 { continue }
        histograms[cell][light] += 1; neutral[cell] += 1
      }
    }
    if neutral.reduce(0, +) < max(32, samples.reduce(0, +) / 4) { return image }
    var paper = [Double](repeating: .nan, count: columns * rows)
    for cell in paper.indices {
      if neutral[cell] < max(16, samples[cell] / 4) { continue }
      var count = 0
      for level in 72...255 {
        count += histograms[cell][level]
        if count >= Int(ceil(Double(neutral[cell]) * 0.85)) { paper[cell] = Double(level); break }
      }
    }
    let known = paper.indices.filter { paper[$0].isFinite }
    if known.isEmpty { return image }
    for cell in paper.indices where !paper[cell].isFinite {
      let nearest = known.min { a, b in
        let ax = a % columns - cell % columns, ay = a / columns - cell / columns
        let bx = b % columns - cell % columns, by = b / columns - cell / columns
        return ax * ax + ay * ay < bx * bx + by * by
      }!
      paper[cell] = paper[nearest]
    }
    let positions = (0..<width).map { min(Double(columns - 1), max(0, (Double($0) + 0.5) * Double(columns) / Double(width) - 0.5)) }
    // Interpolate paper brightness to avoid seams between regions.
    for y in 0..<height {
      let fy = min(Double(rows - 1), max(0, (Double(y) + 0.5) * Double(rows) / Double(height) - 0.5))
      let top = Int(fy), bottom = min(top + 1, rows - 1), dy = fy - Double(top)
      for x in 0..<width {
        let fx = positions[x], left = Int(fx), right = min(left + 1, columns - 1), dx = fx - Double(left)
        let a = paper[top * columns + left] * (1 - dx) + paper[top * columns + right] * dx
        let b = paper[bottom * columns + left] * (1 - dx) + paper[bottom * columns + right] * dx
        let background = a * (1 - dy) + b * dy
        if background >= 255 { continue }
        let i = (y * width + x) * 4
        let r = Int(pixels[i]), g = Int(pixels[i + 1]), blue = Int(pixels[i + 2])
        // A common RGB scale preserves ink hue even at the white limit.
        let gain = min(2.2, min(255 / background, 255 / Double(max(1, max(r, max(g, blue))))))
        pixels[i] = UInt8((Double(r) * gain).rounded())
        pixels[i + 1] = UInt8((Double(g) * gain).rounded())
        pixels[i + 2] = UInt8((Double(blue) * gain).rounded())
      }
    }
    return context.makeImage()
  }
}
