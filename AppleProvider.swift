import Foundation
import FoundationModels

@main
struct AppleProvider {
    static func main() async {
        guard #available(macOS 26.0, *) else { exit(1) }
        guard case .available = SystemLanguageModel.default.availability else { exit(1) }
        if CommandLine.arguments.dropFirst().first == "probe" {
            print("ready")
            return
        }
        do {
            let input = FileHandle.standardInput.readDataToEndOfFile()
            let messages = try JSONDecoder().decode([[String:String]].self, from: input)
            guard messages.count == 2, let system = messages[0]["content"],
                  let request = messages[1]["content"] else { exit(1) }
            let session = LanguageModelSession(instructions: system)
            let answer = try await session.respond(to: request)
            print(answer.content)
        } catch {
            exit(1)
        }
    }
}
