#!/usr/bin/env swift
import AppKit
import Foundation

// Simple, symbolic Trace mark: a single continuous trace pulse returning to its idle baseline.
let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)

func color(_ value: UInt32, alpha: CGFloat = 1.0) -> NSColor {
    NSColor(
        srgbRed: CGFloat((value >> 16) & 255) / 255,
        green: CGFloat((value >> 8) & 255) / 255,
        blue: CGFloat(value & 255) / 255,
        alpha: alpha
    )
}

func render(size: Int, destination: URL) throws {
    let bitmap = NSBitmapImageRep(
        bitmapDataPlanes: nil,
        pixelsWide: size,
        pixelsHigh: size,
        bitsPerSample: 8,
        samplesPerPixel: 4,
        hasAlpha: true,
        isPlanar: false,
        colorSpaceName: .deviceRGB,
        bytesPerRow: 0,
        bitsPerPixel: 0
    )!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
    let transform = NSAffineTransform()
    transform.scale(by: CGFloat(size) / 1024)
    transform.concat()

    // Carbon dark squircle
    let tileRect = NSRect(x: 28, y: 28, width: 968, height: 968)
    let tile = NSBezierPath(roundedRect: tileRect, xRadius: 216, yRadius: 216)
    NSGradient(starting: color(0x222222), ending: color(0x0D0D0D))!.draw(in: tile, angle: -90)

    // Single continuous trace pulse centered on the idle baseline (y = 512)
    let trace = NSBezierPath()
    trace.move(to: NSPoint(x: 196, y: 512))
    trace.line(to: NSPoint(x: 344, y: 512))
    trace.line(to: NSPoint(x: 452, y: 728))
    trace.line(to: NSPoint(x: 572, y: 296))
    trace.line(to: NSPoint(x: 680, y: 512))
    trace.line(to: NSPoint(x: 828, y: 512))
    trace.lineWidth = 76
    trace.lineCapStyle = .round
    trace.lineJoinStyle = .round
    color(0xF4F4F4).setStroke()
    trace.stroke()

    NSGraphicsContext.restoreGraphicsState()
    try bitmap.representation(using: .png, properties: [:])!.write(to: destination)
}

let assets = root.appendingPathComponent("app/Trace/Assets.xcassets")
let iconSet = assets.appendingPathComponent("AppIcon.appiconset")
let json = try JSONSerialization.jsonObject(
    with: Data(contentsOf: iconSet.appendingPathComponent("Contents.json"))
) as! [String: Any]

for image in json["images"] as! [[String: String]] {
    let logical = Int(image["size"]!.split(separator: "x")[0])!
    let scale = image["scale"] == "2x" ? 2 : 1
    try render(size: logical * scale, destination: iconSet.appendingPathComponent(image["filename"]!))
}
try render(size: 1024, destination: iconSet.appendingPathComponent("icon_1024.png"))
try render(size: 256, destination: assets.appendingPathComponent("TraceMark.imageset/trace-mark.png"))
