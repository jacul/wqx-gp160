import SwiftUI
import UniformTypeIdentifiers

struct ContentView: View {
    let emulator: Emulator
    /// What the file picker is open for: one picker serves them all, as SwiftUI handles only one.
    private enum Picking { case firmware, package }
    @State private var picking = Picking.firmware
    @State private var pickerShown = false
    @State private var settingsShown = false
    /// What was chosen in Settings, done once the sheet has gone (a picker can't open over it).
    @State private var settingsAction: SettingsView.Action?
    @State private var problem: Problem?
    @State private var banner: Banner?
    private struct Problem { let title: String, message: String }

    var body: some View {
        ZStack {
            Color(red: 0.16, green: 0.17, blue: 0.19).ignoresSafeArea()
            switch emulator.status {
            case .running:
                DeviceView(emulator: emulator) { settingsShown = true }
            case .needsFirmware:
                FirmwarePrompt(message: nil) { pick(.firmware) }
            case .failed(let message):
                FirmwarePrompt(message: message) { pick(.firmware) }
            }
        }
        .fileImporter(isPresented: $pickerShown, allowedContentTypes: [.data]) { result in
            guard case .success(let url) = result else { return }
            switch picking {
            case .firmware: emulator.importFirmware(from: url)
            case .package:
                switch emulator.install(from: url) {
                case .installed(let name, let folder): show(Banner(title: "Installed \(name)", detail: "Direct install · 网络 → \(folder)"))
                case .sending: break /* the link's progress shows from here */
                case .failed(let message): problem = Problem(title: "Can't Install", message: message)
                }
            }
        }
        .sheet(isPresented: $settingsShown, onDismiss: runSettingsAction) {
            SettingsView(emulator: emulator) { action in
                settingsAction = action
                settingsShown = false
            }
        }
        .overlay(alignment: .top) {
            if emulator.link.busy {
                LinkProgressView(link: emulator.link)
                    .padding(.top, bannerTop)
                    .transition(.move(edge: .top).combined(with: .opacity))
            } else if let banner {
                BannerView(banner: banner)
                    .padding(.top, bannerTop)
                    .transition(.move(edge: .top).combined(with: .opacity))
                    .onTapGesture { withAnimation { self.banner = nil } }
                    .id(banner.id)
            }
        }
        .animation(.spring(duration: 0.35), value: emulator.link.busy)
        .onChange(of: emulator.link.state) { old, state in
            /* The device waits in 接收资料 for a file: offer one, as GGV's PC software would. */
            if state == .waiting && !pickerShown { pick(.package) }
            /* It stopped waiting before the game got there; the game goes the next time it waits. */
            if state == .queued && old == .sending {
                show(Banner(title: "\(Emulator.displayName(emulator.link.name)) waits for a link install",
                            detail: "The GP160 stopped waiting. Choose 通讯 → 接收资料 on it again.", seconds: 6))
            }
        }
        .onChange(of: emulator.linkOutcome) { _, outcome in
            guard let outcome else { return }
            switch outcome.result {
            case .sent: show(Banner(title: "Installed \(outcome.name)", detail: "Link install · 网络 → 应用程序"))
            case .received(let folder):
                let place = folder.isEmpty ? "GP160 received" : "GP160 received › \(folder)"
                show(Banner(title: "Received \(outcome.name)", detail: "Files › GP160 › \(place)", seconds: 4))
            case .notSaved(let reason): problem = Problem(title: "Can't Save \(outcome.name)", message: reason)
            case .failed:
                problem = Problem(title: "The Transfer Stopped",
                                  message: "The GP160 and the app lost touch over the link. Start again from 通讯 on the GP160.")
            }
        }
        .alert(problem?.title ?? "", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK") {}
        } message: {
            Text(problem?.message ?? "")
        }
    }

    /// Banners go below the row of buttons along the top when the device is showing.
    private var bannerTop: CGFloat {
        emulator.status == .running ? DeviceView.topRowHeight + 8 : 8
    }

    private func pick(_ what: Picking) {
        picking = what
        pickerShown = true
    }

    private func runSettingsAction() {
        guard let action = settingsAction else { return }
        settingsAction = nil
        switch action {
        case .install: pick(.package)
        case .backUp: copyOut()
        }
    }

    private func copyOut() {
        switch emulator.copyFilesOut() {
        case .copied(let count, let inUse, let folder):
            let files = count == 1 ? "1 file" : "\(count) files"
            let detail = inUse == 0 ? "GP160 › \(folder)"
                : "\(inUse) open on the GP160 skipped; leave that program and copy again"
            show(Banner(title: "Copied \(files)", detail: detail, seconds: inUse == 0 ? 3 : 6))
        case .failed(let message):
            problem = Problem(title: "Can't Copy Files", message: message)
        }
    }

    /// Show a banner for a few seconds; a newer one replaces it.
    private func show(_ new: Banner) {
        withAnimation(.spring(duration: 0.35)) { banner = new }
        AccessibilityNotification.Announcement("\(new.title). \(new.detail)").post()
        Task {
            try? await Task.sleep(for: .seconds(new.seconds))
            if banner?.id == new.id { withAnimation(.easeOut(duration: 0.3)) { banner = nil } }
        }
    }
}

/// A short note that something worked, shown at the top without stopping anything.
private struct Banner: Equatable {
    let id = UUID()
    let title: String
    let detail: String
    var seconds = 2.5
}

/// A file moving over the infrared link.
private struct LinkProgressView: View {
    let link: Emulator.Link

    var body: some View {
        let sending = link.state == .sending
        let name = Emulator.displayName(link.name)
        HStack(spacing: 10) {
            Image(systemName: sending ? "arrow.down.circle.fill" : "arrow.up.circle.fill")
                .font(.title3)
                .foregroundStyle(.blue)
            VStack(alignment: .leading, spacing: 4) {
                Text(sending ? "Installing \(name) by link" : (name.isEmpty ? "Receiving a file" : "Receiving \(name)"))
                    .font(.subheadline.weight(.semibold))
                ProgressView(value: Double(link.percent), total: 100)
                    .frame(width: 180)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .background(.regularMaterial, in: Capsule())
        .shadow(color: .black.opacity(0.25), radius: 8, y: 3)
        .accessibilityElement(children: .combine)
        .accessibilityValue("\(link.percent) percent")
    }
}

private struct BannerView: View {
    let banner: Banner

    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: "checkmark.circle.fill")
                .font(.title3)
                .foregroundStyle(.green)
            VStack(alignment: .leading, spacing: 1) {
                Text(banner.title).font(.subheadline.weight(.semibold))
                Text(banner.detail).font(.caption).foregroundStyle(.secondary)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .background(.regularMaterial, in: Capsule())
        .shadow(color: .black.opacity(0.25), radius: 8, y: 3)
        .accessibilityElement(children: .combine)
    }
}

/// What is kept out of the way: installing, backing up and restoring files, and GMUD's character.
private struct SettingsView: View {
    enum Action { case install, backUp }
    let emulator: Emulator
    let choose: (Action) -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Button { choose(.install) } label: { Label("Install a File…", systemImage: "square.and.arrow.down") }
                    Button { choose(.backUp) } label: { Label("Back Up All Files", systemImage: "square.and.arrow.up") }
                    NavigationLink { FileBackupsView(emulator: emulator) } label: { Label("Restore Files", systemImage: "clock.arrow.circlepath") }
                } header: {
                    Text("Files")
                } footer: {
                    Text("Install a File… takes a .bin package, or a plain program, LAVA program (.lav) or LAVA data file (.dat). It does a link install when the GP160 is on 通讯 → 接收资料, and a direct install, straight into its storage, from any other screen. Back Up All Files copies every file out at once, notes and settings included, into Files › GP160. Restore Files puts such a copy back.")
                }
                Section {
                    NavigationLink { GMUDView(emulator: emulator) } label: { Label("Character", systemImage: "figure.martial.arts") }
                    NavigationLink { GMUDBackupsView(emulator: emulator) } label: { Label("Backups", systemImage: "clock.arrow.circlepath") }
                    NavigationLink { GMUDItemsView(emulator: emulator) } label: { Label("Things Carried", systemImage: "bag") }
                    NavigationLink { GMUDTimeView(emulator: emulator) } label: { Label("Play Time & Tasks", systemImage: "hourglass") }
                } header: {
                    Text("GMUD (英雄坛说)")
                } footer: {
                    Text("Change the character in GMUD's save (its attributes, 生命, 内力, 食物 and 饮水, 经验, 潜能, 金钱, age, 福缘 and skills), and keep copies of the save to put back. Quit GMUD first: it reads its save only when it starts. What the character carries and the tasks aren't in the save, so those are seen and changed the other way round, while GMUD runs.")
                }
            }
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } }
            }
        }
    }
}

/// The copies Back Up All Files made, to put back.
private struct FileBackupsView: View {
    let emulator: Emulator
    @State private var backups: [Emulator.FileBackup] = []
    /// The backup asked for, until the question whether to put it back is answered.
    @State private var asked: Emulator.FileBackup?
    @State private var done: String?
    @State private var problem: String?

    var body: some View {
        List {
            Section {
                if backups.isEmpty { Text("None yet").foregroundStyle(.secondary) }
                ForEach(backups) { backup in
                    Button { asked = backup } label: {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(backup.name).foregroundStyle(Color.primary)
                            Text(backup.files == 1 ? "1 file" : "\(backup.files) files").font(.footnote).foregroundStyle(Color.secondary)
                        }
                    }
                    /* Asked on the row itself, so the question appears at the backup tapped. */
                    .confirmationDialog("Restore \(backup.name)?",
                                        isPresented: Binding(get: { asked?.id == backup.id }, set: { if !$0 { asked = nil } }),
                                        titleVisibility: .visible) {
                        Button("Restore", role: .destructive) { restore(backup) }
                    } message: {
                        Text("Its files replace those of the same name on the GP160. Other files stay as they are.")
                    }
                }
            } footer: {
                if let done {
                    Label(done, systemImage: "checkmark.circle.fill").foregroundStyle(.green)
                } else {
                    Text("Each puts back the files Back Up All Files copied out then, as they were: notes and other records, settings, games and LAVA files. To leave some out, delete them from the folder in Files › GP160 first. Settings take effect the next time the GP160 starts afresh.")
                }
            }
        }
        .navigationTitle("Restore Files")
        .navigationBarTitleDisplayMode(.inline)
        .onAppear { backups = emulator.fileBackups() }
        .alert("Can't Restore", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK") {}
        } message: {
            Text(problem ?? "")
        }
    }

    private func restore(_ backup: Emulator.FileBackup) {
        switch emulator.restoreFiles(from: backup) {
        case .restored(let count, let inUse):
            let files = count == 1 ? "1 file" : "\(count) files"
            done = inUse == 0 ? "Put back \(files)."
                : "Put back \(files); \(inUse) open on the GP160 left as they are. Leave that program and restore again."
        case .failed(let message):
            problem = message
        }
    }
}

/// The LCD, the printed soft-key strip under it, and the hardware buttons.
private struct DeviceView: View {
    let emulator: Emulator
    let settings: () -> Void

    /// How far down banners go to stay clear of the row along the top.
    static let topRowHeight: CGFloat = 52

    var body: some View {
        VStack(spacing: 0) {
            /* Power and Settings along the top, away from the buttons used in play. */
            HStack {
                HoldButton { emulator.powerKey(down: $0) } label: { Label("Power", systemImage: "power") }
                Spacer()
                Button(action: settings) {
                    Label("Settings", systemImage: "gearshape")
                }
                .buttonStyle(CapsuleButtonStyle())
            }
            .labelStyle(.iconOnly)
            .padding(.horizontal, 16)
            .padding(.top, 4)
            .tint(.white)
            Spacer(minLength: 16)
            VStack(spacing: 24) {
                TouchPanel(emulator: emulator)
                    .padding(.horizontal, 16)
                HStack(spacing: 16) {
                    /* The jog dial: turn it up or down, or press it in to confirm. */
                    VStack(spacing: 8) {
                        HoldButton { emulator.sideKey(.up, down: $0) } label: { Label("Up", systemImage: "chevron.up") }
                        HoldButton { emulator.sideKey(.confirm, down: $0) } label: { Text("确认") }
                        HoldButton { emulator.sideKey(.down, down: $0) } label: { Label("Down", systemImage: "chevron.down") }
                    }
                    HoldButton { emulator.sideKey(.cancel, down: $0) } label: { Text("取消") }
                    Spacer()
                    Toggle(isOn: Binding(get: { emulator.fastForward }, set: { emulator.fastForward = $0 })) {
                        Label("Fast Forward", systemImage: "forward.fill")
                            .font(.title2)
                    }
                    .toggleStyle(.button)
                    .buttonStyle(.bordered)
                    .buttonBorderShape(.capsule)
                }
                .labelStyle(.iconOnly)
                .controlSize(.large) /* the buttons used in play, big enough for thumbs */
                .padding(.horizontal, 16)
                .tint(.white)
            }
            Spacer(minLength: 16)
        }
    }
}

/// A hardware button: held down for as long as the finger is on it, like the real one. It grows
/// with the control size, like the system's buttons.
private struct HoldButton<Content: View>: View {
    let press: (Bool) -> Void
    @ViewBuilder let label: Content
    @GestureState private var pressed = false
    @Environment(\.controlSize) private var controlSize

    var body: some View {
        label
            .capsuleButton(large: controlSize == .large || controlSize == .extraLarge, pressed: pressed)
            .contentShape(Capsule())
            .gesture(DragGesture(minimumDistance: 0).updating($pressed) { _, state, _ in state = true })
            .onChange(of: pressed) { _, down in press(down) }
            .accessibilityAddTraits(.isButton)
            .accessibilityAction { press(true); press(false) } /* the core holds short presses */
    }
}

/// A button that looks like the hardware buttons, for the ones that aren't held (Settings).
private struct CapsuleButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.capsuleButton(large: false, pressed: configuration.isPressed)
    }
}

private extension View {
    /// The buttons' look: a light capsule, 44 points tall (the least Apple advises for anything
    /// tapped), or larger for the buttons used in play.
    func capsuleButton(large: Bool, pressed: Bool) -> some View {
        font(large ? .title2 : .title3)
            .foregroundStyle(.white)
            .padding(.horizontal, large ? 24 : 18)
            .padding(.vertical, large ? 12 : 0)
            .frame(minHeight: 44)
            .background(Capsule().fill(Color.white.opacity(pressed ? 0.4 : 0.15)))
    }
}

/// The touch-sensitive area: 160×160 LCD plus an 18-pixel strip of printed soft keys.
private struct TouchPanel: View {
    let emulator: Emulator
    /// Printed soft keys, left to right, with their widths in LCD pixels (the firmware's own cell
    /// boundaries). 发音 opens the dictionary and 热键 the app chosen as the hot key.
    enum SoftKey: Hashable {
        case text(String)
        case symbol(String)
    }
    static let softKeys: [(key: SoftKey, width: CGFloat)] = [
        (.text("目录"), 16), (.text("名片"), 16), (.text("发音"), 16), (.text("热键"), 12),
        (.text("跳出"), 20), (.text("输入"), 16),
        (.symbol("chevron.up.2"), 16), (.symbol("chevron.down.2"), 16),
        (.symbol("arrowtriangle.up.fill"), 16), (.symbol("arrowtriangle.down.fill"), 16),
    ]

    var body: some View {
        let lcdW = CGFloat(Emulator.lcdWidth), lcdH = CGFloat(Emulator.lcdHeight)
        let panelH = CGFloat(Emulator.touchHeight)
        GeometryReader { geo in
            let scale = geo.size.width / lcdW
            VStack(spacing: 0) {
                Group {
                    if let frame = emulator.frame {
                        Image(decorative: frame, scale: 1).resizable().interpolation(.none)
                    } else {
                        Color(red: 0.61, green: 0.71, blue: 0.42)
                    }
                }
                .frame(width: geo.size.width, height: lcdH * scale)

                HStack(spacing: 0) {
                    ForEach(Self.softKeys, id: \.key) { cell in
                        Group {
                            switch cell.key {
                            case .text(let label): Text(label)
                            case .symbol(let name): Image(systemName: name)
                            }
                        }
                        .font(.system(size: 6.5 * scale, weight: .medium))
                        .minimumScaleFactor(0.5)
                        .lineLimit(1)
                        .frame(width: cell.width * scale)
                        .frame(maxHeight: .infinity)
                        .overlay(Rectangle().stroke(Color.black.opacity(0.35), lineWidth: 0.5))
                    }
                }
                .foregroundStyle(Color.black.opacity(0.75))
                .background(Color(red: 0.55, green: 0.64, blue: 0.38))
                .frame(width: geo.size.width, height: (panelH - lcdH) * scale)
            }
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0)
                .onChanged { pen(true, $0.location, scale) }
                .onEnded { pen(false, $0.location, scale) })
        }
        .aspectRatio(lcdW / panelH, contentMode: .fit)
        .clipShape(RoundedRectangle(cornerRadius: 4))
    }

    private func pen(_ down: Bool, _ p: CGPoint, _ scale: CGFloat) {
        emulator.touch(down: down, x: Int(p.x / scale), y: Int(p.y / scale))
    }
}

private struct FirmwarePrompt: View {
    let message: String?
    let importAction: () -> Void

    var body: some View {
        VStack(spacing: 16) {
            Text("GP160").font(.largeTitle.bold())
            Text("The GP160 firmware is copyrighted and is not included with this app. Import a firmware image to start.")
                .multilineTextAlignment(.center)
                .foregroundStyle(.secondary)
            if let message {
                Text(message).foregroundStyle(.red).multilineTextAlignment(.center)
            }
            Button("Import Firmware…", action: importAction)
                .buttonStyle(.borderedProminent)
        }
        .padding(32)
        .foregroundStyle(.white)
    }
}
