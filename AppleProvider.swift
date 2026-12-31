import Foundation
import FoundationModels

@available(macOS 26.0, *)
@Generable
struct LocalIntent {
    @Guide(description: "One exact operation identifier from the allowed operations")
    var op: String
    @Guide(description: "Only literal operands from the request. Empty for no operands or an unspecified path. Never include flags.")
    var args: [String]
}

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
            if system.hasPrefix("Zshart intent v1.") {
                let reply = try await session.respond(to: request, generating: LocalIntent.self)
                let data = try JSONSerialization.data(withJSONObject: [
                    "v": 1, "op": reply.content.op, "args": reply.content.args
                ])
                FileHandle.standardOutput.write(data)
                return
            }
            let answer = try await session.respond(to: request)
            print(answer.content)
        } catch {
            exit(1)
        }
    }
}
