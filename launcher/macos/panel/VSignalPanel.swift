// VSignal control panel. One window over the existing launcher: it holds no state, setting or
// authorization of its own. Every figure comes from `vsignal-launcher panel-status`, every
// action is a launcher command. Closing the window ends nothing.

import AppKit
import CryptoKit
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
    "HOST_ENROLLED": "Mac ini terhubung ke akun", "TERMINAL_FRESH": "Terminal akun Demo tersambung dan segar",
    "CAPABLE": "Spesifikasi broker mendukung", "POLICY": "Izin Demo pemilik berlaku", "SETTINGS": "Pengaturan dalam batas izin",
    "MONITORING_APPROVAL": "Persetujuan pemantauan berlaku", "EA": "EA VSignal siap",
    "RECONCILED": "Posisi broker cocok dengan catatan", "NO_READ_ONLY_SESSION": "Tidak ada sesi baca saja",
    "TRADER_NOT_UP": "komponen trading belum menyala", "HUB_MISSING": "EA VSignal belum terpasang; pilih Perbarui ke satu EA di Broker & Akun",
    "HUB_NOT_READY": "EA VSignal belum terdaftar untuk akun ini", "HUB_WRONG_ACCOUNT": "terminal masuk ke akun lain atau bukan Demo",
    "HUB_OUTDATED": "versi lama; dapat diperbarui", "TERMINAL_OFFLINE": "terminal tidak tersambung ke broker",
    "ALGO_TRADING_OFF": "nyalakan tombol Algo Trading di toolbar MT5",
    "UPGRADE": "Perbarui ke satu EA", "WAIT_DATA": "Menunggu data terminal",
    "SYMBOL_NOT_TRADABLE": "simbol tidak dapat diperdagangkan atau komisi belum diisi",
    "FOREIGN_POSITION": "ada posisi yang bukan milik VSignal; tutup atau pindahkan sendiri",
    "LEDGER_POSITION_MISSING": "menunggu riwayat broker untuk posisi yang sudah tertutup",
    "TERMINAL_NOT_FRESH": "terminal belum segar", "NOT_DEMO": "terminal melaporkan akun ini BUKAN Demo",
    "REAL_ACCOUNT": "akun ini bukan Demo; akun uang sungguhan ditolak", "BOOK_INVALID": "laporan terminal tidak valid",
    "CURRENCY_NOT_USD": "mata uang akun harus USD", "TICK_VALUE_MISMATCH": "nilai tick tidak cocok (akun cent atau simbol berbeda)",
    "MARGIN_UNKNOWN": "margin simbol tidak dilaporkan", "SESSIONS_UNKNOWN": "jam perdagangan tidak dilaporkan",
    "FILLING_OR_EXECUTION_MODE": "mode pengisian order broker tidak didukung (perlu IOC atau FOK)",
    "NOT_LOGGED_IN": "terminal belum masuk ke akun", "NO_GOLD_SYMBOL": "simbol emas tidak ditemukan",
    "CLOCK_UNKNOWN": "jam server belum dapat dipastikan; tunggu harga emas bergerak", "SYMBOL_NAME": "nama simbol tidak didukung",
    "ENGINE_LOST": "engine terputus", "HOST_LOST": "host terputus", "TERMINAL_LOST": "terminal terputus",
    "RESUME_REFUSED": "belum dapat dilanjutkan", "REJECTED": "ditolak", "UNCERTAIN": "belum pasti", "NOT_PLACED": "tidak terkirim",
    "REFUSED_BY_ADAPTER": "ditolak sebelum dikirim", "ATTEMPTED": "dicoba", "RESERVED": "dipesan",
    "OPEN_TERMINAL": "Buka terminal", "LOGIN_AND_DISCOVER": "Masuk ke akun Demo", "CHOOSE_SYMBOL": "Pilih simbol emas",
    "ATTACH_EA": "Pasang EA VSignal", "APPROVE_MONITORING": "Setujui pemantauan", "FINISH": "Hubungkan akun",
    "DEMO_POLICY_PRESENT": "izin Demo masih ada", "ACCOUNT_SELECTED": "akun sedang dipilih",
    "ORDER_CAPABILITY_PRESENT": "ada izin order; pilih 'juga saat Auto Trading'",
    "OWNER_SWITCHED_TO_DEMO": "beralih ke Auto Trading Demo",
    "EMERGENCY_STOP": "Emergency Stop", "AGENT_START_FAILED": "host gagal dimulai", "ARM_REFUSED": "syarat Auto Trading belum terpenuhi",
    "STARTUP_FAILED": "gagal dimulai", "STARTUP_TIMEOUT": "terlalu lama dimulai", "GRANT_INVALID": "izin sesi tidak berlaku lagi",
    "EXECUTION_AUTHORIZATION_CONFIGURED": "izin order muncul saat sesi baca saja",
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
                if self.message.isEmpty { self.message = "Status tidak dapat dibaca. " + self.last(text) }
                return
            }
            self.failed = false
            self.doc = Doc(parsed)
            // After an authorization ended, the matching build is put back without being asked.
            if self.doc["system"]["build_pending"].on, self.busy == nil,
               !self.doc["trading"]["demo"]["session"]["active"].on,
               Date().timeIntervalSince(self.adapted) > 120 {
                self.adapted = Date()
                self.act("Memulihkan versi biasa", ["start"])
            }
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
                    Menu("") {
                        Button("Ganti nama…") { newName = item["label"].text ?? ""; naming = item["id"].text }
                        if !item["active"].on && !item["first"].on {
                            Button("Hapus dari daftar…") {
                                model.confirm("Hapus \(item["label"].text ?? "akun ini")?", "Akun dan koneksi terminalnya dilepas dari VSignal. Riwayat, catatan order, dan folder terminal tetap tersimpan di Mac ini. Ditolak bila masih ada posisi, order belum pasti, sesi, atau izin Demo.",
                                              "Hapus dari daftar") { model.act("Menghapus akun", ["broker-remove", item["id"].text ?? ""]) }
                            }
                        }
                    }.menuStyle(.borderlessButton).frame(width: 24).disabled(!idle).accessibilityLabel("Kelola akun")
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
            if let id = naming {
                HStack {
                    TextField("Nama akun", text: $newName).textFieldStyle(.roundedBorder)
                    Button("Simpan") { model.act("Mengganti nama", ["broker-rename", id, newName]); naming = nil }.buttonStyle(Press(strong: true))
                    Button("Batal") { naming = nil }.buttonStyle(Press())
                }
            }
            HStack {
                Button("Tambah akun broker…") { adding = true }.buttonStyle(Press(strong: true)).disabled(!up)
                Button("Buka terminal") { model.act("Membuka terminal", ["broker-open", doc["profile"].text ?? ""]) }
                    .buttonStyle(Press()).disabled(!idle || doc["services"]["terminal"].on)
                Button("Putuskan…") {
                    model.confirm("Putuskan \(account["label"].text ?? "akun ini")?", "Host Mac ini tidak lagi membaca terminal akun ini. Riwayat tetap ada. Sambungkan lagi lewat Mulai pemantauan. Ditolak bila ada sesi atau izin Demo.",
                                  "Putuskan") { model.act("Memutuskan akun", ["broker-disconnect"]) }
                }.buttonStyle(Press()).disabled(!idle || sessionOn)
            }
            ForEach(Array(doc["onboarding"]["terminals"].list.filter { $0["step"].text != "READY" && ($0["account_id"].exists || $0["server"].exists) }.enumerated()), id: \.offset) { _, item in
                HStack {
                    Label("\(item["label"].text ?? item["server"].text ?? item["name"].text ?? ""): \(say(item["step"].text))", systemImage: "arrow.right.circle")
                        .font(.caption).foregroundColor(gold)
                    Spacer()
                    Button("Lanjutkan") { adding = true }.buttonStyle(Press()).disabled(!up)
                }
            }
            Divider().overlay(line)
            Row(name: "Saldo", value: "\(terminal["balance"].text ?? "—") \(terminal["currency"].text ?? "")")
            Row(name: "Simbol emas", value: terminal["symbol"].text ?? "—")
            Row(name: "Jenis akun", value: account["local"]["is_demo"].flag.map { $0 ? "Demo (dilaporkan terminal)" : "BUKAN Demo" } ?? "belum dilaporkan")
            if account["local"]["spec"].exists {
                let spec = account["local"]["spec"]
                Row(name: "Spesifikasi", value: "lot \(trim(spec["volume_min"].text))–\(trim(spec["volume_max"].text)) · langkah \(trim(spec["volume_step"].text)) · spread \(account["local"]["spread"].text ?? "—") · leverage 1:\(account["local"]["leverage"].text ?? "—")")
            }
            Row(name: "Data terakhir", value: account["local"]["read_at_utc"].wib)
            Row(name: "Persetujuan pemantauan", value: doc["monitoring_policy_until"].exists ? "sampai \(doc["monitoring_policy_until"].wib)" : "—")
            if account["local"]["fresh"].on {
                Button("Perbarui persetujuan 7 hari…") {
                    model.confirm("Setujui pemantauan baca saja 7 hari?", "Akun: \(name)\nVSignal boleh membaca candle M15/H1 yang selesai dari terminal ini dalam sesi yang Anda mulai sendiri. Batas spread pengamatan 0.50. Jam server diukur ulang dari harga yang bergerak. Tidak memulai sesi dan tidak mengizinkan order.",
                                  "Setujui") { model.act("Menyetujui pemantauan", ["monitoring-approve", "0.50", "7"]) }
                }.buttonStyle(Press()).disabled(!idle || sessionOn)
            }
            Row(name: "Terminal broker", value: doc["profile"].text ?? "—")
            Row(name: "EA VSignal", value: (doc["hub"]["problem"].text ?? "").isEmpty ? "satu EA aktif" : say(doc["hub"]["problem"].text),
                color: (doc["hub"]["problem"].text ?? "").isEmpty ? .white : gold)
            if ["HUB_MISSING", "HUB_OUTDATED"].contains(doc["hub"]["problem"].text ?? ""), account["local"]["fresh"].on {
                Button("Perbarui ke satu EA…") {
                    model.confirm("Perbarui terminal ini ke satu EA?", "\(name). EA lama (baca, trader, notifikasi, candle) diganti satu EA VSignal yang mengatur semuanya sendiri. Terminal akun ini dimulai ulang; akun lain tidak tersentuh. File, preset, dan grafik lama dicadangkan. Tidak ada order dan tidak ada sesi yang dimulai. Algo Trading tetap dapat Anda matikan di MetaTrader.",
                                  "Perbarui") { model.act("Memperbarui terminal", ["broker-upgrade"]) }
                }.buttonStyle(Press(strong: true)).disabled(!idle || sessionOn)
            }
            Row(name: "Aplikasi terminal", value: doc["services"]["terminal"].flag.map { $0 ? "terbuka" : "tidak terbuka" } ?? "—")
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
        let demoOn = doc["trading"]["demo"]["session"]["active"].on
        model.confirm("Izinkan pemantauan \(hours) jam?", (demoOn ? "Sesi Demo yang sedang berjalan DIAKHIRI dahulu.\n" : "") + """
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
        let active = session["active"].on
        let steps = demo["readiness"].list
        let ready = !steps.isEmpty && steps.allSatisfy { $0["ok"].on } && demo["summary"].exists && up
        let state: (String, Color) = !active ? ("Mati", dim)
            : session["entries_paused"].on ? ("Dijeda", gold)
            : session["armed"].on ? ("Aktif", good) : ("Tidak bersenjata", bad)
        return Panel(title: "Auto Trading Demo", badge: state) {
            Row(name: "Kill switch", value: item["kill_switch"].on ? "ON (tidak ada entri)" : "OFF", color: item["kill_switch"].on ? .white : gold)
            Row(name: "Pengaturan", value: "\(say(settings["direction"].text)) · \((settings["auto_timeframes"].words).joined(separator: "/")) · lot \(settings["lot_mode"].text == "MANUAL" ? settings["manual_lot"].text ?? "—" : settings["lot_mode"].text == "AUTO_COMPOUND" ? "otomatis" : "persen risiko") · maks \(settings["max_concurrent"].text ?? "—") posisi")
            if settings["exit_mode"].text == "NONE" {
                Label("TANPA SL/TP: broker tidak membatasi kerugian.", systemImage: "exclamationmark.triangle.fill").font(.caption).foregroundColor(bad)
            }
            Row(name: "Izin Demo", value: policy.exists
                ? "lot \(policy["max_lot"].text ?? "—") · rugi harian \(policy["max_daily_loss"].text ?? "—") · \(policy["current"].on ? "sampai \(policy["valid_until_utc"].wib)" : "berakhir")" : "belum ada")
            if active {
                Row(name: "Sesi sampai", value: "\(session["deadline_utc"].wib) · \(session["minutes_left"].text ?? "0") menit lagi")
                if let why = session["paused_reason"].text {
                    Label("Dijeda otomatis: \(say(why)). Periksa, lalu Lanjutkan.", systemImage: "pause.circle").font(.caption).foregroundColor(gold)
                }
            }
            Row(name: "Hari ini", value: "\(item["day"]["entries"].text ?? "0") entri · TP \(item["day"]["targets"].text ?? "0") · SL \(item["day"]["stops"].text ?? "0") · \(item["day"]["realized"].text ?? "0")")
            ForEach(Array(item["positions"].list.enumerated()), id: \.offset) { _, row in
                Row(name: "Posisi \(row["direction"].text ?? "") \(row["lot"].text ?? "")", value: "entry \(row["entry"].text ?? "—") · SL \(row["sl"].text ?? "—") · TP \(row["tp"].text ?? "—")")
            }
            if !active, (item["managed_open"].int ?? 0) > 0 {
                Label("Posisi VSignal terbuka di luar sesi: SL/TP tetap di broker dan hasilnya dicatat, tetapi penutupan 24 jam dan penjagaan tanpa SL/TP menunggu sesi berikutnya.", systemImage: "exclamationmark.triangle").font(.caption).foregroundColor(gold)
                    .fixedSize(horizontal: false, vertical: true)
            }
            let latest = item["latest"]
            if latest["attempt"].exists {
                Row(name: "Percobaan terakhir", value: "\(latest["attempt"]["timeframe"].text ?? "") \(latest["attempt"]["direction"].text ?? "") · \(say(latest["attempt"]["outcome"].text)) · \(latest["attempt"]["claimed"].wib)")
            }
            if let refusal = latest["refusal"].text {
                Row(name: "Penolakan EA terakhir", value: refusal, color: gold)
            }
            ForEach(Array(item["uncertain"].list.enumerated()), id: \.offset) { _, row in
                HStack {
                    Label("Hasil belum pasti: \(row["timeframe"].text ?? "") \(row["direction"].text ?? "") \(row["lot"].text ?? "") · \(row["created"].wib)", systemImage: "questionmark.circle").font(.caption).foregroundColor(bad)
                    Spacer()
                    Button("Selesaikan…") {
                        model.confirm("Order ini tidak ada di MetaTrader?", "Periksa tab Trade dan History di MetaTrader. Lanjutkan HANYA bila tidak ada posisi atau deal untuk order ini. VSignal memeriksa ulang riwayat broker dan menolak bila menemukannya. Tidak ada order yang dikirim ulang.",
                                      "Sudah saya periksa") { model.act("Menyelesaikan hasil", ["demo-resolve", row["intent_id"].text ?? ""]) }
                    }.buttonStyle(Press()).disabled(!idle)
                }
            }
            if active, !item["limits"]["timeframes"].exists { EmptyView() } else if active {
                ForEach(session["timeframes"].words, id: \.self) { frame in
                    ForEach(Array(item["limits"]["timeframes"][frame]["blocks"].list.prefix(3).enumerated()), id: \.offset) { _, block in
                        Text("\(frame) terblokir · \(block["gate"].text ?? ""): \(block["detail"].text ?? "")").font(.caption).foregroundColor(gold)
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
                    Text("Mulai sesi Demo akan mengakhiri dahulu: " + first.map { $0 == "MONITORING" ? "pemantauan baca saja" : "izin notifikasi yang tidak mencakup Auto Trading" }.joined(separator: ", ") + ". Anda menyetujuinya di satu pertanyaan.")
                        .font(.caption).foregroundColor(gold).fixedSize(horizontal: false, vertical: true)
                }
                if let refusal = demo["refusal"].text, steps.allSatisfy({ $0["ok"].on }) {
                    Text(refusal).font(.caption).foregroundColor(gold)
                }
            }
            HStack {
                if active {
                    Button(session["entries_paused"].on || !session["armed"].on ? "Lanjutkan" : "Jeda") {
                        let go = session["entries_paused"].on || !session["armed"].on
                        model.confirm(go ? "Lanjutkan entri Demo?" : "Jeda entri Demo?",
                                      go ? "\(name). VSignal merekonsiliasi posisi dengan broker dahulu. Entri baru hanya untuk sinyal yang memenuhi syarat sampai \(session["deadline_utc"].wib)."
                                         : "\(name). Tidak ada entri baru. Posisi terbuka tetap dikelola.", go ? "Lanjutkan" : "Jeda") {
                            model.act("Sesi Demo", [go ? "demo-resume" : "demo-pause"])
                        }
                    }.buttonStyle(Press(strong: true))
                    Button("Akhiri sesi") {
                        model.confirm("Akhiri sesi Demo?", "Izin dihapus dan kill switch ON. Posisi terbuka TIDAK ditutup: SL/TP tetap di broker\(settings["exit_mode"].text == "NONE" ? ", tetapi posisi tanpa SL/TP tidak lagi dijaga VSignal" : ""). Layanan dimulai ulang.",
                                      "Akhiri") { model.act("Mengakhiri sesi Demo", ["demo-end"]) }
                    }.buttonStyle(Press(danger: true))
                } else {
                    Picker("", selection: $minutes) { ForEach([30, 60, 90, 240, 480, 1440], id: \.self) { Text($0 < 120 ? "\($0) menit" : "\($0 / 60) jam") } }.frame(width: 105)
                    // The launcher shows the owner policy's own account, limits and end, and asks.
                    Button("Mulai sesi Demo…") { startDemo() }
                        .buttonStyle(Press(strong: true)).disabled(!ready || minutes > (policy["max_session_minutes"].int ?? 0))
                    Button(policy["current"].on ? "Ubah izin…" : "Beri izin Demo…") { authorizing = true }
                        .buttonStyle(Press()).disabled(!up || !account["local"]["fresh"].on)
                    if policy.exists {
                        Button("Cabut izin") {
                            model.confirm("Cabut izin Demo?", "\(name). Tidak ada sesi Demo baru sampai Anda memberi izin lagi. EA VSignal tetap terpasang sebagai pembaca.",
                                          "Cabut") { model.act("Mencabut izin Demo", ["demo-revoke"]) }
                        }.buttonStyle(Press(danger: true))
                    }
                }
            }.disabled(!idle)
            HStack {
                Button("Atur di Website") { openTab("auto-trading") }.buttonStyle(Press())
                Button("Kinerja") { openTab("kinerja") }.buttonStyle(Press())
            }.disabled(!up)
            Text("Hanya akun Demo. Order uang sungguhan tidak tersedia.").font(.caption).foregroundColor(dim)
        }
    }

    /// The launcher words the question from the account's own policy; it is asked here, in this
    /// window, and the start names the exact text that was shown.
    func startDemo() {
        model.busy = "Menyiapkan pertanyaan"
        model.call(["demo-summary", "\(minutes)"]) { _, text in
            model.busy = nil
            let row = text.split(separator: "\n").last(where: { $0.hasPrefix("{") }).map(String.init) ?? "{}"
            let answer = Doc((try? JSONSerialization.jsonObject(with: Data(row.utf8))) ?? [:])
            guard let question = answer["confirmation"].text else {
                model.message = "Sesi Demo belum dapat dimulai. " + (answer["refused"].text ?? "Status tidak dapat dibaca.")
                return
            }
            let shown = SHA256.hash(data: Data(question.utf8)).map { String(format: "%02x", $0) }.joined()
            model.confirm("Izinkan sesi Demo?", question, "Izinkan sesi Demo") {
                model.act("Memulai sesi Demo", ["demo-start", "\(minutes)", shown])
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
            Row(name: "MetaQuotes ID", value: item["paired"].on ? "tersimpan ••••\(item["id_suffix"].text ?? "")" : "belum")
            Row(name: "Bukti di ponsel", value: ready["handset_verified_at"].exists ? "terkonfirmasi \(ready["handset_verified_at"].wib)" : "belum")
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
                Button("Jenis & MetaQuotes ID") { openTab("peringatan") }.buttonStyle(Press()).disabled(!up)
                if !ready["handset_verified_at"].exists || native["scope"].text == "MOBILE_TEST_ONLY" {
                    Button("Uji satu pesan…") { model.act("Panduan uji notifikasi", ["mobile-guide"]) }
                        .buttonStyle(Press()).disabled(!up || doc["trading"]["demo"]["session"]["active"].on || (!native["active"].on && !native["preflight"].list.isEmpty))
                }
                if native["active"].on {
                    Button("Cabut") { model.act("Mencabut izin notifikasi", ["mobile-revoke"]) }.buttonStyle(Press(danger: true))
                }
            }.disabled(!idle)
            if !native["active"].on {
                HStack {
                    Picker("", selection: $deliveryHours) { ForEach([1, 4, 8, 24], id: \.self) { Text("\($0) jam") } }.frame(width: 95)
                    Picker("", selection: $messages) { ForEach([5, 10, 25, 50], id: \.self) { Text("\($0) pesan") } }.frame(width: 110)
                    Button("Izinkan pengiriman…") { deliver(item["opted_in"].words) }.buttonStyle(Press())
                        .disabled(!idle || !up || item["opted_in"].list.isEmpty
                            || !native[beside ? "preflight_beside" : "preflight"].list.isEmpty)
                }
                Toggle("Juga saat Auto Trading Demo", isOn: $beside).font(.callout)
                let why = item["opted_in"].list.isEmpty ? "Pilih jenis peringatan dahulu di Jenis & MetaQuotes ID."
                    : native[beside ? "preflight_beside" : "preflight"].words.joined(separator: ". ")
                if !why.isEmpty { Text(why).font(.caption).foregroundColor(gold).fixedSize(horizontal: false, vertical: true) }
            }
        }
    }

    func deliver(_ chosen: [String]) {
        let kinds = chosen.filter { $0 != "NO_TRADE_SUMMARY" }
        model.confirm("Izinkan pengiriman notifikasi berkelanjutan?", """
            Akun: \(name)
            Dikirim ke MT5 Mobile: \(kinds.count) jenis peringatan yang Anda pilih di website, paling banyak \(messages) pesan (pengulangan dihitung).
            Berakhir otomatis setelah \(deliveryHours) jam. Izin ini tidak mengizinkan order.\(beside ? " Tetap berlaku saat sesi Demo berjalan, lewat EA notifikasi terpisah." : " Berakhir bila sesi Demo dimulai.")
            \(doc["alerts"]["readiness"]["handset_verified_at"].exists ? "Ponsel sudah terbukti; tidak ada uji ulang." : "Dimulai dengan satu pesan uji yang Anda konfirmasi.")\(doc["trading"]["demo"]["session"]["active"].on ? "\nLayanan dimulai ulang sebentar; entri Demo dilanjutkan sendiri setelah rekonsiliasi." : "")
            Cabut: tombol Cabut, Penghentian Darurat, atau Hentikan VSignal.
            """, "Izinkan") {
            model.act("Menyiapkan pengiriman", ["notify-start", "\(deliveryHours)", "\(messages)", beside ? "1" : "0"] + kinds)
        }
    }

    // E. System -----------------------------------------------------------------

    var system: some View {
        let sys = doc["system"]
        return Panel(title: "Sistem", badge: up ? ("Berjalan", good) : ("Berhenti", bad)) {
            Row(name: "Runtime", value: String((sys["runtime_sha"].text ?? "—").prefix(12)))
            Row(name: "Aplikasi", value: sys["app_differs"].flag.map { $0 ? "berbeda dari runtime" : "sama dengan runtime" } ?? "—",
                color: sys["app_differs"].on ? bad : .white)
            Row(name: "Kemampuan versi berjalan", value: sys["build"].words.isEmpty ? "baca saja" : sys["build"].words.map { $0 == "demo" ? "order Demo" : "notifikasi" }.joined(separator: " + "))
            Row(name: "Pemulihan otomatis", value: sessionOn ? "aktif untuk sesi pemantauan" : doc["trading"]["demo"]["session"]["active"].on ? "sesi Demo: dijeda, lanjut hanya oleh Anda" : "tidak ada sesi")
            if sys["build_pending"].on {
                Label("Versi berjalan belum sesuai izin saat ini.", systemImage: "arrow.triangle.2.circlepath").font(.caption).foregroundColor(gold)
                Button("Sesuaikan versi") { model.act("Menyesuaikan versi", ["start"]) }.buttonStyle(Press()).disabled(!idle)
            }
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
            Text("Tambah akun broker Demo").font(.title3.bold()).foregroundColor(gold)
            Text("Setiap akun memakai terminal MT5 terpisah. Anda masuk sendiri di terminal itu; kata sandi tidak pernah sampai ke VSignal. Akun baru mulai kosong, mati, dan tanpa izin.")
                .font(.callout).foregroundColor(dim).fixedSize(horizontal: false, vertical: true)
            HStack {
                TextField("Nama akun, misalnya Broker Baru Demo", text: $label).textFieldStyle(.roundedBorder)
                Button("Siapkan terminal") { model.act("Menyiapkan terminal", ["broker-add", slug, label]); label = "" }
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
                Button("Tutup") { close() }.buttonStyle(Press())
            }
        }
        .padding(20).frame(width: 640, height: 560).background(ink).foregroundColor(.white)
        .onReceive(Timer.publish(every: 5, on: .main, in: .common).autoconnect()) { _ in model.refresh() }
    }

    @ViewBuilder func terminal(_ item: Doc) -> some View {
        let name = item["name"].text ?? ""
        let step = item["step"].text ?? ""
        let found = item["found"]
        Panel(title: item["label"].text ?? item["server"].text ?? name, badge: step == "READY" ? ("Tersambung", good) : (say(step), gold)) {
            if found.exists && step == "CHOOSE_SYMBOL" {
                Row(name: "Broker", value: "\(found["company"].text ?? "—") · \(found["server"].text ?? "—")")
                Row(name: "Akun", value: "\(found["login_masked"].text ?? "—") · \(found["kind"].text ?? "—") · \(found["currency"].text ?? "—") · 1:\(found["leverage"].text ?? "—") · \(found["hedging"].on ? "hedging" : "netting")",
                    color: found["kind"].text == "DEMO" ? .white : bad)
                ForEach(found["refusals"].words, id: \.self) { Text("Belum didukung: \(say($0))").font(.caption).foregroundColor(bad) }
                ForEach(Array(found["symbols"].list.enumerated()), id: \.offset) { _, symbol in
                    HStack {
                        VStack(alignment: .leading) {
                            Text(symbol["symbol"].text ?? "").font(.callout.bold())
                            Text(symbol["refusals"].words.isEmpty ? "spread \(symbol["spread"].text ?? "—")" : symbol["refusals"].words.map { say($0) }.joined(separator: ", "))
                                .font(.caption).foregroundColor(symbol["refusals"].words.isEmpty ? dim : bad)
                        }
                        Spacer()
                        Button("Pakai simbol ini") {
                            model.confirm("Daftarkan akun ini?", "\(found["server"].text ?? "") \(found["login_masked"].text ?? "") · \(symbol["symbol"].text ?? "")\nHanya pengamatan sampai Anda memberi izin lain.", "Daftarkan") {
                                model.act("Mendaftarkan akun", ["broker-bind", name, symbol["symbol"].text ?? ""])
                            }
                        }.buttonStyle(Press()).disabled(!idle || !symbol["refusals"].words.isEmpty)
                    }
                }
            }
            switch step {
            case "OPEN_TERMINAL":
                Text("Buka terminal terpisah akun ini.").font(.callout)
                open(name)
            case "LOGIN_AND_DISCOVER":
                Text("1. Di terminal: File > Login to Trade Account, masuk ke akun DEMO Anda.\n2. EA VSignal menyala sendiri. Bila belum ada wajah biru VSignal di grafik: Navigator > Expert Advisors, tarik VSignal ke satu grafik. Cukup sekali.\n3. Hasilnya muncul di sini dalam beberapa detik.")
                    .font(.callout).fixedSize(horizontal: false, vertical: true)
            case "ATTACH_EA":
                Text("Di terminal: Navigator > Expert Advisors, tarik VSignal ke satu grafik. Cukup sekali, tanpa file pengaturan. Status berubah sendiri saat data masuk.")
                    .font(.callout).fixedSize(horizontal: false, vertical: true)
                open(name)
            case "WAIT_DATA":
                Text("EA VSignal sudah aktif; menunggu data akun pertama. Pastikan terminal masuk ke akun Demo yang didaftarkan.").font(.callout).fixedSize(horizontal: false, vertical: true)
            case "UPGRADE":
                Text("Terminal ini masih memakai EA lama. Pilih akunnya, lalu Perbarui ke satu EA di Broker & Akun.").font(.callout).fixedSize(horizontal: false, vertical: true)
            case "APPROVE_MONITORING", "FINISH":
                Text("Setujui pemantauan baca saja 7 hari, hubungkan Mac ini, dan pilih akun ini. Tidak memulai sesi dan tidak mengizinkan order.").font(.callout).fixedSize(horizontal: false, vertical: true)
                HStack {
                    Text("Batas spread pengamatan").font(.callout)
                    TextField("", text: $spread).textFieldStyle(.roundedBorder).frame(width: 70)
                    Button("Setujui dan hubungkan") { model.act("Menghubungkan akun", ["broker-finish", name, spread, "7"]) }
                        .buttonStyle(Press(strong: true)).disabled(!idle || Decimal(string: spread) == nil)
                }
            default:
                Text("\(item["server"].text ?? "") \(item["symbol"].text ?? "") siap dipantau.").font(.callout).foregroundColor(dim)
            }
            if step != "READY" && step != "OPEN_TERMINAL" {
                Button("Salin ulang EA VSignal") { model.act("Memperbarui EA", ["broker-experts", name]) }.buttonStyle(Press()).disabled(!idle)
            }
        }
    }

    func open(_ name: String) -> some View {
        Button("Buka terminal") { model.act("Membuka terminal", ["broker-open", name]) }.buttonStyle(Press(strong: true)).disabled(!idle)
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
        ("max_lot", "Lot maksimum per order", "0.01"),
        ("max_concurrent", "Posisi bersamaan (1-2)", "2"),
        ("max_exposure_lots", "Total lot maksimum", "0.02"),
        ("max_cash_loss_per_order", "Rugi maksimum per order (USD)", "10"),
        ("max_daily_loss", "Rugi maksimum per hari (USD)", "20"),
        ("max_trades_per_day", "Entri maksimum per hari", "2"),
        ("max_spread", "Spread maksimum", "0.50"),
        ("deviation", "Toleransi harga (USD)", "0.50"),
        ("commission_per_lot", "Komisi broker per lot per sisi (USD), isi 0 bila tanpa komisi", ""),
        ("max_session_minutes", "Durasi sesi maksimum (menit)", "90"),
        ("valid_days", "Masa izin (hari, paling lama 31)", "7"),
    ]
    var account: Doc { model.doc["account"] }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Izin Auto Trading Demo").font(.title3.bold()).foregroundColor(gold)
            Text("\(account["label"].text ?? "") · \(account["local"]["server"].text ?? "—") \(account["local"]["login_masked"].text ?? "") · \(account["local"]["symbol"].text ?? "—")").font(.callout)
            Text("Batas tertinggi untuk akun ini saja. Pengaturan harian di website hanya dapat lebih ketat. Tidak ada order sebelum Anda memulai sesi.").font(.caption).foregroundColor(dim)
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
            Toggle("Izinkan entri TANPA SL/TP", isOn: $bare).font(.callout).foregroundColor(bare ? bad : .white)
            if bare {
                Text("Broker tidak membatasi kerugian. VSignal hanya menutup posisi pada batas rugi selama Mac, host, dan terminal menyala; kerugian dapat melewati batas.").font(.caption).foregroundColor(bad)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack {
                if model.busy != nil { ProgressView().controlSize(.small) }
                Text(model.message).font(.caption).foregroundColor(dim).lineLimit(3)
                Spacer()
                Button("Tutup") { close() }.buttonStyle(Press())
                Button("Beri izin…") { submit() }.buttonStyle(Press(strong: true)).disabled(model.busy != nil || (!m15 && !h1) || !valid)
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
        model.confirm("Beri izin Demo untuk akun ini?", "\(account["local"]["server"].text ?? "") \(account["local"]["login_masked"].text ?? "")\nLot maks \(values["max_lot"] ?? ""), posisi maks \(values["max_concurrent"] ?? ""), rugi per order \(values["max_cash_loss_per_order"] ?? ""), rugi harian \(values["max_daily_loss"] ?? ""), berlaku \(values["valid_days"] ?? "") hari.\nBelum ada order. Komponen trading hanya menyala selama sesi Demo yang Anda mulai.\(bare ? "\nTERMASUK entri TANPA SL/TP." : "")",
                      "Beri izin") { model.act("Memberi izin Demo", ["demo-authorize", text]) }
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
