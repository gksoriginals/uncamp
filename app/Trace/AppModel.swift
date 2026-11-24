import Foundation
import Combine
import AppKit
import SwiftUI

/// Shared state for the main-window app (ADR-0012: no menu bar companion).
@MainActor
final class AppModel: ObservableObject {
    enum Destination: Hashable {
        case setup
        case home
        case settings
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
        let item: ItemInstruction
        let project: ProjectIndexRow
    }
    @Published var itemMemoryPresentation: ItemMemoryPresentation?
    @Published var itemUpdate: ItemMemoryUpdate?
    private var itemUpdateSubscription: AnyCancellable?
    @Published var destination: Destination = .home
    @Published var discoveredProjects: [DiscoveredProject] = []
    @Published var isScanningForProjects = false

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

    @Published var setupDraft = SetupDraft()
    @Published var activeRunProjectId: String?
    @Published var activeRunLabel: String?
    @Published var lastRunOutcome: String?
    @Published var pendingExpandActivityId: String?
    @Published var showDecisionsPopover = false
    @Published var showSettingsWindow = false
    @Published var configuringProject: DiscoveredProject? = nil

    let store: TraceStore
    let supervisor: SessionSupervisor
    let background: BackgroundReview

    private var cancellables = Set<AnyCancellable>()

    init() {
        let store = TraceStore()
        let supervisor = SessionSupervisor()
        self.store = store
        self.supervisor = supervisor
        self.background = BackgroundReview()
        self.destination = store.hasCompletedSetup ? .home : .setup
        self.setupDraft = SetupDraft.from(store: store)
        background.configure(store: store, supervisor: supervisor)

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
        NotificationCenter.default.addObserver(
            forName: .traceOpenSettings,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor in
                self?.openMain(to: .settings)
            }
        }
    }

    func showItemMemory(_ item: ItemInstruction, project: ProjectIndexRow) {
        itemMemoryPresentation = ItemMemoryPresentation(item: item, project: project)
    }

    func updateItem(_ item: ItemInstruction, project: ProjectIndexRow, action: String?, memory: String?) {
        guard !supervisor.isBusy, itemUpdate?.busy != true else { return }
        background.isPaused = true
        let update = ItemMemoryUpdate(item: item, project: project, store: store,
                                     agent: AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor)
        itemUpdate = update
        itemUpdateSubscription = update.objectWillChange.sink { [weak self] _ in self?.objectWillChange.send() }
        Task {
            await update.run(action: action, memory: memory)
            background.isPaused = false
        }
    }

    func cancelItemUpdate() async {
        await itemUpdate?.cancel()
        background.isPaused = false
    }

    func openMain(to dest: Destination) {
        if dest == .settings {
            destination = .home
            withAnimation(.spring(response: 0.32, dampingFraction: 0.82)) {
                showSettingsWindow = true
            }
        } else {
            destination = dest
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
            // `async` does not move synchronous Process work off this MainActor method.
            // Keep project discovery from blocking card interaction while tracectl runs.
            let client = TraceCLIClient()
            let data = try await Task.detached(priority: .utility) {
                try client.scanProjects().data
            }.value
            let object = try JSONSerialization.jsonObject(with: data) as? [String: Any] ?? [:]
            let candidates = try JSONDecoder().decode([DiscoveryRow].self,
                                                       from: JSONSerialization.data(withJSONObject: object["discoveries"] ?? []))
                .map { DiscoveredProject(id: $0.id, path: $0.path, displayName: $0.name, stack: "Repository", detectedAgents: []) }
            let projects = try JSONDecoder().decode([ProjectIndexRow].self,
                                                    from: JSONSerialization.data(withJSONObject: object["projects"] ?? []))
            let uniqueProjects = store.uniqueProjects(projects)
            if store.projects != uniqueProjects {
                store.projects = uniqueProjects
            }
            withAnimation(.easeInOut) { discoveredProjects = candidates }
        } catch {
            store.loadError = "Could not scan projects: \(error.localizedDescription)"
        }
    }

    /// Configures a discovered project directly in-place: writes rules, creates trace memory, and seeds the index.
    /// Everything else (storage discovery, item instructions, hygienic setup) happens during the first run of the coding agent.
    func configureDiscoveredProject(_ project: DiscoveredProject, agents: [AgentKind]? = nil) async {
        if let idx = discoveredProjects.firstIndex(where: { $0.id == project.id }) {
            discoveredProjects[idx].isConfiguring = true
        }

        // 1. Determine specific coding agents chosen or detected for this project
        let defaultAgent = AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor
        let projectAgents: [AgentKind]
        if let agents, !agents.isEmpty {
            projectAgents = agents
        } else if !project.detectedAgents.isEmpty {
            projectAgents = project.detectedAgents
        } else {
            projectAgents = [defaultAgent]
        }

        do {
            _ = try TraceCLIClient().updateDiscovery("restore", path: project.path)
            var roots = store.settings.selectedRoots
            if !roots.contains(project.path) { roots.append(project.path) }
            _ = try TraceCLIClient().appPreference("project_roots", value: roots)
            let hosts = projectAgents.map(\.cliHost)
            _ = try TraceCLIClient().configureProject(project.path, hosts: hosts, mode: "local", projectOnly: true)
        } catch {
            store.loadError = "Could not configure project: \(error.localizedDescription)"
            return
        }

        // 5. Refresh store so the newly created project appears immediately as an active project card
        await store.refreshAutomatically()

        // 6. In-place transition out of discoveredProjects and dismiss modal
        withAnimation(.spring) {
            discoveredProjects.removeAll { $0.id == project.id }
            if configuringProject?.id == project.id {
                configuringProject = nil
            }
        }
    }

    /// Hide an item from Home and stop skills from acting on it (`.trace/suppressed-items.json`).
    func suppressItem(_ item: ItemInstruction, project: ProjectIndexRow) {
        let root = store.projectRoot(for: project)
        do {
            var args = ["prefs", "suppress-item", "--project", root, "--item-id", item.id,
                        "--location", item.path, "--kind", item.categoryId, "--name", item.name, "--json"]
            for path in item.memberPaths { args += ["--member-path", path] }
            if item.isKindScoped { args.append("--kind-scoped") }
            if item.isLegacy, let id = item.event.what?.id { args += ["--what-id", id] }
            _ = try TraceCLIClient().runJSON(args)
            store.refresh(reloadSettings: false)
        } catch {
            store.loadError = "Could not ignore item: \(error.localizedDescription)"
        }
    }

    /// Restore a previously ignored item so it can reappear and skills may act again.
    func unsuppressItem(location: String, whatID: String? = nil, project: ProjectIndexRow) {
        let root = store.projectRoot(for: project)
        do {
            var args = ["prefs", "unsuppress", "--project", root, "--json"]
            args += whatID.map { ["--what-id", $0] } ?? ["--location", location]
            _ = try TraceCLIClient().runJSON(args)
            store.refresh(reloadSettings: false)
        } catch {
            store.loadError = "Could not restore item: \(error.localizedDescription)"
        }
    }

    func keepWorkloadKind(_ kind: String, project: ProjectIndexRow) {
        let root = store.projectRoot(for: project)
        do {
            _ = try TraceCLIClient().runJSON([
                "prefs", "keep-workload", "--project", root, "--kind", kind, "--json",
            ])
        } catch {
            store.loadError = "Could not save the keep preference: \(error.localizedDescription)"
        }
    }

    func suppressedItems(for project: ProjectIndexRow) -> [SuppressedItems.Entry] {
        do {
            let response = try TraceCLIClient().runJSON([
                "prefs", "get", "--project", store.projectRoot(for: project), "--json",
            ])
            let prefs = try JSONDecoder().decode(ProjectPrefsResponse.self, from: response.data)
            return prefs.preferences.suppressed_items
        } catch {
            store.loadError = "Could not read ignored items: \(error.localizedDescription)"
            return []
        }
    }

    /// Flip record_only|default on a configured project. Default may install standard tracked rules.
    func setProjectMode(_ mode: ProjectMode, for project: ProjectIndexRow) {
        do {
            _ = try TraceCLIClient().runJSON([
                "prefs", "set-mode", "--project", store.projectRoot(for: project),
                "--mode", mode.rawValue, "--json",
            ])
        } catch {
            store.loadError = "Could not save project mode: \(error.localizedDescription)"
            return
        }
        if mode == .standard {
            do {
                _ = try TraceCLIClient().configureProject(store.projectRoot(for: project),
                                                         hosts: project.detectedAgents.map(\.cliHost),
                                                         mode: "standard", projectOnly: true)
                _ = try TraceCLIClient().runJSON(["prefs", "set-mode", "--project", store.projectRoot(for: project),
                                                  "--mode", mode.rawValue, "--json"])
            } catch {
                store.loadError = "Could not install standard project rules: \(error.localizedDescription)"
            }
        }
        store.refresh(reloadSettings: false)
    }

    /// Unconfigures a project: unwires rules/hooks from the repository, removes from project index, and refreshes.
    func unconfigureProject(_ project: ProjectIndexRow) async {
        let root = store.projectRoot(for: project)
        do {
            _ = try TraceCLIClient().runJSON(["uninstall", "--project", root, "--json"], timeout: 120)
            var roots = store.settings.selectedRoots
            roots.removeAll { $0 == root }
            _ = try TraceCLIClient().appPreference("project_roots", value: roots)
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
    func dismissDiscoveredProject(_ project: DiscoveredProject) {
        do {
            _ = try TraceCLIClient().updateDiscovery("dismiss", path: project.path)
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
            if let configuring = configuringProject,
               URL(fileURLWithPath: configuring.path).standardizedFileURL.path.compare(normalized, options: [.caseInsensitive, .literal]) == .orderedSame {
                configuringProject = nil
            }
        }
    }

    func restoreDiscovery(path: String) {
        do {
            _ = try TraceCLIClient().updateDiscovery("restore", path: path)
            Task { await scanForProjects() }
        } catch {
            store.loadError = "Could not restore discovery: \(error.localizedDescription)"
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
                    do {
                        _ = try TraceCLIClient().configureProject(url.path,
                            hosts: self.store.settings.enabledAgents.compactMap(AgentKind.init(rawValue:)).map(\.cliHost),
                            mode: "local", projectOnly: true)
                        var roots = self.store.settings.selectedRoots
                        if !roots.contains(url.path) { roots.append(url.path) }
                        _ = try TraceCLIClient().appPreference("project_roots", value: roots)
                        self.store.settings.selectedRoots = roots
                    } catch {
                        self.store.loadError = "Could not add project root: \(error.localizedDescription)"
                    }
                }
            }
        }
    }

    func setProjectOptOut(_ path: String, optedOut: Bool) {
        var values = store.settings.optedOutProjects
        values.removeAll { URL(fileURLWithPath: $0).standardizedFileURL.path == URL(fileURLWithPath: path).standardizedFileURL.path }
        if optedOut { values.append(path) }
        do {
            _ = try TraceCLIClient().appPreference("opted_out_projects", value: values)
            store.settings.optedOutProjects = values
        } catch { store.loadError = error.localizedDescription }
    }

    func removeProjectRoot(_ path: String) {
        do {
            _ = try TraceCLIClient().updateDiscovery("untrack", path: path)
            store.settings.selectedRoots.removeAll { $0 == path }
            store.refresh(reloadSettings: false)
        } catch { store.loadError = "Could not remove project root: \(error.localizedDescription)" }
    }

    func finishSetup() async {
        do {
            try applySetupDraft()
            let enabled = setupDraft.enabledAgents.map(\.cliHost)
            if enabled.isEmpty {
                _ = try TraceCLIClient().runJSON(["init", "--host", "auto", "--json"], timeout: 120)
            } else {
                for agent in setupDraft.enabledAgents {
                    let skills = setupDraft.skillsByAgent[agent]?.skillDirectoryNames ?? []
                    var install = ["init", "--host", agent.cliHost, "--json"]
                    install += ["--skills", skills.joined(separator: ",")]
                    _ = try TraceCLIClient().runJSON(install, timeout: 120)
                }
            }
            let projectsToWire = setupDraft.projectPaths.filter { !setupDraft.optedOutProjects.contains($0) }
            for project in projectsToWire {
                _ = try TraceCLIClient().configureProject(project, hosts: enabled, mode: "local", projectOnly: true)
            }
        } catch {
            setupDraft.lastMessage = error.localizedDescription
            return
        }
        store.markSetupComplete()
        destination = .home

        // S4: Launch initial discovery scan on Home
        await scanForProjects()
    }

    func applySetupDraft() throws {
        store.skillsOptIn = setupDraft.skillsOptIn
        store.settings.preferredAgent = setupDraft.preferredAgent.rawValue
        store.settings.selectedRoots = setupDraft.projectPaths
        store.settings.neverTouch = setupDraft.neverTouch
        store.settings.backgroundReviewEnabled = setupDraft.backgroundReview
        store.settings.optedOutProjects = setupDraft.optedOutProjects
        store.settings.enabledAgents = setupDraft.enabledAgents.map(\.rawValue).sorted()
        _ = try TraceCLIClient().appPreference("project_roots", value: setupDraft.projectPaths)
        _ = try TraceCLIClient().appPreference("opted_out_projects", value: setupDraft.optedOutProjects)
        _ = try TraceCLIClient().appPreference("preferred_agent", value: setupDraft.preferredAgent.rawValue)
        _ = try TraceCLIClient().appPreference("enabled_agents", value: setupDraft.enabledAgents.map(\.cliHost).sorted())
        _ = try TraceCLIClient().appPreference("skills_by_agent", value: setupDraft.skillsByAgent.mapValues(\.skillDirectoryNames))
        _ = try TraceCLIClient().appPreference("never_touch", value: setupDraft.neverTouch)
        _ = try TraceCLIClient().appPreference("background_review_enabled", value: setupDraft.backgroundReview)
        background.restart()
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

struct SetupDraft {
    var step = 0
    var skillsByAgent: [AgentKind: AgentSkillsOptIn] = [
        .cursor: AgentSkillsOptIn(),
        .codex: AgentSkillsOptIn(),
    ]
    /// Agents the user has added (detected or kept). Unavailable adapters stay out until Add agent finds them.
    var enabledAgents: Set<AgentKind> = []
    var preferredAgent: AgentKind = .cursor
    var cursorStatus: AgentAuthStatus = .unknown
    var codexStatus: AgentAuthStatus = .unknown
    var cursorVersion: String?
    var codexVersion: String?
    var projectPaths: [String] = []
    var suggestedPaths: [String] = []
    var neverTouch: [String] = []
    var backgroundReview = false
    var optedOutProjects: [String] = []
    var lastMessage = ""

    var skillsOptIn: SkillsOptIn {
        SkillsOptIn(agents: Dictionary(uniqueKeysWithValues: skillsByAgent.map { ($0.key.rawValue, $0.value) }))
    }

    func status(for kind: AgentKind) -> AgentAuthStatus {
        switch kind {
        case .cursor: return cursorStatus
        case .codex: return codexStatus
        case .claude: return AgentPath.isAvailable("claude") ? .ready : .unsupported
        case .antigravity: return AgentPath.isAvailable("agy") ? .ready : .unsupported
        case .windsurf: return AgentPath.isAvailable("windsurf") ? .ready : .unsupported
        case .copilot: return AgentPath.isAvailable("gh") ? .ready : .unsupported
        }
    }

    func version(for kind: AgentKind) -> String? {
        switch kind {
        case .cursor: return cursorVersion
        case .codex: return codexVersion
        default: return nil
        }
    }

    mutating func applyProbe(cursor: (String?, AgentAuthStatus), codex: (String?, AgentAuthStatus)) {
        cursorVersion = cursor.0
        cursorStatus = cursor.1
        codexVersion = codex.0
        codexStatus = codex.1
        for kind in AgentKind.allCases {
            if status(for: kind) != .unsupported {
                enabledAgents.insert(kind)
            }
        }
        if !enabledAgents.contains(preferredAgent), let first = enabledAgents.sorted(by: { $0.rawValue < $1.rawValue }).first {
            preferredAgent = first
        }
    }

    @MainActor
    static func from(store: TraceStore) -> SetupDraft {
        var d = SetupDraft()
        d.skillsByAgent[.cursor] = store.skillsOptIn[.cursor]
        d.skillsByAgent[.codex] = store.skillsOptIn[.codex]
        let saved = store.settings.enabledAgents.compactMap(AgentKind.init(rawValue:))
        d.enabledAgents = Set(saved.isEmpty ? AgentKind.allCases : saved)
        d.preferredAgent = AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor
        d.projectPaths = store.settings.selectedRoots
        d.neverTouch = store.settings.neverTouch
        d.backgroundReview = store.settings.backgroundReviewEnabled
        d.optedOutProjects = store.settings.optedOutProjects
        return d
    }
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
    var cliHost: String {
        switch self {
        case .windsurf: return "devin"
        default: return rawValue
        }
    }
}
