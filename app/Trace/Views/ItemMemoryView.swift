import SwiftUI

struct ItemMemoryView: View {
    @ObservedObject var model: AppModel
    let item: ItemInstruction
    let project: ProjectIndexRow
    @State private var text: String
    @State private var base: ItemInstruction
    @Environment(\.dismiss) private var dismiss

    init(model: AppModel, item: ItemInstruction, project: ProjectIndexRow) {
        self.model = model
        self.item = item
        self.project = project
        _text = State(initialValue: item.event.why ?? "")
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
                    Text("Latest memory · \(project.displayName)").font(TraceType.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                }
                Spacer()
                Button("Done") { dismiss() }.keyboardShortcut(.cancelAction)
            }
            TextEditor(text: $text).font(TraceType.body)
                .scrollContentBackground(.hidden).padding(10)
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
                Button("Save") { model.updateItem(base, project: project, action: nil, memory: text) }
                    .disabled(model.itemUpdate?.busy == true || text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                              || text == (base.event.why ?? ""))
            }
            Text("Saving uses your selected coding agent to reconcile the instruction and its short action. Reading this memory is local.")
                .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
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
        text = latest.event.why ?? ""
    }

}
