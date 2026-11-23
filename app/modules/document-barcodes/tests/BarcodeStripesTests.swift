import CoreGraphics
import CoreText
import Foundation

// Run on macOS with BarcodeStripes.swift; contains only synthetic documents.
@main enum BarcodeStripesTests {
  static func image(width: Int = 1400, height: Int = 1000, draw: (CGContext) -> Void) -> CGImage {
    let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
      bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(),
      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    c.setFillColor(CGColor(gray: 1, alpha: 1)); c.fill(CGRect(x: 0, y: 0, width: width, height: height))
    draw(c); return c.makeImage()!
  }
  static func bars(_ c: CGContext, x: Int, y: Int, height: Int, unit: Int, varying: Bool = true) {
    c.setFillColor(CGColor(gray: 0, alpha: 1))
    var offset = x
    for i in 0..<90 {
      let width = unit * (varying ? 1 + (i * 7 % 3) : 1)
      if i % 2 == 0 { c.fill(CGRect(x: offset, y: y, width: width, height: height)) }
      offset += width
    }
  }
  static func check(_ condition: Bool, _ name: String) {
    guard condition else { fatalError("FAILED: \(name)") }
    print("PASS: \(name)")
  }
  static func main() {
    check(BarcodeStripes.detect(in: image { _ in }).isEmpty, "blank page")
    check(BarcodeStripes.detect(in: image { c in
      c.setFillColor(CGColor(gray: 0, alpha: 1))
      for y in stride(from: 100, to: 800, by: 20) { c.fill(CGRect(x: 100, y: y, width: 1000, height: 2)) }
    }).isEmpty, "horizontal rules")
    check(BarcodeStripes.detect(in: image { c in
      c.setFillColor(CGColor(gray: 0, alpha: 1))
      for x in stride(from: 100, to: 1200, by: 50) { c.fill(CGRect(x: x, y: 100, width: 2, height: 700)) }
      for y in stride(from: 100, to: 800, by: 30) { c.fill(CGRect(x: 100, y: y, width: 1100, height: 2)) }
    }).isEmpty, "table grid")
    check(BarcodeStripes.detect(in: image { c in
      let font = CTFontCreateWithName("AppleSDGothicNeo-Regular" as CFString, 34, nil)
      let text = "검증용 안내문 진료 예약 시간을 확인하세요. ABCDEFGHIJKLMNOP 1234567890"
      let line = CTLineCreateWithAttributedString(NSAttributedString(string: text,
        attributes: [NSAttributedString.Key(kCTFontAttributeName as String): font]))
      for y in stride(from: 100, to: 900, by: 48) { c.textPosition = CGPoint(x: 70, y: y); CTLineDraw(line, c) }
    }).isEmpty, "Korean and Latin text")
    let one = BarcodeStripes.detect(in: image { bars($0, x: 200, y: 130, height: 85, unit: 2) })
    check(one.count == 1, "undecodable but continuous bars")
    if let rect = one.first {
      // CGContext draws from the bottom; masks use the top-left image origin.
      let expected = CGRect(x: 200.0/1400, y: (1000.0-130-85)/1000, width: 360.0/1400, height: 85.0/1000)
      let intersection = rect.intersection(expected)
      check(intersection.width * intersection.height / (expected.width * expected.height) > 0.95,
        "top-left normalized coordinates cover bars")
    }
    check(BarcodeStripes.detect(in: image { bars($0, x: 200, y: 300, height: 70, unit: 3, varying: false) }).count == 1,
      "uniform narrow bars")
    check(BarcodeStripes.detect(in: image { c in
      bars(c, x: 130, y: 100, height: 80, unit: 2)
      bars(c, x: 700, y: 700, height: 70, unit: 2)
    }).count == 2, "two separate codes")
    check(BarcodeStripes.detect(in: image(width: 2211, height: 3189) {
      bars($0, x: 200, y: 160, height: 140, unit: 3)
    }).count == 1, "full-resolution validation of dense bars")
  }
}
