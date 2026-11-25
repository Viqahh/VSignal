// VSignal control panel. One window over the existing launcher: it holds no state, setting or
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
    "OBSERVING": "Mengamati", "MARKET_CLOSED": "Pasar tutup", "DATA_STALE": "Data pasar tidak segar",
    "TERMINAL_DISCONNECTED": "Terminal terputus", "HOST_UNAVAILABLE": "Host tidak tersedia",
    "PAUSED": "Pemantauan dijeda", "AUTHORIZATION_EXPIRED": "Izin berakhir",
    "NOT_AUTHORIZED": "Belum diizinkan", "CANDLE_MISSED": "Candle terlewat",
    "OPEN": "buka", "CLOSED": "tutup", "UNKNOWN": "tidak diketahui",
    "RECOVERING": "memulihkan", "BACKOFF": "menunggu sebelum mencoba lagi", "WAITING": "menunggu data aman",
    "RECOVERED": "pulih", "NONE": "tidak ada gangguan",
    "OFF": "Mati", "READY": "Siap", "RUNNING": "Berjalan", "BLOCKED": "Terblokir", "ARMED": "Aktif",
    "EXPIRED": "Berakhir", "DISABLED": "Nonaktif", "NOT_READY": "Belum siap",
    "SOAK_RUNNING": "Uji berjalan", "SOAK_COMPLETED": "Uji selesai", "ENDED_EARLY": "Berakhir lebih awal",
    "COMPLETED": "Selesai",
    "ENGINE_AUTHORIZED": "Versi runtime mengizinkan notifikasi", "NATIVE_GRANT": "Izin pemilik berlaku",
    "DEVICE_PAIRED": "Ponsel dipasangkan", "HOST_BOUND": "Host terikat", "HOST_REPORTING": "Host melapor",
    "HANDSET_VERIFIED": "Ponsel terkonfirmasi", "HOST_AUTHORIZED": "Host mengizinkan notifikasi",
    "HOST_ID_HELD": "ID ada di host", "EA_READY": "EA notifikasi siap",
    "BUY_ONLY": "BUY saja", "SELL_ONLY": "SELL saja", "BOTH": "BUY dan SELL",
    "OPEN_POSITION": "ada posisi terbuka", "UNRESOLVED_ORDER": "ada order belum pasti",
    "UNRESOLVED_COMMAND": "ada perintah belum pasti", "MONITORING_ON": "pemantauan masih menyala",
    "SESSION_OPEN": "sesi masih berjalan", "EXECUTION_NOT_OFF": "eksekusi belum mati",
    "DEADLINE": "batas waktu", "OWNER_ENDED": "diakhiri pemilik", "STOP_VSIGNAL": "VSignal dihentikan",
    "RECOVERY_LIMIT": "batas pemulihan tercapai", "SCHEDULER_HALTED": "penjadwal berhenti",
    "CLOCK_DRIFT": "jam Mac menyimpang", "OWNER_POLICY_ENDED": "kebijakan pemilik berakhir",
    "KILL_OR_MODE_CHANGED": "kill switch atau mode berubah", "OK": "OK",
    "TERMINAL_ACCEPTED_UNVERIFIED": "diterima terminal, belum dikonfirmasi di ponsel",
    "OWNER_CONFIRMED": "dikonfirmasi tampil di ponsel", "REVOKED": "ditarik", "HELD": "menunggu",
]
func say(_ code: String?) -> String { code.map { words[$0] ?? $0 } ?? "—" }

@MainActor
final class Model: ObservableObject {
    @Published var doc = Doc(nil)
    @Published var busy: String?
    @Published var message = ""
    @Published var failed = false
    private var reading = false
    private var triedStart = false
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
                if self.message.isEmpty { self.message = "Status tidak dapat dibaca. " + self.last(text) }
                return
            }
            self.failed = false
            self.doc = Doc(parsed)
            let services = self.doc["services"]
            if !self.triedStart {
                self.triedStart = true
                if !services["engine"].on || !services["web"].on { self.act("Memulai VSignal", ["start"]) }
            }
        }
    }

    private func last(_ text: String) -> String {
        let useful = text.split(separator: "\n").map(String.init).filter { !$0.isEmpty }
        for row in useful.reversed() {
            if let data = row.data(using: .utf8),
               let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                return object["refused"] as? String ?? "Selesai."
            }
            if row.hasPrefix("[vsignal] ") { return String(row.dropFirst(10)) }
        }
        return useful.last ?? "Selesai."
    }

    func act(_ name: String, _ arguments: [String], urgent: Bool = false) {
        guard urgent || busy == nil else { return }
        busy = name
        message = name + "…"
        call(arguments) { code, text in
            self.busy = nil
            self.message = (code == 0 ? "" : "Tidak berhasil. ") + self.last(text)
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
        alert.addButton(withTitle: "Batal")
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
                Text("VSignal").font(.title2.bold()).foregroundColor(gold)
                Text(name.isEmpty ? "Membaca status…" : name).font(.callout).foregroundColor(dim)
            }
            Spacer()
            dot("Engine", doc["services"]["engine"].on)
            dot("Website", doc["services"]["web"].on)
            dot("Host", doc["services"]["host"].on)
            dot("Terminal", account["local"]["fresh"].on || account["connection"].text == "LIVE")
            Button("Buka Website") {
                if let url = URL(string: doc["url"].text ?? "") { NSWorkspace.shared.open(url) }
            }.buttonStyle(Press(strong: true)).disabled(!doc["services"]["web"].on)
        }.padding(.horizontal, 18).padding(.vertical, 12).background(card)
    }

    func dot(_ label: String, _ ok: Bool) -> some View {
        HStack(spacing: 5) {
            Circle().fill(ok ? good : bad.opacity(0.75)).frame(width: 8, height: 8)
            Text(label).font(.caption).foregroundColor(dim)
        }.accessibilityElement(children: .ignore).accessibilityLabel("\(label) \(ok ? "aktif" : "tidak aktif")")
    }

    var footer: some View {
        HStack {
            if model.busy != nil { ProgressView().controlSize(.small) }
            Text(model.message.isEmpty ? "Menutup jendela ini tidak menghentikan sesi yang diizinkan." : model.message)
                .font(.callout).foregroundColor(model.failed ? bad : dim).lineLimit(2)
            Spacer()
            Button {
                // Never waits behind another action.
                model.confirm("Penghentian darurat?", "Semua akun: kill switch ON. Sesi Demo dan pengiriman notifikasi diakhiri. Posisi terbuka TIDAK ditutup; pemantauan baca saja tetap berjalan agar posisi tercatat.",
                              "Hentikan sekarang") { model.act("Penghentian darurat", ["emergency"], urgent: true) }
            } label: { Text("PENGHENTIAN DARURAT") }.buttonStyle(Press(danger: true))
        }.padding(.horizontal, 18).padding(.vertical, 9).background(card)
    }

    // A. Broker and account ---------------------------------------------------

    var broker: some View {
        let terminal = account["local"].exists ? account["local"] : account["terminal"]
        let live = account["local"]["fresh"].on || account["connection"].text == "LIVE"
        return Panel(title: "Broker & Akun",
                     badge: live ? ("Terminal tersambung", good) : ("Terminal belum segar", bad)) {
            ForEach(Array(doc["accounts"].list.enumerated()), id: \.offset) { _, item in
                HStack {
                    Image(systemName: item["active"].on ? "largecircle.fill.circle" : "circle")
                        .foregroundColor(item["active"].on ? gold : dim)
                    VStack(alignment: .leading) {
                        Text(item["label"].text ?? "Akun").font(.callout.weight(.semibold))
                        Text([item["server"].text, item["login_masked"].text].compactMap { $0 }.joined(separator: " · "))
                            .font(.caption).foregroundColor(dim)
                    }
                    Spacer()
                    if !item["active"].on {
                        Button("Pilih") { choose(item) }.buttonStyle(Press())
                            .disabled(!idle || !doc["switch_blockers"].list.isEmpty || sessionOn)
                    }
                }
            }
            if !doc["switch_blockers"].words.isEmpty {
                Text("Akun tidak dapat diganti: " + doc["switch_blockers"].words.map(say).joined(separator: ", "))
                    .font(.caption).foregroundColor(gold)
            }
            Divider().overlay(line)
            Row(name: "Saldo", value: "\(terminal["balance"].text ?? "—") \(terminal["currency"].text ?? "")")
            Row(name: "Simbol emas", value: terminal["symbol"].text ?? "—")
            Row(name: "Jenis akun", value: account["local"]["is_demo"].on ? "Demo (dilaporkan terminal)"
                : account["observation_only"].on ? "Hanya pengamatan" : "—")
            Row(name: "Terminal broker", value: doc["profile"].text ?? "—")
            Row(name: "Aplikasi terminal", value: doc["services"]["terminal"].flag.map { $0 ? "terbuka" : "tidak terbuka" } ?? "—")
            ForEach(doc["system"]["guide"].words, id: \.self) { text in
                Label(text, systemImage: "info.circle").font(.caption).foregroundColor(gold)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    func choose(_ item: Doc) {
        model.confirm("Pilih \(item["label"].text ?? "akun ini")?",
                      "Desktop dan website akan menampilkan akun ini. Pengaturan, izin, dan riwayat tiap akun tetap terpisah. Tidak ada sesi yang dimulai.",
                      "Pilih akun") { model.act("Mengganti akun", ["account", item["id"].text ?? ""]) }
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
                        Text("Terakhir \(item["last_observation_utc"].wib) · berikutnya \(item["next_utc"].wib)")
                        if item["missed_candle_utc"].exists {
                            Text("Candle \(item["missed_candle_utc"].wib) terlewat; tidak dianalisis mundur.").foregroundColor(gold)
                        }
                    }.font(.caption).foregroundColor(dim)
                    Spacer()
                    if sessionOn {
                        Button(item["enabled"].on ? "Jeda" : "Lanjut") {
                            model.act("\(frame)", ["monitor", item["enabled"].on ? "off" : "on", frame])
                        }.buttonStyle(Press()).disabled(!idle || !up)
                    }
                }
            }
            Row(name: "Pasar", value: say(operation["market"].text))
            Row(name: "Izin sampai", value: sessionOn ? session["deadline_utc"].wib : "tidak ada sesi")
            if session["max_until_utc"].exists && sessionOn {
                Row(name: "Batas perpanjangan", value: session["max_until_utc"].wib)
            }
            if !sessionOn, session["ended_reason"].exists {
                Row(name: "Sesi terakhir", value: "\(say(session["ended_reason"].text)), \(session["ended_utc"].wib)")
            }
            Row(name: "Pemulihan", value: [say(recovery["state"].text), recovery["reason"].text,
                recovery["used"].int.map { "\($0)/\(recovery["limit"].int ?? 0)" }].compactMap { $0 }.joined(separator: " · "),
                color: ["NONE", "RECOVERED"].contains(recovery["state"].text ?? "NONE") ? .white : gold)
            if doc["evidence"]["state"].exists, doc["evidence"]["state"].text != "NO_SESSION" { evidence }
            Divider().overlay(line)
            if sessionOn {
                HStack {
                    Button("Akhiri pemantauan") {
                        model.confirm("Akhiri pemantauan?", "Izin \(name) dihapus, pemantauan mati, dan host berhenti. Riwayat tetap tersimpan.",
                                      "Akhiri") { model.act("Mengakhiri pemantauan", ["session-end"]) }
                    }.buttonStyle(Press(danger: true))
                    if doc["continuous"]["continuous"].on {
                        Button("Perpanjang 24 jam") {
                            model.confirm("Perpanjang pemantauan?",
                                          "Akun: \(name)\nHanya pengamatan M15/H1; tanpa order atau notifikasi.\nBatas baru paling lama 24 jam dari sekarang dan tidak melewati \(session["max_until_utc"].wib).\nHentikan kapan saja dengan Akhiri pemantauan.",
                                          "Perpanjang") { model.act("Memperpanjang", ["continuous-renew", "24"]) }
                        }.buttonStyle(Press()).disabled(!(session["deadline_utc"].date ?? .distantFuture
                            < session["max_until_utc"].date ?? .distantPast))
                    }
                }.disabled(!idle)
            } else {
                HStack(spacing: 14) {
                    Toggle("M15", isOn: $m15); Toggle("H1", isOn: $h1)
                    Picker("Durasi", selection: $hours) {
                        ForEach([1, 4, 8, 12, 24], id: \.self) { Text("\($0) jam") }
                    }.frame(width: 140)
                    Picker("Maksimum", selection: $most) {
                        ForEach([24, 48, 72, 168], id: \.self) { Text("\($0) jam") }
                    }.frame(width: 160)
                }.font(.callout)
                Toggle("Catat sebagai uji ketahanan 24 jam", isOn: $soak).font(.callout)
                    .onChange(of: soak) { _, value in if value { hours = 24; most = 24 } }
                Button("Mulai pemantauan") { begin() }.buttonStyle(Press(strong: true))
                    .disabled(!idle || !up || (!m15 && !h1) || !account.exists)
            }
        }
    }

    var evidence: some View {
        let item = doc["evidence"]
        return VStack(alignment: .leading, spacing: 4) {
            Row(name: "Bukti sesi", value: "\(say(item["state"].text)) · \(item["hours_elapsed"].text ?? "0") jam")
            ForEach(["M15", "H1"], id: \.self) { frame in
                let part = item["timeframes"][frame]
                if (part["expected"].int ?? 0) > 0 {
                    Row(name: "  \(frame)", value: "\(part["completed"].int ?? 0)/\(part["expected"].int ?? 0) candle · duplikat \(part["duplicate_decisions"].int ?? 0)")
                }
            }
        }
    }

    func begin() {
        let frames = (m15 ? ["M15"] : []) + (h1 ? ["H1"] : [])
        let end = Date().addingTimeInterval(Double(hours) * 3600)
        let out = DateFormatter()
        out.locale = Locale(identifier: "id_ID"); out.dateFormat = "d MMM HH:mm"
        model.confirm("Izinkan pemantauan \(hours) jam?", """
            Akun: \(name)
            Diizinkan: membaca dan menganalisis candle \(frames.joined(separator: "/")) yang selesai. Tanpa order, tanpa notifikasi keluar; kill switch tetap ON.
            Berakhir otomatis: \(out.string(from: end)). Perpanjangan hanya oleh Anda, paling lama \(max(most, hours)) jam sejak mulai.
            Berjalan walau jendela dan browser ditutup; Mac dijaga tidak tidur saat diam. Gangguan layanan dipulihkan otomatis dalam batas.
            Hentikan: Akhiri pemantauan atau Hentikan VSignal.
            """, "Izinkan \(hours) jam") {
            model.act("Memulai pemantauan", ["continuous-start", "\(hours)", "\(max(most, hours))", soak ? "1" : "0"] + frames)
        }
    }

    // C. Auto Trading -----------------------------------------------------------

    var trading: some View {
        let item = doc["trading"]
        let settings = item["settings"]
        let policy = item["owner_policy"]
        let demo = item["demo"]
        let session = demo["session"]
        let capable = doc["system"]["gates"]["demo_orders_engine"].on && doc["system"]["gates"]["demo_orders_host"].on
        let ea = account["local"]["ea"]
        let ready = demo["summary"].exists && policy["current"].on && account["local"]["fresh"].on
            && account["local"]["is_demo"].on && (account["local"]["positions"].int ?? 1) == 0
            && item["unresolved"].list.isEmpty && up
        return Panel(title: "Auto Trading Demo",
                     badge: session["active"].on ? ("Sesi Demo aktif", gold) : ("Mati", dim)) {
            Row(name: "Mode · Kill switch", value: "\(say(settings["mode"].text)) · \(item["kill_switch"].on ? "ON" : "OFF")",
                color: item["kill_switch"].on ? .white : gold)
            if account["observation_only"].on {
                Label("Akun ini hanya pengamatan. Izin Monex tidak berlaku di sini.", systemImage: "eye")
                    .font(.caption).foregroundColor(gold)
            } else {
                Row(name: "Pengaturan tersimpan", value: "\(say(settings["direction"].text)) · lot \(settings["lot_mode"].text == "MANUAL" ? settings["manual_lot"].text ?? "—" : settings["lot_mode"].text ?? "—") · maks \(settings["max_concurrent"].text ?? "—") posisi · \(settings["max_trades_per_day"].text ?? "—") entri/hari")
                Row(name: "Batas izin pemilik", value: policy.exists
                    ? "lot \(policy["max_lot"].text ?? "—") · rugi harian \(policy["max_daily_loss"].text ?? "—") · \(policy["current"].on ? "berlaku" : "berakhir")" : "belum ada")
                Divider().overlay(line)
                check("Identitas akun Demo", account["local"]["is_demo"].on && account["local"]["fresh"].on)
                check("Kebijakan pemilik berlaku", policy["current"].on)
                check("Terminal dan host siap", account["local"]["fresh"].on && up)
                check("Tanpa posisi terbuka", (account["local"]["positions"].int ?? 1) == 0)
                check("Tanpa hasil order yang belum pasti", item["unresolved"].list.isEmpty)
                check("Pengiriman order tersedia (versi runtime dan EA)", capable && ea["order_code"].on)
                if !(capable && ea["order_code"].on) {
                    Text("Versi terpasang tidak dapat mengirim order. Pengaturan dapat disimpan; eksekusi memerlukan otorisasi terpisah dari pemilik.")
                        .font(.caption).foregroundColor(gold).fixedSize(horizontal: false, vertical: true)
                }
                if let refusal = demo["refusal"].text {
                    Text("Sesi Demo ditolak: \(refusal)").font(.caption).foregroundColor(gold)
                }
                HStack {
                    if session["active"].on {
                        Button(session["entries_paused"].on ? "Lanjutkan entri" : "Jeda entri") {
                            let resume = session["entries_paused"].on
                            model.confirm(resume ? "Lanjutkan entri Demo?" : "Jeda entri Demo?",
                                          "\(name). Posisi terbuka tetap memakai SL/TP broker.", resume ? "Lanjutkan" : "Jeda") {
                                model.act("Sesi Demo", [resume ? "demo-resume" : "demo-pause"])
                            }
                        }.buttonStyle(Press())
                        Button("Akhiri sesi Demo") { model.act("Mengakhiri sesi Demo", ["demo-end"]) }.buttonStyle(Press(danger: true))
                    } else {
                        Button("Izinkan sesi Demo…") {
                            // The launcher asks with the owner policy's own account, limits and end.
                            model.act("Memulai sesi Demo", ["demo-start"])
                        }.buttonStyle(Press()).disabled(!ready || sessionOn || !(capable && ea["order_code"].on))
                    }
                    Button("Atur di Website") { openTab("auto-trading") }.buttonStyle(Press()).disabled(!up)
                }.disabled(!idle)
            }
        }
    }

    func check(_ text: String, _ ok: Bool) -> some View {
        Label(text, systemImage: ok ? "checkmark.circle.fill" : "minus.circle").font(.caption)
            .foregroundColor(ok ? good : dim).accessibilityLabel("\(text): \(ok ? "ya" : "belum")")
    }

    func openTab(_ tab: String) {
        if let url = URL(string: (doc["url"].text ?? "") + "#" + tab) { NSWorkspace.shared.open(url) }
    }

    // D. Smart Alerts -----------------------------------------------------------

    var alerts: some View {
        let item = doc["alerts"]
        let native = item["native"]
        let ready = item["readiness"]
        return Panel(title: "Smart Alerts", badge: native["active"].on ? ("Izin aktif", gold) : ("Pengiriman mati", dim)) {
            Row(name: "Tercatat di aplikasi", value: "\(item["summary"]["total"].int ?? 0) · \(item["summary"]["unread"].int ?? 0) belum dibaca")
            Row(name: "Ponsel", value: ready["handset_verified_at"].exists ? "terkonfirmasi \(ready["handset_verified_at"].wib)"
                : item["paired"].on ? "dipasangkan, belum terkonfirmasi" : "belum dipasangkan")
            Row(name: "Uji terakhir", value: say(item["last_test"]["state"].text))
            Row(name: "Izin pengiriman", value: native["active"].on
                ? "\(native["scope"].text == "MOBILE_ALERTS_BOUNDED" ? "maks \(native["max_messages"].int ?? 0) peringatan" : "satu pesan uji") · sampai \(native["deadline_utc"].wib)" : "tidak ada")
            DisclosureGroup("Kesiapan pengiriman") {
                VStack(alignment: .leading, spacing: 3) {
                    ForEach(Array(ready["gates"].list.enumerated()), id: \.offset) { _, gate in
                        check(say(gate["code"].text), gate["state"].text == "PASS")
                    }
                    ForEach(native["preflight"].words, id: \.self) { Text(say($0)).font(.caption).foregroundColor(gold) }
                }.frame(maxWidth: .infinity, alignment: .leading)
            }.font(.callout)
            HStack {
                Button("Pengaturan") { openTab("peringatan") }.buttonStyle(Press()).disabled(!up)
                Button("Uji satu pesan…") { model.act("Panduan uji notifikasi", ["mobile-guide"]) }
                    .buttonStyle(Press()).disabled(!up || (!native["active"].on && !native["preflight"].list.isEmpty))
                if native["active"].on {
                    Button("Cabut") { model.act("Mencabut izin notifikasi", ["mobile-revoke"]) }.buttonStyle(Press(danger: true))
                }
            }.disabled(!idle)
            if !native["active"].on {
                HStack {
                    Picker("", selection: $deliveryHours) { ForEach([1, 4, 8, 24], id: \.self) { Text("\($0) jam") } }.frame(width: 95)
                    Picker("", selection: $messages) { ForEach([5, 10, 25, 50], id: \.self) { Text("\($0) pesan") } }.frame(width: 110)
                    Button("Izinkan pengiriman…") { deliver(item["opted_in"].words) }.buttonStyle(Press())
                        .disabled(!idle || !up || item["opted_in"].list.isEmpty || !native["preflight"].list.isEmpty)
                }
            }
        }
    }

    func deliver(_ chosen: [String]) {
        let kinds = chosen.filter { $0 != "NO_TRADE_SUMMARY" }
        model.confirm("Izinkan pengiriman notifikasi berkelanjutan?", """
            Akun: \(name)
            Dikirim ke MT5 Mobile: \(kinds.count) jenis peringatan yang Anda pilih di website, paling banyak \(messages) pesan (pengulangan dihitung).
            Berakhir otomatis setelah \(deliveryHours) jam. Tidak ada order.
            Dimulai dengan satu pesan uji yang harus Anda konfirmasi. Setelah host dimulai ulang, ID harus dimasukkan lagi.
            Cabut: tombol Cabut, Penghentian Darurat, atau Hentikan VSignal.
            """, "Izinkan") {
            model.act("Menyiapkan pengiriman", ["notify-start", "\(deliveryHours)", "\(messages)"] + kinds)
        }
    }

    // E. System -----------------------------------------------------------------

    var system: some View {
        let sys = doc["system"]
        return Panel(title: "Sistem", badge: up ? ("Berjalan", good) : ("Berhenti", bad)) {
            Row(name: "Runtime", value: String((sys["runtime_sha"].text ?? "—").prefix(12)))
            Row(name: "Aplikasi", value: sys["app_differs"].flag.map { $0 ? "berbeda dari runtime" : "sama dengan runtime" } ?? "—",
                color: sys["app_differs"].on ? bad : .white)
            if let halted = sys["halted"].text, !halted.isEmpty {
                Row(name: "Penjadwal", value: "berhenti: \(halted)", color: bad)
                Button("Pulihkan penjadwal") {
                    model.confirm("Pulihkan penjadwal?", "Penjadwal berhenti setelah beberapa kegagalan berturut-turut. Riwayat tetap tersimpan; tidak ada sesi yang dimulai.",
                                  "Pulihkan") { model.act("Memulihkan penjadwal", ["scheduler-recover"]) }
                }.buttonStyle(Press()).disabled(!idle || sessionOn)
            }
            HStack {
                Button(up ? "Periksa ulang layanan" : "Mulai VSignal") { model.act("Memulai VSignal", ["start"]) }.buttonStyle(Press(strong: !up))
                Button("Hentikan VSignal") {
                    model.confirm("Hentikan VSignal?", "Mengakhiri sesi berkelanjutan, sesi Demo, dan izin notifikasi yang terbuka, lalu menghentikan layanan. Posisi terbuka tidak ditutup; terminal MT5 tetap berjalan.",
                                  "Hentikan") { model.act("Menghentikan VSignal", ["stop"]) }
                }.buttonStyle(Press()).disabled(!up)
            }.disabled(!idle)
        }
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
            alert.messageText = "Ini bukan VSignal yang terpasang"
            alert.informativeText = "Buka VSignal dari folder Applications di folder pengguna Anda."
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
        window.title = "VSignal"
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
        sub.addItem(withTitle: "Tampilkan VSignal", action: #selector(reopen), keyEquivalent: "0").target = self
        sub.addItem(withTitle: "Tutup jendela", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        sub.addItem(withTitle: "Minimalkan", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        sub.addItem(.separator())
        sub.addItem(withTitle: "Tutup panel (sesi tetap berjalan)", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        app.submenu = sub
        main.addItem(app)
        NSApp.mainMenu = main
    }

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
