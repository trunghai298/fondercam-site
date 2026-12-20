// Bakes a film's 3D canister for the site with the app's own Canister3D.swift (compiled next to
// this file by tools/build_canister3d.py), so the site's canister is exactly the app's:
//   <out>/<id>.png   the unrolled label texture (front at u = 0, row 0 at the top, as the app wraps it)
//   <out>/<id>.json  the lathe profile, one ring per row of the app's mesh: y, radius, v and the
//                    normal's slope, read back from the app's own SceneKit geometry
// usage: canister3d <out-dir> <art.heic|png> [<art> ...]   (a "<id>-back.png" beside the art is its back print)
import CoreGraphics
import Foundation
import ImageIO
import SceneKit
import UniformTypeIdentifiers

func load(_ url: URL) -> CGImage? {
    guard let src = CGImageSourceCreateWithURL(url as CFURL, nil) else { return nil }
    return CGImageSourceCreateImageAtIndex(src, 0, nil)
}

func writePNG(_ image: CGImage, _ url: URL) -> Bool {
    guard let dest = CGImageDestinationCreateWithURL(url as CFURL, UTType.png.identifier as CFString, 1, nil) else { return false }
    CGImageDestinationAddImage(dest, image, nil)
    return CGImageDestinationFinalize(dest)
}

/// The floats of one geometry source, `components` per vertex.
func floats(_ source: SCNGeometrySource) -> [Float] {
    var out: [Float] = []
    source.data.withUnsafeBytes { raw in
        for i in 0..<source.vectorCount {
            let base = source.dataOffset + i * source.dataStride
            for c in 0..<source.componentsPerVector {
                out.append(raw.load(fromByteOffset: base + c * source.bytesPerComponent, as: Float.self))
            }
        }
    }
    return out
}

let args = CommandLine.arguments
guard args.count >= 3 else { FileHandle.standardError.write("usage: canister3d <out-dir> <art> [<art> ...]\n".data(using: .utf8)!); exit(2) }
let outDir = URL(fileURLWithPath: args[1])
try FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)
let rings = 180, segments = 96

for path in args.dropFirst(2) {
    let url = URL(fileURLWithPath: path)
    let id = url.deletingPathExtension().lastPathComponent
    let backURL = url.deletingLastPathComponent().appendingPathComponent("\(id)-back.png")
    guard let art = load(url), let src = Canister3D.Source(art), let profile = Canister3D.profile(src) else {
        FileHandle.standardError.write("canister3d: cannot read \(path)\n".data(using: .utf8)!); exit(1)
    }
    let back = load(backURL).flatMap(Canister3D.Source.init)
    guard let texture = Canister3D.texture(src, profile, backPrint: back, width: 1024, height: 1024) else {
        FileHandle.standardError.write("canister3d: no texture for \(id)\n".data(using: .utf8)!); exit(1)
    }
    let geo = Canister3D.geometry(profile, texture: texture, rings: rings, segments: segments)
    guard let vSrc = geo.sources(for: .vertex).first, let nSrc = geo.sources(for: .normal).first,
          let tSrc = geo.sources(for: .texcoord).first else { exit(1) }
    let v = floats(vSrc), n = floats(nSrc), t = floats(tSrc)
    // Ring k's first vertex sits at angle 0: (0, y, r), its normal (0, ny, nr), its uv (0, v).
    var ys: [Double] = [], rs: [Double] = [], vs: [Double] = [], slopes: [Double] = []
    for k in 0..<rings {
        let i = k * (segments + 1)
        ys.append(Double(v[i * 3 + 1])); rs.append(Double(v[i * 3 + 2]))
        slopes.append(Double(n[i * 3 + 1] / n[i * 3 + 2]))
        vs.append(Double(t[i * 2 + 1]))
    }
    func r4(_ a: [Double]) -> [Double] { a.map { ($0 * 10000).rounded() / 10000 } }
    let json: [String: Any] = ["id": id, "height": 2, "rings": rings, "y": r4(ys), "r": r4(rs), "v": r4(vs), "slope": r4(slopes),
                               "backPrint": back != nil,
                               // where the canister sits in its square art, so the page can lay the mesh over the poster
                               "art": ["size": src.width, "top": profile.top, "bottom": profile.bottom, "centre": profile.centre]]
    let data = try JSONSerialization.data(withJSONObject: json, options: [.sortedKeys])
    try data.write(to: outDir.appendingPathComponent("\(id).json"))
    guard writePNG(texture, outDir.appendingPathComponent("\(id).png")) else { exit(1) }
    print("canister3d: \(id)  rings \(rings)  max radius \(rs.max() ?? 0)\(back != nil ? "  back print" : "")")
}
