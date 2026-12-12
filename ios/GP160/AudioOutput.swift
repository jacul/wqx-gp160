import AVFoundation
import os

/// Plays the emulator's sound. The emulator runs on the main thread and the audio hardware pulls
/// samples on its own thread, so samples pass between them through a small locked buffer.
final class AudioOutput {
    private let ring = AudioRing()
    private var engine: AVAudioEngine?
    private var scratch = [Int16](repeating: 0, count: 4096)

    /// Start playing, and tell the core to make samples at the hardware's rate.
    func start(machine: OpaquePointer) {
        if let engine {
            if !engine.isRunning { try? engine.start() }
            return
        }
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.ambient) /* mixes with other apps and honours the silent switch */
        try? session.setActive(true)

        let engine = AVAudioEngine()
        var rate = engine.outputNode.outputFormat(forBus: 0).sampleRate
        if rate <= 0 { rate = 44100 }
        guard let format = AVAudioFormat(standardFormatWithSampleRate: rate, channels: 1) else { return }
        let node = Self.makeSourceNode(ring: ring)
        engine.attach(node)
        engine.connect(node, to: engine.mainMixerNode, format: format)
        do { try engine.start() } catch { return }
        self.engine = engine
        ring.configure(rate: rate)
        gp160_set_audio_rate(machine, UInt32(rate))
    }

    func stop() {
        engine?.pause()
        ring.clear()
    }

    /// Move the samples the core made since the last frame to the audio thread.
    func drain(machine: OpaquePointer, discard: Bool) {
        scratch.withUnsafeMutableBufferPointer { buf in
            while true {
                let n = gp160_read_audio(machine, buf.baseAddress, buf.count)
                if n == 0 { break }
                if !discard && engine != nil { ring.write(UnsafeBufferPointer(rebasing: buf[0..<n])) }
            }
        }
    }

    nonisolated private static func makeSourceNode(ring: AudioRing) -> AVAudioSourceNode {
        AVAudioSourceNode { _, _, frameCount, bufferList -> OSStatus in
            let buffers = UnsafeMutableAudioBufferListPointer(bufferList)
            guard let first = buffers.first?.mData?.assumingMemoryBound(to: Float.self) else { return noErr }
            ring.read(into: first, count: Int(frameCount))
            for buffer in buffers.dropFirst() {
                buffer.mData?.copyMemory(from: first, byteCount: Int(frameCount) * MemoryLayout<Float>.size)
            }
            return noErr
        }
    }
}

/// A fixed-size sample queue shared by the main thread (writer) and the audio thread (reader).
nonisolated final class AudioRing: @unchecked Sendable {
    private struct State {
        var samples = [Float](repeating: 0, count: 16384)
        var head = 0
        var count = 0
        var primed = false
        var prefill = 2048   /* wait for this much before playing, so frame jitter doesn't cause gaps */
        var limit = 6000     /* keep at most this much queued, so sound doesn't lag behind the screen */
    }
    private let state = OSAllocatedUnfairLock(initialState: State())

    func configure(rate: Double) {
        state.withLock { s in
            s.prefill = Int(rate / 25)  /* 40 ms */
            s.limit = Int(rate / 8)     /* 125 ms */
            s.head = 0; s.count = 0; s.primed = false
        }
    }

    func clear() {
        state.withLock { s in s.head = 0; s.count = 0; s.primed = false }
    }

    func write(_ input: UnsafeBufferPointer<Int16>) {
        state.withLockUnchecked { s in /* unchecked: the closure uses a raw pointer, only while locked */
            let capacity = s.samples.count
            for v in input {
                if s.count == capacity || s.count >= s.limit { /* running ahead: drop the oldest */
                    s.head = (s.head + 1) % capacity
                    s.count -= 1
                }
                s.samples[(s.head + s.count) % capacity] = Float(v) / 32768
                s.count += 1
            }
        }
    }

    func read(into out: UnsafeMutablePointer<Float>, count n: Int) {
        state.withLockUnchecked { s in
            if !s.primed && s.count >= s.prefill { s.primed = true }
            let available = s.primed ? min(n, s.count) : 0
            let capacity = s.samples.count
            for i in 0..<available { out[i] = s.samples[(s.head + i) % capacity] }
            for i in available..<n { out[i] = 0 }
            s.head = (s.head + available) % capacity
            s.count -= available
            if available < n { s.primed = false } /* ran dry: build the cushion up again */
        }
    }
}
