import SwiftUI
import TVCore

/// The Pro / Core tag on settings rows. It used to live with the Pro member card;
/// the card is gone now, but Settings still tags its rows with it.
struct MemberTag: View {
    enum Kind: Equatable {
        case pro, core

        /// From the server's `tier`: "pro" or "core". Nil for anything else, and for Pro where Pro isn't offered.
        @MainActor init?(tier: String?) {
            switch tier {
            case "pro" where AccountStore.shared.proAvailable: self = .pro
            case "core": self = .core
            default: return nil
            }
        }

        var title: String { self == .pro ? L10n.text("Pro") : L10n.text("Core") }
        var note: String {
            self == .pro ? L10n.text("Feedback from Pro members is handled first.") : L10n.text("Feedback from Core members is handled first.")
        }
        var gradient: LinearGradient {
            LinearGradient(colors: self == .pro ? [Color(red: 1, green: 0.72, blue: 0.2), Color(red: 1, green: 0.5, blue: 0.2)]
                                                : [Color(red: 0.69, green: 0.47, blue: 1), Color(red: 0.45, green: 0.3, blue: 0.95)],
                           startPoint: .topLeading, endPoint: .bottomTrailing)
        }
        /// Words in its colour, readable on light and dark.
        var accent: Color { self == .pro ? Color(red: 0.9, green: 0.55, blue: 0.1) : Color(red: 0.55, green: 0.36, blue: 0.95) }
    }

    let kind: Kind
    var body: some View {
        Text(kind.title)
            #if os(tvOS)
            .font(.system(size: 20, weight: .bold))
            .padding(.horizontal, 12).padding(.vertical, 4)
            #else
            .font(.caption.weight(.bold))
            .padding(.horizontal, 7).padding(.vertical, 2)
            #endif
            .foregroundStyle(.white)
            .background(kind.gradient, in: Capsule())
            .lineLimit(1)
            .fixedSize()
    }
}
