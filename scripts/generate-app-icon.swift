#!/usr/bin/env swift
import AppKit
import Foundation

// Trace's storage/reclaim mark. Source paths remain editable and reproducible.
let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
func color(_ value: UInt32) -> NSColor {
    NSColor(srgbRed: CGFloat((value >> 16) & 255) / 255,
            green: CGFloat((value >> 8) & 255) / 255,
            blue: CGFloat(value & 255) / 255, alpha: 1)
}
func render(size: Int, destination: URL) throws {
    let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size,
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
    let transform = NSAffineTransform(); transform.scale(by: CGFloat(size) / 1024); transform.concat()
    let tile = NSBezierPath(roundedRect: NSRect(x: 28, y: 28, width: 968, height: 968), xRadius: 216, yRadius: 216)
    NSGradient(starting: color(0x294C35), ending: color(0x101813))!.draw(in: tile, angle: -70)
    // A continuous storage trace: occupied blocks shorten as space is recovered.
    let widths: [CGFloat] = [472, 360, 248]
    let tones: [UInt32] = [0xF5F7F5, 0xD1E0D3, 0x93BE98]
    for i in 0..<3 {
        color(tones[i]).setFill()
        NSBezierPath(roundedRect: NSRect(x: 230, y: 650 - CGFloat(i) * 144,
            width: widths[i], height: 78), xRadius: 24, yRadius: 24).fill()
    }
    // Reclaim path flows out of the stack into newly available space.
    let path = NSBezierPath()
    path.move(to: NSPoint(x: 230, y: 284))
    path.line(to: NSPoint(x: 654, y: 284))
    path.curve(to: NSPoint(x: 786, y: 416), controlPoint1: NSPoint(x: 735, y: 284), controlPoint2: NSPoint(x: 786, y: 335))
    path.line(to: NSPoint(x: 786, y: 554))
    path.lineWidth = 40; path.lineCapStyle = .round; path.lineJoinStyle = .round
    color(0x93BE98).setStroke(); path.stroke()
    let arrow = NSBezierPath(); arrow.move(to: NSPoint(x: 724, y: 502)); arrow.line(to: NSPoint(x: 786, y: 564)); arrow.line(to: NSPoint(x: 848, y: 502))
    arrow.lineWidth = 40; arrow.lineCapStyle = .round; arrow.lineJoinStyle = .round; arrow.stroke()
    NSGraphicsContext.restoreGraphicsState()
    try bitmap.representation(using: .png, properties: [:])!.write(to: destination)
}
let assets = root.appendingPathComponent("app/Trace/Assets.xcassets")
let iconSet = assets.appendingPathComponent("AppIcon.appiconset")
let json = try JSONSerialization.jsonObject(with: Data(contentsOf: iconSet.appendingPathComponent("Contents.json"))) as! [String: Any]
for image in json["images"] as! [[String: String]] {
    let logical = Int(image["size"]!.split(separator: "x")[0])!
    let scale = image["scale"] == "2x" ? 2 : 1
    try render(size: logical * scale, destination: iconSet.appendingPathComponent(image["filename"]!))
}
try render(size: 1024, destination: iconSet.appendingPathComponent("icon_1024.png"))
try render(size: 256, destination: assets.appendingPathComponent("TraceMark.imageset/trace-mark.png"))
