import AppKit
import SwiftUI
import Darwin

private enum Mode {
    case checking, needsKey, starting, ready, stopping, stopped, conflict, failure
    var symbol: String {
        switch self {
        case .ready: return "checkmark.circle.fill"
        case .needsKey: return "key.fill"
        case .conflict, .failure: return "exclamationmark.triangle.fill"
        case .stopped: return "stop.circle"
        default: return "clock"
        }
    }
    var color: Color {
        switch self {
        case .ready: return .green
        case .failure, .conflict: return .orange
        case .needsKey: return .accentColor
        default: return .secondary
        }
    }
}

@MainActor
private final class Presentation: ObservableObject {
    @Published var mode: Mode = .checking
    @Published var title = "Checking adapter"
    @Published var detail = "Looking for your HKU subscription."
    @Published var subscription = "Checking the login keychain…"
    @Published var workBuddy = "Add four chat models and two image generators."
    @Published var configuring = false
    weak var controller: Controller?
}

private struct SettingsView: View {
    @ObservedObject var state: Presentation

    var body: some View {
        VStack(alignment: .leading, spacing: 22) {
            HStack(alignment: .center, spacing: 20) {
                Image(nsImage: NSApp.applicationIconImage)
                    .resizable().frame(width: 74, height: 74).accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 5) {
                    Label("Local adapter", systemImage: state.mode.symbol)
                        .labelStyle(.titleAndIcon).font(.subheadline.weight(.medium))
                        .foregroundStyle(state.mode.color)
                    Text(state.title).font(.system(size: 28, weight: .semibold)).accessibilityAddTraits(.isHeader)
                    Text(state.detail).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
                Spacer(minLength: 0)
            }
            .frame(minHeight: 94, alignment: .leading)

            VStack(alignment: .leading, spacing: 8) {
                Text("Connections").font(.headline).accessibilityAddTraits(.isHeader)
                VStack(spacing: 0) {
                    row("key", "HKU subscription", state.subscription) {
                        Button("Subscription Key…") { state.controller?.editKey() }
                            .help("Save or replace your HKU subscription key.")
                    }
                    Divider().padding(.leading, 52)
                    row("bubble.left.and.bubble.right", "WorkBuddy", state.workBuddy) {
                        Button("Configure WorkBuddy") { state.controller?.configure() }
                            .disabled(state.mode != .ready || state.configuring)
                            .help("Set up the chat models and image tools in WorkBuddy.")
                    }
                }
                .background(.background.secondary, in: RoundedRectangle(cornerRadius: 10))
                .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(.separator.opacity(0.55)))
            }

            HStack {
                Spacer()
                if [.starting, .ready, .stopping].contains(state.mode) {
                    Button("Stop Adapter") { state.controller?.stop() }.disabled(state.mode == .stopping)
                } else {
                    Button("Start Adapter") { state.controller?.start() }
                        .disabled(state.mode == .checking || state.mode == .needsKey)
                }
            }
            .controlSize(.large)
        }
        .padding(.horizontal, 30).padding(.vertical, 25)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(.regularMaterial)
    }

    private func row<Action: View>(_ icon: String, _ title: String, _ detail: String,
                                    @ViewBuilder action: () -> Action) -> some View {
        HStack(spacing: 13) {
            Image(systemName: icon).font(.system(size: 17, weight: .medium))
                .foregroundStyle(.secondary).frame(width: 24).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 3) {
                Text(title).font(.body.weight(.medium))
                Text(detail).font(.callout).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .accessibilityElement(children: .combine)
            Spacer(minLength: 8)
            action().controlSize(.regular)
        }
        .padding(.horizontal, 15).padding(.vertical, 13)
        .frame(minHeight: 64)
    }
}

private enum Endpoint { case adapter(String?), vacant, occupied }

private final class LocalOnly: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
}

@MainActor
private final class Controller: NSObject, NSApplicationDelegate, NSMenuItemValidation {
    private let ui = Presentation()
    private var window: NSWindow!
    private var server: Process?
    private var writer: Process?
    private var monitor: Task<Void, Never>?
    private var quitting = false
    private var restart = false
    private var stopReason: String?
    private var keyPromptOpen = false
    private var hasKey = false
    private var autoPrompt = true
    private let port = Bundle.main.object(forInfoDictionaryKey: "HKUAdapterPort") as? Int ?? 0
    private let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.connectionProxyDictionary = [:]
        config.urlCache = nil
        config.httpShouldSetCookies = false
        config.timeoutIntervalForRequest = 1.5
        config.timeoutIntervalForResource = 2
        return URLSession(configuration: config, delegate: LocalOnly(), delegateQueue: nil)
    }()

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildMenu()
        ui.controller = self
        let hosting = NSHostingController(rootView: SettingsView(state: ui))
        window = NSWindow(contentViewController: hosting)
        window.styleMask = [.titled, .closable, .miniaturizable, .resizable]
        window.title = "HKU Models"
        window.toolbarStyle = .unified
        window.titlebarSeparatorStyle = .line
        window.contentMinSize = NSSize(width: 555, height: 372)
        window.setContentSize(NSSize(width: 585, height: 382))
        window.isReleasedWhenClosed = false
        window.center()
        showWindow()
        start()
    }

    private func buildMenu() {
        let bar = NSMenu()
        func menu(_ name: String) -> NSMenu {
            let item = NSMenuItem()
            bar.addItem(item)
            let menu = NSMenu(title: name)
            item.submenu = menu
            return menu
        }
        let app = menu("HKU Models")
        app.addItem(withTitle: "About HKU Models", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        app.addItem(.separator())
        app.addItem(withTitle: "Subscription Key…", action: #selector(editKey), keyEquivalent: ",").target = self
        app.addItem(withTitle: "Configure WorkBuddy", action: #selector(configure), keyEquivalent: "").target = self
        app.addItem(.separator())
        app.addItem(withTitle: "Hide HKU Models", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        app.addItem(withTitle: "Quit HKU Models", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let edit = menu("Edit")
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        let windows = menu("Window")
        windows.addItem(withTitle: "Show HKU Models", action: #selector(showWindow), keyEquivalent: "1").target = self
        windows.addItem(withTitle: "Close Window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        NSApp.windowsMenu = windows
        NSApp.mainMenu = bar
    }

    @objc private func showWindow() {
        NSApp.activate(ignoringOtherApps: true)
        window.deminiaturize(nil)
        window.makeKeyAndOrderFront(nil)
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        showWindow()
        return true
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }

    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        if item.action == #selector(configure) { return ui.mode == .ready && writer == nil && !quitting }
        if item.action == #selector(editKey) { return !keyPromptOpen && !quitting }
        return true
    }

    private func render(_ mode: Mode, _ title: String, _ detail: String) {
        ui.mode = mode
        ui.title = title
        ui.detail = detail
    }

    @objc func editKey() { presentKeySheet() }

    private func presentKeySheet(_ validation: String? = nil) {
        guard !keyPromptOpen, !quitting else { return }
        showWindow()
        keyPromptOpen = true
        let sheet = NSAlert()
        sheet.icon = NSApp.applicationIconImage
        sheet.messageText = hasKey ? "Replace your subscription key" : "Connect your HKU subscription"
        sheet.informativeText = validation ?? "Enter a primary or secondary key from your HKU Staff GenAI Services subscription. HKU Models saves it in your login keychain on this Mac."
        sheet.addButton(withTitle: "Save Key")
        sheet.addButton(withTitle: "Cancel").keyEquivalent = "\u{1b}"
        let field = NSSecureTextField(frame: NSRect(x: 0, y: 0, width: 320, height: 26))
        field.placeholderString = "HKU subscription key"
        field.setAccessibilityLabel("HKU subscription key")
        field.cell?.usesSingleLineMode = true
        sheet.accessoryView = field
        sheet.window.initialFirstResponder = field
        sheet.beginSheetModal(for: window) { [weak self] result in
            defer { field.stringValue = "" }
            guard let self else { return }
            self.keyPromptOpen = false
            guard result == .alertFirstButtonReturn, !self.quitting else { return }
            do {
                try Credentials.saveSubscription(field.stringValue)
                self.hasKey = true
                self.ui.subscription = "Saved in your login keychain."
                if self.server != nil {
                    self.restart = true
                    self.stop()
                } else { self.start() }
            } catch {
                let message = error.localizedDescription
                DispatchQueue.main.async { self.presentKeySheet(message) }
            }
        }
        sheet.window.makeFirstResponder(field)
    }

    private func health() async -> Endpoint {
        struct Health: Decodable { let service: String; let status: String; let instance: String? }
        guard let url = URL(string: "http://127.0.0.1:\(port)/healthz") else { return .occupied }
        do {
            let (data, response) = try await session.data(from: url)
            if (response as? HTTPURLResponse)?.statusCode == 200,
               let info = try? JSONDecoder().decode(Health.self, from: data),
               info.service == "hku-staff-adapter", info.status == "ok" { return .adapter(info.instance) }
            return .occupied
        } catch let error as URLError where error.code == .cannotConnectToHost { return .vacant }
        catch { return .occupied }
    }

    func start() {
        guard server == nil, !quitting else { return }
        monitor?.cancel()
        guard (1...65535).contains(port) else {
            render(.failure, "App setup unavailable", "Install a fresh copy of HKU Models to restore its bundled settings.")
            return
        }
        do {
            hasKey = try Credentials.subscriptionKey() != nil
            guard hasKey else {
                ui.subscription = "Add your HKU Staff GenAI Services key."
                render(.needsKey, "Connect your subscription", "Save a subscription key to start the adapter on this Mac.")
                if autoPrompt {
                    autoPrompt = false
                    DispatchQueue.main.async { self.presentKeySheet() }
                }
                return
            }
            ui.subscription = "Saved in your login keychain."
        } catch {
            hasKey = false
            ui.subscription = "Keychain access required."
            render(.failure, "Keychain unavailable", error.localizedDescription)
            return
        }
        render(.checking, "Checking adapter", "Checking local port \(port).")
        monitor = Task {
            let endpoint = await health()
            guard !Task.isCancelled, !quitting else { return }
            switch endpoint {
            case .vacant: launchChild()
            case .adapter:
                render(.conflict, "Another adapter is running", "Quit the other adapter, then choose Start Adapter to use this copy and its subscription.")
            case .occupied:
                render(.conflict, "Port \(port) is unavailable", "Close the app using this port, then choose Start Adapter.")
            }
        }
    }

    private func launchChild() {
        let child = Process()
        let id = UUID().uuidString
        do {
            guard let key = try Credentials.subscriptionKey() else { start(); return }
            let token = try Credentials.localToken()
            child.executableURL = try Engine.executable()
            child.arguments = ["serve"]
            child.environment = Engine.environment(["HKU_ADAPTER_INSTANCE": id, "HKU_API_KEY": key, "PROXY_API_KEY": token])
            child.standardInput = FileHandle.nullDevice
            child.standardOutput = FileHandle.nullDevice
            child.standardError = FileHandle.nullDevice
            child.terminationHandler = { [weak self] finished in Task { @MainActor in self?.childExited(finished) } }
            try child.run()
        } catch {
            render(.failure, "Couldn’t start adapter", error.localizedDescription)
            return
        }
        server = child
        stopReason = nil
        render(.starting, "Starting adapter", "Opening the local connection on port \(port).")
        monitor = Task {
            var deadline = ContinuousClock.now + .seconds(15)
            while !Task.isCancelled {
                let result = await health()
                guard !Task.isCancelled, server === child, ui.mode != .stopping else { return }
                if case .adapter(let instance) = result, instance == id {
                    if ui.mode != .ready {
                        render(.ready, "Adapter is ready", "Listening on this Mac at 127.0.0.1:\(port).")
                    }
                    deadline = .now + .seconds(15)
                } else if case .adapter = result {
                    stopReason = "Another adapter is answering on port \(port). Quit that copy, then choose Start Adapter."
                    stop()
                    return
                } else if ContinuousClock.now >= deadline {
                    stopReason = "The local adapter did not answer on port \(port). Check for another app using the port and try again."
                    stop()
                    return
                } else if ui.mode == .ready {
                    render(.starting, "Reconnecting", "Waiting for the local adapter to respond.")
                }
                try? await Task.sleep(for: ui.mode == .ready ? .seconds(2) : .milliseconds(250))
            }
        }
    }

    func stop() {
        monitor?.cancel()
        guard let child = server, ui.mode != .stopping else { return }
        render(.stopping, "Stopping adapter", "Finishing active requests.")
        if child.isRunning { child.terminate() }
    }

    private func childExited(_ child: Process) {
        guard server === child else { return }
        server = nil
        monitor?.cancel()
        if quitting { finishQuit(); return }
        if restart { restart = false; start(); return }
        if let stopReason { render(.failure, "Adapter unavailable", stopReason) }
        else if ui.mode == .stopping { render(.stopped, "Adapter is stopped", "Start the adapter to use the chat models in WorkBuddy.") }
        else { render(.failure, "Adapter stopped", "The local adapter exited (code \(child.terminationStatus)). Choose Start Adapter to reconnect.") }
    }

    @objc func configure() {
        guard ui.mode == .ready, writer == nil, !quitting else { return }
        do {
            guard let own = Bundle.main.executableURL else { throw AdapterError("macOS could not locate this app. Reopen HKU Models.") }
            let task = Process()
            task.executableURL = try Engine.executable()
            task.arguments = ["configure", own.path]
            let token = try Credentials.localToken()
            task.environment = Engine.environment(["PROXY_API_KEY": token])
            task.standardInput = FileHandle.nullDevice
            task.standardOutput = FileHandle.nullDevice
            let pipe = Pipe()
            task.standardError = pipe
            task.terminationHandler = { [weak self] finished in
                // The configure command emits short, user-facing errors. Do not display stack traces.
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                let reason = String(decoding: data.prefix(1024), as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
                    .replacingOccurrences(of: token, with: "[redacted]")
                Task { @MainActor in self?.configurationFinished(finished, reason: reason) }
            }
            try task.run()
            writer = task
            ui.configuring = true
            ui.workBuddy = "Applying settings…"
        } catch { configurationError(error.localizedDescription) }
    }

    private func configurationFinished(_ task: Process, reason: String) {
        guard writer === task else { return }
        writer = nil
        ui.configuring = false
        if quitting { finishQuit(); return }
        if task.terminationStatus == 0 {
            ui.workBuddy = "Configured. Reopen WorkBuddy to load the models."
        } else {
            let safeReason = !reason.isEmpty && !reason.contains("\n") ? reason : "Check WorkBuddy’s settings and try again."
            configurationError(safeReason)
        }
    }

    private func configurationError(_ message: String) {
        ui.workBuddy = "WorkBuddy setup needs attention."
        let alert = NSAlert()
        alert.messageText = "Couldn’t configure WorkBuddy"
        alert.informativeText = message
        alert.beginSheetModal(for: window)
    }

    private func finishQuit() {
        if server == nil, writer == nil { NSApp.reply(toApplicationShouldTerminate: true) }
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        monitor?.cancel()
        guard server != nil || writer != nil else { return .terminateNow }
        quitting = true
        // Let an in-progress WorkBuddy settings transaction finish before exiting.
        stop()
        return .terminateLater
    }
}

@main
private enum HKUModels {
    @MainActor static func main() {
        if CommandLine.arguments.dropFirst().elementsEqual(["--mcp"]) { Engine.runMCP() }
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let controller = Controller()
        app.delegate = controller
        withExtendedLifetime(controller) { app.run() }
    }
}
