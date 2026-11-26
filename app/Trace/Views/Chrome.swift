import SwiftUI

/// The app's navigation shell. Native split-view selection maps directly to existing app state.
struct AppChrome<Content: View>: View {
    @ObservedObject var model: AppModel
    let content: Content
    @State private var unconfiguringProject: ProjectIndexRow?
    @State private var isEditingProjects = false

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

                Section {
                    ForEach(model.store.projects) { project in
                        ProjectSidebarRow(project: project, showRemove: isEditingProjects) {
                            unconfiguringProject = project
                        }
                    }
                } header: {
                    HStack(spacing: TraceSpace.xs) {
                        Text("Projects")
                        Spacer(minLength: 0)
                        if !model.store.projects.isEmpty {
                            Button {
                                withAnimation(.easeInOut(duration: 0.15)) {
                                    isEditingProjects.toggle()
                                }
                            } label: {
                                Image(systemName: "minus")
                                    .font(.system(size: 11, weight: .semibold))
                                    .foregroundStyle(isEditingProjects ? TraceColor.textPrimary : TraceColor.textSecondary)
                                    .frame(width: 18, height: 18)
                                    .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .accessibilityLabel(isEditingProjects ? "Done removing projects" : "Remove projects")
                        }
                        Button {
                            isEditingProjects = false
                            model.addNewProjectFromSidebar()
                        } label: {
                            Image(systemName: "plus")
                                .font(.system(size: 11, weight: .semibold))
                                .foregroundStyle(TraceColor.textSecondary)
                                .frame(width: 18, height: 18)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Add project")
                    }
                    .padding(.trailing, TraceSpace.sm)
                }
            }
            .listStyle(.sidebar)
            .scrollContentBackground(.hidden)
            .background(TraceColor.sidebar.ignoresSafeArea())
            .tint(TraceColor.textSecondary)
            .listItemTint(TraceColor.textSecondary)
            .navigationTitle("Trace")
            .navigationSplitViewColumnWidth(min: 165, ideal: 190, max: 245)
        } detail: {
            content
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .navigationSplitViewStyle(.balanced)
        .tint(TraceColor.textPrimary)
        .background(TraceColor.canvas)
        .toolbarBackground(TraceColor.canvas, for: .windowToolbar)
        .onChange(of: model.store.projects.map(\.id)) { _, ids in
            if let selected = model.selectedProjectID, !ids.contains(selected) {
                model.selectedProjectID = nil
            }
            if ids.isEmpty {
                isEditingProjects = false
            }
        }
        .confirmationDialog(
            "Unconfigure \(unconfiguringProject?.displayName ?? "project") from Trace?",
            isPresented: Binding(
                get: { unconfiguringProject != nil },
                set: { if !$0 { unconfiguringProject = nil } }
            ),
            titleVisibility: .visible
        ) {
            Button("Remove", role: .destructive) {
                if let project = unconfiguringProject {
                    unconfiguringProject = nil
                    Task { await model.unconfigureProject(project) }
                }
            }
            Button("Cancel", role: .cancel) { unconfiguringProject = nil }
        }
    }
}

private struct ProjectSidebarRow: View {
    let project: ProjectIndexRow
    let showRemove: Bool
    let onRemove: () -> Void

    var body: some View {
        HStack(spacing: TraceSpace.xs) {
            Label {
                Text(project.displayName).lineLimit(1)
            } icon: {
                Image(systemName: "folder")
            }
            Spacer(minLength: 0)
            if showRemove {
                Button(action: onRemove) {
                    Image(systemName: "minus")
                        .font(.system(size: 11, weight: .semibold))
                        .foregroundStyle(TraceColor.textSecondary)
                        .frame(width: 18, height: 18)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Remove \(project.displayName)")
            }
        }
        .contentShape(Rectangle())
        .tag(AppModel.SidebarSelection.project(project.id))
    }
}

extension ToolbarContent {
    @ToolbarContentBuilder
    func hideSharedToolbarBackground() -> some ToolbarContent {
        if #available(macOS 26.0, *) {
            self.sharedBackgroundVisibility(.hidden)
        } else {
            self
        }
    }
}
