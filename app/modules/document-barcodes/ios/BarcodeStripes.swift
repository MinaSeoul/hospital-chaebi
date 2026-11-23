import CoreGraphics
import Foundation

/// Conservative position-only fallback for horizontal codes Vision cannot decode.
/// Locate dense vertical edges at reduced size; validate repeated bars at full resolution.
/// No barcode payload or OCR text is read.
enum BarcodeStripes {
  private static func grayscale(_ image: CGImage, width: Int, height: Int) -> [UInt8]? {
    guard let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
      bytesPerRow: width, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue),
      let data = context.data else { return nil }
    context.interpolationQuality = .high
    context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
    return Array(UnsafeBufferPointer(start: data.assumingMemoryBound(to: UInt8.self), count: width * height))
  }

  static func detect(in image: CGImage) -> [CGRect] {
    let scale = min(1, 1400.0 / Double(max(image.width, image.height)))
    let width = max(1, Int((Double(image.width) * scale).rounded()))
    let height = max(1, Int((Double(image.height) * scale).rounded()))
    guard width > 52, height > 8,
      let small = grayscale(image, width: width, height: height),
      let full = grayscale(image, width: image.width, height: image.height) else { return [] }
    let stride = width + 1
    var sums = [Int32](repeating: 0, count: stride * (height + 1))
    for y in 0..<height {
      var row: Int32 = 0
      for x in 0..<width {
        if x > 0 && x < width - 1 && y > 0 && y < height - 1 {
          let i = y * width + x
          let horizontal = abs(Int(small[i + 1]) - Int(small[i - 1]))
          let vertical = abs(Int(small[i + width]) - Int(small[i - width]))
          row += Int32(max(0, horizontal - vertical))
        }
        sums[(y + 1) * stride + x + 1] = sums[y * stride + x + 1] + row
      }
    }
    var mask = [UInt8](repeating: 0, count: width * height)
    for y in 2..<height - 2 {
      for x in 10..<width - 10 {
        let left = x - 10, right = x + 11, top = y - 2, bottom = y + 3
        let sum = sums[bottom * stride + right] - sums[top * stride + right]
          - sums[bottom * stride + left] + sums[top * stride + left]
        if sum > 28 * 105 { mask[y * width + x] = 1 }
      }
    }
    var regions: [CGRect] = []
    var queue: [Int] = []
    for start in mask.indices where mask[start] == 1 {
      queue.removeAll(keepingCapacity: true); queue.append(start); mask[start] = 0
      var position = 0, left = start % width, right = left, top = start / width, bottom = top
      while position < queue.count {
        let i = queue[position]; position += 1
        let x = i % width, y = i / width
        left = min(left, x); right = max(right, x); top = min(top, y); bottom = max(bottom, y)
        for n in [x > 0 ? i - 1 : -1, x + 1 < width ? i + 1 : -1,
                  y > 0 ? i - width : -1, y + 1 < height ? i + width : -1] {
          if n >= 0 && mask[n] == 1 { mask[n] = 0; queue.append(n) }
        }
      }
      guard right - left > 50, bottom - top > 4, queue.count > 300,
        Double(right - left) / Double(bottom - top) > 2.5 else { continue }
      let sx = Double(image.width) / Double(width), sy = Double(image.height) / Double(height)
      guard repeatedBars(full, width: image.width, height: image.height,
        left: Int((Double(left) * sx).rounded()), right: Int((Double(right) * sx).rounded()),
        top: Int((Double(top) * sy).rounded()), bottom: Int((Double(bottom) * sy).rounded())) else { continue }
      let x = Double(max(0, left - 8)) / Double(width), y = Double(max(0, top - 3)) / Double(height)
      regions.append(CGRect(x: x, y: y,
        width: Double(min(width, right + 8)) / Double(width) - x,
        height: Double(min(height, bottom + 3)) / Double(height) - y))
    }
    return regions
  }

  private static func repeatedBars(_ pixels: [UInt8], width: Int, height: Int,
    left: Int, right: Int, top: Int, bottom: Int) -> Bool {
    guard left >= 0, right < width, top >= 0, bottom < height, right - left > 32 else { return false }
    let rows = [0.2, 0.35, 0.5, 0.65, 0.8].map { fraction -> [UInt8] in
      let y = Int((Double(top) + Double(bottom - top) * fraction).rounded())
      return Array(pixels[(y * width + left)...(y * width + right)])
    }
    let values = rows.flatMap { $0 }.sorted()
    let low = Int(values[values.count / 10]), high = Int(values[values.count * 9 / 10])
    guard high - low >= 80 else { return false }
    let patterns = rows.map { row in row.map { Int($0) * 2 < low + high } }
    for row in patterns {
      let changes = zip(row, row.dropFirst()).filter { $0 != $1 }.count
      guard changes >= 24 else { return false }
    }
    let reference = patterns[2]
    let ink = Double(reference.filter { $0 }.count) / Double(reference.count)
    guard ink >= 0.18, ink <= 0.82 else { return false }
    let maxShift = min(8, (bottom - top) / 4)
    var total = 0.0
    for row in patterns {
      var best = 0.0
      for shift in -maxShift...maxShift {
        var matches = 0
        for x in 8..<reference.count - 8 where reference[x] == row[x + shift] { matches += 1 }
        best = max(best, Double(matches) / Double(reference.count - 16))
      }
      guard best >= 0.85 else { return false }
      total += best
    }
    return total / Double(patterns.count) >= 0.91
  }
}
