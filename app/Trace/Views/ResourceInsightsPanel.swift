import Charts
import SwiftUI

struct ResourceInsightsView: View {
    @ObservedObject var store: TraceStore

    private let columns = [GridItem(.flexible(), alignment: .top), GridItem(.flexible(), alignment: .top)]

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.xl) {
            TraceScreenHeader(title: "Project impact")
            overview
            if projectGroups.isEmpty {
                emptyMessage("No task-scoped resource readings recorded")
            } else {
                ForEach(projectGroups) { project in
                    projectSection(project)
                }
            }
        }
        .tracePageColumn()
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var overview: some View {
        HStack(spacing: TraceSpace.xl) {
            metric(title: "Projects measured", value: "\(Set(store.resourceInsights.readings.map(\.projectId)).count)")
            metric(title: "Task readings", value: "\(store.resourceInsights.readings.count)")
            VStack(alignment: .leading, spacing: TraceSpace.xs) {
                Text("Storage moved to Trash")
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textSecondary)
                Text(store.activity.reclaimedStorageLabel)
                    .font(TraceType.section.monospacedDigit())
                    .foregroundStyle(TraceColor.textPrimary)
                Text("Free-space change not measured")
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
            }
            Spacer(minLength: 0)
        }
        .accessibilityElement(children: .contain)
    }

    private func metric(title: String, value: String) -> some View {
        VStack(alignment: .leading, spacing: TraceSpace.xs) {
            Text(title).font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
            Text(value).font(TraceType.outcome).foregroundStyle(TraceColor.textPrimary)
        }
        .accessibilityElement(children: .combine)
    }

    private var projectGroups: [ResourceProjectReadings] {
        let byProjectAndAttribution = Dictionary(grouping: store.resourceInsights.readings) {
            "\($0.projectId)|\($0.attribution.rawValue)"
        }
        return byProjectAndAttribution.map { groupKey, readings in
            let byMeasure = Dictionary(grouping: readings, by: \.comparisonKey)
            let measures = byMeasure.map { key, values in
                ResourceMeasureSeries(key: key, readings: values.sorted { $0.observedAt < $1.observedAt })
            }.sorted {
                let lhs = $0.readings.last?.observedAt ?? .distantPast
                let rhs = $1.readings.last?.observedAt ?? .distantPast
                return lhs == rhs ? $0.key.localizedCaseInsensitiveCompare($1.key) == .orderedAscending : lhs > rhs
            }
            return ResourceProjectReadings(
                id: groupKey,
                name: readings.first?.projectName ?? "Project",
                attribution: readings.first?.attribution ?? .unknown,
                readings: readings.sorted { $0.observedAt > $1.observedAt },
                measures: measures
            )
        }.sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
    }

    private func projectSection(_ project: ResourceProjectReadings) -> some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            HStack(alignment: .firstTextBaseline) {
                Text(project.name)
                    .font(TraceType.section)
                    .foregroundStyle(TraceColor.textPrimary)
                Text(project.attribution.label)
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
                Spacer()
                Text("\(project.readings.count) readings")
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
            }
            Text(project.measurementCaption)
                .font(TraceType.meta)
                .foregroundStyle(TraceColor.textSecondary)
            LazyVGrid(columns: columns, alignment: .leading, spacing: TraceSpace.md) {
                ForEach(project.measures) { series in
                    measureChart(series)
                }
            }
        }
    }

    private func measureChart(_ series: ResourceMeasureSeries) -> some View {
        let readings = series.readings
        let latest = readings.last
        return VStack(alignment: .leading, spacing: TraceSpace.sm) {
            HStack(alignment: .firstTextBaseline) {
                Text(latest?.name ?? "Resource reading")
                    .font(TraceType.bodyMedium)
                    .foregroundStyle(TraceColor.textPrimary)
                    .lineLimit(1)
                Spacer(minLength: TraceSpace.sm)
                if let latest {
                    Text(latest.formattedValue)
                        .font(TraceType.section.monospacedDigit())
                        .foregroundStyle(TraceColor.textPrimary)
                }
            }
            Chart(readings) { reading in
                PointMark(
                    x: .value("Observed", reading.observedAt),
                    y: .value(reading.unit, reading.value)
                )
                .foregroundStyle(reading.dimension == .battery ? TraceColor.review : TraceColor.brand)
                .symbolSize(72)
                .accessibilityLabel(reading.accessibilitySummary)
            }
            .chartXAxis {
                AxisMarks(values: .automatic(desiredCount: min(3, max(1, readings.count)))) { _ in
                    AxisGridLine().foregroundStyle(TraceColor.line)
                    AxisValueLabel(format: .dateTime.month(.abbreviated).day())
                        .foregroundStyle(TraceColor.textSecondary)
                }
            }
            .chartYAxis {
                AxisMarks(position: .leading, values: .automatic(desiredCount: 3)) { value in
                    AxisGridLine().foregroundStyle(TraceColor.line)
                    AxisValueLabel {
                        if let number = value.as(Double.self) {
                            Text(number.formatted(.number.precision(.fractionLength(0...1))))
                        }
                    }
                    .foregroundStyle(TraceColor.textSecondary)
                }
            }
            .chartYScale(domain: yDomain(for: readings))
            .frame(height: 116)
            .accessibilityLabel(chartAccessibilityLabel(for: readings))

            ForEach(readings) { reading in
                HStack(alignment: .firstTextBaseline, spacing: TraceSpace.xs) {
                    Circle()
                        .fill(reading.dimension == .battery ? TraceColor.review : TraceColor.brand)
                        .frame(width: 6, height: 6)
                    Text("\(reading.formattedValue) · \(reading.observedLabel)")
                        .font(TraceType.meta)
                        .foregroundStyle(TraceColor.textSecondary)
                        .lineLimit(1)
                    Spacer(minLength: 0)
                    Text(reading.qualifier ?? "")
                        .font(TraceType.meta)
                        .foregroundStyle(TraceColor.textSecondary)
                        .lineLimit(1)
                }
                DisclosureGroup("Source and task scope") {
                    Text("\(reading.source) · \(reading.scope)")
                        .font(TraceType.meta)
                        .foregroundStyle(TraceColor.textSecondary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.top, TraceSpace.xs)
                }
                .font(TraceType.meta)
                .tint(TraceColor.textSecondary)
            }
        }
        .padding(TraceSpace.md)
        .traceCard(elevated: true)
    }

    private func yDomain(for readings: [ResourceInsightReading]) -> ClosedRange<Double> {
        let values = readings.map(\.value)
        guard let low = values.min(), let high = values.max() else { return 0...1 }
        if low == high {
            let padding = max(abs(low) * 0.12, 1)
            return (low - padding)...(high + padding)
        }
        let padding = max((high - low) * 0.18, abs(high) * 0.025)
        return (low - padding)...(high + padding)
    }

    private func chartAccessibilityLabel(for readings: [ResourceInsightReading]) -> String {
        let dimension = readings.first?.dimension.title ?? "Resource"
        let name = readings.first?.name ?? dimension
        return "Recorded \(dimension) readings for \(name). \(readings.map(\.accessibilitySummary).joined(separator: ". "))"
    }

    private func emptyMessage(_ text: String) -> some View {
        Text(text)
            .font(TraceType.meta)
            .foregroundStyle(TraceColor.textSecondary)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.vertical, TraceSpace.sm)
    }
}

private struct ResourceProjectReadings: Identifiable {
    let id: String
    let name: String
    let attribution: ResourceAttribution
    let readings: [ResourceInsightReading]
    let measures: [ResourceMeasureSeries]

    var measurementCaption: String {
        let present = Set(readings.map(\.dimension))
        let recorded = ResourceDimension.allCases.filter { present.contains($0) }.map(\.title)
        let missing = ResourceDimension.allCases.filter { !present.contains($0) }.map(\.title)
        let recordedText = "Recorded: \(recorded.joined(separator: " / "))"
        return missing.isEmpty ? recordedText : "\(recordedText) · No \(missing.joined(separator: " / ")) readings"
    }
}

private struct ResourceMeasureSeries: Identifiable {
    let key: String
    let readings: [ResourceInsightReading]
    var id: String { key }
}

private extension ResourceInsightReading {
    var comparisonKey: String { "\(dimension.rawValue)|\(name)|\(unit)" }

    var accessibilitySummary: String {
        let qualifierText = qualifier.map { ", \($0)" } ?? ""
        return "\(name): \(formattedValue)\(qualifierText), \(projectName), \(observedLabel), source \(source), task scope \(scope)"
    }
}
