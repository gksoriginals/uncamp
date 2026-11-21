import SwiftUI

struct ResourceInsightsView: View {
    @ObservedObject var store: TraceStore

    private let columns = [GridItem(.flexible(), alignment: .top), GridItem(.flexible(), alignment: .top)]

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.xl) {
            TraceScreenHeader(
                title: "Resource insights"
            )

            outcomesSection
            resourceTypesSection
            measurementsSection
        }
        .tracePageColumn()
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var outcomesSection: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            sectionHeading("Outcomes")
            LazyVGrid(columns: columns, spacing: TraceSpace.sm) {
                outcomeCard(
                    title: "Retirements",
                    value: "\(store.resourceInsights.retiredCount)",
                    symbol: "archivebox"
                )
                outcomeCard(
                    title: "Workloads stopped",
                    value: "\(store.resourceInsights.stoppedCount)",
                    symbol: "stop.circle"
                )
                outcomeCard(
                    title: "Setup changes",
                    value: "\(store.resourceInsights.setupChangesCount)",
                    symbol: "slider.horizontal.3"
                )
                outcomeCard(
                    title: "Storage moved to Trash",
                    value: store.activity.reclaimedStorageLabel,
                    detail: "Free space not measured",
                    symbol: "externaldrive"
                )
            }
        }
    }

    private var resourceTypesSection: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            sectionHeading("By resource type")
            if store.resourceInsights.completedActionsByKind.isEmpty {
                Text("No completed resource actions recorded yet.")
                    .font(TraceType.body)
                    .foregroundStyle(TraceColor.textSecondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(TraceSpace.lg)
                    .traceCard(elevated: true)
            } else {
                LazyVGrid(columns: columns, spacing: TraceSpace.sm) {
                    ForEach(store.resourceInsights.completedActionsByKind) { count in
                        HStack(spacing: TraceSpace.md) {
                            Image(systemName: CategoryRegistry.category(id: count.kind, projectRoot: "/").symbol)
                                .font(.system(size: 16, weight: .medium))
                                .foregroundStyle(TraceColor.brand)
                                .frame(width: 24)
                            VStack(alignment: .leading, spacing: 4) {
                                Text(count.title)
                                    .font(TraceType.bodyMedium)
                                    .foregroundStyle(TraceColor.textPrimary)
                                Text(count.detail)
                                    .font(TraceType.meta)
                                    .foregroundStyle(TraceColor.textSecondary)
                            }
                            Spacer(minLength: 0)
                            Text("\(count.total)")
                                .font(TraceType.section.monospacedDigit())
                                .foregroundStyle(TraceColor.textPrimary)
                        }
                        .padding(TraceSpace.md)
                        .frame(maxWidth: .infinity, minHeight: 64, alignment: .leading)
                        .traceCard(elevated: true)
                        .accessibilityElement(children: .combine)
                    }
                }
            }
        }
    }

    private var measurementsSection: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            sectionHeading("System readings", detail: "Task-scoped · recorded")
            LazyVGrid(columns: columns, spacing: TraceSpace.sm) {
                ForEach(ResourceDimension.allCases) { dimension in
                    measurementCard(dimension)
                }
            }
        }
    }

    private func sectionHeading(_ title: String, detail: String? = nil) -> some View {
        VStack(alignment: .leading, spacing: TraceSpace.xs) {
            Text(title)
                .font(TraceType.section)
                .foregroundStyle(TraceColor.textPrimary)
            if let detail {
                Text(detail)
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
            }
        }
        .accessibilityElement(children: .combine)
    }

    private func outcomeCard(title: String, value: String, detail: String? = nil, symbol: String) -> some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            Label(title, systemImage: symbol)
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)
            Text(value)
                .font(TraceType.screen.monospacedDigit())
                .foregroundStyle(TraceColor.textPrimary)
                .lineLimit(1)
                .minimumScaleFactor(0.75)
            if let detail {
                Text(detail)
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
            }
        }
        .frame(maxWidth: .infinity, minHeight: 88, alignment: .leading)
        .padding(TraceSpace.md)
        .traceCard(elevated: true)
        .accessibilityElement(children: .combine)
    }

    private func measurementCard(_ dimension: ResourceDimension) -> some View {
        let reading = store.resourceInsights.latestByDimension[dimension]
        return VStack(alignment: .leading, spacing: TraceSpace.sm) {
            Label(dimension.title, systemImage: dimension.symbol)
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)
            Text(reading?.formattedValue ?? "Not recorded")
                .font(TraceType.section.monospacedDigit())
                .foregroundStyle(TraceColor.textPrimary)
                .lineLimit(1)
                .minimumScaleFactor(0.75)
            if let reading {
                Text("\(reading.projectName) · \(reading.observedLabel)")
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
                    .lineLimit(1)
                    .truncationMode(.tail)
                Text("\(reading.source) · \(reading.scope)")
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
                    .lineLimit(1)
                    .truncationMode(.tail)
            } else {
                Text("Not recorded")
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
            }
        }
        .frame(maxWidth: .infinity, minHeight: 92, alignment: .leading)
        .padding(TraceSpace.md)
        .traceCard(elevated: true)
        .accessibilityElement(children: .combine)
    }
}
