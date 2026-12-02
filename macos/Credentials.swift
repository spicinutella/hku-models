import Foundation
import Security
import Darwin

struct AdapterError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

enum Credentials {
    private static let service = "org.hkumodels.workbuddy"
    private static let subscription = "subscription-key"
    private static let bearer = "local-proxy-token"

    private static func query(_ account: String) -> [String: Any] {
        // Regular non-synchronized items in the current user's default macOS Keychain.
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: service,
         kSecAttrAccount as String: account,
         kSecAttrSynchronizable as String: false]
    }

    private static func failure(_ status: OSStatus) -> AdapterError {
        switch status {
        case errSecUserCanceled, errSecAuthFailed, errSecInteractionNotAllowed:
            return AdapterError("Keychain access was denied or the login keychain is locked. Unlock it in Keychain Access and try again.")
        default:
            return AdapterError("macOS couldn’t access the login keychain (error \(status)). Check Keychain Access and try again.")
        }
    }

    private static func read(_ account: String) throws -> String? {
        var request = query(account)
        request[kSecMatchLimit as String] = kSecMatchLimitOne
        request[kSecReturnData as String] = true
        var result: CFTypeRef?
        let status = SecItemCopyMatching(request as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess else { throw failure(status) }
        guard let data = result as? Data, let string = String(data: data, encoding: .utf8),
              !string.isEmpty else { throw AdapterError("The saved credential is unreadable. Check the HKU Models items in Keychain Access.") }
        return string
    }

    private static func insert(_ account: String, _ value: String, label: String) -> OSStatus {
        var item = query(account)
        item[kSecAttrLabel as String] = label
        item[kSecValueData as String] = Data(value.utf8)
        return SecItemAdd(item as CFDictionary, nil)
    }

    static func subscriptionKey() throws -> String? { try read(subscription) }

    static func saveSubscription(_ input: String) throws {
        let value = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty, value.utf8.count <= 1024,
              value.utf8.allSatisfy({ (33...126).contains($0) }) else {
            throw AdapterError("Enter the subscription key from the HKU developer portal. Check for spaces within the key.")
        }
        let status = insert(subscription, value, label: "HKU Models subscription key")
        if status == errSecDuplicateItem {
            let attributes = [kSecValueData as String: Data(value.utf8)]
            let updated = SecItemUpdate(query(subscription) as CFDictionary, attributes as CFDictionary)
            guard updated == errSecSuccess else { throw failure(updated) }
        } else if status != errSecSuccess { throw failure(status) }
    }

    static func localToken() throws -> String {
        if let saved = try read(bearer) { return saved }
        var bytes = [UInt8](repeating: 0, count: 32)
        let status = bytes.withUnsafeMutableBytes { SecRandomCopyBytes(kSecRandomDefault, $0.count, $0.baseAddress!) }
        guard status == errSecSuccess else { throw AdapterError("macOS couldn’t create a local access token. Try again.") }
        let token = Data(bytes).base64EncodedString()
        let added = insert(bearer, token, label: "HKU Models local WorkBuddy token")
        // If another copy won the first-launch race, both must use that same token.
        if added == errSecDuplicateItem, let existing = try read(bearer) { return existing }
        guard added == errSecSuccess else { throw failure(added) }
        return token
    }
}

enum Engine {
    static func executable() throws -> URL {
        guard let url = Bundle.main.resourceURL?.appendingPathComponent("engine/hku-engine"),
              FileManager.default.isExecutableFile(atPath: url.path) else {
            throw AdapterError("The bundled adapter is missing or can’t be opened. Install a fresh copy of HKU Models.")
        }
        return url
    }

    static func environment(_ values: [String: String]) -> [String: String] {
        // An allowlist keeps shell credentials and the other command's keys out of the engine.
        let base = ["HOME": NSHomeDirectory(), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
                    "TMPDIR": NSTemporaryDirectory(), "LANG": "en_US.UTF-8"]
        return base.merging(values) { _, new in new }
    }

    static func runMCP() -> Never {
        do {
            guard let key = try Credentials.subscriptionKey() else {
                throw AdapterError("Open HKU Models and choose Subscription Key… to save your HKU key first.")
            }
            let engine = try executable()
            let arguments = [engine.path, "mcp"]
            let env = environment(["HKU_API_KEY": key]).map { "\($0.key)=\($0.value)" }
            // A direct replacement keeps WorkBuddy's stdin/stdout and process lifetime intact.
            let cArgs = arguments.map { strdup($0) } + [nil]
            let cEnv = env.map { strdup($0) } + [nil]
            guard cArgs.dropLast().allSatisfy({ $0 != nil }), cEnv.dropLast().allSatisfy({ $0 != nil }) else {
                throw AdapterError("macOS could not allocate memory for the image tools.")
            }
            _ = cArgs.withUnsafeBufferPointer { argv in
                cEnv.withUnsafeBufferPointer { envp in execve(engine.path, argv.baseAddress!, envp.baseAddress!) }
            }
            throw AdapterError("macOS could not launch the bundled image tools.")
        } catch {
            FileHandle.standardError.write(Data(("HKU Models: " + error.localizedDescription + "\n").utf8))
            exit(EXIT_FAILURE)
        }
    }
}
