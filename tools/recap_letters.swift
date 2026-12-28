// Prints the five "Recap" letters of the keepers effect (reel/keepers.js) as canvas path strings.
//   swiftc -O tools/recap_letters.swift -o /tmp/recap && /tmp/recap AlfaSlabOne-Regular.ttf ArchivoBlack-Regular.ttf \
//     DMSerifDisplay-Italic.ttf AbrilFatface-Regular.ttf CourierPrime-Bold.ttf
// The fonts are in github.com/google/fonts under ofl/. Each letter is drawn at the size that makes its font's
// capitals 200 high; y runs down and the letter's box starts at 0,0.
import CoreText
import Foundation

let letters = Array("Recap".utf16), files = CommandLine.arguments.dropFirst()
guard files.count == letters.count else { fatalError("give the five font files, in the order R e c a p") }
func n(_ v: CGFloat) -> String {
  let s = String(format: "%.1f", v)
  return s.hasSuffix(".0") ? String(s.dropLast(2)) : s
}
print("const RECAP = [")
for (var ch, file) in zip(letters, files) {
  guard let data = CGDataProvider(url: URL(fileURLWithPath: file) as CFURL), let face = CGFont(data) else { fatalError("cannot read \(file)") }
  let unit = CTFontCreateWithGraphicsFont(face, 1000, nil, nil)
  let font = CTFontCreateWithGraphicsFont(face, 1000 * 200 / CTFontGetCapHeight(unit), nil, nil)
  var glyph = CGGlyph()
  guard CTFontGetGlyphsForCharacters(font, &ch, &glyph, 1), let path = CTFontCreatePathForGlyph(font, glyph, nil) else { fatalError("no letter in \(file)") }
  let box = path.boundingBoxOfPath
  var d = ""
  path.applyWithBlock { e in
    let p = e.pointee.points, at = { (i: Int) in "\(n(p[i].x - box.minX)) \(n(box.maxY - p[i].y))" }
    switch e.pointee.type {
    case .moveToPoint: d += "M" + at(0)
    case .addLineToPoint: d += "L" + at(0)
    case .addQuadCurveToPoint: d += "Q" + at(0) + " " + at(1)
    case .addCurveToPoint: d += "C" + at(0) + " " + at(1) + " " + at(2)
    case .closeSubpath: d += "Z"
    @unknown default: break
    }
  }
  print("  { w: \(n(box.width)), h: \(n(box.height)), d: '\(d)' },")
}
print("];")
