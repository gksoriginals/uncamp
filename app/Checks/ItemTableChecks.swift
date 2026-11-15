import Foundation

@main
struct ItemTableChecks {
    struct Expected: Codable { let id: String; let name: String; let action: String }
    struct Fixture: Codable { let events: [MemoryEvent]; let expected: [Expected] }
    static func main() throws {
        let fixture = try JSONDecoder().decode(Fixture.self, from: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1])))
        let items = ItemInstruction.current(events: fixture.events)
        precondition(items.count == fixture.expected.count)
        for (item, expected) in zip(items, fixture.expected) {
            precondition(item.id == expected.id && item.name == expected.name && item.action == expected.action)
        }
        precondition(items.first?.event.why?.contains("Never touch original source") == true)
        precondition(fixture.events.count == 4, "Current projections do not destroy history")
        print("Swift item table matches shared contract fixture")
    }
}
