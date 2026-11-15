import SwiftUI

// MARK: - Bespoke Developer Glyphs for Trace (Dr Doom Aesthetic, No Border Boxes)

/// Minimalist decision diamond aperture replacing generic bell.
/// Represents a fork/decision point awaiting developer resolution.
struct TraceDecisionGlyph: View {
    var hasDecisions: Bool = false
    var active: Bool = false
    var size: CGFloat = 16

    var body: some View {
        Canvas { context, sz in
            let w = sz.width
            let h = sz.height
            let midX = w / 2
            let midY = h / 2
            let inset: CGFloat = 1.5

            // Precision outer diamond aperture
            var diamond = Path()
            diamond.move(to: CGPoint(x: midX, y: inset))
            diamond.addLine(to: CGPoint(x: w - inset, y: midY))
            diamond.addLine(to: CGPoint(x: midX, y: h - inset))
            diamond.addLine(to: CGPoint(x: inset, y: midY))
            diamond.closeSubpath()

            let strokeColor = active || hasDecisions ? TraceColor.brand : TraceColor.textSecondary
            context.stroke(diamond, with: .color(strokeColor), lineWidth: 1.4)

            // Central core node
            if hasDecisions {
                let dotSize: CGFloat = 4.0
                let dotRect = CGRect(x: midX - dotSize / 2, y: midY - dotSize / 2, width: dotSize, height: dotSize)
                context.fill(Path(ellipseIn: dotRect), with: .color(TraceColor.brandFlowStart))
            } else {
                let inner = Path(ellipseIn: CGRect(x: midX - 1.5, y: midY - 1.5, width: 3, height: 3))
                context.stroke(inner, with: .color(strokeColor.opacity(0.6)), lineWidth: 1.0)
            }
        }
        .frame(width: size, height: size)
        .shadow(color: hasDecisions || active ? TraceColor.glow.opacity(0.5) : .clear, radius: 3)
        .accessibilityLabel(hasDecisions ? "Decisions waiting" : "Decisions")
    }
}

/// Minimalist developer tuning calipers replacing generic gear.
/// Dual-rail instrument sliders symbolizing precision configuration.
struct TraceTuneGlyph: View {
    var selected: Bool = false
    var size: CGFloat = 16

    var body: some View {
        Canvas { context, sz in
            let w = sz.width
            let h = sz.height
            let color = selected ? TraceColor.brand : TraceColor.textSecondary

            // Rail 1 (Top)
            var rail1 = Path()
            rail1.move(to: CGPoint(x: 2, y: h * 0.32))
            rail1.addLine(to: CGPoint(x: w - 2, y: h * 0.32))
            context.stroke(rail1, with: .color(color.opacity(0.55)), lineWidth: 1.3)

            // Pip 1 (Offset left)
            var pip1 = Path()
            pip1.move(to: CGPoint(x: w * 0.34, y: h * 0.16))
            pip1.addLine(to: CGPoint(x: w * 0.34, y: h * 0.48))
            context.stroke(pip1, with: .color(color), style: StrokeStyle(lineWidth: 2.0, lineCap: .round))

            // Rail 2 (Bottom)
            var rail2 = Path()
            rail2.move(to: CGPoint(x: 2, y: h * 0.68))
            rail2.addLine(to: CGPoint(x: w - 2, y: h * 0.68))
            context.stroke(rail2, with: .color(color.opacity(0.55)), lineWidth: 1.3)

            // Pip 2 (Offset right)
            var pip2 = Path()
            pip2.move(to: CGPoint(x: w * 0.66, y: h * 0.52))
            pip2.addLine(to: CGPoint(x: w * 0.66, y: h * 0.84))
            context.stroke(pip2, with: .color(color), style: StrokeStyle(lineWidth: 2.0, lineCap: .round))
        }
        .frame(width: size, height: size)
        .shadow(color: selected ? TraceColor.glow.opacity(0.4) : .clear, radius: 3)
        .accessibilityLabel("Settings")
    }
}

/// Minimalist repository radar scanner replacing generic clockwise arrow.
/// Opposing concentric arcs with scanning focus core.
struct TraceScanGlyph: View {
    var isScanning: Bool = false
    var size: CGFloat = 15

    @State private var rotation: Double = 0

    var body: some View {
        Canvas { context, sz in
            let w = sz.width
            let h = sz.height
            let center = CGPoint(x: w / 2, y: h / 2)
            let radius = (min(w, h) / 2) - 1.8
            let color = isScanning ? TraceColor.brand : TraceColor.brandFlowStart

            // Arc 1 (Top-Right sweep)
            var arc1 = Path()
            arc1.addArc(center: center, radius: radius,
                        startAngle: .degrees(-30), endAngle: .degrees(110), clockwise: false)
            context.stroke(arc1, with: .color(color), style: StrokeStyle(lineWidth: 1.5, lineCap: .round))

            // Arc 2 (Bottom-Left sweep)
            var arc2 = Path()
            arc2.addArc(center: center, radius: radius,
                        startAngle: .degrees(150), endAngle: .degrees(290), clockwise: false)
            context.stroke(arc2, with: .color(color.opacity(0.65)), style: StrokeStyle(lineWidth: 1.5, lineCap: .round))

            // Central scan pip
            let pip = Path(ellipseIn: CGRect(x: center.x - 1.75, y: center.y - 1.75, width: 3.5, height: 3.5))
            context.fill(pip, with: .color(color))
        }
        .frame(width: size, height: size)
        .rotationEffect(.degrees(rotation))
        .onAppear {
            if isScanning {
                withAnimation(.linear(duration: 1.2).repeatForever(autoreverses: false)) {
                    rotation = 360
                }
            }
        }
        .onChange(of: isScanning) { _, scanning in
            if scanning {
                rotation = 0
                withAnimation(.linear(duration: 1.2).repeatForever(autoreverses: false)) {
                    rotation = 360
                }
            } else {
                withAnimation(.easeOut(duration: 0.3)) {
                    rotation = 0
                }
            }
        }
    }
}

/// Minimalist project discovery beacon replacing generic sparkles ✨.
/// Geometric pulse vertex detecting untracked repositories.
struct TraceBeaconGlyph: View {
    var size: CGFloat = 14

    var body: some View {
        Canvas { context, sz in
            let w = sz.width
            let h = sz.height
            let midX = w / 2
            let midY = h / 2

            // Core discovery diamond
            var diamond = Path()
            diamond.move(to: CGPoint(x: midX, y: midY - 4))
            diamond.addLine(to: CGPoint(x: midX + 3.5, y: midY))
            diamond.addLine(to: CGPoint(x: midX, y: midY + 4))
            diamond.addLine(to: CGPoint(x: midX - 3.5, y: midY))
            diamond.closeSubpath()
            context.fill(diamond, with: .color(TraceColor.brand))

            // Left radar pulse tick
            var leftTick = Path()
            leftTick.move(to: CGPoint(x: midX - 5.5, y: midY - 3))
            leftTick.addLine(to: CGPoint(x: midX - 7.5, y: midY))
            leftTick.addLine(to: CGPoint(x: midX - 5.5, y: midY + 3))
            context.stroke(leftTick, with: .color(TraceColor.brandFlowStart.opacity(0.8)), style: StrokeStyle(lineWidth: 1.2, lineCap: .round, lineJoin: .round))

            // Right radar pulse tick
            var rightTick = Path()
            rightTick.move(to: CGPoint(x: midX + 5.5, y: midY - 3))
            rightTick.addLine(to: CGPoint(x: midX + 7.5, y: midY))
            rightTick.addLine(to: CGPoint(x: midX + 5.5, y: midY + 3))
            context.stroke(rightTick, with: .color(TraceColor.brandFlowStart.opacity(0.8)), style: StrokeStyle(lineWidth: 1.2, lineCap: .round, lineJoin: .round))
        }
        .frame(width: size, height: size)
        .shadow(color: TraceColor.glow.opacity(0.4), radius: 3)
    }
}

/// Minimalist circuit node connector replacing generic bolt ⚡️.
/// Symbolizes binding Trace hygiene hooks into the project.
struct TraceInitializeGlyph: View {
    var size: CGFloat = 13
    var color: Color = TraceColor.onBrand

    var body: some View {
        Canvas { context, sz in
            let w = sz.width
            let h = sz.height

            var node = Path()
            // Sleek interlocking circuit connector
            node.move(to: CGPoint(x: 2, y: h * 0.25))
            node.addLine(to: CGPoint(x: w * 0.58, y: h * 0.25))
            node.addLine(to: CGPoint(x: w * 0.38, y: h * 0.75))
            node.addLine(to: CGPoint(x: w - 2, y: h * 0.75))

            context.stroke(node, with: .color(color), style: StrokeStyle(lineWidth: 1.7, lineCap: .round, lineJoin: .round))

            // Terminal node pips
            let pip1 = Path(ellipseIn: CGRect(x: 1, y: h * 0.25 - 1.75, width: 3.5, height: 3.5))
            let pip2 = Path(ellipseIn: CGRect(x: w - 4.5, y: h * 0.75 - 1.75, width: 3.5, height: 3.5))
            context.fill(pip1, with: .color(color))
            context.fill(pip2, with: .color(color))
        }
        .frame(width: size, height: size)
    }
}

/// Minimalist developer code editor cursor stylus replacing generic pencil.
struct TraceEditGlyph: View {
    var size: CGFloat = 13

    var body: some View {
        Canvas { context, sz in
            let w = sz.width
            let h = sz.height

            // Angled stylus shaft
            var pen = Path()
            pen.move(to: CGPoint(x: w * 0.78, y: h * 0.15))
            pen.addLine(to: CGPoint(x: w * 0.26, y: h * 0.68))
            pen.addLine(to: CGPoint(x: w * 0.18, y: h * 0.84))
            pen.addLine(to: CGPoint(x: w * 0.34, y: h * 0.76))
            pen.addLine(to: CGPoint(x: w * 0.86, y: h * 0.23))
            pen.closeSubpath()
            context.stroke(pen, with: .color(TraceColor.brand), style: StrokeStyle(lineWidth: 1.3, lineCap: .round, lineJoin: .round))

            // Baseline code edit tick
            var tick = Path()
            tick.move(to: CGPoint(x: w * 0.45, y: h * 0.88))
            tick.addLine(to: CGPoint(x: w * 0.88, y: h * 0.88))
            context.stroke(tick, with: .color(TraceColor.brand.opacity(0.6)), style: StrokeStyle(lineWidth: 1.2, lineCap: .round))
        }
        .frame(width: size, height: size)
        .shadow(color: TraceColor.glow.opacity(0.35), radius: 2)
    }
}

/// Minimalist memory ledger plates replacing generic document page.
struct TraceMemoryLedgerGlyph: View {
    var saved: Bool = false
    var size: CGFloat = 14

    var body: some View {
        Canvas { context, sz in
            let w = sz.width
            let h = sz.height

            // Back layer plate
            var back = Path()
            back.addRoundedRect(in: CGRect(x: 3.5, y: 1.5, width: w - 5, height: h - 5), cornerSize: CGSize(width: 2, height: 2))
            context.stroke(back, with: .color(TraceColor.brand.opacity(0.35)), lineWidth: 1.1)

            // Front memory plate
            var front = Path()
            front.addRoundedRect(in: CGRect(x: 1.5, y: 4, width: w - 5, height: h - 5), cornerSize: CGSize(width: 2, height: 2))
            context.fill(front, with: .color(TraceColor.surface))
            context.stroke(front, with: .color(saved ? TraceColor.brand : TraceColor.brandFlowStart), lineWidth: 1.2)

            // Register track line
            var line1 = Path()
            line1.move(to: CGPoint(x: 4.5, y: 7.5))
            line1.addLine(to: CGPoint(x: w - 6.5, y: 7.5))
            context.stroke(line1, with: .color(TraceColor.brand.opacity(0.7)), lineWidth: 1.0)

            var line2 = Path()
            line2.move(to: CGPoint(x: 4.5, y: 10.5))
            line2.addLine(to: CGPoint(x: w * 0.58, y: 10.5))
            context.stroke(line2, with: .color(TraceColor.brand.opacity(0.5)), lineWidth: 1.0)
        }
        .frame(width: size, height: size)
        .shadow(color: TraceColor.glow.opacity(saved ? 0.45 : 0.2), radius: 3)
    }
}
