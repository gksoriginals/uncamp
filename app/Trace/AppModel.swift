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
            try? store.database.saveSettings(store.settings)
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
    let conductor: RunConductor
    let background: BackgroundReview

    private var cancellables = Set<AnyCancellable>()

    init() {
        let store = TraceStore()
        let supervisor = SessionSupervisor()
        self.store = store
        self.supervisor = supervisor
        self.conductor = RunConductor()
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
        conductor.objectWillChange.sink { [weak self] _ in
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
        let latest = ItemInstruction.current(
            events: store.events(for: project.id),
            projectRoot: store.projectRoot(for: project)
        ).first { $0.id == item.id } ?? item
        itemMemoryPresentation = ItemMemoryPresentation(item: latest, project: project)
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

        await store.refreshAutomatically()

        let existingRoots = Set(store.projects.map { store.projectRoot(for: $0) })
        // Dismissed discoveries persist in settings.optedOutProjects (not an in-memory set).
        let optedOut = Set(store.settings.optedOutProjects.map(ProjectDiscovery.canonicalPath))
        let defaultAgent = AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor

        let candidates = await ProjectDiscovery.shared.discoverProjects(
            selectedRoots: store.settings.selectedRoots,
            existingProjectRoots: existingRoots,
            optedOut: optedOut,
            defaultAgent: defaultAgent
        )

        withAnimation(.easeInOut) {
            self.discoveredProjects = candidates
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

        // 2. Add to selected roots and index; clear any prior dismiss/opt-out for this path
        store.setOptedOut(project.path, optedOut: false)
        store.addSelectedRoot(project.path)

        // 3. Ensure project trace files exist (defaults to default mode when missing)
        store.ensureProjectTraceFiles(at: project.path)

        // 4. Local wire by default: hooks + .trace only (no tracked AGENTS.md / CLAUDE.md).
        try? SkillInstaller.installForProject(at: project.path, agents: projectAgents, installMode: "local")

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
            for key in SuppressedItems.keys(for: item) {
                var args = ["prefs", "suppress", "--project", root, "--location", key.location, "--json"]
                if let whatID = key.what_id { args += ["--what-id", whatID] }
                if let name = key.name { args += ["--name", name] }
                _ = try TraceCLIClient().runJSON(args)
            }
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
        let previous = project.projectMode
        do {
            _ = try TraceCLIClient().runJSON([
                "prefs", "set-mode", "--project", store.projectRoot(for: project),
                "--mode", mode.rawValue, "--json",
            ])
        } catch {
            store.loadError = "Could not save project mode: \(error.localizedDescription)"
            return
        }
        store.setProjectMode(mode, for: project)
        if mode == .standard && previous != .standard {
            try? SkillInstaller.installForProject(
                at: store.projectRoot(for: project),
                agents: project.detectedAgents,
                installMode: "standard"
            )
            // Install must not leave mode stranded: re-assert after host wiring.
            store.setProjectMode(.standard, for: project)
        }
        store.refresh(reloadSettings: false)
    }

    /// Unconfigures a project: unwires rules/hooks from the repository, removes from project index, and refreshes.
    func unconfigureProject(_ project: ProjectIndexRow) async {
        let root = store.projectRoot(for: project)

        // 1. Unwire rules and hooks from the project directory
        try? SkillInstaller.unwireProject(at: root)

        // 2. Remove project from store index and settings
        store.removeProject(project)

        // 3. Refresh and trigger a fast discovery scan so it can show up as discovered again if needed
        await store.refreshAutomatically()
        await scanForProjects()
    }

    /// Hide an unconfigured discovery card permanently until the user clears opt-out in Settings
    /// or configures the project. Writes `settings.optedOutProjects` immediately.
    func dismissDiscoveredProject(_ project: DiscoveredProject) {
        let normalized = store.setOptedOut(project.path, optedOut: true)
        withAnimation(.spring) {
            discoveredProjects.removeAll {
                ProjectDiscovery.canonicalPath($0.path).compare(normalized, options: [.caseInsensitive, .literal]) == .orderedSame
                    || $0.id == project.id
            }
            if let configuring = configuringProject,
               ProjectDiscovery.canonicalPath(configuring.path).compare(normalized, options: [.caseInsensitive, .literal]) == .orderedSame {
                configuringProject = nil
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
                    self.store.addSelectedRoot(url.path)
                }
            }
        }
    }

    func clearRunBanner() {
        supervisor.dismissStatus()
        activeRunProjectId = nil
        activeRunLabel = nil
        lastRunOutcome = nil
    }

    func finishSetup() async {
        applySetupDraft()
        do {
            let enabled = store.settings.enabledAgents.compactMap(AgentKind.init(rawValue:))
            let projectsToWire = setupDraft.projectPaths.filter { !setupDraft.optedOutProjects.contains($0) }
            if projectsToWire.isEmpty {
                _ = try SkillInstaller.install(optIn: store.skillsOptIn, enabledAgents: enabled, projectPath: nil)
            } else {
                for project in projectsToWire {
                    _ = try SkillInstaller.install(optIn: store.skillsOptIn, enabledAgents: enabled, projectPath: project)
                }
            }
        } catch {
            setupDraft.lastMessage = error.localizedDescription
        }
        store.seedProjectsFromSelectedRoots()
        store.markSetupComplete()
        destination = .home

        // S4: Launch initial discovery scan on Home
        await scanForProjects()
    }

    func applySetupDraft() {
        store.skillsOptIn = setupDraft.skillsOptIn
        store.settings.preferredAgent = setupDraft.preferredAgent.rawValue
        store.settings.selectedRoots = setupDraft.projectPaths
        store.settings.neverTouch = setupDraft.neverTouch
        store.settings.backgroundReviewEnabled = setupDraft.backgroundReview
        store.settings.optedOutProjects = setupDraft.optedOutProjects
        store.settings.enabledAgents = setupDraft.enabledAgents.map(\.rawValue).sorted()
        try? store.database.saveSettings(store.settings)
        store.skillsOptIn.save()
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
