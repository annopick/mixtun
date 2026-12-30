import CoreGraphics
import Foundation
import Darwin

func stop(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

let arguments = CommandLine.arguments
guard arguments.count == 3, let hz = Int(arguments[1]), [60, 120, 144, 165].contains(hz) else {
    stop("用法: with-refresh Hz /path/to/probe")
}
let display = CGMainDisplayID()
guard CGDisplayIsActive(display) != 0, CGDisplayIsAsleep(display) == 0,
      CGDisplayIsInMirrorSet(display) == 0, let original = CGDisplayCopyDisplayMode(display),
      let modes = CGDisplayCopyAllDisplayModes(display, [kCGDisplayShowDuplicateLowResolutionModes as String: true] as CFDictionary) as? [CGDisplayMode] else {
    stop("目标显示器不可用于前台采样")
}
guard let target = modes.first(where: {
    abs($0.refreshRate - Double(hz)) < 0.2 && $0.width == original.width && $0.height == original.height &&
    $0.pixelWidth == original.pixelWidth && $0.pixelHeight == original.pixelHeight
}) else {
    stop("没有相同缩放和像素尺寸的目标刷新率")
}
guard CGDisplaySetDisplayMode(display, target, nil) == .success else {
    stop("无法切换当前进程的显示模式")
}
guard let selected = CGDisplayCopyDisplayMode(display), abs(selected.refreshRate - Double(hz)) < 0.2 else {
    stop("系统返回的刷新率与目标不符")
}
FileHandle.standardError.write(Data("active=\(selected.refreshRate)Hz size=\(selected.pixelWidth)x\(selected.pixelHeight) scaled=\(selected.width)x\(selected.height)\n".utf8))
Thread.sleep(forTimeInterval: 2)
let probe = Process()
probe.executableURL = URL(fileURLWithPath: arguments[2])
probe.arguments = ["--sample-hz=\(hz)"]
probe.standardOutput = FileHandle.standardOutput
probe.standardError = FileHandle.standardError
do {
    try probe.run()
    probe.waitUntilExit()
    guard CGDisplaySetDisplayMode(display, original, nil) == .success,
          CGDisplayCopyDisplayMode(display)?.ioDisplayModeID == original.ioDisplayModeID else {
        stop("未确认显示模式恢复")
    }
    FileHandle.standardError.write(Data("restored=\(original.refreshRate)Hz mode=\(original.ioDisplayModeID)\n".utf8))
    exit(probe.terminationStatus)
} catch {
    stop("启动原生采样程序失败: \(error)")
}
