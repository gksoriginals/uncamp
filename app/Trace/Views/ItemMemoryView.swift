import SwiftUI

struct ItemMemoryView: View {
    @ObservedObject var model: AppModel
    let item: ResourceGuidance
    let project: ProjectIndexRow
    @State private var text: String
    @State private var base: ResourceGuidance
    @Environment(\.dismiss) private var dismiss

    init(model: AppModel, item: ResourceGuidance, project: ProjectIndexRow) {
        self.model = model
        self.item = item
        self.project = project
        _text = State(initialValue: Self.encode(item.recommendations))
        _base = State(initialValue: item)
    }

    private var update: ItemMemoryUpdate? {
        model.itemUpdate?.item.id == item.id && model.itemUpdate?.project.id == project.id ? model.itemUpdate : nil
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                VStack(alignment: .leading, spacing: 4) {
                    Text(item.name).font(TraceType.section)
                    Text(project.displayName).font(TraceType.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                }
                Spacer()
                Button("Done") { dismiss() }.keyboardShortcut(.cancelAction)
            }
            TextEditor(text: $text).font(TraceType.body)
                .scrollContentBackground(.hidden).padding(10)
                .scrollIndicators(.never)
                .background(TraceColor.elevated, in: RoundedRectangle(cornerRadius: 8))
                .accessibilityLabel("Detailed item memory")
                .disabled(update?.busy == true)
            if let error = update?.error {
                Text(error).font(TraceType.meta).foregroundStyle(TraceColor.review).textSelection(.enabled)
            }
            HStack {
                if update?.busy == true {
                    ProgressView().controlSize(.small)
                    Text("Updating memory…").font(TraceType.caption)
                    Button("Stop") { Task { await model.cancelItemUpdate() } }
                } else if update?.saved == true {
                    Label("Memory saved", systemImage: "checkmark.circle").font(TraceType.caption)
                }
                Spacer()
                if let update {
                    Text("Usage: \(update.usage.display)").font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
                }
                Button("Save") {
                    guard let recommendations = Self.decode(text) else { return }
                    model.updateItem(base, project: project, recommendations: recommendations)
                }
                    .disabled(model.itemUpdate?.busy == true || Self.decode(text) == nil
                              || text == Self.encode(base.recommendations))
            }
        }
        .padding(24).frame(minWidth: 580, idealWidth: 700, minHeight: 520)
        .background(TraceColor.canvas)
        .onChange(of: update?.saved) { _, saved in
            if saved == true { loadSavedMemory() }
        }
        .onChange(of: model.store.itemsByProject[project.id]?.first(where: { $0.id == item.id })?.event.id) { _, _ in
            if update?.saved == true { loadSavedMemory() }
        }
    }
    private func loadSavedMemory() {
        guard let latest = model.store.itemsByProject[project.id]?.first(where: { $0.id == item.id }) else { return }
        base = latest
        text = Self.encode(latest.recommendations)
    }

    private static func encode(_ recommendations: [MemoryEvent.SituationRecommendation]) -> String {
        let encoder = JSONEncoder(); encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        guard let data = try? encoder.encode(recommendations) else { return "[]" }
        return String(data: data, encoding: .utf8) ?? "[]"
    }

    private static func decode(_ text: String) -> [MemoryEvent.SituationRecommendation]? {
        guard let data = text.data(using: .utf8) else { return nil }
        return try? JSONDecoder().decode([MemoryEvent.SituationRecommendation].self, from: data)
    }

}
