// Draw the same icon at each native resolution so the small Finder and Dock sizes stay crisp.
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

let rgb = CGColorSpace(name: CGColorSpace.sRGB)!
func color(_ red: CGFloat, _ green: CGFloat, _ blue: CGFloat, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(colorSpace: rgb, components: [red, green, blue, alpha])!
}

func drawIcon(pixels: Int) -> Data {
    let context = CGContext(data: nil, width: pixels, height: pixels, bitsPerComponent: 8,
                            bytesPerRow: 0, space: rgb, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    context.scaleBy(x: CGFloat(pixels) / 1024, y: CGFloat(pixels) / 1024)
    let tile = CGPath(roundedRect: CGRect(x: 98, y: 104, width: 828, height: 828),
                      cornerWidth: 182, cornerHeight: 182, transform: nil)
    context.saveGState()
    context.setShadow(offset: CGSize(width: 0, height: -10), blur: 23, color: color(0.02, 0.09, 0.15, 0.28))
    context.setFillColor(color(0.07, 0.25, 0.30))
    context.addPath(tile)
    context.fillPath()
    context.restoreGState()
    context.addPath(tile)
    context.clip()
    let gradient = CGGradient(colorsSpace: rgb, colors: [color(0.12, 0.53, 0.54), color(0.04, 0.17, 0.27)] as CFArray,
                              locations: [0, 1])!
    context.drawLinearGradient(gradient, start: CGPoint(x: 160, y: 930), end: CGPoint(x: 870, y: 80),
                               options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])

    // The bridge between two rails forms an H for HKU and depicts the adapter connection.
    context.setLineWidth(53)
    context.setLineCap(.round)
    context.setStrokeColor(color(0.88, 1, 0.98))
    let points: [(CGFloat, CGFloat)] = [(347, 681), (347, 353), (677, 681), (677, 353), (347, 489), (677, 547)]
    for i in stride(from: 0, to: points.count, by: 2) {
        context.move(to: CGPoint(x: points[i].0, y: points[i].1))
        context.addLine(to: CGPoint(x: points[i + 1].0, y: points[i + 1].1))
    }
    context.strokePath()
    context.setFillColor(color(0.69, 0.98, 0.78))
    for (x, y) in [(347, 681), (677, 353)] {
        context.fillEllipse(in: CGRect(x: x - 47, y: y - 47, width: 94, height: 94))
    }

    let png = NSMutableData()
    let writer = CGImageDestinationCreateWithData(png, UTType.png.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(writer, context.makeImage()!, nil)
    precondition(CGImageDestinationFinalize(writer))
    return png as Data
}

// The ICNS container stores individually tagged PNGs, including high-density representations.
func lengthBytes(_ value: Int) -> Data {
    var bigEndian = UInt32(value).bigEndian
    return withUnsafeBytes(of: &bigEndian) { Data($0) }
}

let representations = [("icp4", 16), ("icp5", 32), ("icp6", 64), ("ic07", 128), ("ic08", 256), ("ic09", 512),
                       ("ic10", 1024), ("ic11", 32), ("ic12", 64), ("ic13", 256), ("ic14", 512)]
var chunks = Data()
for (tag, pixels) in representations {
    let png = drawIcon(pixels: pixels)
    chunks.append(Data(tag.utf8))
    chunks.append(lengthBytes(8 + png.count))
    chunks.append(png)
}
var icon = Data("icns".utf8)
icon.append(lengthBytes(8 + chunks.count))
icon.append(chunks)
try icon.write(to: URL(fileURLWithPath: CommandLine.arguments[1]), options: .atomic)
