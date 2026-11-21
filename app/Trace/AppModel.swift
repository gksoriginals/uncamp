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

    enum HomeTab: String, CaseIterable, Identifiable {
        case tracked = "Tracked"
        case unconfigured = "Unconfigured"

        var id: String { rawValue }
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
    @Published var homeTab: HomeTab = .tracked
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

        // 3. Ensure project trace files exist (defaults to Discovery only when missing)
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
            try SuppressedItems.suppress(item, projectRoot: root)
            store.refresh(reloadSettings: false)
        } catch {
            store.loadError = "Could not ignore item: \(error.localizedDescription)"
        }
    }

    /// Restore a previously ignored item so it can reappear and skills may act again.
    func unsuppressItem(location: String, project: ProjectIndexRow) {
        let root = store.projectRoot(for: project)
        do {
            try SuppressedItems.unsuppress(location: location, projectRoot: root)
            store.refresh(reloadSettings: false)
        } catch {
            store.loadError = "Could not restore item: \(error.localizedDescription)"
        }
    }

    func suppressedItems(for project: ProjectIndexRow) -> [SuppressedItems.Entry] {
        SuppressedItems.load(projectRoot: store.projectRoot(for: project))
    }

    /// Flip Discovery|Full on a configured project. Full may install standard tracked rules.
    func setProjectMode(_ mode: ProjectMode, for project: ProjectIndexRow) {
        let previous = project.projectMode
        store.setProjectMode(mode, for: project)
        if mode == .full && previous != .full {
            try? SkillInstaller.installForProject(
                at: store.projectRoot(for: project),
                agents: project.detectedAgents,
                installMode: "standard"
            )
            // Install must not leave mode stranded: re-assert after host wiring.
            store.setProjectMode(.full, for: project)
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

    /// Move one consented absolute path to Trash, record the journal, refresh Home. No Result sheet.
    @discardableResult
    func trashExactPath(_ path: String, projectId: String?) -> String {
        guard store.loadError == nil else { return "Local safety state is unreadable." }
        guard path.hasPrefix("/") else { return "Path must be absolute." }
        let project = store.projects.first(where: { $0.id == projectId }) ?? store.projects.first
        guard let project else { return "Add a project folder first." }
        let root = store.projectRoot(for: project)
        let expected = Fingerprint.of(path: path)
        let now = ISO8601DateFormatter().string(from: Date())
        var entry = JournalEntry(
            id: UUID().uuidString, selectionId: UUID().uuidString, path: path,
            fingerprintAtConfirm: expected, fingerprintBeforeMove: nil,
            trashDestination: nil, outcome: "intent", reason: nil, at: now,
            bytes: nil, projectId: project.id
        )
        do { try store.database.appendJournal([entry]) }
        catch { return "Recovery journal unavailable: \(error.localizedDescription)" }
        let result = TrashService.moveToTrash(
            path: path,
            expectedFingerprint: expected,
            neverTouch: store.settings.neverTouch,
            selectedRoot: root
        )
        entry.fingerprintBeforeMove = result.fingerprintBefore
        entry.trashDestination = result.trashURL?.path
        entry.outcome = result.outcome.rawValue
        entry.reason = result.reason
        do {
            try store.database.updateJournal(entry)
        } catch {
            store.refresh(reloadSettings: false)
            return "Moved, but the local receipt could not be updated: \(error.localizedDescription)"
        }
        store.refresh(reloadSettings: false)
        switch result.outcome {
        case .moved:
            // Drop any live proposal for this path so Actions buttons clear immediately.
            lastRunOutcome = "Moved \(URL(fileURLWithPath: path).lastPathComponent) to Trash."
            pendingExpandActivityId = store.activity.cardID(matching: nil, path: path, preferring: .cleaned)
            return ""
        case .skipped:
            return result.reason.map { "Skipped: \($0)" } ?? "Skipped."
        case .failed:
            return result.reason.map { "Failed: \($0)" } ?? "Failed."
        }
    }

    /// After multi-select Execute, close the review sheet and return to Home Actions.
    func finishCleanupReview() {
        let moved = conductor.results.filter { $0.outcome == .moved }.count
        let skipped = conductor.results.filter { $0.outcome != .moved }.count
        store.refresh(reloadSettings: false)
        if moved > 0 {
            lastRunOutcome = skipped == 0
                ? "Moved \(moved) item\(moved == 1 ? "" : "s") to Trash."
                : "Moved \(moved) to Trash; \(skipped) skipped."
            pendingExpandActivityId = store.activity.cardID(matching: nil, preferring: .cleaned)
        } else if skipped > 0 {
            lastRunOutcome = "Nothing moved — \(skipped) item\(skipped == 1 ? "" : "s") skipped."
        }
        destination = .home
    }

    func finishSetup(runFirstPass: Bool) async {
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
        store.settings.categories = setupDraft.enabledCategories
        store.settings.neverTouch = setupDraft.neverTouch
        store.settings.backgroundReviewEnabled = setupDraft.backgroundReview
        store.settings.notificationsDecideLater = setupDraft.notifyDecideLater
        store.settings.memoryRetentionDays = setupDraft.retentionDays
        store.settings.freedSound = setupDraft.freedSound
        store.settings.optedOutProjects = setupDraft.optedOutProjects
        store.settings.enabledAgents = setupDraft.enabledAgents.map(\.rawValue).sorted()
        try? store.database.saveSettings(store.settings)
        store.skillsOptIn.save()
        background.restart()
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
    var enabledCategories: [String] = StorageCategory.allCases.map(\.rawValue)
    var neverTouch: [String] = []
    var backgroundReview = false
    var notifyDecideLater = false
    var retentionDays = 90
    var freedSound = true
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
        d.enabledCategories = store.settings.categories
        d.neverTouch = store.settings.neverTouch
        d.backgroundReview = store.settings.backgroundReviewEnabled
        d.notifyDecideLater = store.settings.notificationsDecideLater
        d.retentionDays = store.settings.memoryRetentionDays
        d.freedSound = store.settings.freedSound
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
