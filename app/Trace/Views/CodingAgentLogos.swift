import SwiftUI

/// Vector-rendered authentic coding agent brand logos.
/// Scalable, crisp, and responsive to Light / Dark themes.
struct CodingAgentLogoView: View {
    let agent: AgentKind
    var size: CGFloat = 16
    var showTooltip: Bool = true

    @Environment(\.colorScheme) private var colorScheme

    var body: some View {
        logoBody
            .frame(width: size, height: size)
            .help(showTooltip ? agent.title : "")
            .accessibilityLabel(agent.title)
    }

    @ViewBuilder
    private var logoBody: some View {
        switch agent {
        case .cursor:
            CursorLogo(size: size)
        case .codex:
            CodexOpenAILogo(size: size)
        case .claude:
            ClaudeLogo(size: size)
        case .antigravity:
            AntigravityGeminiLogo(size: size)
        case .windsurf:
            WindsurfLogo(size: size)
        case .copilot:
            CopilotLogo(size: size)
        }
    }
}

/// Row displaying the logo icons of multiple coding agents.
struct AgentLogosRow: View {
    let agents: [AgentKind]
    var size: CGFloat = 16

    var body: some View {
        HStack(spacing: 5) {
            ForEach(agents) { agent in
                CodingAgentLogoView(agent: agent, size: size)
                    .help(agent.title)
            }
        }
    }
}

// MARK: - 1. Cursor Isometric 3D Cube Logo

private struct CursorLogo: View {
    let size: CGFloat
    @Environment(\.colorScheme) private var cs

    var body: some View {
        Canvas { ctx, sz in
            let w = sz.width
            let h = sz.height
            let cx = w / 2.0
            let cy = h / 2.0
            let r = w * 0.44

            // Top rhombus face
            var topFace = Path()
            topFace.move(to: CGPoint(x: cx, y: cy - r))
            topFace.addLine(to: CGPoint(x: cx + r * 0.866, y: cy - r * 0.5))
            topFace.addLine(to: CGPoint(x: cx, y: cy))
            topFace.addLine(to: CGPoint(x: cx - r * 0.866, y: cy - r * 0.5))
            topFace.closeSubpath()
            ctx.fill(topFace, with: .color(cs == .dark ? Color(white: 0.95) : Color(white: 0.35)))

            // Left face
            var leftFace = Path()
            leftFace.move(to: CGPoint(x: cx - r * 0.866, y: cy - r * 0.5))
            leftFace.addLine(to: CGPoint(x: cx, y: cy))
            leftFace.addLine(to: CGPoint(x: cx, y: cy + r))
            leftFace.addLine(to: CGPoint(x: cx - r * 0.866, y: cy + r * 0.5))
            leftFace.closeSubpath()
            ctx.fill(leftFace, with: .color(cs == .dark ? Color(white: 0.65) : Color(white: 0.18)))

            // Right face
            var rightFace = Path()
            rightFace.move(to: CGPoint(x: cx, y: cy))
            rightFace.addLine(to: CGPoint(x: cx + r * 0.866, y: cy - r * 0.5))
            rightFace.addLine(to: CGPoint(x: cx + r * 0.866, y: cy + r * 0.5))
            rightFace.addLine(to: CGPoint(x: cx, y: cy + r))
            rightFace.closeSubpath()
            ctx.fill(rightFace, with: .color(cs == .dark ? Color(white: 0.40) : Color(white: 0.08)))
        }
    }
}

// MARK: - 2. Codex / OpenAI Vortex Logo

private struct CodexOpenAILogo: View {
    let size: CGFloat
    @Environment(\.colorScheme) private var cs

    var body: some View {
        Canvas { ctx, sz in
            let w = sz.width
            let cx = w / 2.0
            let cy = w / 2.0
            let strokeColor = cs == .dark ? Color.white : Color(white: 0.1)

            // 6-petaled OpenAI vortex
            for i in 0..<6 {
                let angle = Double(i) * (.pi / 3.0)
                var path = Path()
                let startX = cx + cos(angle) * (w * 0.16)
                let startY = cy + sin(angle) * (w * 0.16)
                let midX = cx + cos(angle + 0.6) * (w * 0.42)
                let midY = cy + sin(angle + 0.6) * (w * 0.42)
                let endX = cx + cos(angle + 1.2) * (w * 0.32)
                let endY = cy + sin(angle + 1.2) * (w * 0.32)

                path.move(to: CGPoint(x: startX, y: startY))
                path.addQuadCurve(to: CGPoint(x: endX, y: endY), control: CGPoint(x: midX, y: midY))

                ctx.stroke(
                    path,
                    with: .color(strokeColor),
                    style: StrokeStyle(lineWidth: max(1.5, w * 0.10), lineCap: .round)
                )
            }
        }
    }
}

// MARK: - 3. Claude Code / Anthropic Starburst Logo

private struct ClaudeLogo: View {
    let size: CGFloat

    var body: some View {
        Canvas { ctx, sz in
            let w = sz.width
            let cx = w / 2.0
            let cy = w / 2.0
            let terracotta = Color(red: 0.85, green: 0.47, blue: 0.34) // Anthropic Terracotta

            // Central core
            let centerRect = CGRect(x: cx - w * 0.15, y: cy - w * 0.15, width: w * 0.30, height: w * 0.30)
            ctx.fill(Path(ellipseIn: centerRect), with: .color(terracotta))

            // 8 radiating sunburst flares
            for i in 0..<8 {
                let angle = Double(i) * (.pi / 4.0)
                let inner = w * 0.18
                let outer = (i % 2 == 0) ? w * 0.44 : w * 0.36

                var flare = Path()
                flare.move(to: CGPoint(x: cx + cos(angle) * inner, y: cy + sin(angle) * inner))
                flare.addLine(to: CGPoint(x: cx + cos(angle) * outer, y: cy + sin(angle) * outer))

                ctx.stroke(
                    flare,
                    with: .color(terracotta),
                    style: StrokeStyle(lineWidth: max(1.6, w * 0.12), lineCap: .round)
                )
            }
        }
    }
}

// MARK: - 4. Antigravity / Gemini Radiant Star Logo

private struct AntigravityGeminiLogo: View {
    let size: CGFloat

    var body: some View {
        Canvas { ctx, sz in
            let w = sz.width
            let cx = w / 2.0
            let cy = w / 2.0
            let r = w * 0.46
            let innerR = w * 0.14

            var path = Path()
            // 4-pointed concave diamond star
            path.move(to: CGPoint(x: cx, y: cy - r))
            path.addQuadCurve(to: CGPoint(x: cx + r, y: cy), control: CGPoint(x: cx + innerR, y: cy - innerR))
            path.addQuadCurve(to: CGPoint(x: cx, y: cy + r), control: CGPoint(x: cx + innerR, y: cy + innerR))
            path.addQuadCurve(to: CGPoint(x: cx - r, y: cy), control: CGPoint(x: cx - innerR, y: cy + innerR))
            path.addQuadCurve(to: CGPoint(x: cx, y: cy - r), control: CGPoint(x: cx - innerR, y: cy - innerR))
            path.closeSubpath()

            let grad = Gradient(colors: [
                Color(red: 0.26, green: 0.52, blue: 0.96), // Google Blue
                Color(red: 0.07, green: 0.65, blue: 0.36)  // Emerald
            ])
            ctx.fill(path, with: .linearGradient(grad, startPoint: CGPoint(x: 0, y: 0), endPoint: CGPoint(x: w, y: w)))
        }
    }
}

// MARK: - 5. Windsurf Dual Wave Logo

private struct WindsurfLogo: View {
    let size: CGFloat

    var body: some View {
        Canvas { ctx, sz in
            let w = sz.width
            let cyan = Color(red: 0.0, green: 0.79, blue: 0.65) // Windsurf Teal

            // Upper wave
            var wave1 = Path()
            wave1.move(to: CGPoint(x: w * 0.15, y: w * 0.40))
            wave1.addCurve(
                to: CGPoint(x: w * 0.85, y: w * 0.30),
                control1: CGPoint(x: w * 0.40, y: w * 0.15),
                control2: CGPoint(x: w * 0.60, y: w * 0.55)
            )
            ctx.stroke(wave1, with: .color(cyan), style: StrokeStyle(lineWidth: max(1.6, w * 0.14), lineCap: .round))

            // Lower wave
            var wave2 = Path()
            wave2.move(to: CGPoint(x: w * 0.15, y: w * 0.70))
            wave2.addCurve(
                to: CGPoint(x: w * 0.85, y: w * 0.60),
                control1: CGPoint(x: w * 0.40, y: w * 0.45),
                control2: CGPoint(x: w * 0.60, y: w * 0.85)
            )
            ctx.stroke(wave2, with: .color(cyan.opacity(0.8)), style: StrokeStyle(lineWidth: max(1.6, w * 0.14), lineCap: .round))
        }
    }
}

// MARK: - 6. GitHub Copilot Visor Logo

private struct CopilotLogo: View {
    let size: CGFloat

    var body: some View {
        Canvas { ctx, sz in
            let w = sz.width
            let purple = Color(red: 0.52, green: 0.28, blue: 0.94) // Copilot Purple

            // Robot head pill
            let headRect = CGRect(x: w * 0.12, y: w * 0.18, width: w * 0.76, height: w * 0.64)
            let headPath = Path(roundedRect: headRect, cornerRadius: w * 0.22)
            ctx.fill(headPath, with: .color(purple))

            // Visor slit
            let visorRect = CGRect(x: w * 0.24, y: w * 0.38, width: w * 0.52, height: w * 0.18)
            let visorPath = Path(roundedRect: visorRect, cornerRadius: w * 0.09)
            ctx.fill(visorPath, with: .color(Color(white: 0.95)))
        }
    }
}
