import SwiftUI
import TVCore

/// The sources as tiles in the library: switching the current source lives
/// here, not on Watch Now. A tile shows the source's icon and name, its engine, and how
/// long ago it last answered; tapping it makes it the source Watch Now shows.
/// The grid reads the live subscription, so a source added later appears on its own.
/// A subscription with more than one source folds into one tile: tapping it drills into
/// that subscription's sources on this same page, so picking one still goes straight
/// back to Watch Now.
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
    /// The sources page's groups, in the same order, without the hidden one.
    private var groups: [SourceGroup] {
        store.sourceGroups(includeHidden: false).filter { $0.kind != .hidden }
    }
    /// The group being drilled into, by id; nil shows the group list. Only the id is kept,
    /// so a deleted or switched-off subscription drops back to the list on its own.
    @State private var openGroupID: String?
    /// The drilled-into group, live from the store.
    private var openGroup: SourceGroup? {
        guard let openGroupID else { return nil }
        return groups.first { $0.id == openGroupID }
    }

    var body: some View {
        if !sites.isEmpty {
            if let openGroup {
                VStack(alignment: .leading, spacing: 12) {
                    backHeader(for: openGroup)
                    tileGrid(for: openGroup.sites.map { .source($0) })
                }
            } else {
                tileGrid(for: rows)
            }
        }
    }

    /// One row in the grid: a single source tile, or a subscription folded into one tile.
    private enum TileRow: Identifiable {
        case source(Site)
        case group(SourceGroup)
        var id: String {
            switch self {
            case .source(let site): site.key
            case .group(let group): "group." + group.id
            }
        }
    }

    /// The grid's rows, in the sources page's order: a subscription with more than one
    /// source folds into one tile; everything else stays a single source tile.
    private var rows: [TileRow] {
        groups.flatMap { group -> [TileRow] in
            if case .subscription = group.kind, group.sites.count > 1 { return [.group(group)] }
            return group.sites.map { .source($0) }
        }
    }

    /// The two-column tile grid for the given rows.
    private func tileGrid(for rows: [TileRow]) -> some View {
        LazyVGrid(columns: [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)], spacing: 12) {
            ForEach(rows) { row in
                switch row {
                case .source(let site):
                    SourceTile(site: site, config: config, chosen: site.key == current?.key) {
                        // A new key restarts RecommendationsView's load task, so a
                        // quick run of taps only ever finishes the last one.
                        sourceKey = site.key
                        // Back to Watch Now, as picking a source on the Sources page does.
                        dismiss()
                    }
                case .group(let group):
                    GroupTile(group: group, chosen: group.sites.contains { $0.key == current?.key }) {
                        openGroupID = group.id
                    }
                }
            }
        }
        .accessibilityIdentifier("library.sourceTiles")
    }

    /// The back header of a drilled-in group: back to the group list, the group's name,
    /// and how many sources it holds.
    private func backHeader(for group: SourceGroup) -> some View {
        HStack(spacing: 8) {
            Button { openGroupID = nil } label: {
                Label(L10n.text("All Sources"), systemImage: "chevron.left")
                    .font(.headline)
            }
            .accessibilityIdentifier("library.backToGroups")
            Text(group.title).font(.headline).lineLimit(1).truncationMode(.middle)
            Text(L10n.text("%lld sources", group.sites.count)).font(.subheadline).foregroundStyle(.secondary)
            Spacer(minLength: 0)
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

/// One subscription folded into a tile: its name, how many sources it holds, and when it
/// was last fetched. Tapping it drills into its sources on this same page.
private struct GroupTile: View {
    @Environment(Store.self) private var store
    let group: SourceGroup
    var chosen: Bool
    var open: () -> Void

    var body: some View {
        Button(action: open) {
            HStack(spacing: 12) {
                Image(systemName: "square.stack.3d.up.fill").font(.system(size: 48))
                    .frame(width: 48, height: 48).foregroundStyle(.secondary)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 4) {
                    Text(group.title).font(.headline).lineLimit(1).truncationMode(.middle)
                    Text(L10n.text("%lld sources", group.sites.count)).font(.subheadline).foregroundStyle(.secondary).lineLimit(1)
                    Text(updated).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
                Spacer(minLength: 0)
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(.tertiary)
                    .accessibilityHidden(true)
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
        .accessibilityLabel("\(group.title), \(L10n.text("%lld sources", group.sites.count))")
        .accessibilityIdentifier("library.groupTile." + group.id)
    }

    /// When the subscription was last fetched, or that it has not been loaded yet.
    private var updated: String {
        guard let date = store.documents[group.id]?.importedAt else {
            return L10n.text("Not loaded yet")
        }
        return L10n.text("Updated %@", date.formatted(.relative(presentation: .named, unitsStyle: .abbreviated)))
    }
}
