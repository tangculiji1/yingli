import SwiftUI
import TVCore

/// The sources as tiles, opened from the switch on Watch Now: switching the current source lives here.
/// A tile shows the source's icon and name, its engine, and how long ago it last answered;
/// tapping it makes it the source Watch Now shows. New sources appear here on their own:
/// the grid reads the live subscription from the store, so adding a source refreshes it.
struct SourceLibraryView: View {
    @Environment(Store.self) private var store
    /// Opens the sources page, where sources are added and removed.
    private var openSection = SectionOpener()

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Text(L10n.text("Library Sources")).font(.title3.weight(.bold))
                if let config = store.subscription {
                    SourceTileGrid(config: config)
                } else {
                    VStack(spacing: 8) {
                        Image(systemName: "square.grid.2x2.fill")
                            .font(.largeTitle).foregroundStyle(.secondary)
                        Text(L10n.text("No Sources Yet")).font(.headline)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.top, 32)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
        }
        .navigationTitle(AppSection.library.title)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button(L10n.text("Edit")) { openSection(.sites) }
                    .accessibilityIdentifier("library.editSources")
            }
        }
    }
}
