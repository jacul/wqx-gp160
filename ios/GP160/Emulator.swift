import Foundation
import QuartzCore
import CoreGraphics

/// Owns the C emulator core and drives it from the display refresh.
@Observable
final class Emulator: NSObject {
    enum Status: Equatable {
        case needsFirmware
        case running
        case failed(String)
    }

    static let lcdWidth = Int(GP160_LCD_WIDTH)
    static let lcdHeight = Int(GP160_LCD_HEIGHT)
    static let touchHeight = Int(GP160_TOUCH_HEIGHT)

    private(set) var status: Status = .needsFirmware
    private(set) var frame: CGImage?
    /// Whether the core is running with the GP160 switched on; the iPhone stays awake while it is.
    private(set) var isOn = false
    var fastForward = false

    /// What the infrared link (通讯 on the device) is doing.
    struct Link: Equatable {
        enum State { case idle, waiting, queued, sending, receiving }
        var state = State.idle
        var name = ""     /* the file moving */
        var percent = 0
        var busy: Bool { state == .sending || state == .receiving }
    }

    /// How a link transfer ended; each one is new.
    struct LinkOutcome: Equatable {
        enum Result: Equatable {
            case sent
            case received(folder: String)
            case notSaved(String)
            case failed
        }
        let id = UUID()
        let name: String
        let result: Result
    }

    private(set) var link = Link()
    private(set) var linkOutcome: LinkOutcome?

    @ObservationIgnored private var machine: OpaquePointer?
    @ObservationIgnored private var displayLink: CADisplayLink?
    @ObservationIgnored private var lastTimestamp: CFTimeInterval = 0
    @ObservationIgnored private var cycleDebt = 0.0
    @ObservationIgnored private var pixels = [UInt8](repeating: 0, count: Emulator.lcdWidth * Emulator.lcdHeight)
    @ObservationIgnored private var lastPixels = [UInt8]()
    @ObservationIgnored private var lastLcdOn: Int32 = -1
    @ObservationIgnored private let audio = AudioOutput()
    @ObservationIgnored private var linkFinished: UInt32 = 0
    @ObservationIgnored private var lastReceived = LinkOutcome.Result.failed

    /// The firmware image lives in the app's Documents folder, which is visible in Finder
    /// file sharing and the Files app. The core can't ship with the copyrighted firmware.
    static var firmwareURL: URL {
        URL.documentsDirectory.appending(path: "gp160.obj")
    }

    /// User files (the NOR flash), saved next to the image like the desktop frontend does.
    static var flashURL: URL {
        URL.documentsDirectory.appending(path: "gp160.obj.nor")
    }

    /// The whole machine, saved when the app leaves the foreground so the next launch resumes.
    /// Delete it (through Finder or the Files app) to start the device afresh.
    static var stateURL: URL {
        URL.documentsDirectory.appending(path: "gp160.obj.state")
    }

    /// Files the device sends from 发送资料, one subfolder per device folder.
    static var receivedURL: URL {
        URL.documentsDirectory.appending(path: "GP160 received")
    }

    static let imageSize = 16 * 1024 * 1024 /* GP160_GGV_IMAGE_SIZE */

    override init() {
        super.init()
        startIfFirmwarePresent()
    }

    func startIfFirmwarePresent() {
        guard machine == nil, FileManager.default.fileExists(atPath: Self.firmwareURL.path) else { return }
        start()
    }

    /// Copy a user-picked firmware image into Documents and boot it.
    func importFirmware(from url: URL) {
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        do {
            let data = try Data(contentsOf: url)
            guard data.count == Self.imageSize else {
                status = .failed("That file is not a GP160 firmware image (expected 16 MiB).")
                return
            }
            try data.write(to: Self.firmwareURL, options: .atomic)
            stop()
            start()
        } catch {
            status = .failed("Could not import the firmware: \(error.localizedDescription)")
        }
    }

    private func start() {
        guard let data = try? Data(contentsOf: Self.firmwareURL) else {
            status = .needsFirmware
            return
        }
        guard let m = gp160_create() else {
            status = .failed("Out of memory.")
            return
        }
        let loaded = data.withUnsafeBytes { raw in
            gp160_load_ggv_image(m, raw.bindMemory(to: UInt8.self).baseAddress, raw.count)
        }
        guard loaded == 0 else {
            gp160_destroy(m)
            status = .failed("That file is not a GP160 firmware image.")
            return
        }

        var resumed = false
        if let state = try? Data(contentsOf: Self.stateURL) {
            resumed = state.withUnsafeBytes { gp160_load_state(m, $0.bindMemory(to: UInt8.self).baseAddress, $0.count) == 0 }
        }
        if !resumed {
            var size = 0
            if let nor = gp160_nor(m, &size), let saved = try? Data(contentsOf: Self.flashURL), saved.count == size {
                saved.copyBytes(to: nor, count: size)
            }
            gp160_reset(m)
        }

        gp160_set_link_receiver(m, { user, file in
            guard let user, let file else { return }
            let emulator = Unmanaged<Emulator>.fromOpaque(user).takeUnretainedValue()
            let copy = ReceivedFile(file.pointee)
            MainActor.assumeIsolated { emulator.save(received: copy) } /* the core calls from tick, on the main thread */
        }, Unmanaged.passUnretained(self).toOpaque())
        var info = gp160_link_status()
        gp160_get_link_status(m, &info)
        linkFinished = info.finished

        machine = m
        status = .running
        setActive(true)
    }

    private func stop() {
        setActive(false)
        if let m = machine { gp160_destroy(m) }
        machine = nil
    }

    /// Pause emulation (and save user files) when the app leaves the foreground.
    func setActive(_ active: Bool) {
        if active, machine == nil {
            startIfFirmwarePresent() /* the image may have been added through Finder file sharing */
            return
        }
        if active {
            guard displayLink == nil else { return }
            if let m = machine { audio.start(machine: m) }
            lastTimestamp = 0
            let link = CADisplayLink(target: self, selector: #selector(tick(_:)))
            link.add(to: .main, forMode: .common)
            displayLink = link
        } else {
            displayLink?.invalidate()
            displayLink = nil
            isOn = false
            audio.stop()
            save()
        }
    }

    /// Save the user files and the whole machine.
    func save() {
        guard let m = machine else { return }
        var size = 0
        guard let nor = gp160_nor(m, &size) else { return }
        try? Data(bytes: nor, count: size).write(to: Self.flashURL, options: .atomic)
        var state = Data(count: gp160_state_size(m))
        let saved = state.withUnsafeMutableBytes { gp160_save_state(m, $0.bindMemory(to: UInt8.self).baseAddress, $0.count) == 0 }
        if saved { try? state.write(to: Self.stateURL, options: .atomic) }
    }

    /// Pen input in LCD pixels; y may extend into the soft-key strip below the LCD.
    func touch(down: Bool, x: Int, y: Int) {
        guard let m = machine else { return }
        gp160_touch(m, down ? 1 : 0, Int32(x), Int32(y))
    }

    func powerKey(down: Bool) {
        guard let m = machine else { return }
        gp160_power_key(m, down ? 1 : 0)
    }

    /// The buttons on the left side: a jog dial (turn up or down, press in to confirm) and 取消.
    enum SideKey {
        case up, confirm, down, cancel
    }

    func sideKey(_ key: SideKey, down: Bool) {
        guard let m = machine else { return }
        let code = switch key {
        case .up: GP160_KEY_UP
        case .confirm: GP160_KEY_CONFIRM
        case .down: GP160_KEY_DOWN
        case .cancel: GP160_KEY_CANCEL
        }
        gp160_key(m, Int32(code), down ? 1 : 0)
    }

    /// What came of picking a file to install.
    enum InstallResult {
        case installed(name: String, folder: String)
        case sending           /* it goes over the link; the link's progress shows the rest */
        case failed(String)    /* what to tell the user */
    }

    /// Install a .bin package (a game or other download) into the GP160, or a plain file: a program,
    /// a LAVA program (.lav) or a LAVA data file (.dat). A link install, over the infrared link as
    /// GGV's PC software did, when it waits in 接收资料 for a file, else a direct install.
    func install(from url: URL) -> InstallResult {
        guard let m = machine else { return .failed("Start the GP160 first.") }
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        guard let data = try? Data(contentsOf: url) else { return .failed("Could not read that file.") }

        var file = gp160_file()
        var name = [CChar]((url.lastPathComponent.data(using: Self.gb) ?? Data()).map { CChar(bitPattern: $0) }) + [0]
        let opened = data.withUnsafeBytes { raw in
            gp160_file_to_install(&name, raw.bindMemory(to: UInt8.self).baseAddress, raw.count, &file)
        }
        switch Int(opened) {
        case GP160_FILE_PACKAGE, GP160_FILE_PLAIN: break
        case GP160_FILE_LONG_NAME: return .failed("The GP160 takes names of up to 16 bytes (8 Chinese characters). Rename the file and try again.")
        default: return .failed("That file is neither a .bin package nor a program, LAVA program (.lav) or LAVA data file (.dat).")
        }
        defer { free(file.data) }
        switch link.state {
        case .waiting:
            return gp160_link_send(m, &file) == 0 ? .sending
                : .failed("A link install takes only apps. Leave 通讯 on the GP160, then choose this file again for a direct install.")
        case .sending, .receiving:
            return .failed("The GP160 is busy with a link transfer. Try again when it has finished.")
        case .idle, .queued:
            break
        }
        let result = withUnsafeBytes(of: file.folder) { folder in
            withUnsafeBytes(of: file.name) { name in
                gp160_put_file(m, folder.bindMemory(to: CChar.self).baseAddress, name.bindMemory(to: CChar.self).baseAddress,
                               file.type, file.data, file.size)
            }
        }
        switch Int(result) {
        case GP160_XFER_OK:
            return .installed(name: Self.displayName(Self.text(gb2312: file.name)), folder: Self.text(gb2312: file.folder))
        case GP160_XFER_BUSY: return .failed("The GP160 is busy. Go back to its main menu and try again.")
        case GP160_XFER_FULL: return .failed("There is not enough room on the GP160. Delete something and try again.")
        default: return .failed("The GP160 could not save the file.")
        }
    }

    /// What came of copying the device's files out.
    enum CopyOutResult {
        case copied(count: Int, inUse: Int, folder: String)
        case failed(String)
    }

    /// Copy every file in the device into a new dated folder in Documents, which shows in the
    /// Files app and Finder, with a subfolder for each of the device's folders, as the PC link
    /// software's upload did.
    func copyFilesOut() -> CopyOutResult {
        guard let m = machine else { return .failed("Start the GP160 first.") }
        let files = DeviceFiles()
        let result = gp160_get_files(m, { user, file in
            guard let user, let file else { return }
            Unmanaged<DeviceFiles>.fromOpaque(user).takeUnretainedValue().add(file.pointee)
        }, Unmanaged.passUnretained(files).toOpaque())
        switch Int(result) {
        case GP160_XFER_OK: break
        case GP160_XFER_BUSY: return .failed("The GP160 is busy. Go back to its main menu and try again.")
        default: return .failed("The GP160's files could not be read.")
        }

        let folderName = "GP160 files \(Self.stamp())"
        let root = URL.documentsDirectory.appending(path: folderName)
        var index = Self.indexHeader
        do {
            try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
            for file in files.readable {
                let dir = file.folder.isEmpty ? root : root.appending(path: file.folder)
                try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
                try file.data.write(to: dir.appending(path: file.name), options: .atomic)
                index += file.indexLine
            }
            try Data(index.utf8).write(to: root.appending(path: Self.indexName), options: .atomic)
        } catch {
            return .failed("Could not save the files: \(error.localizedDescription)")
        }
        return .copied(count: files.readable.count, inUse: files.inUse, folder: folderName)
    }

    /// The list of what Back Up All Files saved, kept beside the files, by which they are put back
    /// as they were (the desktop app writes the same).
    static let indexName = "GP160 backup index.txt"
    private static let indexHeader = """
        # The GP160's files in this folder, to put back as they were: where each is here, its folder and
        # name on the GP160 (GB2312 in hex), its type and kind, and its folder's type and kind.

        """

    /// A folder Back Up All Files made, to put back.
    struct FileBackup: Identifiable {
        let url: URL
        let files: Int
        var id: URL { url }
        var name: String { url.lastPathComponent }
    }

    /// The folders in Documents that Back Up All Files made, newest first.
    func fileBackups() -> [FileBackup] {
        let folders = (try? FileManager.default.contentsOfDirectory(at: URL.documentsDirectory, includingPropertiesForKeys: nil)) ?? []
        return folders.compactMap { url in
            guard let index = try? String(contentsOf: url.appending(path: Self.indexName), encoding: .utf8) else { return nil }
            return FileBackup(url: url, files: index.split(separator: "\n").filter { !$0.hasPrefix("#") }.count)
        }.sorted { $0.name > $1.name }
    }

    /// What came of putting files back.
    enum FilesRestoreResult {
        case restored(count: Int, inUse: Int)
        case failed(String)
    }

    /// Put back the files of a folder Back Up All Files made, each as it was, in place of any of
    /// the same name. Files deleted from the folder since are left out.
    func restoreFiles(from backup: FileBackup) -> FilesRestoreResult {
        guard let m = machine else { return .failed("Start the GP160 first.") }
        guard let index = try? String(contentsOf: backup.url.appending(path: Self.indexName), encoding: .utf8) else {
            return .failed("That folder has no list of its files.")
        }
        var count = 0, inUse = 0
        for line in index.split(separator: "\n") where !line.hasPrefix("#") {
            let fields = line.split(separator: "\t", omittingEmptySubsequences: false).map(String.init)
            guard fields.count == 5, let folder = Self.bytes(hex: fields[1]), let name = Self.bytes(hex: fields[2]),
                  let kind = Self.numbers(fields[3]), let folderKind = Self.numbers(fields[4]),
                  folder.count <= 16, !name.isEmpty, name.count <= 16,
                  let data = try? Data(contentsOf: backup.url.appending(path: fields[0])) else { continue }
            var file = gp160_file()
            withUnsafeMutableBytes(of: &file.folder) { $0.copyBytes(from: folder) }
            withUnsafeMutableBytes(of: &file.name) { $0.copyBytes(from: name) }
            file.type = kind.0
            file.flags = kind.1
            file.folder_type = folderKind.0
            file.folder_flags = folderKind.1
            let result = data.withUnsafeBytes { raw in
                file.data = UnsafeMutablePointer(mutating: raw.bindMemory(to: UInt8.self).baseAddress)
                file.size = raw.count
                return gp160_restore_file(m, &file)
            }
            switch Int(result) {
            case GP160_XFER_OK: count += 1
            case GP160_XFER_IN_USE: inUse += 1
            case GP160_XFER_BUSY: return .failed("The GP160 is busy. Go back to its main menu and try again.")
            case GP160_XFER_FULL: return .failed("There is not enough room on the GP160: \(count) of the files were put back. Delete something and try again.")
            default: return .failed("The files could not be put back (\(count) were).")
            }
        }
        return .restored(count: count, inUse: inUse)
    }

    /// Hex as the index writes it (- for none), as bytes.
    private static func bytes(hex: String) -> [UInt8]? {
        if hex == "-" { return [] }
        let chars = Array(hex)
        guard chars.count % 2 == 0 else { return nil }
        let out = stride(from: 0, to: chars.count, by: 2).compactMap { UInt8(String(chars[$0...$0 + 1]), radix: 16) }
        return out.count == chars.count / 2 && !out.contains(0) ? out : nil
    }

    /// "DFF9 0F": a type and the code it was made with.
    private static func numbers(_ text: String) -> (UInt32, UInt32)? {
        let parts = text.split(separator: " ").compactMap { UInt32($0, radix: 16) }
        return parts.count == 2 ? (parts[0], parts[1]) : nil
    }

    /// The date and time for the name of something saved now: 2026-10-11 14.30.05.
    private static func stamp() -> String {
        Date.now.formatted(.verbatim("\(year: .defaultDigits)-\(month: .twoDigits)-\(day: .twoDigits) \(hour: .twoDigits(clock: .twentyFourHour, hourCycle: .zeroBased)).\(minute: .twoDigits).\(second: .twoDigits)",
                                     timeZone: .current, calendar: .current))
    }

    /// The character in the save of GMUD (英雄坛说), the one game that saves.
    struct GMUDCharacter {
        var name: String
        var sect: Int        /* 门派, 0-8 */
        var female: Bool
        var stats: [UInt32]  /* in the core's order, GMUD_STRENGTH on; the attributes as the character was made */
        var raised: [Int]    /* what the game adds to each of the five attributes for a basic skill */
        var hpMost: Int      /* the most 生命 can be */
        var skills: [Skill]  /* in the save's order */

        /// A skill the character has: its number in the game's list of 54, and its level.
        struct Skill: Equatable {
            var number: Int
            var level: Int
        }

        fileprivate init(_ c: gmud_character) {
            name = Emulator.text(gb2312: c.name)
            sect = Int(c.sect)
            female = c.female != 0
            stats = withUnsafeBytes(of: c.stat) { Array($0.bindMemory(to: UInt32.self)) }
            raised = withUnsafeBytes(of: c.raised) { $0.map(Int.init) }
            hpMost = Int(c.hp_most)
            skills = withUnsafeBytes(of: c.skill) { $0.bindMemory(to: gmud_skill.self).prefix(Int(c.skills)) }
                .map { Skill(number: Int($0.number), level: Int($0.level)) }
        }
    }

    /// The character in GMUD's save, or nil when the GP160 holds no save the game would take.
    func gmudCharacter() -> GMUDCharacter? {
        var size = 0
        var c = gmud_character()
        guard let m = machine, let flash = gp160_nor(m, &size), gmud_read(flash, size, &c) == 0 else { return nil }
        return GMUDCharacter(c)
    }

    /// Change the stats of the character in GMUD's save and make its skills the ones given, for
    /// when GMUD isn't running: it reads the save only when it starts. The core holds each stat to
    /// what the save and the game allow and leaves out skills without a level, so read the
    /// character again for what came of it.
    func setGMUD(stats: [UInt32], skills: [GMUDCharacter.Skill]) -> Bool {
        var size = 0
        var c = gmud_character()
        guard let m = machine, let flash = gp160_nor(m, &size), stats.count == Int(GMUD_STATS),
              skills.count <= Int(GMUD_MAX_SKILLS) else { return false }
        withUnsafeMutableBytes(of: &c.stat) { $0.copyBytes(from: stats.withUnsafeBytes { Data($0) }) }
        c.skills = Int32(skills.count)
        withUnsafeMutableBytes(of: &c.skill) { raw in
            let list = raw.bindMemory(to: gmud_skill.self)
            for (i, skill) in skills.enumerated() {
                list[i] = gmud_skill(number: UInt8(clamping: skill.number), level: UInt8(clamping: skill.level))
            }
        }
        return gmud_write(flash, size, &c) == 0
    }

    /// A copy of GMUD's save in the app's Documents folder, to put back.
    struct GMUDBackup: Identifiable {
        let url: URL
        let character: GMUDCharacter
        let date: Date
        let folder: String  /* the folder it lies in, as Files shows it */
        let ours: Bool      /* made by Back Up Now, so the app may delete it */
        var id: URL { url }
    }

    /// Where Back Up Now keeps its copies.
    static var gmudBackupsURL: URL {
        URL.documentsDirectory.appending(path: "GMUD saves")
    }

    /// Keep a copy of GMUD's save, as the GP160 stores it, in Documents › GMUD saves. Returns
    /// false when the GP160 holds no save or the copy can't be written.
    func backUpGMUD() -> Bool {
        var size = 0
        var c = gmud_character()
        var save = [UInt8](repeating: 0, count: Int(GMUD_SAVE_SIZE))
        guard let m = machine, let flash = gp160_nor(m, &size), gmud_get_save(flash, size, &save) == 0,
              gmud_read_save(save, &c) == 0 else { return false }
        let name = DeviceFiles.safe(GMUDCharacter(c).name)
        let file = Self.gmudBackupsURL.appending(path: "\(name.isEmpty ? "GMUD" : name) \(Self.stamp()).gmudsave")
        do {
            try FileManager.default.createDirectory(at: Self.gmudBackupsURL, withIntermediateDirectories: true)
            try Data(save).write(to: file, options: .atomic)
            return true
        } catch {
            return false
        }
    }

    /// Every copy of a GMUD save in Documents, newest first: those Back Up Now made, those inside
    /// the folders Back Up All Files made, and any put there through Files or Finder.
    func gmudBackups() -> [GMUDBackup] {
        let keys: [URLResourceKey] = [.fileSizeKey, .contentModificationDateKey, .isRegularFileKey]
        guard let files = FileManager.default.enumerator(at: URL.documentsDirectory, includingPropertiesForKeys: keys) else { return [] }
        var found: [GMUDBackup] = []
        for case let url as URL in files {
            guard let values = try? url.resourceValues(forKeys: Set(keys)), values.isRegularFile == true,
                  values.fileSize == Int(GMUD_SAVE_SIZE), let data = try? Data(contentsOf: url) else { continue }
            var c = gmud_character()
            guard data.withUnsafeBytes({ gmud_read_save($0.bindMemory(to: UInt8.self).baseAddress, &c) }) == 0 else { continue }
            let folder = url.deletingLastPathComponent()
            found.append(GMUDBackup(url: url, character: GMUDCharacter(c), date: values.contentModificationDate ?? .distantPast,
                                    folder: folder.lastPathComponent, ours: folder.lastPathComponent == Self.gmudBackupsURL.lastPathComponent))
        }
        return found.sorted { $0.date > $1.date }
    }

    /// What came of putting a copy back.
    enum RestoreResult {
        case restored
        case failed(String) /* what to tell the user */
    }

    /// Make a copy GMUD's save again, in place of any the GP160 has, for when GMUD isn't running.
    func restoreGMUD(_ backup: GMUDBackup) -> RestoreResult {
        guard let m = machine else { return .failed("Start the GP160 first.") }
        guard let data = try? Data(contentsOf: backup.url), data.count == Int(GMUD_SAVE_SIZE) else {
            return .failed("That backup can't be read any more.")
        }
        let result = data.withUnsafeBytes { gmud_put_save(m, $0.bindMemory(to: UInt8.self).baseAddress) }
        switch Int(result) {
        case GP160_XFER_OK: return .restored
        case GP160_XFER_BUSY: return .failed("The GP160 is busy. Go back to its main menu and try again.")
        case GP160_XFER_FULL: return .failed("There is not enough room on the GP160. Delete something and try again.")
        default: return .failed("The GP160 could not save the file.")
        }
    }

    func delete(_ backup: GMUDBackup) {
        try? FileManager.default.removeItem(at: backup.url)
    }

    /// Something carried in a running GMUD: its number in the game's list (1-91), how many, and
    /// whether it is worn or wielded.
    struct GMUDItem: Equatable {
        var number: Int
        var count: Int
        var worn = false
    }

    /// What the character carries in the GMUD that runs now, place by place, or nil when GMUD
    /// isn't running. The game doesn't save these: each start of it hands out the same few again.
    func gmudItems() -> [GMUDItem]? {
        guard let m = machine else { return nil }
        var out = [gmud_item](repeating: gmud_item(), count: Int(GMUD_MAX_ITEMS))
        let n = out.withUnsafeMutableBufferPointer { gmud_get_items(m, $0.baseAddress) }
        guard n >= 0 else { return nil }
        return out.prefix(Int(n)).map { GMUDItem(number: Int($0.number), count: Int($0.count), worn: $0.worn != 0) }
    }

    /// Make what the running game's character carries, besides anything worn, the items given: a
    /// number and how many in all. The core keeps worn things, stacks food and medicine up to 255
    /// and fills no more than the game's 20 places, so read the items again for what came of it.
    func setGMUD(items: [GMUDItem]) -> Bool {
        guard let m = machine else { return false }
        let want = items.map { gmud_item(number: UInt8(clamping: $0.number), count: UInt8(clamping: $0.count), worn: 0) }
        return want.withUnsafeBufferPointer { gmud_set_items(m, $0.baseAddress, Int32($0.count)) } >= 0
    }

    /// The character's own weapon or armour (items 77 and 78), which the game names from the save.
    /// Only the copy of GMUD that tools/gmud_gold.py writes makes such a weapon at its forge and
    /// adds the bonuses below when it is wielded; with the game as it came, bonuses is false and
    /// they are 0.
    struct GMUDOwnItem: Equatable {
        var name: String
        var weapon: Int       // 1 刀, 6 剑, 7 杖, 9 鞭, as the skills have them; 0 for the armour
        var level: Int
        var attack, hit, dodge, poison: Int
        var attribute: Int?   // GMUD_STRENGTH ... raised by raise
        var raise: Int
        var bonuses: Bool
    }

    /// Item 77 or 78 in the GMUD that runs now, or nil for another number or when it isn't running.
    func gmudOwnItem(_ number: Int) -> GMUDOwnItem? {
        guard let m = machine else { return nil }
        var o = gmud_own_item()
        guard gmud_get_own_item(m, UInt32(number), &o) == 0 else { return nil }
        return GMUDOwnItem(name: Self.text(gb2312: o.name), weapon: Int(o.weapon), level: Int(o.level),
                           attack: Int(o.attack), hit: Int(o.hit), dodge: Int(o.dodge), poison: Int(o.poison),
                           attribute: o.attribute >= 0 ? Int(o.attribute) : nil, raise: Int(o.raise),
                           bonuses: o.bonuses != 0)
    }

    /// The play time of the GMUD that runs now, in the game's ticks (about 44 a minute), or nil
    /// when it isn't running.
    func gmudPlayTime() -> Int? {
        guard let m = machine else { return nil }
        var ticks: UInt32 = 0
        guard gmud_get_play_time(m, &ticks) == 0 else { return nil }
        return Int(ticks)
    }

    /// Move the running game's play time on, as if that many ticks had been played: the tasks'
    /// timers and the age follow it. False when GMUD isn't running.
    func passGMUDTime(ticks: Int) -> Bool {
        guard let m = machine else { return false }
        return gmud_pass_time(m, UInt32(clamping: ticks)) == 0
    }

    /// 捕快's bounty in the running game.
    struct GMUDBounty: Equatable {
        enum State { case none, running, ranOut, killed }
        var state: State
        var name: String
        var level: Int
        var given: Int   // the play time it was given at
        var reward: Int  // 经验 on the kill, with a quarter of it as 潜能
    }

    /// The running game's bounty, or nil when GMUD isn't running.
    func gmudBounty() -> GMUDBounty? {
        guard let m = machine else { return nil }
        var b = gmud_bounty()
        guard gmud_get_bounty(m, &b) == 0 else { return nil }
        let state: GMUDBounty.State = switch Int(b.state) {
        case Int(GMUD_BOUNTY_RUNNING): .running
        case Int(GMUD_BOUNTY_RAN_OUT): .ranOut
        case Int(GMUD_BOUNTY_KILLED): .killed
        default: .none
        }
        return GMUDBounty(state: state, name: Self.text(gb2312: b.name), level: Int(b.level),
                          given: Int(b.given), reward: Int(b.reward))
    }

    /// The tasks 顾炎武 pays for in the running game (村长's, 中年妇人's and 平一指's), with what a
    /// claim would pay now.
    struct GMUDTasks: Equatable {
        struct Task: Equatable {
            enum State { case none, given, done, reported }
            var state: State
            var target: Int       // while given: the NPC to visit or defeat, or the item to bring
            var worth: Int        // what it adds to a claim, before the tripling
            var counts: Bool      // whether 顾炎武 would add it now
            var countsUntil: Int  // the play time it counts up to
        }
        var tasks: [Task]
        var fortune: Int          // 福缘 and 悟性 now, which a new task's worth is rolled from
        var insight: Int
        var claimable: Bool       // a task has been reported, so 顾炎武 pays
        var claim: Int            // 经验, or half of it as 潜能
    }

    /// The running game's tasks, or nil when GMUD isn't running.
    func gmudTasks() -> GMUDTasks? {
        guard let m = machine else { return nil }
        var t = gmud_tasks()
        guard gmud_get_tasks(m, &t) == 0 else { return nil }
        let tasks = withUnsafeBytes(of: t.task) { $0.bindMemory(to: gmud_task.self).map { task in
            let state: GMUDTasks.Task.State = switch Int(task.state) {
            case Int(GMUD_TASK_GIVEN): .given
            case Int(GMUD_TASK_DONE): .done
            case Int(GMUD_TASK_REPORTED): .reported
            default: .none
            }
            return GMUDTasks.Task(state: state, target: Int(task.target), worth: Int(task.worth),
                                  counts: task.counts != 0, countsUntil: Int(task.counts_until))
        } }
        return GMUDTasks(tasks: tasks, fortune: Int(t.fortune), insight: Int(t.insight),
                         claimable: t.claimable != 0, claim: Int(t.claim))
    }

    /// An NPC's name, from the GMUD part of the firmware's ROM.
    func gmudNPCName(_ number: Int) -> String? {
        guard let m = machine else { return nil }
        var name = [CChar](repeating: 0, count: 13)
        guard gmud_npc_name(m, UInt32(clamping: number), &name) == 0 else { return nil }
        return String(data: Data(name.prefix { $0 != 0 }.map { UInt8(bitPattern: $0) }), encoding: Self.gb)
    }

    /// The device's text is GB2312.
    nonisolated fileprivate static let gb = String.Encoding(rawValue: CFStringConvertEncodingToNSStringEncoding(CFStringEncoding(CFStringEncodings.GB_18030_2000.rawValue)))
    nonisolated fileprivate static func text<T>(gb2312 chars: T) -> String {
        let bytes = withUnsafeBytes(of: chars) { Data($0.prefix { $0 != 0 }) }
        return String(data: bytes, encoding: gb) ?? "the file"
    }

    @objc private func tick(_ link: CADisplayLink) {
        guard let m = machine else { return }
        if lastTimestamp == 0 { lastTimestamp = link.timestamp }
        let dt = min(link.timestamp - lastTimestamp, 0.1) /* don't burst after a stall */
        lastTimestamp = link.timestamp

        /* Link transfers run at fast-forward speed: the real line was slow. */
        let fast = fastForward || self.link.busy
        cycleDebt += dt * Double(GP160_CPU_HZ) * (fast ? 8 : 1)
        let cycles = UInt32(cycleDebt)
        cycleDebt -= Double(cycles)
        gp160_sync_clock(m, Date.now.timeIntervalSince1970) /* the GP160's clock keeps real time, whatever the speed */
        gp160_run_cycles(m, cycles)
        audio.drain(machine: m, discard: fast)
        updateLink(m)

        let on = pixels.withUnsafeMutableBufferPointer { gp160_get_lcd(m, $0.baseAddress) }
        if (on != 0) != isOn { isOn = on != 0 }
        if on != lastLcdOn || pixels != lastPixels {
            lastLcdOn = on
            lastPixels = pixels
            frame = Self.makeImage(pixels: pixels, on: on != 0)
        }
    }

    /// Follow the link's state, and note how each transfer ends.
    private func updateLink(_ m: OpaquePointer) {
        var info = gp160_link_status()
        gp160_get_link_status(m, &info)
        let state: Link.State = switch Int(info.state) {
        case GP160_LINK_WAITING: .waiting
        case GP160_LINK_QUEUED: .queued
        case GP160_LINK_SENDING: .sending
        case GP160_LINK_RECEIVING: .receiving
        default: .idle
        }
        let percent = info.total > 0 ? Int(info.done * 100 / info.total) : 0
        let name = Self.text(gb2312: info.name)
        let now = Link(state: state, name: name, percent: percent)
        if now != link { link = now }
        if info.finished != linkFinished {
            linkFinished = info.finished
            let result: LinkOutcome.Result = switch Int(info.last) {
            case GP160_LINK_SENT: .sent
            case GP160_LINK_RECEIVED: lastReceived
            default: .failed
            }
            linkOutcome = LinkOutcome(name: Self.displayName(name), result: result)
        }
    }

    /// Save a file the device sent into Documents › GP160 received.
    private func save(received file: ReceivedFile) {
        let dir = file.folder.isEmpty ? Self.receivedURL : Self.receivedURL.appending(path: file.folder)
        do {
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            try file.data.write(to: dir.appending(path: file.name), options: .atomic)
            lastReceived = .received(folder: file.folder)
        } catch {
            lastReceived = .notSaved(error.localizedDescription)
        }
    }

    /// A file name as people see it: apps without their .bin.
    static func displayName(_ name: String) -> String {
        name.hasSuffix(".bin") ? String(name.dropLast(4)) : name
    }

    private static func makeImage(pixels: [UInt8], on: Bool) -> CGImage? {
        let dark: [UInt8] = [0x20, 0x28, 0x18, 0xFF]
        let blank: [UInt8] = [0x9C, 0xB4, 0x6A, 0xFF]
        var rgba = [UInt8](repeating: 0, count: pixels.count * 4)
        for (i, p) in pixels.enumerated() {
            let c = (on && p != 0) ? dark : blank
            rgba[i * 4] = c[0]; rgba[i * 4 + 1] = c[1]; rgba[i * 4 + 2] = c[2]; rgba[i * 4 + 3] = c[3]
        }
        guard let provider = CGDataProvider(data: Data(rgba) as CFData) else { return nil }
        return CGImage(width: lcdWidth, height: lcdHeight, bitsPerComponent: 8, bitsPerPixel: 32,
                       bytesPerRow: lcdWidth * 4, space: CGColorSpaceCreateDeviceRGB(),
                       bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue),
                       provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent)
    }
}

/// A file the device sent over the link, copied out of the core's callback.
nonisolated private struct ReceivedFile: Sendable {
    let folder: String
    let name: String
    let data: Data

    init(_ file: gp160_file) {
        folder = DeviceFiles.safe(Emulator.text(gb2312: file.folder))
        name = DeviceFiles.safe(Emulator.text(gb2312: file.name))
        data = file.data.map { Data(bytes: $0, count: file.size) } ?? Data()
    }
}

/// The files gp160_get_files hands over, collected for saving. The core calls back synchronously,
/// on the thread that asked.
nonisolated private final class DeviceFiles {
    struct File {
        let folder: String
        let name: String
        let data: Data
        let indexLine: String /* its line in the backup's index */
    }
    var readable: [File] = []
    var inUse = 0 /* open in a program on the device, so unreadable */

    func add(_ file: gp160_file) {
        guard let data = file.data else { inUse += 1; return }
        let folder = Self.safe(Emulator.text(gb2312: file.folder)), name = Self.safe(Emulator.text(gb2312: file.name))
        let place = folder.isEmpty ? name : "\(folder)/\(name)"
        let line = [place, Self.hex(file.folder), Self.hex(file.name),
                    String(format: "%04X %02X", file.type, file.flags),
                    String(format: "%04X %02X", file.folder_type, file.folder_flags)].joined(separator: "\t") + "\n"
        readable.append(File(folder: folder, name: name, data: Data(bytes: data, count: file.size), indexLine: line))
    }

    /// A device name (GB2312) in hex, as the index has it; - for none.
    static func hex<T>(_ chars: T) -> String {
        let bytes = withUnsafeBytes(of: chars) { Array($0.prefix { $0 != 0 }) }
        return bytes.isEmpty ? "-" : bytes.map { String(format: "%02X", $0) }.joined()
    }

    static func safe(_ name: String) -> String {
        name.replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: ":", with: "_")
    }
}
