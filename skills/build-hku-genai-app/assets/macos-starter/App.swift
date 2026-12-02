import SwiftUI
import Security

struct AppIssue: LocalizedError {
    let description: String
    init(_ description: String) { self.description = description }
    var errorDescription: String? { description }
}

// A generated app's bundle identifier determines its own Keychain service.
enum Subscription {
    private static func reference() throws -> [String: Any] {
        guard let identifier = Bundle.main.bundleIdentifier, !identifier.isEmpty else {
            throw AppIssue("Open the built app bundle to access its subscription.")
        }
        return [kSecClass as String: kSecClassGenericPassword,
                kSecAttrService as String: identifier + ".hku-subscription",
                kSecAttrAccount as String: "staff-genai",
                kSecAttrSynchronizable as String: false]
    }

    static func read() throws -> String? {
        var query = try reference()
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess else {
            throw AppIssue("Unlock your login keychain and allow this app to read its subscription key.")
        }
        guard let data = result as? Data, let key = String(data: data, encoding: .utf8), !key.isEmpty else {
            throw AppIssue("The saved key is unreadable. Choose Subscription Key to replace it.")
        }
        return key
    }

    static func save(_ input: String) throws {
        let key = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !key.isEmpty, key.utf8.count <= 1024, key.utf8.allSatisfy({ (33...126).contains($0) }) else {
            throw AppIssue("Enter a subscription key from your HKU developer account. Check for spaces within the key.")
        }
        let query = try reference()
        let value = Data(key.utf8)
        var item = query
        item[kSecValueData as String] = value
        item[kSecAttrLabel as String] = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String ?? "Chat") + " HKU subscription"
        var status = SecItemAdd(item as CFDictionary, nil)
        if status == errSecDuplicateItem {
            status = SecItemUpdate(query as CFDictionary, [kSecValueData as String: value] as CFDictionary)
        }
        guard status == errSecSuccess else {
            throw AppIssue("Unlock your login keychain and allow this app to save its subscription key.")
        }
    }
}

private final class RefuseRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        // Keep the subscription header on the one fixed HKU request.
        completionHandler(nil)
    }
}

enum StaffChat {
    static let address = URL(string: "https://api.hku.hk/openai/deployments/gpt-6.2-sol/chat/completions?api-version=2025-04-01-preview")!
    private static let session: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.urlCache = nil
        configuration.urlCredentialStorage = nil
        configuration.httpShouldSetCookies = false
        configuration.timeoutIntervalForRequest = 240
        configuration.timeoutIntervalForResource = 250
        return URLSession(configuration: configuration, delegate: RefuseRedirects(), delegateQueue: nil)
    }()

    static func ask(_ prompt: String, key: String) async throws -> String {
        var request = URLRequest(url: address)
        request.httpMethod = "POST"
        request.setValue(key, forHTTPHeaderField: "api-key")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        // This gateway selects the GPT deployment in the path. The body contains the prompt and reasoning level.
        request.httpBody = try JSONSerialization.data(withJSONObject: [
            "messages": [["role": "user", "content": prompt]], "reasoning_effort": "xhigh"
        ])
        let data: Data, response: URLResponse
        do { (data, response) = try await session.data(for: request) }
        catch let error as URLError where error.code == .timedOut {
            throw AppIssue("HKU took too long to respond. Try again or shorten your prompt.")
        } catch {
            throw AppIssue("Couldn’t connect to the HKU gateway. Check your internet connection and retry.")
        }
        guard let http = response as? HTTPURLResponse else { throw AppIssue("The gateway returned an unexpected response.") }
        return try reply(status: http.statusCode, data: data)
    }

    static func reply(status: Int, data: Data) throws -> String {
        // Some gateway errors echo request fields. Show fixed guidance for each status.
        switch status {
        case 200..<300: break
        case 300..<400: throw AppIssue("HKU redirected the request. Check the deployment address in the app source before retrying.")
        case 401, 403: throw AppIssue("HKU denied access. Check your subscription key and its access to GPT-6.2 Sol.")
        case 404: throw AppIssue("HKU couldn’t find this deployment. Check the model and API version in the developer portal.")
        case 429: throw AppIssue("The subscription has reached an HKU rate or quota limit. Wait before trying again.")
        case 500..<600: throw AppIssue("The HKU gateway is temporarily unavailable. Try again later.")
        default: throw AppIssue("HKU rejected the request (HTTP \(status)). Check your prompt and deployment.")
        }
        struct Reply: Decodable {
            struct Choice: Decodable {
                struct Message: Decodable { let content: String? }
                let message: Message
            }
            let choices: [Choice]
        }
        guard let parsed = try? JSONDecoder().decode(Reply.self, from: data),
              let text = parsed.choices.first?.message.content,
              !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            throw AppIssue("HKU returned no text answer. Try rephrasing your prompt.")
        }
        return text
    }
}

private struct KeyEditor: View {
    @Environment(\.dismiss) private var dismiss
    @State private var entry = ""
    @State private var error = ""
    @FocusState private var focused: Bool
    let didSave: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("HKU subscription key").font(.title2.weight(.semibold))
            Text("Enter a primary or secondary key for HKU Staff GenAI Services. This app saves it in your login keychain on this Mac.")
                .foregroundStyle(.secondary)
            SecureField("Subscription key", text: $entry).focused($focused)
            if !error.isEmpty { Text(error).foregroundStyle(.red) }
            HStack {
                Spacer()
                Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Save Key") {
                    do {
                        try Subscription.save(entry)
                        entry = ""
                        didSave()
                        dismiss()
                    } catch { self.error = error.localizedDescription }
                }.keyboardShortcut(.defaultAction).disabled(entry.isEmpty)
            }
        }.padding(24).frame(width: 400).onAppear { focused = true }
    }
}

private struct PromptWindow: View {
    @State private var prompt = ""
    @State private var answer = ""
    @State private var issue = ""
    @State private var keySheet = false
    @State private var checkedKey = false
    @State private var waiting = false

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Text("Ask GPT-6.2 Sol").font(.title.weight(.semibold))
                Spacer()
                Button("Subscription Key…") { keySheet = true }
            }
            Text("Prompt").font(.headline)
            TextEditor(text: $prompt).font(.body).accessibilityLabel("Prompt")
                .padding(6).background(.background, in: RoundedRectangle(cornerRadius: 8))
                .overlay(RoundedRectangle(cornerRadius: 8).stroke(.separator))
                .frame(minHeight: 82, idealHeight: 105, maxHeight: 160)
            HStack {
                if waiting { ProgressView().controlSize(.small); Text("Waiting for HKU…").foregroundStyle(.secondary) }
                Spacer()
                Button("Send to HKU") { send() }
                    .keyboardShortcut(.return, modifiers: .command)
                    .disabled(waiting || prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }
            Divider()
            Text("Response").font(.headline)
            if !issue.isEmpty { Text(issue).foregroundStyle(.primary).textSelection(.enabled) }
            ScrollView {
                Text(answer).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
            }.frame(maxHeight: .infinity)
        }
        .padding(24).frame(minWidth: 500, minHeight: 430)
        .sheet(isPresented: $keySheet) { KeyEditor { issue = "" } }
        .onAppear {
            guard !checkedKey else { return }
            checkedKey = true
            do { keySheet = try Subscription.read() == nil }
            catch { issue = error.localizedDescription }
        }
    }

    private func send() {
        let submitted = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !submitted.isEmpty, !waiting else { return }
        do {
            guard let key = try Subscription.read() else { keySheet = true; return }
            waiting = true
            issue = ""
            answer = ""
            Task { @MainActor in
                defer { waiting = false }
                do { answer = try await StaffChat.ask(submitted, key: key) }
                catch { issue = (error as? AppIssue)?.description ?? "Couldn’t prepare the request. Try again." }
            }
        } catch { issue = error.localizedDescription }
    }
}

@main
struct PromptApp: App {
    var body: some Scene {
        WindowGroup { PromptWindow() }.defaultSize(width: 640, height: 510)
    }
}
