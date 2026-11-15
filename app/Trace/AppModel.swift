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
    struct ReviewPresentation: Identifiable {
        let id = UUID()
        let scope: RunScope
    }

    @Published var reviewPresentation: ReviewPresentation?
    @Published var setupDraft = SetupDraft()
    /// In-place Home run: which project id is active (nil = all permitted / unknown).
    @Published var activeRunProjectId: String?
    @Published var activeRunLabel: String?
    /// Filled after a finished in-place run so Home can show proposal / empty outcome.
    @Published var lastRunOutcome: String?
    /// Home expands this Actions row after a finished Run (proposal preferred).
    @Published var pendingExpandActivityId: String?
    /// Decisions checklist lives in the chrome bell popover.
    @Published var showDecisionsPopover = false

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
        let latest = ItemInstruction.current(events: store.events(for: project.id)).first { $0.id == item.id } ?? item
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
        destination = dest
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
        for window in NSApp.windows {
            window.makeKeyAndOrderFront(nil)
        }
    }

    /// Open the existing conservative action review in context, without an agent call.
    func openCleanupReview(_ scope: RunScope) {
        guard !supervisor.isBusy, itemUpdate?.busy != true else { return }
        let projects: [ProjectIndexRow]
        switch scope {
        case .project(let project): projects = [project]
        case .allPermitted: projects = store.projects
        }
        conductor.buildLocalOnly(store: store, projects: projects,
                                 agent: AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor)
        reviewPresentation = ReviewPresentation(scope: scope)
    }

    /// Start a read-only Reviewing pass on Home — progress stays in the status banner, no Run screen.
    func runInPlace(_ scope: RunScope) async {
        guard !supervisor.isBusy, itemUpdate?.busy != true else { return }
        destination = .home
        lastRunOutcome = nil
        let projects: [ProjectIndexRow]
        switch scope {
        case .project(let p):
            projects = [p]
            activeRunProjectId = p.id
            activeRunLabel = p.displayName
        case .allPermitted:
            projects = store.projects
            activeRunProjectId = nil
            activeRunLabel = "All permitted projects"
        }
        guard !projects.isEmpty else {
            activeRunLabel = nil
            lastRunOutcome = "Add at least one project folder, then Run."
            return
        }
        let agent = AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor
        let root = store.projectRoot(for: projects[0])
        let scopeLabel = activeRunLabel ?? scope.title
        let startedAt = ISO8601DateFormatter().string(from: Date())
        let runId = UUID().uuidString
        supervisor.beginRunLogging(runId: runId)
        supervisor.autoAllowToolPermissions = true
        defer { supervisor.autoAllowToolPermissions = false }
        var completed: [String] = []
        var incomplete: [String] = []
        var milestones: [String] = []
        for project in projects {
            let projectRoot = store.projectRoot(for: project)
            store.ensureProjectTraceFiles(at: projectRoot)
            milestones.append("Reviewing \(project.displayName)")
            RunLogStore.append(runId: runId, kind: "milestone", message: "Reviewing \(project.displayName)", projectId: project.id)
            let payload = SkillComposer.reviewingPayload(project: project, store: store)
            await supervisor.start(
                kind: agent,
                projectRoot: projectRoot,
                resumeId: nil,
                prompt: SkillComposer.compose(payload)
            )
            store.refresh()
            if supervisor.isCancelled {
                incomplete.append(project.displayName)
                milestones.append("\(project.displayName): stopped")
                break
            }
            if supervisor.isFailed {
                incomplete.append(project.displayName)
                milestones.append("\(project.displayName): failed")
            } else {
                let hasCoverage = store.hasCoverageReceipt(for: project)
                if hasCoverage {
                    completed.append(project.displayName)
                    milestones.append("\(project.displayName): coverage recorded")
                } else {
                    incomplete.append(project.displayName)
                    milestones.append("\(project.displayName): no coverage receipt yet")
                }
            }
        }
        store.refresh()
        let projectIds = Set(projects.map(\.id))
        let open = store.decideLater.filter { projectIds.contains($0.project_id ?? "") }.count
        let proposals = store.activity.items.filter { $0.kind == .proposal && projectIds.contains($0.projectId ?? "") }
        let agentTitle = agent.title
        let status: String
        if supervisor.isFailed {
            status = "failed"
            lastRunOutcome = supervisor.lastMessage ?? "\(agentTitle) failed."
        } else if supervisor.isCancelled {
            status = "cancelled"
            lastRunOutcome = "Stopped before proposals were ready."
        } else if !incomplete.isEmpty {
            status = "partial"
            lastRunOutcome = "\(agentTitle) finished \(completed.count) of \(projects.count) projects with recorded coverage; \(incomplete.count) still need a receipt."
        } else if !proposals.isEmpty {
            status = "completed"
            lastRunOutcome = "\(agentTitle) found \(proposals.count) cleanup proposal\(proposals.count == 1 ? "" : "s"). Review them under Actions."
        } else {
            status = "completed"
            lastRunOutcome = "\(agentTitle) recorded coverage for \(completed.count) project\(completed.count == 1 ? "" : "s")."
        }
        if let focus = proposals.first {
            pendingExpandActivityId = store.activity.cardID(matching: focus.id, preferring: .proposal)
        } else {
            pendingExpandActivityId = store.activity.cards.first?.id
        }
        if open > 0 {
            showDecisionsPopover = true
        }
        let entry = RunHistoryEntry(
            id: runId,
            startedAt: startedAt,
            finishedAt: ISO8601DateFormatter().string(from: Date()),
            status: status,
            agent: agent.rawValue,
            scopeLabel: scopeLabel,
            projectIds: projects.map(\.id),
            rootPath: root,
            summary: lastRunOutcome ?? status,
            openDecideLaterCount: open,
            logTail: milestones + ["log_file: \(RunLogStore.logURL(runId: runId).path)"],
            usage: nil
        )
        store.recordRun(entry)
        RunLogStore.append(runId: runId, kind: "summary", message: lastRunOutcome ?? status)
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
        reviewPresentation = nil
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

        // S4: first run stays on Home with a progress banner (never Execute, no Run screen).
        guard runFirstPass else { return }
        guard !store.projects.isEmpty else {
            setupDraft.lastMessage = "Saved. Add at least one project root, then use Run from Home."
            return
        }
        let scope: RunScope = store.projects.count == 1
            ? .project(store.projects[0])
            : .allPermitted
        await runInPlace(scope)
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
        }
    }

    func version(for kind: AgentKind) -> String? {
        switch kind {
        case .cursor: return cursorVersion
        case .codex: return codexVersion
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
