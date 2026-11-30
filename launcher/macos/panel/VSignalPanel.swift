// Victory AI control panel. One window over the existing launcher: it holds no state, setting or
// authorization of its own. Every figure comes from `vsignal-launcher panel-status`, every
// action is a launcher command. Closing the window ends nothing.

import AppKit
import SwiftUI

let gold = Color(red: 0.84, green: 0.67, blue: 0.29)
let ink = Color(red: 0.035, green: 0.05, blue: 0.08)
let card = Color(red: 0.075, green: 0.095, blue: 0.135)
let line = Color.white.opacity(0.09)
let good = Color(red: 0.30, green: 0.80, blue: 0.55)
let bad = Color(red: 0.95, green: 0.42, blue: 0.40)
let dim = Color.white.opacity(0.62)

/// A read-only view over the status document: a missing field is simply absent.
struct Doc {
    let raw: Any?
    init(_ raw: Any?) { self.raw = raw is NSNull ? nil : raw }
    subscript(_ key: String) -> Doc { Doc((raw as? [String: Any])?[key]) }
    var exists: Bool { raw != nil }
    var text: String? { raw as? String ?? (raw as? NSNumber).map { "\($0)" } }
    var flag: Bool? { raw as? Bool }
    var on: Bool { flag == true }
    var int: Int? { raw as? Int }
    var list: [Doc] { (raw as? [Any] ?? []).map(Doc.init) }
    var words: [String] { list.compactMap(\.text) }
    var date: Date? {
        guard let text else { return nil }
        let full = ISO8601DateFormatter()
        full.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        // Python writes microseconds, the formatter reads milliseconds.
        let trimmed = text.replacingOccurrences(of: #"(\.\d{3})\d+"#, with: "$1", options: .regularExpression)
        return full.date(from: trimmed) ?? ISO8601DateFormatter().date(from: text)
    }
    var wib: String {
        guard let date else { return "—" }
        let out = DateFormatter()
        out.locale = Locale(identifier: "id_ID")
        out.timeZone = TimeZone(identifier: "Asia/Jakarta")
        out.dateFormat = Calendar.current.isDateInToday(date) ? "HH:mm" : "d MMM HH:mm"
        return out.string(from: date) + " WIB"
    }
}

let words: [String: String] = [
    "OBSERVING": "Observing", "MARKET_CLOSED": "Market closed", "DATA_STALE": "Market data stale",
    "TERMINAL_DISCONNECTED": "Terminal disconnected", "HOST_UNAVAILABLE": "Host unavailable",
    "PAUSED": "Monitoring paused", "AUTHORIZATION_EXPIRED": "Authorization expired",
    "NOT_AUTHORIZED": "Not authorized", "CANDLE_MISSED": "Candle missed",
    "OPEN": "open", "CLOSED": "closed", "UNKNOWN": "unknown",
    "RECOVERING": "recovering", "BACKOFF": "waiting before retry", "WAITING": "waiting for safe data",
    "RECOVERED": "recovered", "NONE": "no disruption",
    "OFF": "Off", "READY": "Ready", "RUNNING": "Running", "BLOCKED": "Blocked", "ARMED": "Armed",
    "EXPIRED": "Expired", "DISABLED": "Disabled", "NOT_READY": "Not ready",
    "SOAK_RUNNING": "Soak running", "SOAK_COMPLETED": "Soak completed", "ENDED_EARLY": "Ended early",
    "COMPLETED": "Completed",
    "ENGINE_AUTHORIZED": "Runtime authorizes notifications", "NATIVE_GRANT": "Owner authorization valid",
    "DEVICE_PAIRED": "Phone paired", "HOST_BOUND": "Host bound", "HOST_REPORTING": "Host reporting",
    "HANDSET_VERIFIED": "Phone confirmed", "HOST_AUTHORIZED": "Host authorizes notifications",
    "HOST_ID_HELD": "ID on host", "EA_READY": "Notification EA ready",
    "BUY_ONLY": "BUY only", "SELL_ONLY": "SELL only", "BOTH": "BUY and SELL",
    "OPEN_POSITION": "open position exists", "UNRESOLVED_ORDER": "uncertain order exists",
    "UNRESOLVED_COMMAND": "uncertain command exists", "MONITORING_ON": "monitoring still active",
    "SESSION_OPEN": "session still active", "EXECUTION_NOT_OFF": "execution is not off",
    "DEADLINE": "deadline", "OWNER_ENDED": "ended by owner", "STOP_VSIGNAL": "Victory AI stopped",
    "RECOVERY_LIMIT": "recovery limit reached", "SCHEDULER_HALTED": "scheduler stopped",
    "CLOCK_DRIFT": "Mac clock drift", "OWNER_POLICY_ENDED": "owner policy expired",
    "KILL_OR_MODE_CHANGED": "kill switch or mode changed", "OK": "OK",
    "TERMINAL_ACCEPTED_UNVERIFIED": "accepted by terminal, not confirmed on phone",
    "OWNER_CONFIRMED": "confirmed on phone", "REVOKED": "revoked", "HELD": "waiting",
    "HOST_ENROLLED": "This Mac is connected to the account", "TERMINAL_FRESH": "Demo account terminal connected and fresh",
    "CAPABLE": "Broker specifications supported", "POLICY": "Owner Demo authorization valid", "SETTINGS": "Settings within authorization limits",
    "MONITORING_APPROVAL": "Monitoring approval valid", "EA": "Victory AI EA ready",
    "RECONCILED": "Broker positions match records", "NO_READ_ONLY_SESSION": "No read-only session",
    "TRADER_NOT_UP": "trading component is not running", "HUB_MISSING": "Victory AI EA is not attached; select Upgrade to one EA in Broker & Accounts",
    "HUB_NOT_READY": "Victory AI EA is not registered for this account", "HUB_WRONG_ACCOUNT": "terminal is signed in to another account or is not Demo",
    "HUB_OUTDATED": "older version; upgrade available", "TERMINAL_OFFLINE": "terminal is not connected to the broker",
    "ALGO_TRADING_OFF": "enable Algo Trading in the MT5 toolbar",
    "UPGRADE": "Upgrade to one EA", "WAIT_DATA": "Waiting for terminal data",
    "SYMBOL_NOT_TRADABLE": "symbol is not tradable or commission is missing",
    "FOREIGN_POSITION": "a position not owned by Victory AI exists; close or move it yourself",
    "LEDGER_POSITION_MISSING": "waiting for broker history for closed positions",
    "TERMINAL_NOT_FRESH": "terminal data is stale", "NOT_DEMO": "terminal reports this account is NOT Demo",
    "REAL_ACCOUNT": "this account is not Demo; real-money accounts are refused", "BOOK_INVALID": "terminal report is invalid",
    "CURRENCY_NOT_USD": "account currency must be USD", "TICK_VALUE_MISMATCH": "tick value mismatch (cent account or different symbol)",
    "MARGIN_UNKNOWN": "symbol margin not reported", "SESSIONS_UNKNOWN": "trading hours not reported",
    "FILLING_OR_EXECUTION_MODE": "broker filling mode unsupported (IOC or FOK required)",
    "NOT_LOGGED_IN": "terminal is not signed in", "NO_GOLD_SYMBOL": "gold symbol not found",
    "CLOCK_UNKNOWN": "server time cannot be confirmed; wait for gold quotes to move", "SYMBOL_NAME": "symbol name unsupported",
    "ENGINE_LOST": "engine disconnected", "HOST_LOST": "host disconnected", "TERMINAL_LOST": "terminal disconnected",
    "RESUME_REFUSED": "cannot resume yet", "REJECTED": "refused", "UNCERTAIN": "uncertain", "NOT_PLACED": "not sent",
    "REFUSED_BY_ADAPTER": "refused before sending", "ATTEMPTED": "attempted", "RESERVED": "reserved",
    "OPEN_TERMINAL": "Open terminal", "LOGIN_AND_DISCOVER": "Sign in to Demo account", "CHOOSE_SYMBOL": "Select gold symbol",
    "ATTACH_EA": "Attach Victory AI EA", "APPROVE_MONITORING": "Approve monitoring", "FINISH": "Connect account",
    "DEMO_POLICY_PRESENT": "Demo authorization still exists", "ACCOUNT_SELECTED": "account is selected",
    "ORDER_CAPABILITY_PRESENT": "order authorization exists; select “also during Auto Trading”",
    "OWNER_SWITCHED_TO_DEMO": "switched to Demo Auto Trading",
    "EMERGENCY_STOP": "Emergency Stop", "AGENT_START_FAILED": "host failed to start", "ARM_REFUSED": "Auto Trading requirements not met",
    "STARTUP_FAILED": "failed to start", "STARTUP_TIMEOUT": "startup timed out", "GRANT_INVALID": "session authorization is no longer valid",
    "EXECUTION_AUTHORIZATION_CONFIGURED": "order authorization appeared during a read-only session",
]
/// Each code of a list in the owner's words; an unknown one is shown as it is.
func sayAll(_ text: String?) -> String {
    (text ?? "").components(separatedBy: ", ").map { say($0) }.joined(separator: ", ")
}
func say(_ code: String?) -> String { code.map { words[$0] ?? $0 } ?? "—" }

@MainActor
final class Model: ObservableObject {
    @Published var doc = Doc(nil)
    @Published var busy: String?
    @Published var message = ""
    @Published var failed = false
    private var reading = false
    private var triedStart = false
    private var adapted = Date.distantPast
    let launcher = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/vsignal-launcher")
    let support = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/VSignal")

    func call(_ arguments: [String], done: @escaping @MainActor (Int32, String) -> Void) {
        let output = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        FileManager.default.createFile(atPath: output.path, contents: nil,
                                       attributes: [.posixPermissions: 0o600])
        let process = Process()
        process.executableURL = launcher
        process.arguments = arguments
        var env = ProcessInfo.processInfo.environment
        env["VSIGNAL_PANEL"] = "1"
        process.environment = env
        process.standardInput = FileHandle.nullDevice
        // A file, not a pipe: a service started by the command must never hold the panel up.
        let handle = try? FileHandle(forWritingTo: output)
        process.standardOutput = handle
        process.standardError = handle
        process.terminationHandler = { finished in
            let text = (try? String(contentsOf: output, encoding: .utf8)) ?? ""
            try? FileManager.default.removeItem(at: output)
            let code = finished.terminationStatus
            Task { @MainActor in done(code, text) }
        }
        do { try process.run() } catch { done(1, error.localizedDescription) }
    }

    func refresh() {
        guard !reading else { return }
        reading = true
        call(["panel-status"]) { code, text in
            self.reading = false
            guard code == 0, let object = text.split(separator: "\n").last(where: { $0.hasPrefix("{") }),
                  let parsed = try? JSONSerialization.jsonObject(with: Data(object.utf8)) else {
                self.failed = true
                if self.message.isEmpty { self.message = "Status could not be read. " + self.last(text) }
                return
            }
            self.failed = false
            self.doc = Doc(parsed)
            // After an authorization ended, the matching build is put back without being asked.
            if self.doc["system"]["build_pending"].on, self.busy == nil,
               !self.doc["trading"]["demo"]["session"]["active"].on,
               Date().timeIntervalSince(self.adapted) > 120 {
                self.adapted = Date()
                self.act("Restoring standard build", ["start"])
            }
            let services = self.doc["services"]
            if !self.triedStart {
                self.triedStart = true
                if !services["engine"].on || !services["web"].on { self.act("Starting Victory AI", ["start"]) }
            }
        }
    }

    private func last(_ text: String) -> String {
        let useful = text.split(separator: "\n").map(String.init).filter { !$0.isEmpty }
        for row in useful.reversed() {
            if let data = row.data(using: .utf8),
               let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                return object["refused"] as? String ?? "Completed."
            }
            if row.hasPrefix("[vsignal] ") { return String(row.dropFirst(10)) }
        }
        return useful.last ?? "Completed."
    }

    func act(_ name: String, _ arguments: [String], urgent: Bool = false) {
        guard urgent || busy == nil else { return }
        busy = name
        message = name + "…"
        call(arguments) { code, text in
            self.busy = nil
            self.message = (code == 0 ? "" : "Unsuccessful. ") + self.last(text)
            self.record(name, code, text)
            self.refresh()
        }
    }

    private func record(_ name: String, _ code: Int32, _ text: String) {
        let path = support.appendingPathComponent("launcher.log")
        guard let handle = try? FileHandle(forWritingTo: path) else { return }
        handle.seekToEndOfFile()
        handle.write(Data("[panel] \(ISO8601DateFormatter().string(from: Date())) \(name): \(code)\n\(text)\n".utf8))
        try? handle.close()
    }

    func confirm(_ title: String, _ body: String, _ button: String, _ go: () -> Void) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = body
        alert.alertStyle = .warning
        alert.addButton(withTitle: "Cancel")
        alert.addButton(withTitle: button)
        if alert.runModal() == .alertSecondButtonReturn { go() }
    }
}

struct Panel<Content: View>: View {
    let title: String
    var badge: (String, Color)?
    @ViewBuilder let content: Content
    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text(title).font(.headline).foregroundColor(gold)
                Spacer()
                if let badge {
                    Text(badge.0).font(.caption.bold()).padding(.horizontal, 9).padding(.vertical, 4)
                        .background(badge.1.opacity(0.16)).foregroundColor(badge.1).clipShape(Capsule())
                }
            }
            content
        }
        .padding(16).frame(maxWidth: .infinity, alignment: .topLeading)
        .background(card).clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(line))
    }
}

struct Row: View {
    let name: String
    let value: String
    var color: Color = .white
    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(name).foregroundColor(dim)
            Spacer(minLength: 12)
            Text(value).foregroundColor(color).multilineTextAlignment(.trailing)
                .fixedSize(horizontal: false, vertical: true)
        }.font(.callout).accessibilityElement(children: .combine)
    }
}

struct Press: ButtonStyle {
    var strong = false
    var danger = false
    @Environment(\.isEnabled) private var enabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.callout.weight(.semibold)).lineLimit(1)
            .padding(.horizontal, 12).padding(.vertical, 7)
            .background(strong ? gold : danger ? bad.opacity(0.18) : Color.white.opacity(0.07))
            .foregroundColor(strong ? ink : danger ? bad : .white)
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .opacity(!enabled ? 0.35 : configuration.isPressed ? 0.7 : 1)
    }
}

struct Content: View {
    @EnvironmentObject var model: Model
    @State private var hours = 24
    @State private var most = 24
    @State private var m15 = true
    @State private var h1 = true
    @State private var soak = false
    @State private var deliveryHours = 8
    @State private var messages = 10
    @State private var beside = true
    @State private var minutes = 60
    @State private var adding = false
    @State private var authorizing = false
    @State private var naming: String?
    @State private var newName = ""
    @Environment(\.controlActiveState) private var active

    var doc: Doc { model.doc }
    var idle: Bool { model.busy == nil }
    var up: Bool { doc["services"]["engine"].on && doc["services"]["web"].on }
    var account: Doc { doc["account"] }
    var operation: Doc { doc["operation"] }
    var sessionOn: Bool { doc["continuous"]["active"].on }
    var observing: Bool { ["OBSERVING", "MARKET_CLOSED"].contains(operation["state"].text ?? "") }
    var name: String {
        let masked = account["terminal"]["login_masked"].text ?? account["local"]["login_masked"].text
        return [account["label"].text, account["terminal"]["server"].text, masked]
            .compactMap { $0 }.joined(separator: " · ")
    }

    var body: some View {
        VStack(spacing: 0) {
            header
            ScrollView {
                VStack(spacing: 14) {
                    HStack(alignment: .top, spacing: 14) {
                        VStack(spacing: 14) { broker; trading }
                        VStack(spacing: 14) { monitoring; alerts; system }
                    }
                }.padding(16)
            }
            footer
        }
        .background(ink).foregroundColor(.white).preferredColorScheme(.dark)
        .frame(minWidth: 860, minHeight: 620)
        .sheet(isPresented: $adding) { AddBroker(close: { adding = false }).environmentObject(model) }
        .sheet(isPresented: $authorizing) {
            Authorize(close: { authorizing = false }).environmentObject(model)
        }
        .onAppear { model.refresh() }
        .onReceive(Timer.publish(every: 10, on: .main, in: .common).autoconnect()) { _ in
            // Nothing is read while the window cannot be seen.
            if NSApp.windows.contains(where: { $0.isVisible && $0.occlusionState.contains(.visible) }) {
                model.refresh()
            }
        }
    }

    var header: some View {
        HStack(spacing: 14) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Victory AI").font(.title2.bold()).foregroundColor(gold)
                Text(name.isEmpty ? "Reading status…" : name).font(.callout).foregroundColor(dim)
            }
            Spacer()
            dot("Engine", doc["services"]["engine"].on)
            dot("Website", doc["services"]["web"].on)
            dot("Host", doc["services"]["host"].on)
            dot("Terminal", account["local"]["fresh"].on || account["connection"].text == "LIVE")
            Button("Open Website") {
                if let url = URL(string: doc["url"].text ?? "") { NSWorkspace.shared.open(url) }
            }.buttonStyle(Press(strong: true)).disabled(!doc["services"]["web"].on)
        }.padding(.horizontal, 18).padding(.vertical, 12).background(card)
    }

    func dot(_ label: String, _ ok: Bool) -> some View {
        HStack(spacing: 5) {
            Circle().fill(ok ? good : bad.opacity(0.75)).frame(width: 8, height: 8)
            Text(label).font(.caption).foregroundColor(dim)
        }.accessibilityElement(children: .ignore).accessibilityLabel("\(label) \(ok ? "active" : "inactive")")
    }

    var footer: some View {
        HStack {
            if model.busy != nil { ProgressView().controlSize(.small) }
            Text(model.message.isEmpty ? "Closing this window does not end an authorized session." : model.message)
                .font(.callout).foregroundColor(model.failed ? bad : dim).lineLimit(2)
            Spacer()
            Button {
                // Never waits behind another action.
                model.confirm("Emergency stop?", "All accounts: kill switch ON. Demo sessions and notification sending end. Open positions are NOT closed; read-only monitoring continues so positions remain recorded.",
                              "Stop now") { model.act("Emergency stop", ["emergency"], urgent: true) }
            } label: { Text("EMERGENCY STOP") }.buttonStyle(Press(danger: true))
        }.padding(.horizontal, 18).padding(.vertical, 9).background(card)
    }

    // A. Broker and account ---------------------------------------------------

    var broker: some View {
        let terminal = account["local"].exists ? account["local"] : account["terminal"]
        let live = account["local"]["fresh"].on || account["connection"].text == "LIVE"
        return Panel(title: "Broker & Accounts",
                     badge: live ? ("Terminal connected", good) : ("Terminal data stale", bad)) {
            ForEach(Array(doc["accounts"].list.enumerated()), id: \.offset) { _, item in
                HStack {
                    Image(systemName: item["active"].on ? "largecircle.fill.circle" : "circle")
                        .foregroundColor(item["active"].on ? gold : dim)
                    VStack(alignment: .leading) {
                        Text(item["label"].text ?? "Account").font(.callout.weight(.semibold))
                        Text([item["server"].text, item["login_masked"].text].compactMap { $0 }.joined(separator: " · "))
                            .font(.caption).foregroundColor(dim)
                    }
                    Spacer()
                    Menu("") {
                        Button("Rename…") { newName = item["label"].text ?? ""; naming = item["id"].text }
                        if !item["active"].on && !item["first"].on {
                            Button("Remove from list…") {
                                model.confirm("Remove \(item["label"].text ?? "this account")?", "The account and terminal connection are removed from Victory AI. History, order records, and terminal folders remain on this Mac. Refused while positions, uncertain orders, sessions, or Demo authorization exist.",
                                              "Remove from list") { model.act("Removing account", ["broker-remove", item["id"].text ?? ""]) }
                            }
                        }
                    }.menuStyle(.borderlessButton).frame(width: 24).disabled(!idle).accessibilityLabel("Manage account")
                    if !item["active"].on {
                        Button("Select") { choose(item) }.buttonStyle(Press())
                            .disabled(!idle || !doc["switch_blockers"].list.isEmpty || sessionOn)
                    }
                }
            }
            if !doc["switch_blockers"].words.isEmpty {
                Text("Account cannot be changed: " + doc["switch_blockers"].words.map(say).joined(separator: ", "))
                    .font(.caption).foregroundColor(gold)
            }
            if let id = naming {
                HStack {
                    TextField("Account name", text: $newName).textFieldStyle(.roundedBorder)
                    Button("Save") { model.act("Renaming", ["broker-rename", id, newName]); naming = nil }.buttonStyle(Press(strong: true))
                    Button("Cancel") { naming = nil }.buttonStyle(Press())
                }
            }
            HStack {
                Button("Add broker account…") { adding = true }.buttonStyle(Press(strong: true)).disabled(!up)
                Button("Open terminal") { model.act("Opening terminal", ["broker-open", doc["profile"].text ?? ""]) }
                    .buttonStyle(Press()).disabled(!idle || doc["services"]["terminal"].on)
                Button("Disconnect…") {
                    model.confirm("Disconnect \(account["label"].text ?? "this account")?", "This Mac will stop reading the account terminal. History remains. Reconnect through Start monitoring. Refused while a session or Demo authorization exists.",
                                  "Disconnect") { model.act("Disconnecting account", ["broker-disconnect"]) }
                }.buttonStyle(Press()).disabled(!idle || sessionOn)
            }
            ForEach(Array(doc["onboarding"]["terminals"].list.filter { $0["step"].text != "READY" && ($0["account_id"].exists || $0["server"].exists) }.enumerated()), id: \.offset) { _, item in
                HStack {
                    Label("\(item["label"].text ?? item["server"].text ?? item["name"].text ?? ""): \(say(item["step"].text))", systemImage: "arrow.right.circle")
                        .font(.caption).foregroundColor(gold)
                    Spacer()
                    Button("Continue") { adding = true }.buttonStyle(Press()).disabled(!up)
                }
            }
            Divider().overlay(line)
            Row(name: "Balance", value: "\(terminal["balance"].text ?? "—") \(terminal["currency"].text ?? "")")
            Row(name: "Gold symbol", value: terminal["symbol"].text ?? "—")
            Row(name: "Account type", value: account["local"]["is_demo"].flag.map { $0 ? "Demo (reported by terminal)" : "NOT Demo" } ?? "not reported")
            if account["local"]["spec"].exists {
                let spec = account["local"]["spec"]
                Row(name: "Specifications", value: "lot \(trim(spec["volume_min"].text))–\(trim(spec["volume_max"].text)) · step \(trim(spec["volume_step"].text)) · spread \(account["local"]["spread"].text ?? "—") · leverage 1:\(account["local"]["leverage"].text ?? "—")")
            }
            Row(name: "Latest data", value: account["local"]["read_at_utc"].wib)
            Row(name: "Monitoring approval", value: doc["monitoring_policy_until"].exists ? "until \(doc["monitoring_policy_until"].wib)" : "—")
            if account["local"]["fresh"].on {
                Button("Renew 7-day approval…") {
                    model.confirm("Approve 7 days of read-only monitoring?", "Account: \(name)\nVictory AI may read completed M15/H1 candles from this terminal during a session you start yourself. Observation spread limit: 0.50. Server time is recalibrated from moving quotes. This does not start a session or authorize orders.",
                                  "Approve") { model.act("Approving monitoring", ["monitoring-approve", "0.50", "7"]) }
                }.buttonStyle(Press()).disabled(!idle || sessionOn)
            }
            Row(name: "Broker terminal", value: doc["profile"].text ?? "—")
            Row(name: "EA Victory AI", value: (doc["hub"]["problem"].text ?? "").isEmpty ? "one EA active" : say(doc["hub"]["problem"].text),
                color: (doc["hub"]["problem"].text ?? "").isEmpty ? .white : gold)
            if ["HUB_MISSING", "HUB_OUTDATED"].contains(doc["hub"]["problem"].text ?? ""), account["local"]["fresh"].on {
                Button("Upgrade to one EA…") {
                    model.confirm("Upgrade this terminal to one EA?", "\(name). Legacy EAs (reader, trader, notification, candle) are replaced by one Victory AI EA. This account terminal restarts; other accounts are untouched. Old files, presets, and charts are backed up. No order or session starts. You can still turn Algo Trading off in MetaTrader.",
                                  "Upgrade") { model.act("Upgrading terminal", ["broker-upgrade"]) }
                }.buttonStyle(Press(strong: true)).disabled(!idle || sessionOn)
            }
            Row(name: "Terminal application", value: doc["services"]["terminal"].flag.map { $0 ? "open" : "closed" } ?? "—")
            ForEach(doc["system"]["guide"].words, id: \.self) { text in
                Label(text, systemImage: "info.circle").font(.caption).foregroundColor(gold)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    func trim(_ text: String?) -> String {
        guard let text, let number = Decimal(string: text) else { return "—" }
        return "\(number)"
    }

    func choose(_ item: Doc) {
        model.confirm("Select \(item["label"].text ?? "this account")?",
                      "The desktop and website will display this account. Settings, permissions, and history remain separate for each account. No session starts.",
                      "Select account") { model.act("Changing account", ["account", item["id"].text ?? ""]) }
    }

    // B. Auto Monitoring --------------------------------------------------------

    var monitoring: some View {
        let state = operation["state"].text
        let session = operation["session"]
        let recovery = operation["recovery"]
        return Panel(title: "Auto Monitoring", badge: (say(state), observing ? good : state == "PAUSED" ? gold : bad)) {
            ForEach(["M15", "H1"], id: \.self) { frame in
                let item = operation["timeframes"][frame]
                HStack {
                    Text(frame).font(.callout.bold()).frame(width: 38, alignment: .leading)
                    VStack(alignment: .leading) {
                        Text("Last \(item["last_observation_utc"].wib) · next \(item["next_utc"].wib)")
                        if item["missed_candle_utc"].exists {
                            Text("Candle \(item["missed_candle_utc"].wib) missed; not analyzed retroactively.").foregroundColor(gold)
                        }
                    }.font(.caption).foregroundColor(dim)
                    Spacer()
                    if sessionOn {
                        Button(item["enabled"].on ? "Pause" : "Resume") {
                            model.act("\(frame)", ["monitor", item["enabled"].on ? "off" : "on", frame])
                        }.buttonStyle(Press()).disabled(!idle || !up)
                    }
                }
            }
            Row(name: "Market", value: say(operation["market"].text))
            Row(name: "Authorization until", value: sessionOn ? session["deadline_utc"].wib : "no session")
            if session["max_until_utc"].exists && sessionOn {
                Row(name: "Extension limit", value: session["max_until_utc"].wib)
            }
            if !sessionOn, session["ended_reason"].exists {
                Row(name: "Last session", value: "\(say(session["ended_reason"].text)), \(session["ended_utc"].wib)")
            }
            Row(name: "Recovery", value: [say(recovery["state"].text), recovery["reason"].text,
                recovery["used"].int.map { "\($0)/\(recovery["limit"].int ?? 0)" }].compactMap { $0 }.joined(separator: " · "),
                color: ["NONE", "RECOVERED"].contains(recovery["state"].text ?? "NONE") ? .white : gold)
            if doc["evidence"]["state"].exists, doc["evidence"]["state"].text != "NO_SESSION" { evidence }
            Divider().overlay(line)
            if sessionOn {
                HStack {
                    Button("End monitoring") {
                        model.confirm("End monitoring?", "Authorization for \(name) is removed, monitoring turns off, and the host stops. History remains saved.",
                                      "End") { model.act("Ending monitoring", ["session-end"]) }
                    }.buttonStyle(Press(danger: true))
                    if doc["continuous"]["continuous"].on {
                        Button("Extend 24 hours") {
                            model.confirm("Extend monitoring?",
                                          "Account: \(name)\nM15/H1 observation only; no orders or notifications.\nThe new limit is at most 24 hours from now and cannot pass \(session["max_until_utc"].wib).\nStop at any time with End monitoring.",
                                          "Extend") { model.act("Extending", ["continuous-renew", "24"]) }
                        }.buttonStyle(Press()).disabled(!(session["deadline_utc"].date ?? .distantFuture
                            < session["max_until_utc"].date ?? .distantPast))
                    }
                }.disabled(!idle)
            } else {
                HStack(spacing: 14) {
                    Toggle("M15", isOn: $m15); Toggle("H1", isOn: $h1)
                    Picker("Duration", selection: $hours) {
                        ForEach([1, 4, 8, 12, 24], id: \.self) { Text("\($0) hours") }
                    }.frame(width: 140)
                    Picker("Maximum", selection: $most) {
                        ForEach([24, 48, 72, 168], id: \.self) { Text("\($0) hours") }
                    }.frame(width: 160)
                }.font(.callout)
                Toggle("Record as a 24-hour soak test", isOn: $soak).font(.callout)
                    .onChange(of: soak) { _, value in if value { hours = 24; most = 24 } }
                Button("Start monitoring") { begin() }.buttonStyle(Press(strong: true))
                    .disabled(!idle || !up || (!m15 && !h1) || !account.exists)
            }
        }
    }

    var evidence: some View {
        let item = doc["evidence"]
        return VStack(alignment: .leading, spacing: 4) {
            Row(name: "Session evidence", value: "\(say(item["state"].text)) · \(item["hours_elapsed"].text ?? "0") hours")
            ForEach(["M15", "H1"], id: \.self) { frame in
                let part = item["timeframes"][frame]
                if (part["expected"].int ?? 0) > 0 {
                    Row(name: "  \(frame)", value: "\(part["completed"].int ?? 0)/\(part["expected"].int ?? 0) candle · duplicates \(part["duplicate_decisions"].int ?? 0)")
                }
            }
        }
    }

    func begin() {
        let frames = (m15 ? ["M15"] : []) + (h1 ? ["H1"] : [])
        let end = Date().addingTimeInterval(Double(hours) * 3600)
        let out = DateFormatter()
        out.locale = Locale(identifier: "id_ID"); out.dateFormat = "d MMM HH:mm"
        let demoOn = doc["trading"]["demo"]["session"]["active"].on
        model.confirm("Authorize monitoring \(hours) hours?", (demoOn ? "The active Demo session will END first.\n" : "") + """
            Account: \(name)
            Authorized: read and analyze completed \(frames.joined(separator: "/")) candles. No orders, no outbound notifications; kill switch stays ON.
            Ends automatically: \(out.string(from: end)). Only you may extend it, at most \(max(most, hours)) hours from the start.
            Continues when windows and browser close; the Mac is kept awake while idle. Service interruptions are recovered automatically within limits.
            Stop with End monitoring or Stop Victory AI.
            """, "Authorize \(hours) hours") {
            model.act("Starting monitoring", ["continuous-start", "\(hours)", "\(max(most, hours))", soak ? "1" : "0"] + frames)
        }
    }

    // C. Auto Trading -----------------------------------------------------------

    var trading: some View {
        let item = doc["trading"]
        let settings = item["settings"]
        let policy = item["owner_policy"]
        let demo = item["demo"]
        let session = demo["session"]
        let active = session["active"].on
        let steps = demo["readiness"].list
        let ready = !steps.isEmpty && steps.allSatisfy { $0["ok"].on } && demo["summary"].exists && up
        let state: (String, Color) = !active ? ("Off", dim)
            : session["entries_paused"].on ? ("Paused", gold)
            : session["armed"].on ? ("Armed", good) : ("Not armed", bad)
        return Panel(title: "Auto Trading Demo", badge: state) {
            Row(name: "Kill switch", value: item["kill_switch"].on ? "ON (no entries)" : "OFF", color: item["kill_switch"].on ? .white : gold)
            Row(name: "Settings", value: "\(say(settings["direction"].text)) · \((settings["auto_timeframes"].words).joined(separator: "/")) · lot \(settings["lot_mode"].text == "MANUAL" ? settings["manual_lot"].text ?? "—" : settings["lot_mode"].text == "AUTO_COMPOUND" ? "automatic" : "risk percentage") · max. \(settings["max_concurrent"].text ?? "—") positions")
            if settings["exit_mode"].text == "NONE" {
                Label("NO SL/TP: the broker does not limit losses.", systemImage: "exclamationmark.triangle.fill").font(.caption).foregroundColor(bad)
            }
            Row(name: "Demo authorization", value: policy.exists
                ? "lot \(policy["max_lot"].text ?? "—") · daily loss \(policy["max_daily_loss"].text ?? "—") · \(policy["current"].on ? "until \(policy["valid_until_utc"].wib)" : "expired")" : "none yet")
            if active {
                Row(name: "Session until", value: "\(session["deadline_utc"].wib) · \(session["minutes_left"].text ?? "0") minutes left")
                if let why = session["paused_reason"].text {
                    Label("Automatically paused: \(say(why)). Check, then resume.", systemImage: "pause.circle").font(.caption).foregroundColor(gold)
                }
            }
            Row(name: "Today", value: "\(item["day"]["entries"].text ?? "0") entries · TP \(item["day"]["targets"].text ?? "0") · SL \(item["day"]["stops"].text ?? "0") · \(item["day"]["realized"].text ?? "0")")
            ForEach(Array(item["positions"].list.enumerated()), id: \.offset) { _, row in
                Row(name: "Position \(row["direction"].text ?? "") \(row["lot"].text ?? "")", value: "entry \(row["entry"].text ?? "—") · SL \(row["sl"].text ?? "—") · TP \(row["tp"].text ?? "—")")
            }
            if !active, (item["managed_open"].int ?? 0) > 0 {
                Label("Victory AI positions open outside a session: SL/TP remains with the broker and results are recorded, but 24-hour close and unprotected position management wait until the next session.", systemImage: "exclamationmark.triangle").font(.caption).foregroundColor(gold)
                    .fixedSize(horizontal: false, vertical: true)
            }
            let latest = item["latest"]
            if latest["attempt"].exists {
                Row(name: "Latest attempt", value: "\(latest["attempt"]["timeframe"].text ?? "") \(latest["attempt"]["direction"].text ?? "") · \(say(latest["attempt"]["outcome"].text)) · \(latest["attempt"]["claimed"].wib)")
            }
            if let refusal = latest["refusal"].text {
                Row(name: "Latest EA refusal", value: refusal, color: gold)
            }
            ForEach(Array(item["uncertain"].list.enumerated()), id: \.offset) { _, row in
                HStack {
                    Label("Uncertain result: \(row["timeframe"].text ?? "") \(row["direction"].text ?? "") \(row["lot"].text ?? "") · \(row["created"].wib)", systemImage: "questionmark.circle").font(.caption).foregroundColor(bad)
                    Spacer()
                    Button("Resolve…") {
                        model.confirm("This order is absent in MetaTrader?", "Check MetaTrader’s Trade and History tabs. Continue ONLY if there is no position or deal for this order. Victory AI checks broker history again and refuses if it finds one. No order is resent.",
                                      "I checked") { model.act("Resolving result", ["demo-resolve", row["intent_id"].text ?? ""]) }
                    }.buttonStyle(Press()).disabled(!idle)
                }
            }
            if active, !item["limits"]["timeframes"].exists { EmptyView() } else if active {
                ForEach(session["timeframes"].words, id: \.self) { frame in
                    ForEach(Array(item["limits"]["timeframes"][frame]["blocks"].list.prefix(3).enumerated()), id: \.offset) { _, block in
                        Text("\(frame) blocked · \(block["gate"].text ?? ""): \(block["detail"].text ?? "")").font(.caption).foregroundColor(gold)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
            }
            if !active {
                Divider().overlay(line)
                ForEach(Array(steps.enumerated()), id: \.offset) { _, step in
                    check(say(step["code"].text) + (step["ok"].on ? "" : step["reason"].text.map { $0.isEmpty ? "" : ": " + sayAll($0) } ?? ""), step["ok"].on)
                }
                let first = demo["transition"].words
                if !first.isEmpty {
                    Text("Starting a Demo session first ends: " + first.map { $0 == "MONITORING" ? "read-only monitoring" : "notification permission that excludes Auto Trading" }.joined(separator: ", ") + ". You approve these in one prompt.")
                        .font(.caption).foregroundColor(gold).fixedSize(horizontal: false, vertical: true)
                }
                if let refusal = demo["refusal"].text, steps.allSatisfy({ $0["ok"].on }) {
                    Text(refusal).font(.caption).foregroundColor(gold)
                }
            }
            HStack {
                if active {
                    Button(session["entries_paused"].on || !session["armed"].on ? "Continue" : "Pause") {
                        let go = session["entries_paused"].on || !session["armed"].on
                        model.confirm(go ? "Resume Demo entries?" : "Pause Demo entries?",
                                      go ? "\(name). Victory AI reconciles positions with the broker first. New entries require eligible signals until \(session["deadline_utc"].wib)."
                                         : "\(name). No new entries. Open positions remain managed.", go ? "Continue" : "Pause") {
                            model.act("Demo session", [go ? "demo-resume" : "demo-pause"])
                        }
                    }.buttonStyle(Press(strong: true))
                    Button("End session") {
                        model.confirm("End Demo session?", "Authorization is removed and kill switch turns ON. Open positions are NOT closed: SL/TP remains with the broker\(settings["exit_mode"].text == "NONE" ? ", but Victory AI no longer manages positions without SL/TP" : ""). Services restart.",
                                      "End") { model.act("Ending Demo session", ["demo-end"]) }
                    }.buttonStyle(Press(danger: true))
                } else {
                    Picker("", selection: $minutes) { ForEach([30, 60, 90, 240, 480, 1440], id: \.self) { Text($0 < 120 ? "\($0) minutes" : "\($0 / 60) hours") } }.frame(width: 105)
                    // The launcher shows the owner policy's own account, limits and end, and asks.
                    Button("Start Demo session…") { model.act("Waiting for your approval: Demo session", ["demo-start", "\(minutes)"]) }
                        .buttonStyle(Press(strong: true)).disabled(!ready || minutes > (policy["max_session_minutes"].int ?? 0))
                    Button(policy["current"].on ? "Change authorization…" : "Grant Demo authorization…") { authorizing = true }
                        .buttonStyle(Press()).disabled(!up || !account["local"]["fresh"].on)
                    if policy.exists {
                        Button("Revoke authorization") {
                            model.confirm("Revoke Demo authorization?", "\(name). No new Demo session starts until you grant authorization again. The Victory AI EA remains attached as a reader.",
                                          "Cabut") { model.act("Revoking Demo authorization", ["demo-revoke"]) }
                        }.buttonStyle(Press(danger: true))
                    }
                }
            }.disabled(!idle)
            HStack {
                Button("Configure on Website") { openTab("auto-trading") }.buttonStyle(Press())
                Button("Performance") { openTab("kinerja") }.buttonStyle(Press())
            }.disabled(!up)
            Text("Demo accounts only. Real-money orders are unavailable.").font(.caption).foregroundColor(dim)
        }
    }

    func check(_ text: String, _ ok: Bool) -> some View {
        Label(text, systemImage: ok ? "checkmark.circle.fill" : "minus.circle").font(.caption)
            .foregroundColor(ok ? good : dim).accessibilityLabel("\(text): \(ok ? "yes" : "no")")
    }

    func openTab(_ tab: String) {
        if let url = URL(string: (doc["url"].text ?? "") + "#" + tab) { NSWorkspace.shared.open(url) }
    }

    // D. Smart Alerts -----------------------------------------------------------

    var alerts: some View {
        let item = doc["alerts"]
        let native = item["native"]
        let ready = item["readiness"]
        return Panel(title: "Smart Alerts", badge: native["active"].on ? ("Authorization active", gold) : ("Sending off", dim)) {
            Row(name: "Recorded in app", value: "\(item["summary"]["total"].int ?? 0) · \(item["summary"]["unread"].int ?? 0) unread")
            Row(name: "MetaQuotes ID", value: item["paired"].on ? "saved ••••\(item["id_suffix"].text ?? "")" : "pending")
            Row(name: "Phone receipt", value: ready["handset_verified_at"].exists ? "confirmed \(ready["handset_verified_at"].wib)" : "pending")
            Row(name: "Latest test", value: say(item["last_test"]["state"].text))
            Row(name: "Send authorization", value: native["active"].on
                ? "\(native["scope"].text == "MOBILE_ALERTS_BOUNDED" ? "max. \(native["max_messages"].int ?? 0) alerts" : "one test message") · until \(native["deadline_utc"].wib)" : "none")
            DisclosureGroup("Send readiness") {
                VStack(alignment: .leading, spacing: 3) {
                    ForEach(Array(ready["gates"].list.enumerated()), id: \.offset) { _, gate in
                        check(say(gate["code"].text), gate["state"].text == "PASS")
                    }
                    ForEach(native["preflight"].words, id: \.self) { Text(say($0)).font(.caption).foregroundColor(gold) }
                }.frame(maxWidth: .infinity, alignment: .leading)
            }.font(.callout)
            HStack {
                Button("Type & MetaQuotes ID") { openTab("peringatan") }.buttonStyle(Press()).disabled(!up)
                if !ready["handset_verified_at"].exists || native["scope"].text == "MOBILE_TEST_ONLY" {
                    Button("Test one message…") { model.act("Notification test guide", ["mobile-guide"]) }
                        .buttonStyle(Press()).disabled(!up || doc["trading"]["demo"]["session"]["active"].on || (!native["active"].on && !native["preflight"].list.isEmpty))
                }
                if native["active"].on {
                    Button("Cabut") { model.act("Revoking notification authorization", ["mobile-revoke"]) }.buttonStyle(Press(danger: true))
                }
            }.disabled(!idle)
            if !native["active"].on {
                HStack {
                    Picker("", selection: $deliveryHours) { ForEach([1, 4, 8, 24], id: \.self) { Text("\($0) hours") } }.frame(width: 95)
                    Picker("", selection: $messages) { ForEach([5, 10, 25, 50], id: \.self) { Text("\($0) messages") } }.frame(width: 110)
                    Button("Authorize sending…") { deliver(item["opted_in"].words) }.buttonStyle(Press())
                        .disabled(!idle || !up || item["opted_in"].list.isEmpty
                            || !native[beside ? "preflight_beside" : "preflight"].list.isEmpty)
                }
                Toggle("Also during Demo Auto Trading", isOn: $beside).font(.callout)
                let why = item["opted_in"].list.isEmpty ? "Select alert types first in Type & MetaQuotes ID."
                    : native[beside ? "preflight_beside" : "preflight"].words.joined(separator: ". ")
                if !why.isEmpty { Text(why).font(.caption).foregroundColor(gold).fixedSize(horizontal: false, vertical: true) }
            }
        }
    }

    /// Asked by the launcher itself, like every permission that can order or send.
    func deliver(_ chosen: [String]) {
        model.act("Waiting for your approval: sending", ["notify-start", "\(deliveryHours)", "\(messages)", beside ? "1" : "0"]
            + chosen.filter { $0 != "NO_TRADE_SUMMARY" })
    }

    // E. System -----------------------------------------------------------------

    var system: some View {
        let sys = doc["system"]
        return Panel(title: "System", badge: up ? ("Running", good) : ("Stopped", bad)) {
            Row(name: "Runtime", value: String((sys["runtime_sha"].text ?? "—").prefix(12)))
            Row(name: "Application", value: sys["app_differs"].flag.map { $0 ? "differs from runtime" : "matches runtime" } ?? "—",
                color: sys["app_differs"].on ? bad : .white)
            Row(name: "Running version capabilities", value: sys["build"].words.isEmpty ? "read only" : sys["build"].words.map { $0 == "demo" ? "order Demo" : "notifications" }.joined(separator: " + "))
            Row(name: "Automatic recovery", value: sessionOn ? "active for monitoring session" : doc["trading"]["demo"]["session"]["active"].on ? "Demo session: paused, only you can resume" : "no session")
            if sys["build_pending"].on {
                Label("Running version does not match current permission.", systemImage: "arrow.triangle.2.circlepath").font(.caption).foregroundColor(gold)
                Button("Update running version") { model.act("Updating running version", ["start"]) }.buttonStyle(Press()).disabled(!idle)
            }
            if let halted = sys["halted"].text, !halted.isEmpty {
                Row(name: "Scheduler", value: "stopped: \(halted)", color: bad)
                Button("Recover scheduler") {
                    model.confirm("Recover scheduler?", "Scheduler stopped after repeated failures. History remains saved; no session starts.",
                                  "Pulihkan") { model.act("Recovering scheduler", ["scheduler-recover"]) }
                }.buttonStyle(Press()).disabled(!idle || sessionOn)
            }
            HStack {
                Button(up ? "Recheck services" : "Start Victory AI") { model.act("Starting Victory AI", ["start"]) }.buttonStyle(Press(strong: !up))
                Button("Stop Victory AI") {
                    model.confirm("Stop Victory AI?", "Ends continuous monitoring, Demo sessions, and open notification permission, then stops services. Open positions are not closed; MT5 terminals keep running.",
                                  "Hentikan") { model.act("Stopping Victory AI", ["stop"]) }
                }.buttonStyle(Press()).disabled(!up)
            }.disabled(!idle)
        }
    }
}

/// Connect one more broker. Every step shown is what the Mac observed, never what was clicked.
struct AddBroker: View {
    @EnvironmentObject var model: Model
    let close: () -> Void
    @State private var label = ""
    @State private var spread = "0.50"

    var slug: String {
        let allowed = label.lowercased().map { $0.isASCII && ($0.isLetter || $0.isNumber) ? String($0) : "-" }.joined()
        return String(allowed.split(separator: "-").joined(separator: "-").prefix(32))
    }
    var idle: Bool { model.busy == nil }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Add Demo broker account").font(.title3.bold()).foregroundColor(gold)
            Text("Each account uses a separate MT5 terminal. You sign in there yourself; passwords never reach Victory AI. A new account starts empty, disabled, and without permission.")
                .font(.callout).foregroundColor(dim).fixedSize(horizontal: false, vertical: true)
            HStack {
                TextField("Account name, for example New Demo Broker", text: $label).textFieldStyle(.roundedBorder)
                Button("Prepare terminal") { model.act("Preparing terminal", ["broker-add", slug, label]); label = "" }
                    .buttonStyle(Press(strong: true)).disabled(!idle || slug.isEmpty || label.count < 2)
            }
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    ForEach(Array(model.doc["onboarding"]["terminals"].list.enumerated()), id: \.offset) { _, item in terminal(item) }
                }
            }
            HStack {
                if model.busy != nil { ProgressView().controlSize(.small) }
                Text(model.message).font(.caption).foregroundColor(dim).lineLimit(3)
                Spacer()
                Button("Close") { close() }.buttonStyle(Press())
            }
        }
        .padding(20).frame(width: 640, height: 560).background(ink).foregroundColor(.white)
        .onReceive(Timer.publish(every: 5, on: .main, in: .common).autoconnect()) { _ in model.refresh() }
    }

    @ViewBuilder func terminal(_ item: Doc) -> some View {
        let name = item["name"].text ?? ""
        let step = item["step"].text ?? ""
        let found = item["found"]
        Panel(title: item["label"].text ?? item["server"].text ?? name, badge: step == "READY" ? ("Connected", good) : (say(step), gold)) {
            if found.exists && step == "CHOOSE_SYMBOL" {
                Row(name: "Broker", value: "\(found["company"].text ?? "—") · \(found["server"].text ?? "—")")
                Row(name: "Account", value: "\(found["login_masked"].text ?? "—") · \(found["kind"].text ?? "—") · \(found["currency"].text ?? "—") · 1:\(found["leverage"].text ?? "—") · \(found["hedging"].on ? "hedging" : "netting")",
                    color: found["kind"].text == "DEMO" ? .white : bad)
                ForEach(found["refusals"].words, id: \.self) { Text("Unsupported: \(say($0))").font(.caption).foregroundColor(bad) }
                ForEach(Array(found["symbols"].list.enumerated()), id: \.offset) { _, symbol in
                    HStack {
                        VStack(alignment: .leading) {
                            Text(symbol["symbol"].text ?? "").font(.callout.bold())
                            Text(symbol["refusals"].words.isEmpty ? "spread \(symbol["spread"].text ?? "—")" : symbol["refusals"].words.map { say($0) }.joined(separator: ", "))
                                .font(.caption).foregroundColor(symbol["refusals"].words.isEmpty ? dim : bad)
                        }
                        Spacer()
                        Button("Use this symbol") {
                            model.confirm("Register this account?", "\(found["server"].text ?? "") \(found["login_masked"].text ?? "") · \(symbol["symbol"].text ?? "")\nObservation only until you grant further permission.", "Register") {
                                model.act("Registering account", ["broker-bind", name, symbol["symbol"].text ?? ""])
                            }
                        }.buttonStyle(Press()).disabled(!idle || !symbol["refusals"].words.isEmpty)
                    }
                }
            }
            switch step {
            case "OPEN_TERMINAL":
                Text("Open this account’s separate terminal.").font(.callout)
                open(name)
            case "LOGIN_AND_DISCOVER":
                Text("1. In the terminal: File > Login to Trade Account, sign in to your DEMO account.\n2. The Victory AI EA starts automatically. If its blue icon is absent on the chart: Navigator > Expert Advisors, drag VSignal (Victory AI EA) onto one chart. Once is enough.\n3. The result appears here in a few seconds.")
                    .font(.callout).fixedSize(horizontal: false, vertical: true)
            case "ATTACH_EA":
                Text("In the terminal: Navigator > Expert Advisors, drag VSignal (Victory AI EA) onto one chart. Once is enough; no settings file is needed. Status updates when data arrives.")
                    .font(.callout).fixedSize(horizontal: false, vertical: true)
                open(name)
            case "WAIT_DATA":
                Text("The Victory AI EA is active; waiting for account data. Confirm the terminal is signed in to the registered Demo account.").font(.callout).fixedSize(horizontal: false, vertical: true)
            case "UPGRADE":
                Text("This terminal still uses legacy EAs. Select its account, then Upgrade to one EA in Broker & Accounts.").font(.callout).fixedSize(horizontal: false, vertical: true)
            case "APPROVE_MONITORING", "FINISH":
                Text("Approve seven days of read-only monitoring, connect this Mac, and select this account. This does not start a session or authorize orders.").font(.callout).fixedSize(horizontal: false, vertical: true)
                HStack {
                    Text("Observation spread limit").font(.callout)
                    TextField("", text: $spread).textFieldStyle(.roundedBorder).frame(width: 70)
                    Button("Approve and connect") { model.act("Connecting account", ["broker-finish", name, spread, "7"]) }
                        .buttonStyle(Press(strong: true)).disabled(!idle || Decimal(string: spread) == nil)
                }
            default:
                Text("\(item["server"].text ?? "") \(item["symbol"].text ?? "") ready for monitoring.").font(.callout).foregroundColor(dim)
            }
            if step != "READY" && step != "OPEN_TERMINAL" {
                Button("Copy Victory AI EA again") { model.act("Updating EA", ["broker-experts", name]) }.buttonStyle(Press()).disabled(!idle)
            }
        }
    }

    func open(_ name: String) -> some View {
        Button("Open terminal") { model.act("Opening terminal", ["broker-open", name]) }.buttonStyle(Press(strong: true)).disabled(!idle)
    }
}

/// The owner's Demo execution policy for the selected account. The launcher checks every bound
/// again against the account's own terminal; a refusal says which one.
struct Authorize: View {
    @EnvironmentObject var model: Model
    let close: () -> Void
    @State private var values: [String: String] = [:]
    @State private var m15 = true
    @State private var h1 = true
    @State private var bare = false
    @State private var filled = false

    let fields: [(String, String, String)] = [
        ("max_lot", "Maximum lot per order", "0.01"),
        ("max_concurrent", "Concurrent positions (1–2)", "2"),
        ("max_exposure_lots", "Maximum total lots", "0.02"),
        ("max_cash_loss_per_order", "Maximum loss per order (USD)", "10"),
        ("max_daily_loss", "Maximum daily loss (USD)", "20"),
        ("max_trades_per_day", "Maximum entries per day", "2"),
        ("max_spread", "Maximum spread", "0.50"),
        ("deviation", "Price tolerance (USD)", "0.50"),
        ("commission_per_lot", "Broker commission per lot per side (USD); enter 0 if none", ""),
        ("max_session_minutes", "Maximum session duration (minutes)", "90"),
        ("valid_days", "Authorization term (days, up to 31)", "7"),
    ]
    var account: Doc { model.doc["account"] }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Demo Auto Trading authorization").font(.title3.bold()).foregroundColor(gold)
            Text("\(account["label"].text ?? "") · \(account["local"]["server"].text ?? "—") \(account["local"]["login_masked"].text ?? "") · \(account["local"]["symbol"].text ?? "—")").font(.callout)
            Text("These are upper limits for this account only. Daily website settings can only be stricter. No orders are sent before you start a session.").font(.caption).foregroundColor(dim)
                .fixedSize(horizontal: false, vertical: true)
            ForEach(fields, id: \.0) { key, title, _ in
                HStack {
                    Text(title).font(.callout)
                    Spacer()
                    TextField("", text: Binding(get: { values[key] ?? "" }, set: { values[key] = $0.replacingOccurrences(of: ",", with: ".") }))
                        .textFieldStyle(.roundedBorder).frame(width: 110).multilineTextAlignment(.trailing)
                        .accessibilityLabel(title)
                }
            }
            HStack(spacing: 18) { Toggle("M15", isOn: $m15); Toggle("H1", isOn: $h1) }.font(.callout)
            Toggle("Authorize entries WITHOUT SL/TP", isOn: $bare).font(.callout).foregroundColor(bare ? bad : .white)
            if bare {
                Text("The broker does not limit losses. Victory AI closes positions at the loss limit only while the Mac, host, and terminal are running; losses may exceed the limit.").font(.caption).foregroundColor(bad)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack {
                if model.busy != nil { ProgressView().controlSize(.small) }
                Text(model.message).font(.caption).foregroundColor(dim).lineLimit(3)
                Spacer()
                Button("Close") { close() }.buttonStyle(Press())
                Button("Grant authorization…") { submit() }.buttonStyle(Press(strong: true)).disabled(model.busy != nil || (!m15 && !h1) || !valid)
            }
        }
        .padding(20).frame(width: 520).background(ink).foregroundColor(.white)
        .onAppear {
            guard !filled else { return }
            filled = true
            let policy = model.doc["trading"]["owner_policy"]
            for (key, _, start) in fields { values[key] = policy[key].text ?? start }
            if let least = Decimal(string: account["local"]["spec"]["volume_min"].text ?? ""), !policy.exists { values["max_lot"] = "\(least)"; values["max_exposure_lots"] = "\(least * 2)" }
            if let fee = account["local"]["spec"]["commission_per_lot"].text.flatMap({ Decimal(string: $0) }), account["local"]["spec"]["commission_reviewed"].on { values["commission_per_lot"] = "\(fee)" }
            if account["local"]["margin_mode"].int != 2 { values["max_concurrent"] = "1" }
            bare = policy["allow_unprotected"].on
        }
    }

    var valid: Bool { fields.allSatisfy { Decimal(string: values[$0.0] ?? "") != nil } }

    func submit() {
        var request: [String: Any] = values
        for key in ["max_concurrent", "max_session_minutes", "max_trades_per_day", "valid_days"] { request[key] = Int(values[key] ?? "") ?? 0 }
        request["timeframes"] = (m15 ? ["M15"] : []) + (h1 ? ["H1"] : [])
        request["allow_unprotected"] = bare
        guard let data = try? JSONSerialization.data(withJSONObject: request), let text = String(data: data, encoding: .utf8) else { return }
        model.act("Waiting for your approval: Demo authorization", ["demo-authorize", text])
    }
}

@MainActor
final class Delegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    var window: NSWindow?
    let model = Model()

    func applicationDidFinishLaunching(_ notification: Notification) {
        let installed = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Applications/VSignal.app")
        if Bundle.main.bundleURL.resolvingSymlinksInPath().path != installed.resolvingSymlinksInPath().path
            && ProcessInfo.processInfo.environment["VSIGNAL_PANEL_DEV"] != "1" {
            let alert = NSAlert()
            alert.messageText = "This is not the installed Victory AI"
            alert.informativeText = "Open Victory AI from the Applications folder in your user directory."
            alert.runModal()
            NSApp.terminate(nil)
            return
        }
        let mine = NSRunningApplication.current
        if let other = NSRunningApplication.runningApplications(withBundleIdentifier: Bundle.main.bundleIdentifier ?? "")
            .first(where: { $0.processIdentifier != mine.processIdentifier && $0.bundleURL == mine.bundleURL }) {
            other.activate()
            NSApp.terminate(nil)
            return
        }
        NSApp.setActivationPolicy(.regular)
        menu()
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1040, height: 800),
                              styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Victory AI"
        window.appearance = NSAppearance(named: .darkAqua)
        window.isReleasedWhenClosed = false
        window.contentView = NSHostingView(rootView: Content().environmentObject(model))
        window.center()
        window.setFrameAutosaveName("VSignalPanel")
        self.window = window
        show()
    }

    func show() {
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        model.refresh()
    }

    func menu() {
        let main = NSMenu(), app = NSMenuItem(), sub = NSMenu()
        sub.addItem(withTitle: "Show Victory AI", action: #selector(reopen), keyEquivalent: "0").target = self
        sub.addItem(withTitle: "Close window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        sub.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        sub.addItem(.separator())
        sub.addItem(withTitle: "Close panel (session continues)", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        app.submenu = sub
        main.addItem(app)
        NSApp.mainMenu = main
    }

    // A link from the page brings this window forward and does nothing else, whatever it says.
    func application(_ application: NSApplication, open urls: [URL]) { show() }
    @objc func reopen() { show() }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool { show(); return true }
}

@main
struct Main {
    @MainActor static func main() {
        let app = NSApplication.shared
        let delegate = Delegate()
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}
