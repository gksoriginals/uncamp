import SwiftUI
import AppKit

/// A native scrollable table with true per-row heights, preserving aligned columns
/// while one outcome's full explanation is open. No nested SwiftUI disclosures.
struct ActivityAccordionTable: NSViewRepresentable {
    let items: [TraceActivity]
    let projectNames: [String: String]
    @Binding var selection: String?

    func makeCoordinator() -> Coordinator { Coordinator(parent: self) }

    func makeNSView(context: Context) -> NSScrollView {
        let table = NSTableView()
        table.style = .inset
        table.autoresizingMask = [.width]
        table.rowSizeStyle = .custom
        table.rowHeight = 48
        table.usesAlternatingRowBackgroundColors = true
        table.backgroundColor = NSColor(TraceColor.surface)
        table.gridStyleMask = .solidHorizontalGridLineMask
        table.gridColor = NSColor(TraceColor.line).withAlphaComponent(0.15)
        table.columnAutoresizingStyle = .firstColumnOnlyAutoresizingStyle
        table.allowsMultipleSelection = false
        table.allowsEmptySelection = true
        for (id, title, width) in [("outcome", "Outcome", 360.0), ("project", "Project", 110.0),
                                   ("date", "Date", 80.0), ("size", "Recorded size", 110.0)] {
            let column = NSTableColumn(identifier: NSUserInterfaceItemIdentifier(id))
            column.title = title
            column.width = width
            column.minWidth = id == "outcome" ? 200 : width
            column.resizingMask = id == "outcome" ? [.autoresizingMask, .userResizingMask] : []
            table.addTableColumn(column)
        }
        table.delegate = context.coordinator
        table.dataSource = context.coordinator
        table.target = context.coordinator
        table.action = #selector(Coordinator.clicked(_:))
        table.setAccessibilityLabel("Activity outcomes")
        let scroll = NSScrollView()
        scroll.hasVerticalScroller = true
        scroll.autohidesScrollers = true
        scroll.drawsBackground = false
        scroll.documentView = table
        context.coordinator.table = table
        return scroll
    }

    func updateNSView(_ scroll: NSScrollView, context: Context) {
        let coordinator = context.coordinator
        let changed = coordinator.parent.items != items || coordinator.parent.projectNames != projectNames
        coordinator.parent = self
        guard let table = coordinator.table else { return }
        if changed {
            if !items.contains(where: { $0.id == coordinator.expandedID }) { coordinator.expandedID = nil }
            table.reloadData()
        }
    }

    final class Coordinator: NSObject, NSTableViewDataSource, NSTableViewDelegate {
        var parent: ActivityAccordionTable
        weak var table: NSTableView?
        var expandedID: String?

        init(parent: ActivityAccordionTable) { self.parent = parent }

        func numberOfRows(in tableView: NSTableView) -> Int { parent.items.count }

        @objc func clicked(_ sender: NSTableView) {
            expand(row: sender.clickedRow)
        }

        @objc func disclosureClicked(_ sender: NSButton) { expand(row: sender.tag) }

        private func expand(row: Int) {
            guard parent.items.indices.contains(row), let table else { return }
            let item = parent.items[row]
            let previous = expandedID.flatMap { id in parent.items.firstIndex(where: { $0.id == id }) }
            expandedID = expandedID == item.id ? nil : item.id
            parent.selection = item.id
            table.selectRowIndexes(IndexSet(integer: row), byExtendingSelection: false)
            var rows = IndexSet(integer: row)
            if let previous { rows.insert(previous) }
            table.noteHeightOfRows(withIndexesChanged: rows)
            table.reloadData(forRowIndexes: rows, columnIndexes: IndexSet(integer: 0))
        }

        func tableViewSelectionDidChange(_ notification: Notification) {
            guard let table, parent.items.indices.contains(table.selectedRow) else { return }
            parent.selection = parent.items[table.selectedRow].id
        }

        func tableViewColumnDidResize(_ notification: Notification) {
            guard let table, let index = parent.items.firstIndex(where: { $0.id == expandedID }) else { return }
            table.noteHeightOfRows(withIndexesChanged: IndexSet(integer: index))
        }

        func tableView(_ tableView: NSTableView, rowViewForRow row: Int) -> NSTableRowView? {
            DoomTableRow(alternate: row % 2 == 1)
        }

        func tableView(_ tableView: NSTableView, heightOfRow row: Int) -> CGFloat {
            guard parent.items.indices.contains(row), parent.items[row].id == expandedID else { return 48 }
            let width = max(80, (tableView.tableColumns.first?.width ?? 360) - 40)
            let height = (parent.items[row].detail as NSString).boundingRect(
                with: CGSize(width: width, height: .greatestFiniteMagnitude),
                options: [.usesLineFragmentOrigin, .usesFontLeading],
                attributes: [.font: NSFont.systemFont(ofSize: 12)]).height
            return max(48, ceil(height) + 36)
        }

        func tableView(_ tableView: NSTableView, viewFor tableColumn: NSTableColumn?, row: Int) -> NSView? {
            guard parent.items.indices.contains(row), let column = tableColumn?.identifier.rawValue else { return nil }
            let item = parent.items[row]
            let expanded = item.id == expandedID
            if column == "outcome" {
                let cell = NSTableCellView()
                let disclosure = NSButton(image: NSImage(systemSymbolName: expanded ? "chevron.down" : "chevron.right",
                                                       accessibilityDescription: nil)!, target: self,
                                          action: #selector(disclosureClicked(_:)))
                disclosure.isBordered = false
                disclosure.tag = row
                disclosure.setAccessibilityLabel("\(expanded ? "Collapse" : "Expand") \(item.title)")
                let title = NSTextField(labelWithString: item.title)
                title.font = .systemFont(ofSize: 13, weight: .medium)
                title.textColor = NSColor(TraceColor.textPrimary)
                title.lineBreakMode = .byTruncatingTail
                let detail = NSTextField(wrappingLabelWithString: item.detail)
                detail.font = .systemFont(ofSize: 12)
                detail.textColor = NSColor(TraceColor.textSecondary)
                detail.maximumNumberOfLines = expanded ? 0 : 1
                detail.lineBreakMode = expanded ? .byWordWrapping : .byTruncatingTail
                detail.cell?.wraps = expanded
                detail.cell?.usesSingleLineMode = !expanded
                for view in [disclosure, title, detail] {
                    view.translatesAutoresizingMaskIntoConstraints = false
                    cell.addSubview(view)
                }
                NSLayoutConstraint.activate([
                    disclosure.leadingAnchor.constraint(equalTo: cell.leadingAnchor, constant: 2),
                    disclosure.topAnchor.constraint(equalTo: cell.topAnchor, constant: 8),
                    disclosure.widthAnchor.constraint(equalToConstant: 14),
                    disclosure.heightAnchor.constraint(equalToConstant: 16),
                    title.leadingAnchor.constraint(equalTo: disclosure.trailingAnchor, constant: 8),
                    title.trailingAnchor.constraint(equalTo: cell.trailingAnchor, constant: -4),
                    title.topAnchor.constraint(equalTo: cell.topAnchor, constant: 6),
                    detail.leadingAnchor.constraint(equalTo: title.leadingAnchor),
                    detail.trailingAnchor.constraint(equalTo: title.trailingAnchor),
                    detail.topAnchor.constraint(equalTo: title.bottomAnchor, constant: 3)
                ])
                return cell
            }
            let value: String
            switch column {
            case "project": value = item.projectId.flatMap { parent.projectNames[$0] ?? $0 } ?? "—"
            case "date": value = ActivitySummary.date(item.at)?.formatted(.dateTime.day().month()) ?? "—"
            case "size": value = item.bytes.flatMap { $0 >= 0 ? ByteCountFormatter.string(fromByteCount: Int64($0), countStyle: .file) : nil } ?? "—"
            default: value = ""
            }
            let cell = NSTableCellView()
            let label = NSTextField(labelWithString: value)
            label.font = .systemFont(ofSize: 12)
            label.textColor = NSColor(TraceColor.textSecondary)
            label.lineBreakMode = .byTruncatingTail
            label.translatesAutoresizingMaskIntoConstraints = false
            cell.addSubview(label)
            NSLayoutConstraint.activate([
                label.leadingAnchor.constraint(equalTo: cell.leadingAnchor, constant: 2),
                label.trailingAnchor.constraint(lessThanOrEqualTo: cell.trailingAnchor, constant: -2),
                label.topAnchor.constraint(equalTo: cell.topAnchor, constant: 16)
            ])
            return cell
        }
    }
}

private final class DoomTableRow: NSTableRowView {
    private let alternate: Bool

    init(alternate: Bool) {
        self.alternate = alternate
        super.init(frame: .zero)
    }

    required init?(coder: NSCoder) { return nil }

    override func drawBackground(in dirtyRect: NSRect) {
        NSColor(alternate ? TraceColor.elevated : TraceColor.surface).setFill()
        dirtyRect.fill()
    }

    override func drawSelection(in dirtyRect: NSRect) {
        NSColor(TraceColor.brand).withAlphaComponent(isEmphasized ? 0.2 : 0.12).setFill()
        NSBezierPath(roundedRect: bounds.insetBy(dx: 0, dy: 1), xRadius: 5, yRadius: 5).fill()
    }
}
