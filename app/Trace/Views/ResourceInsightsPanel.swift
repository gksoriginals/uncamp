import SwiftUI

struct ResourceInsightsPanel: View {
    @ObservedObject var store: TraceStore
    @Binding var isPresented: Bool

    private var trackedProjectsLabel: String {
        "Across \(store.projects.count) tracked project\(store.projects.count == 1 ? "" : "s")"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 10) {
                VStack(alignment: .leading, spacing: 3) {
                    Text("Resource insights")
                        .font(TraceType.section)
                        .foregroundStyle(TraceColor.textPrimary)
                    Text("\(trackedProjectsLabel) · recorded readings, not live")
                        .font(TraceType.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                }
                Spacer(minLength: 0)
                Button {
                    withAnimation(.spring(response: 0.28, dampingFraction: 0.86)) {
                        isPresented = false
                    }
                } label: {
                    Image(systemName: "xmark")
                        .font(.system(size: 11, weight: .semibold))
                        .foregroundStyle(TraceColor.textSecondary)
                        .frame(width: 24, height: 24)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Close resource insights")
            }

            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 8) {
                metric(
                    title: "Storage reclaimed",
                    value: store.activity.reclaimedStorageLabel,
                    detail: "Across tracked projects",
                    symbol: "externaldrive"
                )
                ForEach(ResourceDimension.allCases) { dimension in
                    let reading = store.resourceInsights.latestByDimension[dimension]
                    metric(
                        title: dimension.title,
                        value: reading?.formattedValue ?? "Not recorded",
                        detail: reading.map {
                            [
                                $0.name,
                                $0.qualifier.map { "Qualifier: \($0)" },
                                $0.projectName,
                                $0.scope,
                                $0.observedLabel,
                                $0.source,
                            ].compactMap { $0 }.joined(separator: " · ")
                        } ?? "No task reading recorded yet",
                        symbol: dimension.symbol
                    )
                }
            }
        }
        .padding(16)
        .frame(width: 356, height: 344, alignment: .topLeading)
        .background(TraceGlassCard(radius: 16))
        .accessibilityElement(children: .contain)
    }

    private func metric(title: String, value: String, detail: String, symbol: String) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Label(title, systemImage: symbol)
                .font(TraceType.meta)
                .foregroundStyle(TraceColor.textSecondary)
                .lineLimit(1)
            Text(value)
                .font(TraceType.section.monospacedDigit())
                .foregroundStyle(TraceColor.textPrimary)
                .lineLimit(1)
                .minimumScaleFactor(0.8)
            Text(detail)
                .font(TraceType.meta)
                .foregroundStyle(TraceColor.textSecondary)
                .lineLimit(1)
                .help(detail)
        }
        .frame(maxWidth: .infinity, minHeight: 64, alignment: .leading)
        .padding(.horizontal, 9)
        .padding(.vertical, 6)
        .background(TraceColor.elevated.opacity(0.78), in: RoundedRectangle(cornerRadius: 9, style: .continuous))
        .accessibilityElement(children: .combine)
    }
}
