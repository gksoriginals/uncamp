import SwiftUI

/// The app's navigation shell. Native split-view selection maps directly to existing app state.
struct AppChrome<Content: View>: View {
    @ObservedObject var model: AppModel
    let content: Content

    private var selection: Binding<AppModel.SidebarSelection?> {
        Binding(
            get: {
                if let projectID = model.selectedProjectID { return .project(projectID) }
                return .insights
            },
            set: { value in
                switch value {
                case .insights:
                    model.selectedProjectID = nil
                case .project(let id):
                    model.selectedProjectID = id
                case nil:
                    break
                }
            }
        )
    }

    var body: some View {
        NavigationSplitView {
            List(selection: selection) {
                Section {
                    NavigationLink(value: AppModel.SidebarSelection.insights) {
                        Label("Insights", systemImage: "chart.xyaxis.line")
                    }
                }

                if !model.store.projects.isEmpty {
                    Section("Projects") {
                        ForEach(model.store.projects) { project in
                            ProjectSidebarRow(project: project)
                        }
                    }
                }
            }
            .listStyle(.sidebar)
            .scrollContentBackground(.hidden)
            .background(TraceColor.sidebar.ignoresSafeArea())
            .tint(TraceColor.brand)
            .listItemTint(TraceColor.brand)
            .navigationTitle("Trace")
            .navigationSplitViewColumnWidth(min: 165, ideal: 190, max: 245)
        } detail: {
            content
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .toolbar {
                    ToolbarItem(placement: .automatic) {
                        if model.store.refreshIndicator.isRefreshing || model.isScanningForProjects {
                            ProgressView()
                                .controlSize(.small)
                                .accessibilityLabel("Refreshing Trace data")
                        }
                    }
                }
        }
        .navigationSplitViewStyle(.balanced)
        .tint(TraceColor.brand)
        .background(TraceColor.canvas)
        .onChange(of: model.store.projects.map(\.id)) { _, ids in
            if let selected = model.selectedProjectID, !ids.contains(selected) {
                model.selectedProjectID = nil
            }
        }
    }
}

private struct ProjectSidebarRow: View {
    let project: ProjectIndexRow

    var body: some View {
        NavigationLink(value: AppModel.SidebarSelection.project(project.id)) {
            Label {
                Text(project.displayName).lineLimit(1)
            } icon: {
                Image(systemName: "folder")
            }
        }
        .help(project.roots?.first ?? project.id)
    }
}
