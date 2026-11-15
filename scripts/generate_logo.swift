import AppKit
import CoreGraphics

func renderLogoBitmap(pixels: Int) -> Data? {
    guard let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil,
        pixelsWide: pixels,
        pixelsHigh: pixels,
        bitsPerSample: 8,
        samplesPerPixel: 4,
        hasAlpha: true,
        isPlanar: false,
        colorSpaceName: .deviceRGB,
        bytesPerRow: 0,
        bitsPerPixel: 0
    ) else { return nil }

    rep.size = NSSize(width: pixels, height: pixels)

    NSGraphicsContext.saveGraphicsState()
    guard let nsCtx = NSGraphicsContext(bitmapImageRep: rep) else {
        NSGraphicsContext.restoreGraphicsState()
        return nil
    }
    NSGraphicsContext.current = nsCtx
    let ctx = nsCtx.cgContext

    let scale = CGFloat(pixels) / 1024.0
    ctx.scaleBy(x: scale, y: scale)

    let colorSpace = CGColorSpaceCreateDeviceRGB()

    // 1. macOS Squircle Tile
    let squircleRect = CGRect(x: 82, y: 82, width: 860, height: 860)
    let squircleRadius: CGFloat = 195
    let squirclePath = CGPath(roundedRect: squircleRect, cornerWidth: squircleRadius, cornerHeight: squircleRadius, transform: nil)

    // Squircle drop shadow
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -22), blur: 44, color: CGColor(gray: 0, alpha: 0.55))
    ctx.addPath(squirclePath)
    ctx.setFillColor(CGColor(red: 0.05, green: 0.06, blue: 0.08, alpha: 1.0))
    ctx.fillPath()
    ctx.restoreGState()

    // Squircle background gradient
    ctx.saveGState()
    ctx.addPath(squirclePath)
    ctx.clip()

    let bgColors = [
        CGColor(red: 0.09, green: 0.10, blue: 0.13, alpha: 1.0),
        CGColor(red: 0.04, green: 0.05, blue: 0.07, alpha: 1.0)
    ] as CFArray
    if let bgGrad = CGGradient(colorsSpace: colorSpace, colors: bgColors, locations: [0.0, 1.0]) {
        ctx.drawLinearGradient(bgGrad, start: CGPoint(x: 512, y: 942), end: CGPoint(x: 512, y: 82), options: [])
    }

    // Subtle inner top rim highlight on tile
    ctx.setLineWidth(2.5)
    ctx.setStrokeColor(CGColor(red: 0.35, green: 0.40, blue: 0.48, alpha: 0.35))
    ctx.addPath(squirclePath)
    ctx.strokePath()

    // 2. THE SONAR / RADAR SCOPE INSTRUMENT (Single physical item)
    let center = CGPoint(x: 512, y: 512)
    let outerRadius: CGFloat = 320
    let dialRadius: CGFloat = 270

    // Scope Bezel Outer Shadow
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -20), blur: 36, color: CGColor(gray: 0, alpha: 0.65))

    // Scope Outer Titanium Bezel
    let bezelRect = CGRect(x: center.x - outerRadius, y: center.y - outerRadius, width: outerRadius * 2, height: outerRadius * 2)
    let bezelPath = CGPath(ellipseIn: bezelRect, transform: nil)
    ctx.addPath(bezelPath)

    let bezelColors = [
        CGColor(red: 0.22, green: 0.25, blue: 0.32, alpha: 1.0), // Top specular titanium
        CGColor(red: 0.12, green: 0.14, blue: 0.18, alpha: 1.0), // Mid metallic
        CGColor(red: 0.07, green: 0.08, blue: 0.10, alpha: 1.0)  // Deep bottom rim
    ] as CFArray
    if let bezelGrad = CGGradient(colorsSpace: colorSpace, colors: bezelColors, locations: [0.0, 0.45, 1.0]) {
        ctx.saveGState()
        ctx.addPath(bezelPath)
        ctx.clip()
        ctx.drawLinearGradient(bezelGrad, start: CGPoint(x: 512, y: center.y + outerRadius), end: CGPoint(x: 512, y: center.y - outerRadius), options: [])
        ctx.restoreGState()
    }
    ctx.restoreGState() // Shadow

    // Bezel Inner Chamfer Rim
    ctx.saveGState()
    ctx.setLineWidth(3.0)
    ctx.setStrokeColor(CGColor(red: 0.45, green: 0.52, blue: 0.64, alpha: 0.5))
    ctx.addPath(bezelPath)
    ctx.strokePath()
    ctx.restoreGState()

    // Precision Cardinal Bezel Notches (at 12, 3, 6, 9 o'clock)
    for i in 0..<4 {
        let angle = CGFloat(i) * (CGFloat.pi / 2.0)
        let innerPt = CGPoint(x: center.x + (outerRadius - 28) * cos(angle), y: center.y + (outerRadius - 28) * sin(angle))
        let outerPt = CGPoint(x: center.x + (outerRadius - 10) * cos(angle), y: center.y + (outerRadius - 10) * sin(angle))
        ctx.saveGState()
        ctx.setLineWidth(3.5)
        ctx.setStrokeColor(CGColor(red: 0.50, green: 0.58, blue: 0.70, alpha: 0.6))
        ctx.setLineCap(.round)
        ctx.move(to: innerPt)
        ctx.addLine(to: outerPt)
        ctx.strokePath()
        ctx.restoreGState()
    }

    // 3. Inner Scope Dial Face (Deep Obsidian Recess)
    let dialRect = CGRect(x: center.x - dialRadius, y: center.y - dialRadius, width: dialRadius * 2, height: dialRadius * 2)
    let dialPath = CGPath(ellipseIn: dialRect, transform: nil)

    ctx.saveGState()
    ctx.addPath(dialPath)
    ctx.clip()

    // Deep radial cavity
    let dialColors = [
        CGColor(red: 0.07, green: 0.10, blue: 0.14, alpha: 1.0),
        CGColor(red: 0.04, green: 0.05, blue: 0.07, alpha: 1.0),
        CGColor(red: 0.02, green: 0.02, blue: 0.03, alpha: 1.0)
    ] as CFArray
    if let dialGrad = CGGradient(colorsSpace: colorSpace, colors: dialColors, locations: [0.0, 0.7, 1.0]) {
        ctx.drawRadialGradient(dialGrad, startCenter: center, startRadius: 0, endCenter: center, endRadius: dialRadius, options: [.drawsAfterEndLocation])
    }

    // Dial Inner Shadow / Vignette (deep recess feel)
    ctx.setLineWidth(10.0)
    ctx.setStrokeColor(CGColor(red: 0.01, green: 0.01, blue: 0.02, alpha: 0.85))
    ctx.addPath(dialPath)
    ctx.strokePath()

    // 4. Concentric Range Rings (Dr. Doom Imperial Emerald)
    let rangeRadii: [CGFloat] = [80, 160, 240]
    for r in rangeRadii {
        let ringRect = CGRect(x: center.x - r, y: center.y - r, width: r * 2, height: r * 2)
        ctx.setLineWidth(1.8)
        ctx.setStrokeColor(CGColor(red: 0.07, green: 0.53, blue: 0.29, alpha: 0.35))
        ctx.addEllipse(in: ringRect)
        ctx.strokePath()
    }

    // Crosshair Reticle Axes
    ctx.saveGState()
    ctx.setLineWidth(1.5)
    ctx.setStrokeColor(CGColor(red: 0.07, green: 0.53, blue: 0.29, alpha: 0.28))
    ctx.setLineDash(phase: 0, lengths: [6, 4])
    // Horizontal axis
    ctx.move(to: CGPoint(x: center.x - dialRadius + 14, y: center.y))
    ctx.addLine(to: CGPoint(x: center.x - 30, y: center.y))
    ctx.move(to: CGPoint(x: center.x + 30, y: center.y))
    ctx.addLine(to: CGPoint(x: center.x + dialRadius - 14, y: center.y))
    // Vertical axis
    ctx.move(to: CGPoint(x: center.x, y: center.y - dialRadius + 14))
    ctx.addLine(to: CGPoint(x: center.x, y: center.y - 30))
    ctx.move(to: CGPoint(x: center.x, y: center.y + 30))
    ctx.addLine(to: CGPoint(x: center.x, y: center.y + dialRadius - 14))
    ctx.strokePath()
    ctx.restoreGState()

    // 5. Phosphor Persistence Sweep Sector (Glowing Emerald Trail)
    // Sweeps clockwise from trailStart to leadAngle
    let leadAngle: CGFloat = 62.0 * (.pi / 180.0) // Leading edge
    let trailSpan: CGFloat = 65.0 * (.pi / 180.0) // 65 degree trail
    let trailStart: CGFloat = leadAngle - trailSpan
    let slices = 45

    for s in 0..<slices {
        let t0 = CGFloat(s) / CGFloat(slices)
        let t1 = CGFloat(s + 1) / CGFloat(slices)
        let a0 = trailStart + t0 * trailSpan
        let a1 = trailStart + t1 * trailSpan

        let slicePath = CGMutablePath()
        slicePath.move(to: center)
        slicePath.addLine(to: CGPoint(x: center.x + dialRadius * cos(a0), y: center.y + dialRadius * sin(a0)))
        slicePath.addArc(center: center, radius: dialRadius, startAngle: a0, endAngle: a1, clockwise: false)
        slicePath.closeSubpath()

        let alpha = pow(t1, 1.8) * 0.34
        ctx.setFillColor(CGColor(red: 0.09, green: 0.63, blue: 0.35, alpha: alpha))
        ctx.addPath(slicePath)
        ctx.fillPath()
    }

    // 6. Detected Echo / Target Blips (Traced Caches)
    // Blip 1: Fresh bright echo right in the sweep trail at r = 160 (on middle ring)
    let blip1Angle: CGFloat = 45.0 * (.pi / 180.0)
    let blip1Pos = CGPoint(x: center.x + 160 * cos(blip1Angle), y: center.y + 160 * sin(blip1Angle))

    // Pulse halo ring
    ctx.saveGState()
    ctx.setLineWidth(2.0)
    ctx.setStrokeColor(CGColor(red: 0.15, green: 0.88, blue: 0.48, alpha: 0.55))
    ctx.addEllipse(in: CGRect(x: blip1Pos.x - 14, y: blip1Pos.y - 14, width: 28, height: 28))
    ctx.strokePath()

    // Glowing core
    ctx.setShadow(offset: .zero, blur: 14, color: CGColor(red: 0.20, green: 0.95, blue: 0.55, alpha: 0.95))
    ctx.setFillColor(CGColor(red: 0.45, green: 1.0, blue: 0.70, alpha: 1.0))
    ctx.addEllipse(in: CGRect(x: blip1Pos.x - 6, y: blip1Pos.y - 6, width: 12, height: 12))
    ctx.fillPath()
    ctx.restoreGState()

    // Blip 2: Second secondary echo earlier in the trail at r = 210
    let blip2Angle: CGFloat = 18.0 * (.pi / 180.0)
    let blip2Pos = CGPoint(x: center.x + 210 * cos(blip2Angle), y: center.y + 210 * sin(blip2Angle))

    ctx.saveGState()
    ctx.setFillColor(CGColor(red: 0.15, green: 0.75, blue: 0.42, alpha: 0.55))
    ctx.addEllipse(in: CGRect(x: blip2Pos.x - 4, y: blip2Pos.y - 4, width: 8, height: 8))
    ctx.fillPath()
    ctx.restoreGState()

    // 7. Sweeping Radial Trace Line (Leading Emerald Beam)
    let beamEnd = CGPoint(x: center.x + dialRadius * cos(leadAngle), y: center.y + dialRadius * sin(leadAngle))

    ctx.saveGState()
    // Outer emerald bloom
    ctx.setShadow(offset: .zero, blur: 16, color: CGColor(red: 0.09, green: 0.75, blue: 0.40, alpha: 0.9))
    ctx.setLineWidth(4.5)
    ctx.setLineCap(.round)
    ctx.setStrokeColor(CGColor(red: 0.25, green: 0.95, blue: 0.55, alpha: 1.0))
    ctx.move(to: center)
    ctx.addLine(to: beamEnd)
    ctx.strokePath()

    // Intense laser core
    ctx.setLineWidth(2.0)
    ctx.setStrokeColor(CGColor(red: 0.85, green: 1.0, blue: 0.92, alpha: 1.0))
    ctx.move(to: center)
    ctx.addLine(to: beamEnd)
    ctx.strokePath()
    ctx.restoreGState()

    // 8. Scope Center Pivot / Emitter Hub
    let hubRadius: CGFloat = 26
    let hubRect = CGRect(x: center.x - hubRadius, y: center.y - hubRadius, width: hubRadius * 2, height: hubRadius * 2)

    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -4), blur: 10, color: CGColor(gray: 0, alpha: 0.7))
    ctx.setFillColor(CGColor(red: 0.16, green: 0.18, blue: 0.24, alpha: 1.0))
    ctx.addEllipse(in: hubRect)
    ctx.fillPath()
    ctx.restoreGState()

    ctx.setLineWidth(2.0)
    ctx.setStrokeColor(CGColor(red: 0.45, green: 0.52, blue: 0.65, alpha: 0.6))
    ctx.addEllipse(in: hubRect)
    ctx.strokePath()

    // Center jewel emitter
    let jewelRadius: CGFloat = 12
    let jewelRect = CGRect(x: center.x - jewelRadius, y: center.y - jewelRadius, width: jewelRadius * 2, height: jewelRadius * 2)
    ctx.saveGState()
    ctx.setShadow(offset: .zero, blur: 10, color: CGColor(red: 0.15, green: 0.85, blue: 0.45, alpha: 0.85))
    ctx.setFillColor(CGColor(red: 0.30, green: 0.95, blue: 0.55, alpha: 1.0))
    ctx.addEllipse(in: jewelRect)
    ctx.fillPath()
    ctx.restoreGState()

    // Specular highlight on jewel
    ctx.setFillColor(CGColor(red: 0.90, green: 1.0, blue: 0.95, alpha: 0.85))
    ctx.addEllipse(in: CGRect(x: center.x - 4, y: center.y + 2, width: 6, height: 4))
    ctx.fillPath()

    ctx.restoreGState() // Dial clip
    ctx.restoreGState() // Squircle clip

    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])
}

// Exact pixel mappings for macOS AppIcon.appiconset
let targets: [(String, Int)] = [
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_1024.png", 1024),
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_512x512@2x.png", 1024),
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_512x512.png", 512),
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_256x256@2x.png", 512),
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_256x256.png", 256),
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_128x128@2x.png", 256),
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_128x128.png", 128),
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_32x32@2x.png", 64),
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_32x32.png", 32),
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_16x16@2x.png", 32),
    ("app/Trace/Assets.xcassets/AppIcon.appiconset/icon_16x16.png", 16),
    ("app/Trace/Assets.xcassets/TraceMark.imageset/trace-mark.png", 256)
]

for (path, px) in targets {
    if let png = renderLogoBitmap(pixels: px) {
        do {
            try png.write(to: URL(fileURLWithPath: path))
            print("Exported [\(px)x\(px)]: \(path)")
        } catch {
            print("Error writing \(path): \(error)")
        }
    }
}
print("Sonar / Radar Scope logo generation complete!")
