import SwiftUI
import AppKit

/// Appearance mode setting: System (default), Light, or Dark.
enum AppearanceMode: String, CaseIterable, Codable, Identifiable {
    case system = "system"
    case light = "light"
    case dark = "dark"

    var id: String { rawValue }

    var title: String {
        switch self {
        case .system: return "System (Default)"
        case .light: return "Light"
        case .dark: return "Dark"
        }
    }

    var colorScheme: ColorScheme? {
        switch self {
        case .system: return nil
        case .light: return .light
        case .dark: return .dark
        }
    }
}

extension NSColor {
    static func dynamic(light: NSColor, dark: NSColor) -> NSColor {
        return NSColor(name: nil) { appearance in
            let match = appearance.bestMatch(from: [.darkAqua, .aqua])
            return match == .darkAqua ? dark : light
        }
    }

    convenience init(hex: String) {
        var h = hex.trimmingCharacters(in: .whitespacesAndNewlines)
        if h.hasPrefix("#") { h.removeFirst() }
        var rgb: UInt64 = 0
        Scanner(string: h).scanHexInt64(&rgb)
        self.init(
            srgbRed: CGFloat((rgb >> 16) & 0xFF) / 255,
            green: CGFloat((rgb >> 8) & 0xFF) / 255,
            blue: CGFloat(rgb & 0xFF) / 255,
            alpha: 1
        )
    }
}

extension Color {
    init(hex: String) { self.init(nsColor: NSColor(hex: hex)) }

    static func dynamic(lightHex: String, darkHex: String) -> Color {
        let lightNS = NSColor(hex: lightHex)
        let darkNS = NSColor(hex: darkHex)
        return Color(nsColor: NSColor.dynamic(light: lightNS, dark: darkNS))
    }
}

/// Dynamic forest, charcoal, and developer steel tokens adapting to Light and Dark mode.
enum TraceColor {
    // Canvas (Window background): Clean neutral developer dark #0E1013 (NO green!), crisp neutral off-white #F8F9FA
    static let canvas = Color.dynamic(lightHex: "F8F9FA", darkHex: "0E1013")
    // Surface (Card background): Clean neutral dark surface #16181D (NO green!), pure crisp white #FFFFFF
    static let surface = Color.dynamic(lightHex: "FFFFFF", darkHex: "16181D")
    // Elevated (Inputs, secondary surfaces): Neutral elevated #202228, clean gray #EDF0F2
    static let elevated = Color.dynamic(lightHex: "EDF0F2", darkHex: "202228")
    // Pure white in dark mode, pure black in light mode
    static let textPrimary = Color.dynamic(lightHex: "000000", darkHex: "FFFFFF")
    // High-contrast clean cool gray secondary
    static let textSecondary = Color.dynamic(lightHex: "525866", darkHex: "9DA4AF")
    static let line = Color.dynamic(lightHex: "E2E4E8", darkHex: "282A31")

    // Dr Doom imperial emerald theme: deeper hooded green with gradient flow
    static let brand = Color.dynamic(lightHex: "0D6636", darkHex: "12884A")
    static let brandFlowStart = Color.dynamic(lightHex: "0F733E", darkHex: "17A058")
    static let brandFlowMid = Color.dynamic(lightHex: "0A522C", darkHex: "0E6E3B")
    static let brandFlowEnd = Color.dynamic(lightHex: "0B5E32", darkHex: "14924F")

    // Text on prominent brand button: Pure white #FFFFFF on deep Dr Doom emerald
    static let onBrand = Color.dynamic(lightHex: "FFFFFF", darkHex: "FFFFFF")
    static let focus = Color.dynamic(lightHex: "0E703B", darkHex: "18A85C")
    static let safe = Color.dynamic(lightHex: "0D6636", darkHex: "14924F")
    static let review = Color.dynamic(lightHex: "B45309", darkHex: "F59E0B")
    static let critical = Color.dynamic(lightHex: "DC2626", darkHex: "F87171")
    static let freed = Color.dynamic(lightHex: "0D6636", darkHex: "169A53")
    static let caches = Color.dynamic(lightHex: "B45309", darkHex: "FBBF24")
    static let builds = Color.dynamic(lightHex: "1D4ED8", darkHex: "3B82F6")
    static let worktrees = Color.dynamic(lightHex: "6D28D9", darkHex: "8B5CF6")
    static let containers = Color.dynamic(lightHex: "0E7490", darkHex: "06B6D4")
    static let models = Color.dynamic(lightHex: "4B5563", darkHex: "9CA3AF")

    // Glowing halo color with Dr Doom green depth
    static let glow = Color.dynamic(lightHex: "0C5E32", darkHex: "0E743C")
}

/// Clean developer canvas: neutral dark in dark mode and neutral light in light mode (no green haze).
struct TraceAmbientBackground: View {
    var body: some View {
        TraceColor.canvas
            .ignoresSafeArea()
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }
}

struct TracePanelSurface: View {
    var elevated = false
    var radius: CGFloat = TraceSpace.radius
    @Environment(\.colorScheme) private var colorScheme
    @Environment(\.accessibilityReduceTransparency) private var reduceTransparency

    var body: some View {
        RoundedRectangle(cornerRadius: radius, style: .continuous)
            .fill(elevated ? TraceColor.elevated : TraceColor.surface)
            .overlay(
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .stroke(
                        LinearGradient(
                            colors: [
                                TraceColor.brandFlowStart.opacity(colorScheme == .dark ? 0.65 : 0.40),
                                TraceColor.brandFlowMid.opacity(colorScheme == .dark ? 0.18 : 0.10),
                                TraceColor.brandFlowEnd.opacity(colorScheme == .dark ? 0.50 : 0.30)
                            ],
                            startPoint: .topLeading,
                            endPoint: .bottomTrailing
                        ),
                        lineWidth: 1
                    )
            )
            .shadow(
                color: TraceColor.glow.opacity(colorScheme == .dark ? 0.28 : 0.08),
                radius: 8,
                y: 2
            )
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }
}

/// Translucent card with neutral dark/light background and flowing Dr Doom emerald border.
struct TraceGlassCard: View {
    var radius: CGFloat = 12
    @Environment(\.colorScheme) private var colorScheme
    @Environment(\.accessibilityReduceTransparency) private var reduceTransparency

    var body: some View {
        RoundedRectangle(cornerRadius: radius, style: .continuous)
            .fill(TraceColor.surface)
            .overlay(
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .stroke(
                        LinearGradient(
                            colors: [
                                TraceColor.brandFlowStart.opacity(colorScheme == .dark ? 0.70 : 0.45),
                                TraceColor.brandFlowMid.opacity(colorScheme == .dark ? 0.20 : 0.12),
                                TraceColor.brandFlowEnd.opacity(colorScheme == .dark ? 0.55 : 0.35)
                            ],
                            startPoint: .topLeading,
                            endPoint: .bottomTrailing
                        ),
                        lineWidth: 1
                    )
            )
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }
}

/// Dr Doom glowing green button style: flowing darker emerald gradient with crisp white text and deep mystical glow.
struct TraceGlowingButtonStyle: ButtonStyle {
    @Environment(\.colorScheme) private var colorScheme
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12, weight: .semibold))
            .foregroundStyle(TraceColor.onBrand)
            .padding(.horizontal, 14)
            .padding(.vertical, 6)
            .background(
                RoundedRectangle(cornerRadius: 6, style: .continuous)
                    .fill(
                        LinearGradient(
                            colors: [TraceColor.brandFlowStart, TraceColor.brand, TraceColor.brandFlowMid],
                            startPoint: .topLeading,
                            endPoint: .bottomTrailing
                        )
                        .opacity(isEnabled ? (configuration.isPressed ? 0.82 : 1.0) : 0.45)
                    )
            )
            .shadow(
                color: TraceColor.glow.opacity(isEnabled ? (colorScheme == .dark ? 0.45 : 0.22) : 0),
                radius: configuration.isPressed ? 3 : 6,
                x: 0,
                y: 0
            )
            .scaleEffect(configuration.isPressed ? 0.98 : 1.0)
    }
}

extension ButtonStyle where Self == TraceGlowingButtonStyle {
    static var traceGlowing: TraceGlowingButtonStyle { TraceGlowingButtonStyle() }
}

/// Design.md type scale — SF Pro + SF Mono.
enum TraceType {
    static let outcome = Font.system(size: 28, weight: .semibold).monospacedDigit()
    static let screen = Font.system(size: 20, weight: .semibold)
    static let section = Font.system(size: 15, weight: .semibold)
    static let body = Font.system(size: 13, weight: .regular)
    static let bodyMedium = Font.system(size: 13, weight: .medium)
    static let path = Font.system(size: 12, weight: .regular, design: .monospaced)
    static let meta = Font.system(size: 12, weight: .regular)
    static let caption = Font.system(size: 11, weight: .medium)
}

enum TraceSpace {
    static let xs: CGFloat = 4
    static let sm: CGFloat = 8
    static let md: CGFloat = 12
    static let lg: CGFloat = 16
    static let xl: CGFloat = 24
    static let xxl: CGFloat = 32
    static let windowPad: CGFloat = 24
    /// Leading inset so nav content clears native traffic lights in a unified title bar.
    static let trafficLights: CGFloat = 78
    static let contentMax: CGFloat = 960
    static let hit: CGFloat = 28
    static let radius: CGFloat = 8
    static let inspector: CGFloat = 320
}

struct TraceCardModifier: ViewModifier {
    var elevated = false
    var selected = false
    var compact = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        content
            .padding(compact ? TraceSpace.sm : TraceSpace.lg)
            .padding(.horizontal, compact ? TraceSpace.md : 0)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(TracePanelSurface(elevated: elevated))
            .overlay(
                RoundedRectangle(cornerRadius: TraceSpace.radius, style: .continuous)
                    .stroke(selected ? TraceColor.brand : .clear, lineWidth: 2)
            )
            .animation(reduceMotion ? nil : .easeInOut(duration: 0.14), value: selected)
    }
}

extension View {
    func traceCard(elevated: Bool = false, selected: Bool = false, compact: Bool = false) -> some View {
        modifier(TraceCardModifier(elevated: elevated, selected: selected, compact: compact))
    }

    /// Full-width page body inside a ScrollView. Default fills the window (window pad only)
    /// so wide macOS windows do not leave an empty right gutter.
    func tracePageColumn(maxWidth: CGFloat = .infinity) -> some View {
        self
            .padding(TraceSpace.windowPad)
            .frame(maxWidth: maxWidth == .infinity ? .infinity : maxWidth, alignment: .leading)
            .frame(maxWidth: .infinity, alignment: .leading)
    }

    func traceFocusRing() -> some View {
        self.focusable()
            .focusEffectDisabled(false)
    }

    /// Compact floating controls use Liquid Glass on macOS 26+ and a quiet fallback below it.
    func traceFloatingGlass<S: Shape>(in shape: S, interactive: Bool = false) -> some View {
        modifier(TraceFloatingGlassModifier(shape: shape, interactive: interactive))
    }

    /// Standard Home chrome pill: every pill shares one height and follows system transparency.
    func traceGlassPill(interactive: Bool = false) -> some View {
        modifier(TraceGlassPillModifier(interactive: interactive))
    }
}

private struct TraceFloatingGlassModifier<S: Shape>: ViewModifier {
    let shape: S
    let interactive: Bool
    @Environment(\.accessibilityReduceTransparency) private var reduceTransparency

    @ViewBuilder
    func body(content: Content) -> some View {
        if reduceTransparency {
            content
                .background(shape.fill(TraceColor.elevated))
                .overlay(shape.stroke(TraceColor.line, lineWidth: 1))
        } else if #available(macOS 26.0, *) {
            content.glassEffect(interactive ? .regular.interactive() : .regular, in: shape)
        } else {
            content
                .background(.ultraThinMaterial, in: shape)
                .overlay(shape.stroke(TraceColor.line.opacity(0.28), lineWidth: 0.8))
        }
    }
}

private struct TraceGlassPillModifier: ViewModifier {
    let interactive: Bool

    func body(content: Content) -> some View {
        content
            .padding(.horizontal, 10)
            .frame(height: 36)
            .traceFloatingGlass(in: Capsule(), interactive: interactive)
    }
}

enum TraceSymbol {
    static let home = "house"
    static let setup = "slider.horizontal.3"
    static let run = "play.circle"
    static let memory = "books.vertical"
    static let history = "clock.arrow.circlepath"
    static let settings = "gearshape"
    /// Uncertain leftovers waiting for a decision.
    static let decideLater = "bell"
    static let decideLaterFill = "bell.fill"
    static let addFolder = "plus"
    static let protected = "lock.fill"
    static let safe = "checkmark.circle"
    static let review = "questionmark.diamond"
    static let caches = "square.stack.3d.up"
    static let builds = "hammer"
    static let worktrees = "arrow.triangle.branch"
    static let containers = "shippingbox"
    static let models = "cube.transparent"
    static let data = "externaldrive"
    static let trash = "trash"
    static let stop = "stop.circle"
}

struct TraceScreenHeader: View {
    let title: String
    var subtitle: String? = nil
    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            Text(title)
                .font(TraceType.screen)
                .foregroundStyle(TraceColor.textPrimary)
            if let subtitle {
                Text(subtitle)
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityAddTraits(.isHeader)
    }
}

/// High-visibility status strip for dogfood — errors must not hide in scroll chrome.
struct TraceStatusBanner: View {
    enum Kind { case error, working, info }

    let kind: Kind
    let title: String
    let detail: String?
    var primaryTitle: String? = nil
    var primaryAction: (() -> Void)? = nil
    var secondaryTitle: String? = nil
    var secondaryAction: (() -> Void)? = nil
    var tertiaryTitle: String? = nil
    var tertiaryAction: (() -> Void)? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            HStack(alignment: .top, spacing: TraceSpace.md) {
                Image(systemName: icon)
                    .font(.system(size: 16, weight: .semibold))
                    .foregroundStyle(accent)
                VStack(alignment: .leading, spacing: 4) {
                    Text(title)
                        .font(TraceType.bodyMedium)
                        .foregroundStyle(TraceColor.textPrimary)
                    if let detail, !detail.isEmpty {
                        Text(detail)
                            .font(TraceType.path)
                            .foregroundStyle(TraceColor.textPrimary)
                            .textSelection(.enabled)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                Spacer(minLength: 0)
            }
            if primaryTitle != nil || secondaryTitle != nil || tertiaryTitle != nil {
                HStack(spacing: TraceSpace.sm) {
                    if let primaryTitle, let primaryAction {
                        Button(primaryTitle, action: primaryAction)
                            .buttonStyle(.borderedProminent)
                            .tint(kind == .error ? TraceColor.critical : TraceColor.brand)
                    }
                    if let secondaryTitle, let secondaryAction {
                        Button(secondaryTitle, action: secondaryAction)
                            .buttonStyle(.bordered)
                    }
                    if let tertiaryTitle, let tertiaryAction {
                        Button(tertiaryTitle, action: tertiaryAction)
                            .buttonStyle(.bordered)
                    }
                    Spacer(minLength: 0)
                }
            }
        }
        .padding(TraceSpace.md)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(
            RoundedRectangle(cornerRadius: TraceSpace.radius, style: .continuous)
                .fill(fill)
        )
        .overlay(
            RoundedRectangle(cornerRadius: TraceSpace.radius, style: .continuous)
                .stroke(accent.opacity(0.55), lineWidth: 1.5)
        )
        .accessibilityElement(children: .contain)
        .accessibilityLabel("\(title). \(detail ?? "")")
    }

    private var icon: String {
        switch kind {
        case .error: return "exclamationmark.triangle.fill"
        case .working: return "arrow.triangle.2.circlepath"
        case .info: return "info.circle.fill"
        }
    }

    private var accent: Color {
        switch kind {
        case .error: return TraceColor.critical
        case .working: return TraceColor.review
        case .info: return TraceColor.brand
        }
    }

    private var fill: Color {
        switch kind {
        case .error: return TraceColor.critical.opacity(0.14)
        case .working: return TraceColor.review.opacity(0.12)
        case .info: return TraceColor.elevated
        }
    }
}

struct TraceSectionLabel: View {
    let title: String
    var symbol: String? = nil
    var body: some View {
        HStack(spacing: TraceSpace.sm) {
            if let symbol {
                Image(systemName: symbol)
                    .foregroundStyle(TraceColor.brand)
                    .frame(width: 16, height: 16)
            }
            Text(title)
                .font(TraceType.section)
                .foregroundStyle(TraceColor.textPrimary)
        }
        .accessibilityAddTraits(.isHeader)
    }
}

/// Middle-elide long paths; full string remains for accessibility / copy.
struct PathLabel: View {
    let path: String
    var lineLimit: Int = 1
    var body: some View {
        Text(elided)
            .font(TraceType.path)
            .foregroundStyle(TraceColor.textSecondary)
            .lineLimit(lineLimit)
            .truncationMode(.middle)
            .textSelection(.enabled)
            .accessibilityLabel(path)
    }

    private var elided: String {
        guard path.count > 64 else { return path }
        let url = URL(fileURLWithPath: path)
        let tail = url.lastPathComponent
        let parent = url.deletingLastPathComponent().lastPathComponent
        if parent.isEmpty { return "…/\(tail)" }
        return "…/\(parent)/\(tail)"
    }
}

/// 3 pt category leading mark per design.md — recognition, not safety.
struct CategoryLeadingMark: View {
    let category: StorageCategory
    var body: some View {
        HStack(spacing: TraceSpace.sm) {
            RoundedRectangle(cornerRadius: 1.5, style: .continuous)
                .fill(category.accent)
                .frame(width: 3, height: 28)
            Image(systemName: category.symbol)
                .font(.system(size: 14, weight: .medium))
                .foregroundStyle(category.accent)
                .frame(width: 18, height: 18)
        }
        .accessibilityLabel(category.title)
    }
}

struct TraceMark: View {
    var size: CGFloat = 28
    var body: some View {
        Image("TraceMark")
            .resizable()
            .interpolation(.high)
            .frame(width: size, height: size)
            .clipShape(RoundedRectangle(cornerRadius: size * 0.22, style: .continuous))
            .accessibilityLabel("Trace")
    }
}

struct AgentBadge: View {
    let kind: AgentKind
    var compact = false
    var body: some View {
        HStack(spacing: 7) {
            CodingAgentLogoView(agent: kind, size: compact ? 14 : 20, showTooltip: false)
            if !compact {
                VStack(alignment: .leading, spacing: 2) {
                    Text(kind.title)
                        .font(TraceType.bodyMedium)
                        .foregroundStyle(TraceColor.textPrimary)
                    Text(kind.subtitle)
                        .font(TraceType.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                }
            } else {
                Text(kind.title)
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textPrimary)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(kind.title) agent")
    }
}

extension AgentKind {
    var subtitle: String {
        switch self {
        case .cursor: return "ACP adapter · .cursor/rules"
        case .codex: return "app-server adapter · AGENTS.md"
        case .claude: return "CLI adapter · CLAUDE.md"
        case .antigravity: return "Gemini adapter · .agents"
        case .windsurf: return "Cascade adapter · .windsurfrules"
        case .copilot: return "Copilot adapter · .github"
        }
    }
}

struct OriginBadge: View {
    enum Origin: String { case skill = "Skill", app = "App run", user = "You" }
    let origin: Origin
    var body: some View {
        Text(origin.rawValue)
            .font(TraceType.caption)
            .padding(.horizontal, 6)
            .padding(.vertical, 2)
            .background(TraceColor.elevated)
            .foregroundStyle(TraceColor.textSecondary)
            .clipShape(RoundedRectangle(cornerRadius: 4, style: .continuous))
            .accessibilityLabel("Origin \(origin.rawValue)")
    }
}

struct SafetyBadge: View {
    let state: ActionCard.SafetyState
    var body: some View {
        Label(label, systemImage: icon)
            .font(TraceType.caption)
            .foregroundStyle(color)
            .accessibilityLabel(label)
    }
    private var label: String {
        switch state {
        case .verifiedDisposable: return "Verified disposable"
        case .needsReview: return "Needs review"
        case .protected: return "Protected"
        case .shared: return "Shared"
        case .unknown: return "Unknown"
        }
    }
    private var icon: String {
        switch state {
        case .verifiedDisposable: return TraceSymbol.safe
        case .needsReview: return TraceSymbol.review
        case .protected: return TraceSymbol.protected
        case .shared: return "person.2"
        case .unknown: return "questionmark.circle"
        }
    }
    private var color: Color {
        switch state {
        case .verifiedDisposable: return TraceColor.safe
        case .needsReview: return TraceColor.review
        case .protected: return TraceColor.critical
        case .shared: return TraceColor.review
        case .unknown: return TraceColor.textSecondary
        }
    }
}

/// Quiet secondary control; primary stays `.borderedProminent` + brand tint at call site.
struct TraceToolbarButton: View {
    let title: String
    var symbol: String? = nil
    let action: () -> Void
    var body: some View {
        Button(action: action) {
            if let symbol {
                Label(title, systemImage: symbol)
            } else {
                Text(title)
            }
        }
        .buttonStyle(.bordered)
        .controlSize(.regular)
        .frame(minHeight: TraceSpace.hit)
    }
}

/// Fixed-height page toolbar — keeps pickers/labels vertically centered (no floating controls).
struct TracePageBar<Leading: View, Trailing: View>: View {
    var height: CGFloat = 44
    @ViewBuilder var leading: () -> Leading
    @ViewBuilder var trailing: () -> Trailing

    var body: some View {
        HStack(alignment: .center, spacing: TraceSpace.md) {
            leading()
            Spacer(minLength: 0)
            trailing()
        }
        .padding(.horizontal, TraceSpace.windowPad)
        .frame(height: height)
        .frame(maxWidth: .infinity)
        .background(TraceColor.canvas)
    }
}
