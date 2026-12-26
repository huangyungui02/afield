import SwiftUI

final class ItinerarySelection: ObservableObject {
    @Published var index: Int?
}

struct ItineraryStopList: View {
    let items: [ItineraryMapItem]
    @ObservedObject var selection: ItinerarySelection
    let onSelect: (Int) -> Void
    private let tint = Color(red: 0.27, green: 0.36, blue: 0.26)

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 0) {
                    ForEach(items.indices, id: \.self) { index in
                        let item = items[index]
                        let selected = selection.index == index
                        VStack(alignment: .leading, spacing: 8) {
                            Button { onSelect(index) } label: {
                                HStack(alignment: .top, spacing: 12) {
                                    Text("\(index + 1)")
                                        .font(.footnote.weight(.semibold).monospacedDigit())
                                        .frame(width: 26, height: 26)
                                        .foregroundStyle(selected ? Color.white : Color.secondary)
                                        .background(selected ? tint : Color.secondary.opacity(0.1), in: Circle())
                                    VStack(alignment: .leading, spacing: 4) {
                                        Text(item.title).fontWeight(.medium).foregroundStyle(.primary)
                                        Text(item.time + (item.place.map { " · " + $0.name } ?? ""))
                                            .font(.footnote).foregroundStyle(.secondary)
                                    }
                                    Spacer(minLength: 0)
                                }
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .accessibilityAddTraits(selected ? .isSelected : [])
                            if selected, !item.description.isEmpty {
                                Text((try? AttributedString(markdown: item.description,
                                    options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)))
                                    ?? AttributedString(item.description))
                                    .font(.subheadline)
                                    .foregroundStyle(.secondary)
                                    .padding(.leading, 38)
                            }
                        }
                        .padding(12)
                        .background(selected ? tint.opacity(0.08) : Color.clear, in: RoundedRectangle(cornerRadius: 12))
                        .id(index)
                    }
                }
                .padding(.horizontal, 8)
                .padding(.bottom, 12)
            }
            .onChange(of: selection.index) { index in
                if let index { withAnimation { proxy.scrollTo(index, anchor: .top) } }
            }
        }
    }
}
