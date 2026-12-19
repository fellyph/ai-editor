// Local contrast matching on the luma plane. Only counts, indices and PTS leave this process.
import Foundation
import AVFoundation

struct Config: Decodable {
    let source, crop: [Int]
    let windows, masks: [[Int]]
    let templates: [[[Int]]]
}
struct Pair {
    let light, dark, threshold, x, y, u, v: Int
}
struct Report: Encodable {
    var frames = 0, visible = 0
    var hits: [Int]
    var alerts: [[Int]] = []
}
func covered(_ x: Int, _ y: Int, _ masks: [[Int]]) -> Bool {
    masks.contains { x >= $0[2] && x < $0[4] && y >= $0[3] && y < $0[5] }
}
func inspect(_ buffer: CVPixelBuffer, _ ms: Int, _ config: Config,
             _ report: inout Report) throws {
    guard CVPixelBufferGetWidth(buffer) == config.source[0],
          CVPixelBufferGetHeight(buffer) == config.source[1],
          CVPixelBufferGetPlaneCount(buffer) == 2,
          CVPixelBufferLockBaseAddress(buffer, .readOnly) == kCVReturnSuccess else {
        throw Check.failed
    }
    defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
    guard let base = CVPixelBufferGetBaseAddressOfPlane(buffer, 0) else { throw Check.failed }
    let stride = CVPixelBufferGetBytesPerRowOfPlane(buffer, 0)
    let pixels = base.assumingMemoryBound(to: UInt8.self)
        .advanced(by: config.crop[1]*stride + config.crop[0])
    let masks = config.masks.filter { ms >= $0[0] && ms < $0[1] }
    for (id, pattern) in config.templates.enumerated() {
        let pairs = pattern.map { Pair(light: $0[0]+$0[1]*stride, dark: $0[2]+$0[3]*stride,
                                      threshold: $0[4]/3, x: $0[0], y: $0[1], u: $0[2], v: $0[3]) }
        let limit = config.crop[3] - pairs.reduce(0) { max($0, $1.v, $1.y) }
        let tolerance = pairs.count * 3 / 10
        var hit = false
        for y in 0..<limit {
            let row = y*stride
            var misses = 0
            for p in pairs {
                if Int(pixels[row+p.light])-Int(pixels[row+p.dark]) <= p.threshold {
                    misses += 1
                    if misses > tolerance { break }
                }
            }
            if misses > tolerance { continue }
            hit = true
            if pairs.contains(where: { !covered($0.x, $0.y+y, masks) || !covered($0.u, $0.v+y, masks) }) {
                report.alerts.append([id, ms])
                break
            }
        }
        if hit { report.hits[id] += 1 }
    }
}

enum Check: Error { case failed }
func scan() throws {
    let args = CommandLine.arguments
    let config = try JSONDecoder().decode(Config.self, from: Data(contentsOf: URL(fileURLWithPath: args[1])))
    let asset = AVURLAsset(url: URL(fileURLWithPath: args[2]))
    let reader = try AVAssetReader(asset: asset)
    guard let track = asset.tracks(withMediaType: .video).first else { throw Check.failed }
    let output = AVAssetReaderTrackOutput(track: track, outputSettings: [
        kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange])
    output.alwaysCopiesSampleData = false
    guard reader.canAdd(output) else { throw Check.failed }
    reader.add(output)
    guard reader.startReading() else { throw Check.failed }
    var report = Report(hits: Array(repeating: 0, count: config.templates.count))
    while let sample = output.copyNextSampleBuffer() {
        let time = CMSampleBufferGetPresentationTimeStamp(sample).seconds
        guard time.isFinite else { throw Check.failed }
        let ms = Int((time*1000).rounded())
        report.frames += 1
        if !config.windows.contains(where: { $0[0] <= ms && ms < $0[1] }) { continue }
        report.visible += 1
        guard let buffer = CMSampleBufferGetImageBuffer(sample) else { throw Check.failed }
        try autoreleasepool { try inspect(buffer, ms, config, &report) }
    }
    guard reader.status == .completed else { throw Check.failed }
    FileHandle.standardOutput.write(try JSONEncoder().encode(report))
}
do { try scan() } catch { exit(1) }
