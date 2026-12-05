import SwiftUI
import TVCore

/// The sources as tiles in the library: switching the current source lives
/// here, not on Watch Now. A tile shows the source's icon and name, its engine, and how
/// long ago it last answered; tapping it makes it the source Watch Now shows.
/// The grid reads the live subscription, so a source added later appears on its own.
struct SourceTileGrid: View {
    @Environment(Store.self) private var store
    @Environment(\.dismiss) private var dismiss
    /// The source Watch Now shows (`RecommendationsView` reads the same key, so it follows).
    @AppStorage("recommendationSource") private var sourceKey = ""
    let config: Subscription

    /// The sources Watch Now can show, in the same order it uses.
    private var sites: [Site] { store.recommendationSites(config) }
    /// The source Watch Now is showing: the stored pick, else the first that is not paused,
    /// else the first — as `RecommendationsView` picks it.
    private var current: Site? {
        sites.first(where: { $0.key == sourceKey })
            ?? sites.first(where: { !SourceHealth.shared.paused($0, origin: config.origin) }) ?? sites.first
    }

    var body: some View {
        if !sites.isEmpty {
            LazyVGrid(columns: [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)], spacing: 12) {
                ForEach(sites) { site in
                    SourceTile(site: site, config: config, chosen: site.key == current?.key) {
                        // A new key restarts RecommendationsView's load task, so a
                        // quick run of taps only ever finishes the last one.
                        sourceKey = site.key
                        // Back to Watch Now, as picking a source on the Sources page does.
                        dismiss()
                    }
                }
            }
            .accessibilityIdentifier("library.sourceTiles")
        }
    }
}

/// One source as a tile: its icon and name, its engine, and when it last answered.
private struct SourceTile: View {
    @Environment(Store.self) private var store
    let site: Site
    let config: Subscription
    var chosen: Bool
    var choose: () -> Void

    var body: some View {
        let label = SourceLabel(site.name)
        Button(action: choose) {
            HStack(spacing: 12) {
                SourceIcon(site: site, label: label, size: 48)
                VStack(alignment: .leading, spacing: 4) {
                    HStack(spacing: 6) {
                        Text(label.parts.first ?? site.name).font(.headline).lineLimit(1)
                        SourceHealthDot(status: store.health(of: site))
                    }
                    Text(site.compatibility).font(.subheadline).foregroundStyle(.secondary).lineLimit(1)
                    Text(freshness).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
                Spacer(minLength: 0)
                if chosen {
                    Image(systemName: "checkmark.circle.fill").font(.title2).foregroundStyle(Brand.accent)
                        .accessibilityHidden(true)
                }
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background { TileSurface(focused: false, radius: 16) }
            .contentShape(Rectangle())
            .overlay {
                if chosen {
                    RoundedRectangle(cornerRadius: 16, style: .continuous)
                        .strokeBorder(Brand.accent, lineWidth: 1.5)
                }
            }
        }
        .tileButton()
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(site.name), \(site.compatibility)")
        .accessibilityIdentifier("library.sourceTile." + site.key)
    }

    /// How long ago the source last answered, or that it has not been asked yet.
    private var freshness: String {
        guard let last = SourceHealth.shared.lastSuccess(site, origin: config.origin) else {
            return L10n.text("Not tried yet")
        }
        return last.formatted(.relative(presentation: .named))
    }
}
