// The page in a WKWebView, as Brice's Mac app shows it. A line of JSON in, one out. Throwaway.
import AppKit
import WebKit
func out(_ what: [String: Any]) {
    let data = try! JSONSerialization.data(withJSONObject: what)
    print(String(data: data, encoding: .utf8)!); fflush(stdout)
}
final class Shown: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    let web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1200, height: 900))
    var window: NSWindow!
    var ready = false
    func applicationDidFinishLaunching(_ n: Notification) {
        window = NSWindow(contentRect: web.frame, styleMask: [.titled], backing: .buffered, defer: false)
        window.contentView = web; window.makeKeyAndOrderFront(nil)
        web.navigationDelegate = self
        web.load(URLRequest(url: URL(string: CommandLine.arguments[1])!))
    }
    func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { out(["error": "\(e)"]) }
    func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
        if ready { return }
        ready = true; out(["value": "ready"])
        Thread.detachNewThread {
            while let line = readLine() {
                let code = (try! JSONSerialization.jsonObject(with: Data(line.utf8)) as! [String: String])["code"]!
                DispatchQueue.main.async {
                    self.web.callAsyncJavaScript(code, arguments: [:], in: nil, in: .page) { result in
                        switch result {
                        case .success(let value): out(["value": value])
                        case .failure(let error): out(["error": "\(error)"])
                        }
                    }
                }
            }
            exit(0)
        }
    }
}
let app = NSApplication.shared
app.setActivationPolicy(.regular)
let shown = Shown()
app.delegate = shown
app.run()
