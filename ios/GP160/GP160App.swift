import SwiftUI

@main
struct GP160App: App {
    @State private var emulator = Emulator()
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            ContentView(emulator: emulator)
                .onChange(of: emulator.isOn, initial: true) { _, on in
                    UIApplication.shared.isIdleTimerDisabled = on /* no auto-lock while the GP160 is on */
                }
        }
        .onChange(of: scenePhase) { _, phase in
            emulator.setActive(phase == .active)
        }
    }
}
