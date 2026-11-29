import Foundation
import Combine
import AppKit
import SwiftUI

/// Shared state for the main-window app (ADR-0012: no menu bar companion).
@MainActor
final class AppModel: ObservableObject {
    enum Destination: Hashable {
        case home
        case settings
    }

    enum SidebarSelection: Hashable {
        case insights
        case project(String)
    }

    /// Deep Run scope. "All permitted" is every indexed Trace project under selected roots — never whole-disk.
    enum RunScope: Hashable {
        case project(ProjectIndexRow)
        case allPermitted

        var title: String {
            switch self {
            case .project(let p): return p.displayName
            case .allPermitted: return "All permitted projects"
            }
        }
    }

    struct ItemMemoryPresentation: Identifiable {
        let id = UUID()
        let item: ResourceGuidance
        let project: ProjectIndexRow
    }
    @Published var itemMemoryPresentation: ItemMemoryPresentation?
    @Published var itemUpdate: ItemMemoryUpdate?
    private var itemUpdateSubscription: AnyCancellable?
    @Published var destination: Destination = .home
    @Published var selectedProjectID: String?
    @Published var discoveredProjects: [DiscoveredProject] = []
    @Published private(set) var dismissedDiscoveries: [String] = []
    @Published private(set) var suppressedItemsByProject: [String: [SuppressedItems.Entry]] = [:]
    @Published var isScanningForProjects = false
    private var loadingSuppressedProjects = Set<String>()

    var appearanceMode: AppearanceMode {
        get { AppearanceMode(rawValue: store.settings.appearance) ?? .system }
        set {
            store.settings.appearance = newValue.rawValue
            var appOnly = store.database.loadSettings()
            appOnly.appearance = newValue.rawValue
            try? store.database.saveSettings(appOnly)
            objectWillChange.send()
        }
    }

    @Published var isInstallingTracectl = false
    @Published var tracectlStatusMessage: String?
    @Published var activeRunProjectId: String?
    @Published var activeRunLabel: String?
    @Published var lastRunOutcome: String?
    @Published var pendingExpandActivityId: String?
    @Published var showDecisionsPopover = false

    let store: TraceStore
    let supervisor: SessionSupervisor

    private var cancellables = Set<AnyCancellable>()

    init() {
        let store = TraceStore()
        let supervisor = SessionSupervisor()
        self.store = store
        self.supervisor = supervisor
        self.destination = .home

        store.objectWillChange.sink { [weak self] _ in
            self?.objectWillChange.send()
        }.store(in: &cancellables)
        supervisor.objectWillChange.sink { [weak self] _ in
            self?.objectWillChange.send()
        }.store(in: &cancellables)

        NotificationCenter.default.addObserver(
            forName: .traceOpenHome,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor in
                self?.openMain(to: .home)
            }
        }
    }

    func showItemMemory(_ item: ResourceGuidance, project: ProjectIndexRow) {
        itemMemoryPresentation = ItemMemoryPresentation(item: item, project: project)
    }

    func updateItem(_ item: ResourceGuidance, project: ProjectIndexRow, recommendations: [MemoryEvent.SituationRecommendation]) {
        guard !supervisor.isBusy, itemUpdate?.busy != true else { return }
        let update = ItemMemoryUpdate(item: item, project: project, store: store,
                                     agent: AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor)
        itemUpdate = update
        itemUpdateSubscription = update.objectWillChange.sink { [weak self] _ in self?.objectWillChange.send() }
        Task {
            await update.run(recommendations: recommendations)
        }
    }

    func cancelItemUpdate() async {
        await itemUpdate?.cancel()
    }

    func openMain(to dest: Destination) {
        if dest == .settings {
            destination = .home
            NotificationCenter.default.post(name: .traceOpenSettings, object: nil)
        } else {
            destination = dest
            if dest == .home {
                selectedProjectID = nil
            }
        }
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
        for window in NSApp.windows {
            window.makeKeyAndOrderFront(nil)
        }
    }

    /// Scans for unconfigured repositories with heavy storage footprints.
    func scanForProjects() async {
        guard !isScanningForProjects else { return }
        isScanningForProjects = true
        defer { isScanningForProjects = false }
        do {
            let response = try await TraceCLIClient().scanProjects()
            let object = response.object
            let candidates = try JSONDecoder().decode([DiscoveryRow].self,
                                                       from: JSONSerialization.data(withJSONObject: object["discoveries"] ?? []))
                .map { DiscoveredProject(id: $0.id, path: $0.path, displayName: $0.name, stack: "Repository", detectedAgents: []) }
            let projects = try JSONDecoder().decode([ProjectIndexRow].self,
                                                    from: JSONSerialization.data(withJSONObject: object["projects"] ?? []))
            let uniqueProjects = store.uniqueProjects(projects)
            if store.projects != uniqueProjects {
                store.projects = uniqueProjects
            }
            let dismissed = (object["dismissed"] as? [String] ?? []).sorted()
            if dismissedDiscoveries != dismissed { dismissedDiscoveries = dismissed }
            withAnimation(.easeInOut) { discoveredProjects = candidates }
        } catch {
            store.loadError = "Could not scan projects: \(error.localizedDescription)"
        }
    }

    /// Configures a discovered project directly in-place: writes rules, creates trace memory, and seeds the index.
    /// Everything else (storage discovery, item instructions, hygienic setup) happens during the first run of the coding agent.
    func configureDiscoveredProject(_ project: DiscoveredProject, agents: [AgentKind]? = nil) async -> Bool {
        defer {
            if let index = discoveredProjects.firstIndex(where: { $0.id == project.id }) {
                discoveredProjects[index].isConfiguring = false
            }
        }
        if let idx = discoveredProjects.firstIndex(where: { $0.id == project.id }) {
            discoveredProjects[idx].isConfiguring = true
        }

        // 1. Determine specific coding agents chosen or detected for this project
        let projectAgents: [AgentKind]
        if let agents, !agents.isEmpty {
            projectAgents = agents
        } else {
            projectAgents = await detectedTraceAgents()
        }
        guard !projectAgents.isEmpty else {
            store.loadError = "Install Codex, Cursor, or Claude Code to add a Trace project."
            return false
        }

        do {
            await installTracectl()
            guard tracectlStatusMessage == "Installed" else {
                throw NSError(domain: "TraceInstall", code: 1,
                              userInfo: [NSLocalizedDescriptionKey: tracectlStatusMessage ?? "Could not install Trace for the selected coding agent."])
            }
            _ = try await TraceCLIClient().updateDiscovery("restore", path: project.path)
            var roots = store.settings.selectedRoots
            if !roots.contains(project.path) { roots.append(project.path) }
            _ = try await TraceCLIClient().appPreference("project_roots", value: roots)
            let hosts = projectAgents.map(\.cliHost)
            _ = try await TraceCLIClient().configureProject(project.path, hosts: hosts, mode: "local", projectOnly: true)
        } catch {
            store.loadError = "Could not configure project: \(error.localizedDescription)"
            return false
        }

        // 5. Refresh store so the newly created project appears immediately as an active project card
        await store.refreshAutomatically()

        let normalizedPath = URL(fileURLWithPath: project.path).standardizedFileURL.path
        if let matched = store.projects.first(where: {
            ($0.roots ?? []).contains { URL(fileURLWithPath: $0).standardizedFileURL.path == normalizedPath }
        }) {
            selectedProjectID = matched.id
        }

        // 6. In-place transition out of discoveredProjects and dismiss modal
        withAnimation(.spring) {
            discoveredProjects.removeAll { $0.id == project.id }
        }
        return true
    }

    /// Hide an item from Home and stop skills from acting on it (`.trace/suppressed-items.json`).
    func suppressItem(_ item: ResourceGuidance, project: ProjectIndexRow) async {
        let root = store.projectRoot(for: project)
        do {
            let args = ["prefs", "suppress-item", "--project", root, "--item-id", item.id,
                        "--location", item.location, "--name", item.name, "--json"]
            _ = try await TraceCLIClient().runJSON(args)
            await store.refresh(reloadSettings: false)
            await loadSuppressedItems(for: project, force: true)
        } catch {
            store.loadError = "Could not ignore item: \(error.localizedDescription)"
        }
    }

    /// Restore a previously ignored item so it can reappear and skills may act again.
    func unsuppressItem(location: String, whatID: String? = nil, project: ProjectIndexRow) async {
        let root = store.projectRoot(for: project)
        do {
            var args = ["prefs", "unsuppress", "--project", root, "--json"]
            args += whatID.map { ["--what-id", $0] } ?? ["--location", location]
            _ = try await TraceCLIClient().runJSON(args)
            await store.refresh(reloadSettings: false)
            await loadSuppressedItems(for: project, force: true)
        } catch {
            store.loadError = "Could not restore item: \(error.localizedDescription)"
        }
    }

    func keepWorkloadKind(_ kind: String, project: ProjectIndexRow) async {
        let root = store.projectRoot(for: project)
        do {
            _ = try await TraceCLIClient().runJSON([
                "prefs", "keep-workload", "--project", root, "--kind", kind, "--json",
            ])
        } catch {
            store.loadError = "Could not save the keep preference: \(error.localizedDescription)"
        }
    }

    func suppressedItems(for project: ProjectIndexRow) -> [SuppressedItems.Entry] {
        suppressedItemsByProject[suppressionKey(for: project)] ?? []
    }

    func loadSuppressedItems(for project: ProjectIndexRow, force: Bool = false) async {
        let key = suppressionKey(for: project)
        guard !loadingSuppressedProjects.contains(key), force || suppressedItemsByProject[key] == nil else { return }
        loadingSuppressedProjects.insert(key)
        defer { loadingSuppressedProjects.remove(key) }
        do {
            let response = try await TraceCLIClient().runJSON([
                "prefs", "get", "--project", store.projectRoot(for: project), "--json",
            ])
            let prefs = try JSONDecoder().decode(ProjectPrefsResponse.self, from: response.data)
            suppressedItemsByProject[key] = prefs.preferences.suppressed_items
        } catch {
            store.loadError = "Could not read ignored items: \(error.localizedDescription)"
        }
    }

    private func suppressionKey(for project: ProjectIndexRow) -> String {
        URL(fileURLWithPath: store.projectRoot(for: project)).standardizedFileURL.path
    }

    /// Flip record_only|default on a configured project. Default may install standard tracked rules.
    func setProjectMode(_ mode: ProjectMode, for project: ProjectIndexRow) async {
        do {
            _ = try await TraceCLIClient().runJSON([
                "prefs", "set-mode", "--project", store.projectRoot(for: project),
                "--mode", mode.rawValue, "--json",
            ])
        } catch {
            store.loadError = "Could not save project mode: \(error.localizedDescription)"
            return
        }
        if mode == .standard {
            do {
                _ = try await TraceCLIClient().configureProject(store.projectRoot(for: project),
                                                         hosts: project.detectedAgents.map(\.cliHost),
                                                         mode: "standard", projectOnly: true)
                _ = try await TraceCLIClient().runJSON(["prefs", "set-mode", "--project", store.projectRoot(for: project),
                                                        "--mode", mode.rawValue, "--json"])
            } catch {
                store.loadError = "Could not install standard project rules: \(error.localizedDescription)"
            }
        }
        await store.refresh(reloadSettings: false)
    }

    /// Unconfigures a project: unwires rules/hooks from the repository, removes from project index, and refreshes.
    func unconfigureProject(_ project: ProjectIndexRow) async {
        let root = store.projectRoot(for: project)
        do {
            _ = try await TraceCLIClient().runJSON(["uninstall", "--project", root, "--json"], timeout: 120)
            var roots = store.settings.selectedRoots
            roots.removeAll { $0 == root }
            _ = try await TraceCLIClient().appPreference("project_roots", value: roots)
        } catch {
            store.loadError = "Could not unconfigure project: \(error.localizedDescription)"
            return
        }

        // 3. Refresh and trigger a fast discovery scan so it can show up as discovered again if needed
        await store.refreshAutomatically()
        await scanForProjects()
    }

    /// Hide an unconfigured discovery card permanently until the user clears opt-out in Settings
    /// or configures the project. Writes `settings.optedOutProjects` immediately.
    func dismissDiscoveredProject(_ project: DiscoveredProject) async {
        do {
            _ = try await TraceCLIClient().updateDiscovery("dismiss", path: project.path)
        } catch {
            store.loadError = "Could not dismiss discovery: \(error.localizedDescription)"
            return
        }
        let normalized = URL(fileURLWithPath: project.path).standardizedFileURL.path
        withAnimation(.spring) {
            discoveredProjects.removeAll {
                URL(fileURLWithPath: $0.path).standardizedFileURL.path.compare(normalized, options: [.caseInsensitive, .literal]) == .orderedSame
                    || $0.id == project.id
            }
        }
        dismissedDiscoveries = Array(Set(dismissedDiscoveries + [project.path])).sorted()
    }

    func restoreDiscovery(path: String) async {
        do {
            _ = try await TraceCLIClient().updateDiscovery("restore", path: path)
            dismissedDiscoveries.removeAll { $0 == path }
            await scanForProjects()
        } catch {
            store.loadError = "Could not restore discovery: \(error.localizedDescription)"
        }
    }

    var isTracectlInstalled: Bool {
        TraceCLIClient.executablePath() != nil
    }

    func installTracectl() async {
        guard !isInstallingTracectl else { return }
        isInstallingTracectl = true
        defer { isInstallingTracectl = false }
        tracectlStatusMessage = nil
        let agents = await detectedTraceAgents()
        guard !agents.isEmpty else {
            tracectlStatusMessage = "No supported coding agent found. Install Codex, Cursor, or Claude Code, then try again."
            return
        }

        if let repoCLI = findLocalTracectlSource() {
            await runTracectlInstaller(at: repoCLI)
            return
        }

        if let installed = TraceCLIClient.executablePath() {
            do {
                for agent in agents {
                    let skills = ["trace"]
                    _ = try await TraceCLIClient(pathOverride: installed).runJSON(
                        ["init", "--host", agent.cliHost, "--skills", skills.joined(separator: ","), "--json"],
                        timeout: 120
                    )
                }
                tracectlStatusMessage = "Installed"
                await store.refreshAutomatically()
            } catch {
                tracectlStatusMessage = error.localizedDescription
            }
            return
        }

        tracectlStatusMessage = "Trace's bundled installer could not be found. Reinstall Trace.app."
    }

    private func findLocalTracectlSource() -> String? {
        if let bundled = Bundle.main.resourceURL?.appendingPathComponent("TraceInstaller/cli/tracectl").path,
           FileManager.default.fileExists(atPath: bundled) {
            return bundled
        }
        var candidates: [String] = store.settings.selectedRoots
        let home = NSHomeDirectory()
        candidates.append("\(home)/projects/trace")
        candidates.append("\(home)/Developer/trace")
        var current = Bundle.main.bundleURL
        for _ in 0..<6 {
            current = current.deletingLastPathComponent()
            candidates.append(current.path)
        }
        for root in candidates {
            let cli = URL(fileURLWithPath: root).appendingPathComponent("cli/tracectl").path
            if FileManager.default.fileExists(atPath: cli) {
                return cli
            }
        }
        return nil
    }

    private func runTracectlInstaller(at scriptPath: String) async {
        let agents = await detectedTraceAgents()
        let plans = agents.map { ($0, ["trace"]) }
        do {
            try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
                DispatchQueue.global(qos: .userInitiated).async {
                    do {
                        for (agent, skills) in plans {
                            let process = Process()
                            process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
                            process.arguments = ["python3", scriptPath, "init", "--host", agent.cliHost,
                                                 "--skills", skills.joined(separator: ","), "--json"]
                            let errPipe = Pipe()
                            process.standardOutput = FileHandle.nullDevice
                            process.standardError = errPipe
                            try process.run()
                            process.waitUntilExit()
                            guard process.terminationStatus == 0 else {
                                let msg = String(data: errPipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? "Install failed"
                                continuation.resume(throwing: NSError(domain: "TraceCLI", code: Int(process.terminationStatus), userInfo: [NSLocalizedDescriptionKey: msg]))
                                return
                            }
                        }
                        continuation.resume()
                    } catch {
                        continuation.resume(throwing: error)
                    }
                }
            }
            tracectlStatusMessage = "Installed"
            await store.refreshAutomatically()
        } catch {
            tracectlStatusMessage = error.localizedDescription
        }
    }

    /// Pick a folder, install Trace for detected hosts, and configure the project in one step.
    func addNewProjectFromSidebar() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = false
        panel.prompt = "Add Project"
        panel.message = "Choose a project folder. Trace will install its agent skill and connect this project."
        panel.begin { [weak self] response in
            guard response == .OK, let url = panel.url, let self else { return }
            Task { @MainActor in
                let normalized = url.standardizedFileURL.path
                let existing = self.store.projects.first {
                    ($0.roots ?? []).contains { URL(fileURLWithPath: $0).standardizedFileURL.path == normalized }
                }
                let project = DiscoveredProject(id: normalized, path: normalized,
                    displayName: existing?.displayName ?? url.lastPathComponent,
                    stack: "Repository", detectedAgents: existing?.detectedAgents ?? [])
                _ = await self.configureDiscoveredProject(project)
            }
        }
    }

    /// Add project folders after setup (Settings). Seeds the index immediately.
    func addProjectFolders() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        panel.prompt = "Add"
        panel.message = "Choose project folders for Trace to manage."
        panel.begin { [weak self] response in
            guard response == .OK, let self else { return }
            Task { @MainActor in
                for url in panel.urls {
                    let path = url.standardizedFileURL.path
                    let project = DiscoveredProject(id: path, path: path,
                        displayName: url.lastPathComponent, stack: "Repository", detectedAgents: [])
                    _ = await self.configureDiscoveredProject(project)
                }
            }
        }
    }

    func setProjectOptOut(_ path: String, optedOut: Bool) async {
        var values = store.settings.optedOutProjects
        values.removeAll { URL(fileURLWithPath: $0).standardizedFileURL.path == URL(fileURLWithPath: path).standardizedFileURL.path }
        if optedOut { values.append(path) }
        do {
            _ = try await TraceCLIClient().appPreference("opted_out_projects", value: values)
            store.settings.optedOutProjects = values
        } catch { store.loadError = error.localizedDescription }
    }

    func removeProjectRoot(_ path: String) async {
        do {
            _ = try await TraceCLIClient().updateDiscovery("untrack", path: path)
            store.settings.selectedRoots.removeAll { $0 == path }
            await store.refresh(reloadSettings: false)
        } catch { store.loadError = "Could not remove project root: \(error.localizedDescription)" }
    }

    private func detectedTraceAgents() async -> [AgentKind] {
        if !store.settings.enabledAgents.isEmpty {
            let saved = store.settings.enabledAgents.compactMap { AgentKind(rawValue: $0) }
                .filter(AgentKind.traceMCPHosts.contains)
            if !saved.isEmpty { return saved.sorted { $0.rawValue < $1.rawValue } }
        }
        guard let response = try? await TraceCLIClient().runJSON(["status", "--json"]),
              let hosts = response.object["hosts"] as? [String: [String: Any]] else { return [] }
        return AgentKind.traceMCPHosts.filter { hosts[$0.cliHost]?["detected"] as? Bool == true }
            .sorted { $0.rawValue < $1.rawValue }
    }
}

private struct ProjectPrefsResponse: Decodable {
    let contract: String
    let contract_version: String
    let preferences: Preferences

    struct Preferences: Decodable {
        let suppressed_items: [SuppressedItems.Entry]
    }
}

private struct DiscoveryRow: Decodable {
    let id: String
    let name: String
    let path: String
}

struct DiscoveredProject: Identifiable, Hashable {
    let id: String
    let path: String
    let displayName: String
    let stack: String
    let detectedAgents: [AgentKind]
    var isConfiguring: Bool = false
}

enum StorageCategory: String, CaseIterable, Identifiable {
    case caches, builds, worktrees, containers, models, data
    var id: String { rawValue }
    var title: String {
        switch self {
        case .caches: return "Caches"
        case .builds: return "Builds & environments"
        case .worktrees: return "Worktrees"
        case .containers: return "Containers"
        case .models: return "Models"
        case .data: return "Project data"
        }
    }
    var symbol: String {
        switch self {
        case .caches: return TraceSymbol.caches
        case .builds: return TraceSymbol.builds
        case .worktrees: return TraceSymbol.worktrees
        case .containers: return TraceSymbol.containers
        case .models: return TraceSymbol.models
        case .data: return TraceSymbol.data
        }
    }
    var accent: Color {
        switch self {
        case .caches: return TraceColor.caches
        case .builds: return TraceColor.builds
        case .worktrees: return TraceColor.worktrees
        case .containers: return TraceColor.containers
        case .models: return TraceColor.models
        case .data: return TraceColor.textSecondary
        }
    }
}

extension Notification.Name {
    static let traceOpenHome = Notification.Name("trace.openHome")
    static let traceOpenSettings = Notification.Name("trace.openSettings")
    static let traceStopAgent = Notification.Name("trace.stopAgent")
}

extension AgentKind {
    static let traceMCPHosts: Set<AgentKind> = [.codex, .cursor, .claude]

    var cliHost: String {
        switch self {
        case .windsurf: return "devin"
        default: return rawValue
        }
    }
}
