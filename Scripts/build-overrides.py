#!/usr/bin/env python3
"""Small source adjustments applied to a clean checkout right before the Xcode build.

They live here instead of in the sources themselves because this repository is edited
through the GitHub API from a phone, which refuses files above roughly 150 KB.
Each one is idempotent, so running this twice changes nothing.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RENAMES = {"映匣": "影栗", "Yingxia": "Yingli"}

# Add from File opens the browser from UIKit: SwiftUI's `.fileImporter` does nothing at all on some
# iPhones, and it is on a view inside the Add Subscription sheet there. The picked file goes through
# the same `importSubscriptionFile`, and `.fileImporter` stays in place as the fallback.
SETTINGS_METHODS = '''    /// The browser from UIKit (see `DocumentPicker`), with `.fileImporter` as the fallback.
    private func addFromFile() {
        focused = false
        if !DocumentPicker.present(SubscriptionFile.types, onPick: importFile) { choosesFile = true }
    }

    private func importFile(_ file: URL) {
        Task {
            await store.importSubscriptionFile(file)
            if store.importError == nil { dismiss() }
        }
    }

'''

LIVE_METHODS = '''    /// The browser from UIKit (see `DocumentPicker`), with `.fileImporter` as the fallback.
    private func addFromFile() {
        #if os(iOS)
        if DocumentPicker.present(SubscriptionFile.types, onPick: { file in
            Task { await store.importSubscriptionFile(file) }
        }) { return }
        #endif
        #if !os(tvOS)
        choosesFile = true
        #endif
    }

'''

# The 映匣 account card and the run of feedback tiles that follows it on iPhone, iPad and Mac.
# 1.8.40 puts the card in its own `#if !os(iOS)` block, so the match takes the directive too:
# without it the `#if` would be left open and the file would not compile.
ACCOUNT_CARD = re.compile(
    r"            #if !os\(iOS\)\n"
    r"            // Who is signed in: their feedback points, and Pro\.\n"
    r".*?\n            #endif\n\n",
    re.S,
)

# The feedback tiles are their own blocks now, so they need their own matches: the iOS
# Help & Feedback tiles, and the macOS Send Feedback / Telegram Group rows.
HELP_FEEDBACK_IOS = re.compile(
    r"            // Two tiles side by side, so the way to the developer reads as a place, not two more rows\.\n"
    r".*?\n            \} header: \{\n                Text\(L10n\.text\(\"Help & Feedback\"\)\)\n            \}\n",
    re.S,
)
FEEDBACK_MAC = re.compile(
    r"            #if !os\(iOS\)\n"
    r"            Section \{\n"
    r"                SettingsLinkRow\(symbol: \"bubble\.left\.and\.text\.bubble\.right\.fill\".*?\n"
    r"            #endif\n",
    re.S,
)

# The same two sections on Apple TV.
ACCOUNT_CARD_TV = '''            if !updates.available.isEmpty { updateSection }
            TVSettingsSection { AccountSettingsRow() }
            // First in the list, beside the app: a problem or an idea is one press away.
            TVSettingsSection {
                TVSettingsLink(title: L10n.text("Send Feedback")) { FeedbackView() }
                TVSettingsLink(title: L10n.text("Telegram Group")) { TelegramGroupView() }
            }
'''

UPDATE_CHANNEL = (
    "    static var channel: Channel { Distribution.isTestFlight ? .testFlight"
    " : Distribution.isAppStore ? .none : .direct }"
)

# Settings keeps the upstream 1.8.40 layout now: no top cards are added and no
# Accounts section is put back. The Profiles rows and the iCloud switch stay where they are.

LIVE_FEED = 'URL(string: "https://yingxia.getmegaportal.com/releases.json")!'
DEAD_FEED = 'URL(string: "http://127.0.0.1:9/releases.json")!'


def rename_interface_strings() -> int:
    """Only the right-hand side of a .strings entry: the left side is the lookup key."""
    changed = 0
    for path in sorted(ROOT.glob("App/Resources/*.lproj/InfoPlist.strings")) + sorted(
        ROOT.glob("Sources/TVCore/Resources/*.lproj/Localizable.strings")
    ):
        out, count = [], 0
        for line in path.read_text(encoding="utf-8").splitlines(True):
            match = re.match(r'^(\s*".*?"\s*=\s*")(.*)("\s*;\s*)$', line)
            if match:
                value = match.group(2)
                for old, new in RENAMES.items():
                    value = value.replace(old, new)
                if value != match.group(2):
                    count += 1
                    line = match.group(1) + value + match.group(3)
            out.append(line)
        if count:
            path.write_text("".join(out), encoding="utf-8")
            changed += count
    return changed


def accept_any_file() -> bool:
    """Add from File dimmed files whose type iOS did not recognise; accept any data file."""
    path = ROOT / "App/SettingsView.swift"
    text = path.read_text(encoding="utf-8")
    old = "static let types: [UTType] = [.json, .pythonScript, .javaScript, .m3uPlaylist, .plainText]"
    new = "static let types: [UTType] = [.json, .pythonScript, .javaScript, .m3uPlaylist, .plainText, .data]"
    if old not in text:
        return False
    path.write_text(text.replace(old, new), encoding="utf-8")
    return True


def pick_files_through_uikit() -> int:
    """Point Add from File at `DocumentPicker`, in the subscription sheet and the live editor."""
    changed = 0
    for name, opening, methods in (
        ("App/SettingsView.swift", "    private func add() {\n        guard canAdd else { return }", SETTINGS_METHODS),
        ("App/LiveView.swift", "    private func add() {\n        Task { await store.importSubscription() }", LIVE_METHODS),
    ):
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        if "private func addFromFile()" in text:
            continue
        before = text
        text = text.replace("Button { choosesFile = true } label: {", "Button(action: addFromFile) {", 1)
        if opening not in text:
            raise SystemExit(f"{name}: could not find the add() that follows the button")
        text = text.replace(opening, methods + opening, 1)
        if text != before:
            path.write_text(text, encoding="utf-8")
            changed += 1
    if changed:
        return changed
    return 0


def hide_upstream_accounts() -> list:
    """Take out the 映匣 account card, the Send Feedback tile and the Telegram group link."""
    path = ROOT / "App/SettingsView.swift"
    text = path.read_text(encoding="utf-8")
    before = text
    text, phones = ACCOUNT_CARD.subn("", text, count=1)
    tvs = text.count(ACCOUNT_CARD_TV)
    text = text.replace(ACCOUNT_CARD_TV, "")
    text, ios_feedback = HELP_FEEDBACK_IOS.subn("", text, count=1)
    text, mac_feedback = FEEDBACK_MAC.subn("", text, count=1)
    if text != before:
        path.write_text(text, encoding="utf-8")
    return [phones, tvs]


def turn_off_updates() -> list:
    """No news from the upstream release feed: no fetch, no Software Update row, no What's New."""
    channel = False
    path = ROOT / "App/Updates.swift"
    text = path.read_text(encoding="utf-8")
    if UPDATE_CHANNEL in text:
        path.write_text(text.replace(UPDATE_CHANNEL,
                                     "    static var channel: Channel { .none }"), encoding="utf-8")
        channel = True
    feed = False
    path = ROOT / "Sources/TVCore/ReleaseFeed.swift"
    text = path.read_text(encoding="utf-8")
    if LIVE_FEED in text:
        path.write_text(text.replace(LIVE_FEED, DEAD_FEED), encoding="utf-8")
        feed = True
    return [channel, feed]


REX_CASE = '    case sunset = "Sunset", rose = "Rose", crimson = "Crimson", orchid = "Orchid", graphite = "Graphite"\n'
REX_CASE_NEW = (REX_CASE
                + "    /// Rex: near-black pages and a violet highlight, the look of Rex - All Your Media.\n"
                + '    case rex = "Rex"\n')
REX_TITLE_ANCHOR = '        case .custom: L10n.text("Custom")\n'
REX_PALETTE_ANCHOR = '        .orchid: hued(285, light: Color(red: 0.60, green: 0.26, blue: 0.80), dark: Color(red: 0.84, green: 0.63, blue: 1.0)),\n'
REX_PALETTE_OLD = '''        // Rex: a near-black canvas, white panels on light pages, and a violet highlight.
        .rex: ThemePalette(accentLight: rgb(0.42, 0.35, 0.95), accentDark: rgb(0.55, 0.46, 1.0),
                           onAccentLight: .white, onAccentDark: .white,
                           backdropLight: rgb(0.97, 0.97, 0.98), backdropDark: rgb(0.035, 0.035, 0.045),
                           surfaceLight: .white, surfaceDark: rgb(0.095, 0.095, 0.115),
                           tvSurface: rgb(0.07, 0.07, 0.085), tvRaised: rgb(0.13, 0.13, 0.155)),
'''
REX_PALETTE = '''        // Rex: near-black pages, neutral charcoal panels, and a white pill for prominent actions.
        .rex: ThemePalette(accentLight: rgb(0.06, 0.06, 0.07), accentDark: rgb(0.95, 0.95, 0.97),
                           onAccentLight: .white, onAccentDark: rgb(0.04, 0.04, 0.05),
                           backdropLight: rgb(0.985, 0.985, 0.99), backdropDark: rgb(0.030, 0.030, 0.035),
                           surfaceLight: .white, surfaceDark: rgb(0.085, 0.085, 0.100),
                           tvSurface: rgb(0.055, 0.055, 0.065), tvRaised: rgb(0.115, 0.115, 0.135)),
'''
REX_STANDARD = "    static let standard = ColorTheme.classic\n"
REX_RADIUS = "    static let radius: CGFloat = 12\n"
REX_STORED = "        current = defaults.string(forKey: Self.key).flatMap(ColorTheme.init(rawValue:)) ?? .standard\n"
REX_MATERIAL = "                shape.fill(.ultraThinMaterial).overlay { if let tint = style.tint { shape.fill(tint) } }\n"
REX_GLASS = "    public static let current = drawsGlass(model: ErrorReports.model)\n"

# 1.8.40 put an Edit Layout button first in Discover's toolbar, so the anchor is the
# search button itself now (it is the only ToolbarItem with a magnifying glass).
CALENDAR_ANCHOR = '''            ToolbarItem(placement: .primaryAction) {
                Button { searchShown = true } label: { Image(systemName: "text.magnifyingglass") }
'''
CALENDAR_NEW = '''            ToolbarItem(placement: .primaryAction) {
                Button { openRoute?(Route { AnyView(WatchCalendarView()) }) } label: { Image(systemName: "calendar") }
                    .accessibilityLabel(L10n.text("Following Calendar"))
                    .accessibilityIdentifier("discover.watchCalendar")
            }
            ToolbarItem(placement: .primaryAction) {
                Button { searchShown = true } label: { Image(systemName: "text.magnifyingglass") }
'''


def rex_look() -> list:
    """A Rex theme (near-black pages, white pills) as the standard look, and Rex's rounder blocks."""
    done = []
    path = ROOT / "App/ColorThemes.swift"
    text = path.read_text(encoding="utf-8")
    before = text
    if 'case rex = "Rex"' not in text:
        for piece, name in ((REX_CASE, "the theme cases"), (REX_TITLE_ANCHOR, "the theme titles"),
                            (REX_PALETTE_ANCHOR, "the palettes"), (REX_STANDARD, "the standard theme")):
            if piece not in text:
                raise SystemExit(f"App/ColorThemes.swift: could not find {name}")
        text = text.replace(REX_CASE, REX_CASE_NEW, 1)
        text = text.replace(REX_TITLE_ANCHOR, '        case .rex: L10n.text("Rex")\n' + REX_TITLE_ANCHOR, 1)
        text = text.replace(REX_PALETTE_ANCHOR, REX_PALETTE_ANCHOR + REX_PALETTE, 1)
        text = text.replace(REX_STANDARD, "    static let standard = ColorTheme.rex\n", 1)
        done.append("theme")
    if REX_PALETTE_OLD in text:
        text = text.replace(REX_PALETTE_OLD, REX_PALETTE, 1)
        done.append("palette")
    if text != before:
        path.write_text(text, encoding="utf-8")

    path = ROOT / "App/SettingsView.swift"
    text = path.read_text(encoding="utf-8")
    if REX_RADIUS in text:
        path.write_text(text.replace(REX_RADIUS, "    static let radius: CGFloat = 18\n", 1), encoding="utf-8")
        done.append("radius")
    return done


def rex_skin() -> list:
    """Rex's chrome: cards are flat instead of glassy, and the old default theme moves to Rex."""
    done = []

    path = ROOT / "App/ColorThemes.swift"
    text = path.read_text(encoding="utf-8")
    before = text
    if REX_STORED in text:
        text = text.replace(REX_STORED,
                            "        let stored = defaults.string(forKey: Self.key).flatMap(ColorTheme.init(rawValue:))\n"
                            "        // Rex is the app's look now: a viewer left on the old default (Classic) moves with it.\n"
                            "        current = stored.map { $0 == .classic ? .rex : $0 } ?? .standard\n"
                            "        if stored == .classic { defaults.removeObject(forKey: Self.key) }\n", 1)
        done.append("migrate")
    if text != before:
        path.write_text(text, encoding="utf-8")

    path = ROOT / "App/GlassKit.swift"
    text = path.read_text(encoding="utf-8")
    if REX_MATERIAL in text:
        path.write_text(text.replace(REX_MATERIAL,
                                     "                shape.fill(ColorThemes.shared.current.palette.panel)"
                                     ".overlay { if let tint = style.tint { shape.fill(tint) } }\n", 1),
                        encoding="utf-8")
        done.append("flat")

    path = ROOT / "Sources/TVCore/LiquidGlassSupport.swift"
    text = path.read_text(encoding="utf-8")
    if REX_GLASS in text:
        path.write_text(text.replace(REX_GLASS, "    public static let current = false\n", 1), encoding="utf-8")
        done.append("solid")
    return done


def add_watch_calendar() -> bool:
    """A calendar button in Discover's toolbar, opening the following calendar."""
    if not (ROOT / "App/WatchCalendarView.swift").exists():
        raise SystemExit("App/WatchCalendarView.swift is missing")
    path = ROOT / "App/DiscoverView.swift"
    text = path.read_text(encoding="utf-8")
    if "discover.watchCalendar" in text:
        return False
    if CALENDAR_ANCHOR not in text:
        raise SystemExit("App/DiscoverView.swift: could not find the toolbar")
    path.write_text(text.replace(CALENDAR_ANCHOR, CALENDAR_NEW, 1), encoding="utf-8")
    return True


GLOBAL_SEARCH_BUTTON = """            ToolbarItem(placement: .primaryAction) {
                Button {
                    // Opened as a page on Discover's own stack, so Back returns here: Global Search
                    // has no tab any more, and the More stack's back button would only lead to More.
                    // No back section: the pushed page's own back button is the way back.
                    store.sectionBeforeSearch = nil
                    openRoute?(Route { AnyView(GlobalSearchView()) })
                } label: { Image(systemName: "magnifyingglass") }
                    .accessibilityLabel(L10n.text("Global Search"))
                    .accessibilityIdentifier("discover.globalSearch")
            }
"""


def add_global_search_button() -> bool:
    """A Global Search button in Discover's toolbar, opening search on Discover's stack."""
    path = ROOT / "App/DiscoverView.swift"
    text = path.read_text(encoding="utf-8")
    if "discover.globalSearch" in text:
        return False
    if CALENDAR_ANCHOR not in text:
        raise SystemExit("App/DiscoverView.swift: could not find the toolbar")
    path.write_text(text.replace(CALENDAR_ANCHOR, GLOBAL_SEARCH_BUTTON + CALENDAR_ANCHOR, 1), encoding="utf-8")
    return True


# The switch beside the source capsule on Watch Now opens the library (the source tiles)
# instead of the Sources page: choosing a tile switches the source and comes back here,
# as picking a source on the Sources page does. The capsule itself still opens the
# current source's own page, and pickSource() stays for tvOS.
SWITCH_BUTTON_OLD = """            Button { pickSource(site) } label: {
"""
SWITCH_BUTTON_NEW = """            Button { openRoute?(Route { AnyView(SectionPage(section: .library).tvDefaultControls()) }) } label: {
"""
SWITCH_DOC_OLD = "    /// The chosen source as a capsule that opens it, and a switch beside it that opens the Sources page to choose another.\n"
SWITCH_DOC_NEW = "    /// The chosen source as a capsule that opens it, and a switch beside it that opens the library to choose another.\n"


def open_library_from_switch() -> bool:
    """The switch beside the source capsule on Watch Now opens the library."""
    path = ROOT / "App/DiscoveryView.swift"
    text = path.read_text(encoding="utf-8")
    if "SectionPage(section: .library)" in text:
        return False
    if SWITCH_BUTTON_OLD not in text:
        raise SystemExit("App/DiscoveryView.swift: could not find the source switch button")
    text = text.replace(SWITCH_BUTTON_OLD, SWITCH_BUTTON_NEW, 1)
    if SWITCH_DOC_OLD in text:
        text = text.replace(SWITCH_DOC_OLD, SWITCH_DOC_NEW, 1)
    path.write_text(text, encoding="utf-8")
    return True


# The four shortcut tiles on the General row, and the plain SF Symbols they become.
# The titles and destinations stay the same; only the coloured Kubai artwork goes.
SHORTCUT_ICONS = (
    ("k-play-cyan", "play.fill"),
    ("k-sliders-indigo", "slider.horizontal.3"),
    ("k-palette-purple", "paintpalette.fill"),
    ("k-sparkles-indigo", "sparkles"),
)

# The three Library rows on iPhone, whose coloured tint becomes the plain foreground.
# They are replaced only inside the iOS Library section: the Mac copy below it has the
# same two rows, and a plain first-occurrence replace would eat those on a second run.
LIBRARY_TINTS = (
    ('FormLabel(symbol: "square.grid.2x2.fill", tint: .indigo, title: L10n.text("Sources & Accounts"))',
     'FormLabel(symbol: "square.grid.2x2.fill", tint: .primary, title: L10n.text("Sources & Accounts"))'),
    ('FormLink(symbol: "person.2.fill", tint: .teal, title: L10n.text("Profiles"), value: store.profile.title) { ProfilesView() }',
     'FormLink(symbol: "person.2.fill", tint: .primary, title: L10n.text("Profiles"), value: store.profile.title) { ProfilesView() }'),
    ('FormLink(symbol: "externaldrive.badge.timemachine", tint: .indigo, title: L10n.text("Backup & Restore"),',
     'FormLink(symbol: "externaldrive.badge.timemachine", tint: .primary, title: L10n.text("Backup & Restore"),'),
)

# IconStyle is stored in seven places (the @AppStorage defaults) plus the fallback
# in IconStyle.current and the standard value in the settings catalogue.
# (AccountView.swift is gone now — remove_pro_dead_code deletes the Pro pages —
# so it is not in this list any more.)
ICON_STYLE_FILES = (
    ("App/SettingsView.swift", "private var style = IconStyle.kubai", "private var style = IconStyle.symbols"),
    ("App/MoreView.swift", "private var iconStyle = IconStyle.kubai", "private var iconStyle = IconStyle.symbols"),
    ("App/SourcesLibraryView.swift", "private var style = IconStyle.kubai", "private var style = IconStyle.symbols"),
)


def recolor_settings_icons() -> list:
    """The General tiles and the Library rows in black and white, and System Symbols as the default icon style."""
    done = []

    path = ROOT / "App/SettingsView.swift"
    text = path.read_text(encoding="utf-8")
    before = text
    for old, new in SHORTCUT_ICONS:
        text = text.replace(f'shortcut("{old}",', f'shortcut("{new}",', 1)
    start = text.find("            #if os(iOS)\n            // The library and where it lives,")
    end = text.find('            } header: {\n                Text(L10n.text("Library"))', start)
    if start < 0 or end < 0:
        raise SystemExit("App/SettingsView.swift: could not find the iOS Library section")
    head, section, tail = text[:start], text[start:end], text[end:]
    for old, new in LIBRARY_TINTS:
        section = section.replace(old, new, 1)
    text = head + section + tail
    if text != before:
        path.write_text(text, encoding="utf-8")
        done.append("tiles")

    changed_defaults = False
    for name, old, new in ICON_STYLE_FILES:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        if old in text:
            path.write_text(text.replace(old, new), encoding="utf-8")
            changed_defaults = True
    if changed_defaults:
        done.append("defaults")

    path = ROOT / "App/SourcesLibraryView.swift"
    text = path.read_text(encoding="utf-8")
    old = "UserDefaults.standard.string(forKey: key).flatMap(IconStyle.init(rawValue:)) ?? .kubai"
    if old in text:
        path.write_text(text.replace(old, "UserDefaults.standard.string(forKey: key).flatMap(IconStyle.init(rawValue:)) ?? .symbols"),
                        encoding="utf-8")
        done.append("fallback")

    path = ROOT / "App/Agent/Tools/SettingsCatalog.swift"
    text = path.read_text(encoding="utf-8")
    old = "standard: IconStyle.kubai.rawValue,"
    if old in text:
        path.write_text(text.replace(old, "standard: IconStyle.symbols.rawValue,"), encoding="utf-8")
        done.append("catalogue")
    return done


def dim_settings_glow() -> bool:
    """The purple glow behind Settings is barely there in the light look, so the page reads as flat and pale."""
    path = ROOT / "App/SettingsDashboard.swift"
    text = path.read_text(encoding="utf-8")
    old = "let strength = scheme == .dark ? 1.0 : 0.6"
    if old not in text:
        return False
    path.write_text(text.replace(old, "let strength = scheme == .dark ? 1.0 : 0.15"), encoding="utf-8")
    return True


# The 映匣 account card at the top of Settings on iPhone/iPad, and the daily-points
# check that pings the account server every time the app comes to the foreground.
ACCOUNT_HEADER = re.compile(
    r"        Section \{\n"
    r"            AccountHeaderRow\(\)\.settingsAnchor\(\.account\)\n"
    r"        \}\n",
    re.S,
)
MARK_ACTIVE_DAY = """                // A day of use earns a point while signed in (Settings › Account).
                .onChange(of: scenePhase, initial: true) { _, phase in
                    if phase == .active { Task { await AccountStore.shared.markActiveDay() } }
                }
"""


def remove_yingxia_account() -> list:
    """The account card on top of Settings, and the daily-points ping on every foreground."""
    done = []

    path = ROOT / "App/SettingsView.swift"
    text = path.read_text(encoding="utf-8")
    if "AccountHeaderRow()" in text:
        new, count = ACCOUNT_HEADER.subn("", text, count=1)
        if count != 1:
            raise SystemExit("App/SettingsView.swift: could not find the account card section")
        path.write_text(new, encoding="utf-8")
        done.append("card")
    # The card's own lead comment describes a card that is gone now.
    text = path.read_text(encoding="utf-8")
    stale = ("        // Who is signed in leads, large, like the account card at the top of the Settings app; the app's own name and\n"
             "        // version are the first row of About. A waiting release is a banner right under the account.\n")
    if stale in text:
        path.write_text(text.replace(stale, "", 1), encoding="utf-8")

    path = ROOT / "App/TVBoxApp.swift"
    text = path.read_text(encoding="utf-8")
    if "markActiveDay()" in text:
        if MARK_ACTIVE_DAY not in text:
            raise SystemExit("App/TVBoxApp.swift: could not find the daily-points check")
        path.write_text(text.replace(MARK_ACTIVE_DAY, ""), encoding="utf-8")
        done.append("daily points")
    return done


# The thanks at the bottom of Settings, and the two checks that fetch their lists
# every time Settings opens.
THANKS_COMMENT = (
    "            // The thanks read as an appendix: under About, after the version and the licence, so the page\n"
    "            // leads with the settings and ends with the credit.\n"
)
THANKS_ROWS = (
    "            if store.extrasUnlocked { ContributorsSection() }\n"
    "            if store.extrasUnlocked, AccountStore.shared.proAvailable { SupportersSection() }\n"
)
LISTS_TASK = """        .task(id: store.extrasUnlocked) {
            guard store.extrasUnlocked else { return }
            await ContributorList.shared.check()
            if AccountStore.shared.proAvailable { await SupporterList.shared.check() }
        }
"""


def remove_supporters_contributors() -> list:
    """The Supporters and Contributors sections, and the list checks that fetch them."""
    done = []
    path = ROOT / "App/SettingsView.swift"
    text = path.read_text(encoding="utf-8")
    if "ContributorsSection()" in text or "SupportersSection()" in text:
        text = text.replace(THANKS_COMMENT + THANKS_ROWS, "", 1)
        text = text.replace(THANKS_ROWS, "")
        if "ContributorsSection()" in text or "SupportersSection()" in text:
            raise SystemExit("App/SettingsView.swift: could not remove the thanks sections")
        path.write_text(text, encoding="utf-8")
        done.append("sections")
    text = path.read_text(encoding="utf-8")
    if "ContributorList.shared.check()" in text or "SupporterList.shared.check()" in text:
        if text.count(LISTS_TASK) != 2:
            raise SystemExit("App/SettingsView.swift: expected 2 list checks, found "
                             f"{text.count(LISTS_TASK)}")
        path.write_text(text.replace(LISTS_TASK, ""), encoding="utf-8")
        done.append("checks")
    return done


# About, iPhone and Mac: the whole `#if os(iOS) ... #else ... #endif` block, from the
# comment that opens it to the footer that closes it.
ABOUT_IOS_MAC = re.compile(
    r"            #if os\(iOS\)\n"
    r"            // As in the Settings app: one-line rows with their state on the right, and the notes under\n"
    r"            // each group instead of a second line and a small link inside the row\.\n"
    r"            Section \{\n"
    r".*?\n"
    r"                if store\.extrasUnlocked \{ Text\(supportNote\) \}\n"
    r"            \}\n"
    r"            #endif\n",
    re.S,
)

# About on Apple TV: the single section with the licence link.
ABOUT_TV = re.compile(
    r"            TVSettingsSection\(title: L10n\.text\(\"About\"\),\n"
    r".*?\n"
    r"                TVSettingsLink\(title: L10n\.text\(\"Open Source Licenses\"\)\) \{ LicensesView\(\) \}\n"
    r"            \}\n",
    re.S,
)

# The three search entries whose pages are gone: the account, the feedback form, the Telegram group.
SEARCH_DEAD = (
    '        let secAccounts = L10n.text("Accounts")\n',
    '        add(.account, title: L10n.text("Sign In"), section: secAccounts, subtitle: L10n.text("Feedback points and Pro codes"),\n'
    '            keywords: ["account", "pro", "points", "login", "账号", "登录", "积分", "会员"])\n',
    '        add(.feedback, title: L10n.text("Send Feedback"), section: secGeneral, subtitle: L10n.text("Report a problem or share an idea"),\n'
    '            keywords: ["feedback", "bug", "issue", "report", "反馈", "建议"])\n',
    '        add(.telegram, title: L10n.text("Telegram Group"), section: secGeneral, subtitle: L10n.text("Chat with the developer and other users"),\n'
    '            keywords: ["telegram", "tg", "group", "chat", "电报", "群组"])\n',
)


def remove_about_and_search_entries() -> list:
    """The About section on every platform, and the search entries for what is gone."""
    done = []
    path = ROOT / "App/SettingsView.swift"
    text = path.read_text(encoding="utf-8")
    if 'Text(L10n.text("About"))' in text:
        new, count = ABOUT_IOS_MAC.subn("", text, count=1)
        if count != 1:
            raise SystemExit("App/SettingsView.swift: could not find the About section")
        new, count = ABOUT_TV.subn("", new, count=1)
        if count != 1:
            raise SystemExit("App/SettingsView.swift: could not find the About section on Apple TV")
        path.write_text(new, encoding="utf-8")
        done.append("section")
    text = path.read_text(encoding="utf-8")
    if "add(.account," in text or "add(.feedback," in text or "add(.telegram," in text:
        for piece in SEARCH_DEAD:
            if piece not in text:
                raise SystemExit("App/SettingsView.swift: could not find a dead search entry")
            text = text.replace(piece, "", 1)
        path.write_text(text, encoding="utf-8")
        done.append("search")
    return done


# Trakt is dead in this build (no app ID): the greyed-out card beside iCloud, the sync
# row on Mac and TV, and the guarded entry in the Mac/TV settings list.
TRAKT_CARD = re.compile(
    r"                    // Builds without a Trakt app ID show it greyed out with why, instead of hiding it \(#3116\)\.\n"
    r".*?\n"
    r"                    \.settingsAnchor\(\.trakt\)\n",
    re.S,
)
TRAKT_ROW = re.compile(
    r"                // Next to the other sync: what's watched, checked in on Trakt \(#2957\)\. Builds without a Trakt app ID\n"
    r".*?\n"
    r"                    if !Trakt\.isAvailable \{ Text\(L10n\.text\(\"This build has no Trakt key, so Trakt sign-in is unavailable\.\"\)\) \}\n"
    r"                \}\n",
    re.S,
)
TRAKT_TV = """                // What's watched, checked in on Trakt (#2957). Only in builds with a Trakt app ID.
                if Trakt.isAvailable {
                    TVSettingsSection { TVSettingsLink(title: L10n.text("Trakt")) { TraktAccountView() } }
                }
"""


def remove_trakt() -> list:
    """Trakt is dead in this build: the greyed-out card, the sync row, and the guarded list entry."""
    done = []
    path = ROOT / "App/SettingsView.swift"
    text = path.read_text(encoding="utf-8")
    if "TraktAccountView()" in text:
        new, count = TRAKT_CARD.subn("", text, count=1)
        if count != 1:
            raise SystemExit("App/SettingsView.swift: could not find the Trakt card")
        text = new
        new, count = TRAKT_ROW.subn("", text, count=1)
        if count != 1:
            raise SystemExit("App/SettingsView.swift: could not find the Trakt sync row")
        text = new
        if TRAKT_TV in text:
            text = text.replace(TRAKT_TV, "", 1)
        path.write_text(text, encoding="utf-8")
        done.append("card and rows")
    # The iCloud tile stands alone now; its comment still says Trakt sits beside it.
    text = path.read_text(encoding="utf-8")
    stale = "        // Only the main profile's library syncs (#1456): iCloud and Trakt side by side, each with its state.\n"
    if stale in text:
        path.write_text(text.replace(
            stale, "        // Only the main profile's library syncs (#1456): iCloud, with its state.\n", 1),
            encoding="utf-8")
    return done


# Library and Advanced as tiles, like the General row: the same ShortcutTile, the same
# spacing, the same row styling. The destinations stay the same; only the rows become
# tiles. Library has three tiles in one row; Advanced has five (four without the JAR
# runtime), so it runs as three over two — or two over two — with each row filling the
# width evenly, so no row ends half empty.
LIBRARY_TILES = """            #if os(iOS)
            // The library and where it lives, as tiles like the General ones, so the three places read as a row.
            Section {
                HStack(spacing: 10) {
                    Button { openSection(.sites) } label: {
                        ShortcutTile(artwork: "square.grid.2x2.fill", title: L10n.text("Sources & Accounts"))
                    }
                    .accessibilityIdentifier("settings.sources")
                    .settingsAnchor(.sources)
                    shortcut("person.2.fill", L10n.text("Profiles"), id: "settings.profiles", anchor: .profiles) { ProfilesView() }
                    shortcut("externaldrive.badge.timemachine", L10n.text("Backup & Restore"), id: "settings.backup", anchor: .backup) { BackupSettingsView() }
                }
                .buttonStyle(LiftButtonStyle())
                .listRowBackground(Color.clear)
                .listRowInsets(EdgeInsets())
"""

ADVANCED_TILES = """                #if os(iOS)
                VStack(spacing: 10) {
                    HStack(spacing: 10) {
                        shortcut("play.fill", L10n.text("Play a URL"), id: "settings.playURL", anchor: .playURL) { PlayURLView() }
                        if store.extrasUnlocked {
                            shortcut("cpu.fill", L10n.text("JAR Runtime and Compatibility"), id: "settings.jarRuntime", anchor: .jarRuntime) { RuntimeView() }
                        }
                        shortcut("doc.text.magnifyingglass", L10n.text("Diagnostic Logs"), id: "settings.diagnostics", anchor: .diagnostics) { DiagnosticsView() }
                    }
                    HStack(spacing: 10) {
                        shortcut("hand.raised.fill", L10n.text("Privacy"), id: "settings.privacy", anchor: .privacy) { PrivacySettingsView() }
                        shortcut("doc.plaintext.fill", L10n.text("Open Source Licenses"), id: "settings.licenses", anchor: .licenses) { LicensesView() }
                    }
                }
                .buttonStyle(LiftButtonStyle())
                .listRowBackground(Color.clear)
                .listRowInsets(EdgeInsets())
                #else
                FormLink(symbol: "internaldrive", tint: .blue, title: L10n.text("Local Cache")) { CacheSettingsView() }
                    .settingsAnchor(.localCache)
                if store.extrasUnlocked {
                    FormLink(symbol: "cpu.fill", tint: .orange, title: L10n.text("JAR Runtime and Compatibility")) { RuntimeView() }
                        .settingsAnchor(.jarRuntime)
                }
                FormLink(symbol: "doc.text.magnifyingglass", tint: .gray, title: L10n.text("Diagnostic Logs")) { DiagnosticsView() }
                    .settingsAnchor(.diagnostics)
                Toggle(isOn: $sendsErrorReports) {
                    FormLabel(symbol: "ladybug.fill", tint: .red, title: L10n.text("Send Error Reports"), subtitle: errorReportsNote)
                }
                .settingsSwitch()
                .onChange(of: sendsErrorReports) { _, on in if !on { ErrorReports.shared.discard() } }
                .settingsAnchor(.errorReports)
                Toggle(isOn: $looksUpTMDB) {
                    FormLabel(symbol: "film.stack.fill", tint: .teal, title: L10n.text("Look Up Titles on TMDB"), subtitle: tmdbNote)
                }
                .settingsSwitch()
                .settingsAnchor(.tmdbLookup)
                Toggle(isOn: $keepsSourceIntro) {
                    FormLabel(symbol: "text.alignleft", tint: .teal, title: L10n.text("Keep the Source's Own Intro"))
                }
                .settingsSwitch()
                #endif
"""

ADVANCED_SECTION = re.compile(
    r"                #if os\(iOS\)\n"
    r"                // Local Cache is the storage card at the top\.\n"
    r".*?\n"
    r"                #endif\n"
    r"            \} header: \{\n"
    r"                Text\(L10n\.text\(\"Advanced\"\)\)\n"
    r"            \}\n",
    re.S,
)


# The 1.8.41 sync merged against a flattened history (merge-base eb237f1d, from the
# #1560 era), so blocks both sides added after the base came out doubled, and one
# reference lost its definition. Each repair drops the stale copy and keeps upstream
# 1.8.41's form, so a later sync that fixes the tree upstream is a no-op.
#
# - AccountView: upstream #4403 (0317555a) removed the standalone avatar row and put
#   the picture on the member card instead (customAvatar/avatarActions). The merge
#   dropped the `avatarSection` definition but kept its use in `body`.
# - DiscoverView: upstream ada9c15a added a `.task` that loads scores to the
#   `favorites` shelf; our 1.8.40 copy has no `.task`. The merge kept both copies.
# - StyledSubtitleOverlay: upstream #4187 gave `PGSSubtitleImage` a `shown` rect; our
#   1.8.40 copy is the older form without it. The merge kept both structs.
#
# Each stale block starts with the blank line before it, so removing it leaves exactly
# one blank line between the neighbours.
AVATAR_REFERENCE = (
    "                cardSection(account)\n"
    "                #if !os(tvOS)\n"
    "                avatarSection\n"
    "                #endif\n"
    "                messages\n"
)
AVATAR_REFERENCE_FIXED = (
    "                cardSection(account)\n"
    "                messages\n"
)
FAVORITES_STALE = (
    "\n"
    "    /// The movies favorited from Discover (#2782), newest first, as the shelf above opens their pages. Only once the\n"
    "    /// viewer favorites something.\n"
    "    @ViewBuilder private var favorites: some View {\n"
    "        let titles = store.followedTitles.titles\n"
    "        if !titles.isEmpty {\n"
    "            VStack(alignment: .leading, spacing: 0) {\n"
    "                sectionHeading(DiscoverSection.favorites.title)\n"
    "                #if os(tvOS)\n"
    "                DiscoverTVRow {\n"
    "                    ForEach(titles) { title in\n"
    "                        DiscoverFavoriteLink(title: title) {\n"
    "                            DiscoverFavoriteTile(title: title, width: DiscoverLayout.posterWidth)\n"
    "                        }\n"
    "                    }\n"
    "                }\n"
    "                #else\n"
    "                DiscoverRail(arrowCenter: 87) {\n"
    "                    LazyHStack(alignment: .top, spacing: DiscoverLayout.spacing) {\n"
    "                        ForEach(titles) { title in\n"
    "                            DiscoverFavoriteLink(title: title) {\n"
    "                                DiscoverFavoriteTile(title: title, width: DiscoverLayout.posterWidth)\n"
    "                            }\n"
    "                        }\n"
    "                    }.padding(.horizontal, DiscoverLayout.gutter)\n"
    "                }\n"
    "                #endif\n"
    "            }\n"
    "        }\n"
    "    }\n"
)
PGS_STALE = (
    "\n"
    "/// The decoded bitmap already contains every line, including the gap between two languages.\n"
    "struct PGSSubtitleImage: View {\n"
    "    let frame: StyledSubtitleFrame\n"
    "    let style: SubtitleStyle\n"
    "    let picture: CGRect\n"
    "    let visible: CGRect\n"
    "\n"
    "    var body: some View {\n"
    "        if let image = frame.image {\n"
    "            let rect = frame.pgsImageRect(in: picture, visible: visible, style: style)\n"
    "            Image(decorative: image, scale: 1)\n"
    "                .resizable()\n"
    "                .frame(width: rect.width, height: rect.height)\n"
    "                .subtitleDynamicRange(style)\n"
    "                .position(x: rect.midX, y: rect.midY)\n"
    "        }\n"
    "    }\n"
    "}\n"
)


def fix_1841_merge_duplicates() -> list:
    """Drop the stale half of the three blocks the 1.8.41 sync doubled (or orphaned)."""
    done = []

    path = ROOT / "App/AccountView.swift"
    # The Pro pages are gone in this build (remove_pro_dead_code deletes the file):
    # there is no avatarSection reference left to repair.
    if path.exists():
        text = path.read_text(encoding="utf-8")
        if "private var avatarSection" not in text and AVATAR_REFERENCE in text:
            path.write_text(text.replace(AVATAR_REFERENCE, AVATAR_REFERENCE_FIXED, 1), encoding="utf-8")
            done.append("avatarSection")

    path = ROOT / "App/DiscoverView.swift"
    text = path.read_text(encoding="utf-8")
    copies = text.count("@ViewBuilder private var favorites: some View {")
    if copies == 1:
        pass
    elif copies == 2 and FAVORITES_STALE in text:
        path.write_text(text.replace(FAVORITES_STALE, "", 1), encoding="utf-8")
        text = path.read_text(encoding="utf-8")
        if text.count("@ViewBuilder private var favorites: some View {") != 1:
            raise SystemExit("App/DiscoverView.swift: still not one favorites shelf after the repair")
        if ".task(id: titles.map" not in text:
            raise SystemExit("App/DiscoverView.swift: the kept favorites shelf is not the 1.8.41 one (no .task)")
        done.append("favorites")
    elif copies == 2:
        raise SystemExit("App/DiscoverView.swift: two favorites shelves but neither is the stale 1.8.40 copy")
    else:
        raise SystemExit(f"App/DiscoverView.swift: expected 1 or 2 favorites shelves, found {copies}")

    path = ROOT / "App/StyledSubtitleOverlay.swift"
    text = path.read_text(encoding="utf-8")
    copies = text.count("struct PGSSubtitleImage: View {")
    if copies == 1:
        pass
    elif copies == 2 and PGS_STALE in text:
        path.write_text(text.replace(PGS_STALE, "", 1), encoding="utf-8")
        text = path.read_text(encoding="utf-8")
        if text.count("struct PGSSubtitleImage: View {") != 1:
            raise SystemExit("App/StyledSubtitleOverlay.swift: still not one PGSSubtitleImage after the repair")
        if "var shown: CGRect? = nil" not in text:
            raise SystemExit("App/StyledSubtitleOverlay.swift: the kept PGSSubtitleImage is not the 1.8.41 one (no shown)")
        done.append("PGSSubtitleImage")
    elif copies == 2:
        raise SystemExit("App/StyledSubtitleOverlay.swift: two PGSSubtitleImage structs but neither is the stale 1.8.40 copy")
    else:
        raise SystemExit(f"App/StyledSubtitleOverlay.swift: expected 1 or 2 PGSSubtitleImage structs, found {copies}")
    return done


def tile_library_and_advanced() -> list:
    """Library and Advanced as tiles, like the General row; the licence moves to Advanced."""
    done = []
    path = ROOT / "App/SettingsView.swift"
    text = path.read_text(encoding="utf-8")

    if 'ShortcutTile(artwork: "square.grid.2x2.fill"' not in text:
        start = text.find("            #if os(iOS)\n            // The library and where it lives,")
        end = text.find('            } header: {\n                Text(L10n.text("Library"))', start)
        if start < 0 or end < 0:
            raise SystemExit("App/SettingsView.swift: could not find the iOS Library section")
        text = text[:start] + LIBRARY_TILES + text[end:]
        path.write_text(text, encoding="utf-8")
        done.append("library")

    text = path.read_text(encoding="utf-8")
    if 'shortcut("doc.plaintext.fill", L10n.text("Open Source Licenses")' not in text:
        new, count = ADVANCED_SECTION.subn(
            ADVANCED_TILES + '            } header: {\n                Text(L10n.text("Advanced"))\n            }\n',
            text, count=1)
        if count != 1:
            raise SystemExit("App/SettingsView.swift: could not find the Advanced section")
        path.write_text(new, encoding="utf-8")
        done.append("advanced")
    return done


# The message feed is dead (its address is 127.0.0.1:9), but the app still asks for it on
# every foreground and logs a warning each time. The check becomes a no-op: the Messages
# page still reads the saved copy, which is empty. The update check needs nothing: it
# already returns at once now that the update channel is off.
ANNOUNCE_CHECK = re.compile(
    r"    func check\(force: Bool = false\) async \{\n"
    r".*?\n    \}\n"
    r"\n    /// Records the message on screen as shown",
    re.S,
)


def silence_dead_feed_checks() -> bool:
    """The message feed check stops asking a dead address."""
    path = ROOT / "App/Announcements.swift"
    text = path.read_text(encoding="utf-8")
    if "MessageFeed.fetch(address" not in text:
        return False
    new, count = ANNOUNCE_CHECK.subn(
        "    func check(force: Bool = false) async {\n"
        "        // No message feed in this build: the endpoint is dead, so don't even ask.\n"
        "    }\n"
        "\n    /// Records the message on screen as shown",
        text, count=1)
    if count != 1:
        raise SystemExit("App/Announcements.swift: could not find the feed check")
    path.write_text(new, encoding="utf-8")
    return True


LAST_SUCCESS_ANCHOR = """        return record.lastSuccess == nil ? .unknown : .healthy
    }
"""
LAST_SUCCESS_NEW = """        return record.lastSuccess == nil ? .unknown : .healthy
    }

    /// When this source last answered, for the source tiles in the library.
    public func lastSuccess(_ site: Site, origin: URL) -> Date? {
        records[Self.key(site, origin: origin)]?.lastSuccess
    }
"""


def add_source_last_success() -> bool:
    """The tiles need when a source last answered; `SourceHealth` keeps it but never told anyone."""
    path = ROOT / "Sources/TVCore/SourceHealth.swift"
    text = path.read_text(encoding="utf-8")
    if "func lastSuccess(_ site: Site, origin: URL)" in text:
        return False
    if LAST_SUCCESS_ANCHOR not in text:
        raise SystemExit("Sources/TVCore/SourceHealth.swift: could not find the status check")
    path.write_text(text.replace(LAST_SUCCESS_ANCHOR, LAST_SUCCESS_NEW, 1), encoding="utf-8")
    return True

# The library tab: a new section for the sources, as tiles. It lives in the phone's
# tab bar (four places now) and is phone-only, like Messages: the iPad sidebar keeps
# its sections, and the Mac sidebar is a fixed list.
LIBRARY_ENUM = '    case home = "Watch Now", discover = "Discover", live = "Live TV", music = "Music", manga = "Manga", novels = "Novels", rss = "RSS", search = "Global Search", sites = "Sources", files = "Cloud Files", favorites = "Favorites", history = "Playback History", downloads = "Downloads", settings = "Settings", more = "More"\n'
LIBRARY_ENUM_NEW = '    case home = "Watch Now", discover = "Discover", live = "Live TV", music = "Music", manga = "Manga", novels = "Novels", rss = "RSS", search = "Global Search", sites = "Sources", files = "Cloud Files", favorites = "Favorites", history = "Playback History", downloads = "Downloads", settings = "Settings", more = "More", library = "Resource Library"\n'
LIBRARY_ICON = '        case .sites: "square.grid.2x2.fill"\n'
LIBRARY_ICON_NEW = '        case .sites: "square.grid.2x2.fill"\n        case .library: "externaldrive.fill"\n'
LIBRARY_PAGE = '        case .sites: SourcesLibraryView()\n'
LIBRARY_PAGE_NEW = '        case .sites: SourcesLibraryView()\n        case .library: SourceLibraryView()\n'


def add_library_section() -> list:
    """The library section: a new AppSection with its icon and its page."""
    done = []
    path = ROOT / "App/RootView.swift"
    text = path.read_text(encoding="utf-8")
    if 'library = "Resource Library"' not in text:
        if LIBRARY_ENUM not in text:
            raise SystemExit("App/RootView.swift: could not find the AppSection cases")
        text = text.replace(LIBRARY_ENUM, LIBRARY_ENUM_NEW, 1)
        done.append("case")
    if 'case .library: "externaldrive.fill"' not in text:
        if LIBRARY_ICON not in text:
            raise SystemExit("App/RootView.swift: could not find the section icons")
        text = text.replace(LIBRARY_ICON, LIBRARY_ICON_NEW, 1)
        done.append("icon")
    if "case .library: SourceLibraryView()" not in text:
        if LIBRARY_PAGE not in text:
            raise SystemExit("App/RootView.swift: could not find the section pages")
        text = text.replace(LIBRARY_PAGE, LIBRARY_PAGE_NEW, 1)
        done.append("page")
    if done:
        path.write_text(text, encoding="utf-8")
    return done


LIBRARY_TINT = '        case .sites: Color(red: 0.60, green: 0.46, blue: 1.0)\n'
LIBRARY_TINT_NEW = '        case .sites: Color(red: 0.60, green: 0.46, blue: 1.0)\n        case .library: Color(red: 0.72, green: 0.52, blue: 0.28)\n'
LIBRARY_KUBAI = '        case .sites: "k-grid-violet"\n'
LIBRARY_KUBAI_NEW = '        case .sites: "k-grid-violet"\n        case .library: "k-grid-violet"\n'


def add_library_glyphs() -> list:
    """The library's tile colour and artwork on its More tile."""
    done = []
    path = ROOT / "App/MoreView.swift"
    text = path.read_text(encoding="utf-8")
    if 'case .library: Color(red: 0.72, green: 0.52, blue: 0.28)' not in text:
        if LIBRARY_TINT not in text:
            raise SystemExit("App/MoreView.swift: could not find the section tints")
        text = text.replace(LIBRARY_TINT, LIBRARY_TINT_NEW, 1)
        done.append("tint")
    if 'case .library: "k-grid-violet"' not in text:
        if LIBRARY_KUBAI not in text:
            raise SystemExit("App/MoreView.swift: could not find the section artwork")
        text = text.replace(LIBRARY_KUBAI, LIBRARY_KUBAI_NEW, 1)
        done.append("artwork")
    if done:
        path.write_text(text, encoding="utf-8")
    return done


LIBRARY_SLOTS = "    static let barSlots = 4\n"
LIBRARY_SLOTS_NEW = "    static let barSlots = 5\n"
LIBRARY_STANDARD = "    static let standard = PhoneTabs(bar: [.home, .discover, .live, .search], more: [.music, .manga, .novels, .sites, .files, .history, .favorites, .downloads, .incognito, .messages, .settings, .rss])\n"
LIBRARY_STANDARD_NEW = "    static let standard = PhoneTabs(bar: [.home, .discover, .live, .library, .search], more: [.music, .manga, .novels, .sites, .files, .history, .favorites, .downloads, .incognito, .messages, .settings])\n"
# #92: four places again, and Global Search lives in More, not the bar.
LIBRARY_STANDARD_92 = "    static let standard = PhoneTabs(bar: [.home, .discover, .live, .library], more: [.search, .music, .manga, .novels, .sites, .files, .history, .favorites, .downloads, .incognito, .messages, .settings])\n"
# #96: three places, and the library has no tab at all: it opens from the switch on
# Watch Now. Global Search is not in More any more either.
LIBRARY_STANDARD_96 = "    static let standard = PhoneTabs(bar: [.home, .discover, .live], more: [.music, .manga, .novels, .sites, .files, .history, .favorites, .downloads, .incognito, .messages, .settings, .rss])\n"
# The migration the #91/#92 script inserted: the library no longer migrates into the
# bar, so a tree it already touched has the insert and its note taken back out.
LIBRARY_MIGRATION_FOUR = """        // Add the library once to an existing installation's visible tabs, after Live TV: the
        // bar has four places now, and the sources live there.
        if !(halves[0] + halves[1]).contains(.library) { bar.insert(.library, at: min(3, bar.count)) }
"""
LIBRARY_MIGRATION_FIVE = """        // Add the library once to an existing installation's visible tabs, after Live TV: the
        // bar has five places now, and the sources live there.
        if !(halves[0] + halves[1]).contains(.library) { bar.insert(.library, at: min(3, bar.count)) }
"""
LIBRARY_SIDEBAR = "        return order.filter { $0 != .messages && !hidden.contains($0) }\n"
LIBRARY_SIDEBAR_NEW = "        // The library is a phone tab only, like Messages: the iPad sidebar keeps its sections.\n        return order.filter { $0 != .messages && $0 != .library && !hidden.contains($0) }\n"
LIBRARY_FOOTER_FOUR = '"Drag to reorder. Up to four sections fit in the tab bar; the rest stay in More."'
LIBRARY_FOOTER_FIVE = '"Drag to reorder. Up to five sections fit in the tab bar; the rest stay in More."'
LIBRARY_FOOTER_DUO_FOUR = '"Drag to reorder. Up to seven sections fit in the tab bar here, and four when the phone is closed; the rest stay in More."'
LIBRARY_FOOTER_DUO_FIVE = '"Drag to reorder. Up to seven sections fit in the tab bar here, and five when the phone is closed; the rest stay in More."'


def add_library_tab() -> list:
    """The library has no tab: three places in the phone's bar, and it opens from the
    switch beside the source capsule on Watch Now."""
    done = []
    path = ROOT / "App/MoreView.swift"
    text = path.read_text(encoding="utf-8")
    if "static let barSlots = 5" in text:
        # A tree the #91 script already touched: the bar is back to four places.
        text = text.replace(LIBRARY_SLOTS_NEW, LIBRARY_SLOTS, 1)
        done.append("places")
    if LIBRARY_STANDARD_96 not in text:
        if LIBRARY_STANDARD in text:
            text = text.replace(LIBRARY_STANDARD, LIBRARY_STANDARD_96, 1)
        elif LIBRARY_STANDARD_NEW in text:
            text = text.replace(LIBRARY_STANDARD_NEW, LIBRARY_STANDARD_96, 1)
        elif LIBRARY_STANDARD_92 in text:
            text = text.replace(LIBRARY_STANDARD_92, LIBRARY_STANDARD_96, 1)
        else:
            raise SystemExit("App/MoreView.swift: could not find the standard tabs")
        done.append("standard")
    if "bar.insert(.library, at: min(3, bar.count))" in text:
        # A tree the #91/#92 script already touched: the library no longer migrates into
        # the bar, so the insert and its note come back out.
        if LIBRARY_MIGRATION_FOUR in text:
            text = text.replace(LIBRARY_MIGRATION_FOUR, "", 1)
        elif LIBRARY_MIGRATION_FIVE in text:
            text = text.replace(LIBRARY_MIGRATION_FIVE, "", 1)
        else:
            raise SystemExit("App/MoreView.swift: could not find the library tab migration")
        done.append("migration")
    if "$0 != .library" not in text:
        if LIBRARY_SIDEBAR not in text:
            raise SystemExit("App/MoreView.swift: could not find the sidebar sections")
        text = text.replace(LIBRARY_SIDEBAR, LIBRARY_SIDEBAR_NEW, 1)
        done.append("sidebar")
    if LIBRARY_FOOTER_FIVE in text:
        # A tree the #91 script already touched: the editor note counts four again.
        text = text.replace(LIBRARY_FOOTER_FIVE, LIBRARY_FOOTER_FOUR, 1)
        done.append("note")
    if LIBRARY_FOOTER_DUO_FIVE in text:
        text = text.replace(LIBRARY_FOOTER_DUO_FIVE, LIBRARY_FOOTER_DUO_FOUR, 1)
        done.append("wide note")
    if done:
        path.write_text(text, encoding="utf-8")
    return done


# Global Search and the library leave the phone's tab bar and More: Search opens from
# Discover's toolbar, the library from the switch on Watch Now. Neither is offered in
# the tab bar editor any more. The iPad sidebar keeps neither either.
ARRANGED = """    func arranged(slots: Int, hiding hidden: [AppSection] = []) -> PhoneTabs {
        let all = (bar + more).filter { !hidden.contains($0) }
        let places = bar.count < Self.barSlots || trimmed ? min(bar.count, slots) : slots
        return PhoneTabs(bar: Array(all.prefix(places)), more: Array(all.dropFirst(places)))
    }
"""
# The #92 version: Search left the bar but lived in More.
ARRANGED_92 = """    /// Global Search has no tab: it opens from Discover's toolbar and lives in More, so the
    /// bar never takes it however a stored order reads, while More keeps it for the stack.
    func withoutSearch() -> PhoneTabs {
        PhoneTabs(bar: bar.filter { $0 != .search }, more: more.filter { $0 != .search }, trimmed: trimmed)
    }

    func arranged(slots: Int, hiding hidden: [AppSection] = []) -> PhoneTabs {
        let all = (bar + more).filter { !hidden.contains($0) }
        let places = bar.count < Self.barSlots || trimmed ? min(bar.count, slots) : slots
        // Global Search has no tab: it opens from Discover's toolbar and lives in More. The bar
        // keeps its other places as they were; dropping Search does not pull the top of More up.
        let bar = Array(all.prefix(places)).filter { $0 != .search }
        return PhoneTabs(bar: bar, more: all.filter { !bar.contains($0) })
    }
"""
ARRANGED_NEW = """    /// Global Search has no tab and the library has none either: Search opens from Discover's
    /// toolbar, the library from the switch on Watch Now. Neither lives in More.
    func withoutSearch() -> PhoneTabs {
        PhoneTabs(bar: bar.filter { $0 != .search }, more: more.filter { $0 != .search }, trimmed: trimmed)
    }

    func withoutLibrary() -> PhoneTabs {
        PhoneTabs(bar: bar.filter { $0 != .library }, more: more.filter { $0 != .library }, trimmed: trimmed)
    }

    func arranged(slots: Int, hiding hidden: [AppSection] = []) -> PhoneTabs {
        let all = (bar + more).filter { !hidden.contains($0) }
        let places = bar.count < Self.barSlots || trimmed ? min(bar.count, slots) : slots
        // Global Search has no tab and the library has none either: Search opens from Discover's
        // toolbar, the library from the switch on Watch Now. The bar keeps its other places as
        // they were; dropping them does not pull the top of More up.
        let bar = Array(all.prefix(places)).filter { $0 != .search && $0 != .library }
        return PhoneTabs(bar: bar, more: all.filter { !bar.contains($0) && $0 != .search && $0 != .library })
    }
"""
EDITOR_TABS = """            TabBarEditor(tabs: PhoneTabs(stored: storedTabs).arranged(slots: slots, hiding: store.hiddenSections),
"""
EDITOR_TABS_NEW_92 = """            TabBarEditor(tabs: PhoneTabs(stored: storedTabs).arranged(slots: slots, hiding: store.hiddenSections).withoutSearch(),
"""
EDITOR_TABS_NEW = """            TabBarEditor(tabs: PhoneTabs(stored: storedTabs).arranged(slots: slots, hiding: store.hiddenSections).withoutSearch().withoutLibrary(),
"""
EDITOR_STANDARD = """        standard = PhoneTabs.standard.arranged(slots: slots)
"""
EDITOR_STANDARD_NEW_92 = """        standard = PhoneTabs.standard.arranged(slots: slots).withoutSearch()
"""
EDITOR_STANDARD_NEW = """        standard = PhoneTabs.standard.arranged(slots: slots).withoutSearch().withoutLibrary()
"""
# The iPad sidebar loses Global Search too: Discover's toolbar button opens it there as well.
SIDEBAR_SEARCH_OLD = "        return order.filter { $0 != .messages && $0 != .library && !hidden.contains($0) }\n"
SIDEBAR_SEARCH_NEW = "        return order.filter { $0 != .messages && $0 != .library && $0 != .search && !hidden.contains($0) }\n"
SIDEBAR_STANDARD_SEARCH = "    static let sidebarStandard: [AppSection] = [.home, .discover, .live, .music, .manga, .novels, .search, .sites, .files, .history, .favorites, .downloads, .incognito, .settings, .rss]\n"
SIDEBAR_STANDARD_NO_SEARCH = "    static let sidebarStandard: [AppSection] = [.home, .discover, .live, .music, .manga, .novels, .sites, .files, .history, .favorites, .downloads, .incognito, .settings, .rss]\n"


def remove_search_tab() -> list:
    """Global Search and the library leave the phone's tab bar and More: Search opens from
    Discover's toolbar, the library from the switch on Watch Now."""
    done = []
    path = ROOT / "App/MoreView.swift"
    text = path.read_text(encoding="utf-8")
    if "func withoutLibrary()" not in text:
        if ARRANGED in text:
            text = text.replace(ARRANGED, ARRANGED_NEW, 1)
        elif ARRANGED_92 in text:
            text = text.replace(ARRANGED_92, ARRANGED_NEW, 1)
        else:
            raise SystemExit("App/MoreView.swift: could not find the tab arrangement")
        done.append("arranged")
    if EDITOR_TABS in text:
        text = text.replace(EDITOR_TABS, EDITOR_TABS_NEW, 1)
        done.append("editor")
    elif EDITOR_TABS_NEW_92 in text:
        text = text.replace(EDITOR_TABS_NEW_92, EDITOR_TABS_NEW, 1)
        done.append("editor")
    if EDITOR_STANDARD in text:
        text = text.replace(EDITOR_STANDARD, EDITOR_STANDARD_NEW, 1)
        done.append("reset")
    elif EDITOR_STANDARD_NEW_92 in text:
        text = text.replace(EDITOR_STANDARD_NEW_92, EDITOR_STANDARD_NEW, 1)
        done.append("reset")
    if "$0 != .search && !hidden.contains($0)" not in text:
        if SIDEBAR_SEARCH_OLD in text:
            text = text.replace(SIDEBAR_SEARCH_OLD, SIDEBAR_SEARCH_NEW, 1)
        elif LIBRARY_SIDEBAR in text:
            # A tree whose sidebar never got the library filter: only Search goes.
            text = text.replace(LIBRARY_SIDEBAR,
                                "        return order.filter { $0 != .messages && $0 != .search && !hidden.contains($0) }\n", 1)
        else:
            raise SystemExit("App/MoreView.swift: could not find the sidebar sections")
        done.append("sidebar")
    if SIDEBAR_STANDARD_SEARCH in text:
        text = text.replace(SIDEBAR_STANDARD_SEARCH, SIDEBAR_STANDARD_NO_SEARCH, 1)
        done.append("sidebar standard")
    if done:
        path.write_text(text, encoding="utf-8")
    return done


# New words the library tab needs: its name and its group heading.
# English needs no entry: the key is the text.
LIBRARY_STRINGS = (
    ("Resource Library", "資源庫", "资源库"),
    ("Library Sources", "來源", "来源"),
)


def localize_library() -> list:
    """The library's words in Traditional and Simplified Chinese."""
    done = []
    for locale, column in (("zh-Hant", 1), ("zh-Hans", 2)):
        path = ROOT / f"Sources/TVCore/Resources/{locale}.lproj/Localizable.strings"
        text = path.read_text(encoding="utf-8")
        before = text
        for key, hant, hans in LIBRARY_STRINGS:
            if f'"{key}"' not in text:
                if not text.endswith("\n"):
                    text += "\n"
                text += f'"{key}" = "{hant if column == 1 else hans}";\n'
        if text != before:
            path.write_text(text, encoding="utf-8")
            done.append(locale)
    return done


# Watch Now shows eight category rows instead of four (the 1.8.44 sync).
#
# The six `model.categories.prefix(4)` sites — the .task preload id, the .task load
# loop, and the ForEach, on iOS phoneRails and tvOS tvRails — become prefix(8).
# The search-history prefix(4) is a different call and stays. Rows still start
# loading with the heading, as before; a row the plugin queue turns away is
# retried by PluginQueue.retrying in WatchNowRows.load.
def watch_now_eight_rows() -> bool:
    """Watch Now shows eight category rows instead of four."""
    path = ROOT / "App/DiscoveryView.swift"
    text = path.read_text(encoding="utf-8")
    if "model.categories.prefix(8)" in text:
        return False
    count = text.count("model.categories.prefix(4)")
    if count != 6:
        raise SystemExit(f"App/DiscoveryView.swift: expected 6 Watch Now prefix(4), found {count}")
    text = text.replace("model.categories.prefix(4)", "model.categories.prefix(8)")
    text = text.replace("a row for each of the source's first four categories",
                        "a row for each of the source's first eight categories", 1)
    path.write_text(text, encoding="utf-8")
    return True


# Watch Now's category rows load one at a time per source (the 1.8.46 queue fix).
#
# Eight rows start together (Discover starts eight at once since the 1.8.44 sync),
# and the plugin queue only holds two interactive calls: the rest are turned away
# ("The plugin runtime is busy"), and PluginQueue.retrying's synchronized retries
# collide again, so some rows never load (diagnostics 2026-12-10: 黄豆 3x, ONE 2x,
# jar.queue "rejected busy" 43x). WatchNowRows.load chains each load onto the
# previous load of the same source, so a source's rows load one after another.
# Still eight rows, still starting with the heading; only the order changes.
def watch_now_rows_serialize() -> bool:
    """Watch Now category rows load one at a time per source, not eight at once."""
    path = ROOT / "App/WatchNowTV.swift"
    text = path.read_text(encoding="utf-8")
    if "private var chains: [String: Task<Void, Never>] = [:]" in text:
        return False
    old_head = (
        "@MainActor @Observable final class WatchNowRows {\n"
        "    static let shared = WatchNowRows()\n"
        "    struct Row { var videos: [Video]; var date: Date }\n"
        "    private(set) var rows: [String: Row] = [:]\n"
        "    @ObservationIgnored private var loading: Set<String> = []\n"
    )
    new_head = (
        "@MainActor @Observable final class WatchNowRows {\n"
        "    static let shared = WatchNowRows()\n"
        "    struct Row { var videos: [Video]; var date: Date }\n"
        "    private(set) var rows: [String: Row] = [:]\n"
        "    @ObservationIgnored private var loading: Set<String> = []\n"
        "    // One category load at a time per source: eight rows starting together hit the plugin\n"
        "    // queue (two interactive slots) at once and get turned away (\"The plugin runtime is\n"
        "    // busy\"), so a row loads only after the previous load of its source finished.\n"
        "    @ObservationIgnored private var chains: [String: Task<Void, Never>] = [:]\n"
    )
    if old_head not in text:
        raise SystemExit("App/WatchNowTV.swift: could not find WatchNowRows header")
    text = text.replace(old_head, new_head, 1)
    old_load = r"""    func load(category: String, client: CatalogClient) {
        let key = Self.key(category: category, client: client)
        if let row = rows[key], Date().timeIntervalSince(row.date) < 600 { return }
        guard loading.insert(key).inserted else { return }
        Task {
            defer { loading.remove(key) }
            do {
                // Rows of one plugin source start together (Discover starts four at once), and its queue turns
                // away calls past the few it holds: wait and ask again, or the row would be gone for ten minutes.
                let page = try await PluginQueue.retrying { try await client.list(category: category, query: "", page: 1) }
                var seen = Set<String>()
                let videos = page.videos.filter { seen.insert($0.id).inserted }
                if rows[key]?.videos != videos { rows[key] = Row(videos: videos, date: Date()) } else { rows[key]?.date = Date() }
            } catch {
                Diagnostics.shared.failure("catalog", "watch now row \(client.reportContext)", error)
                // Keep covers already shown; a row that never loaded goes away.
                if rows[key] == nil { rows[key] = Row(videos: [], date: Date()) }
            }
            if rows.count > 40, let oldest = rows.min(by: { $0.value.date < $1.value.date })?.key { rows[oldest] = nil }
        }
    }
"""
    new_load = r"""    func load(category: String, client: CatalogClient) {
        let key = Self.key(category: category, client: client)
        if let row = rows[key], Date().timeIntervalSince(row.date) < 600 { return }
        guard loading.insert(key).inserted else { return }
        // Chain onto the previous load of this source, so its rows load one after
        // another instead of eight at once.
        let sourceKey = "\(client.origin)|\(client.site.key)"
        let previous = chains[sourceKey]
        let task = Task<Void, Never> {
            await previous?.value
            defer { loading.remove(key) }
            do {
                // Retrying still covers a call the queue turns away, but with one load in
                // flight per source there is nothing to turn away.
                let page = try await PluginQueue.retrying { try await client.list(category: category, query: "", page: 1) }
                var seen = Set<String>()
                let videos = page.videos.filter { seen.insert($0.id).inserted }
                if rows[key]?.videos != videos { rows[key] = Row(videos: videos, date: Date()) } else { rows[key]?.date = Date() }
            } catch {
                Diagnostics.shared.failure("catalog", "watch now row \(client.reportContext)", error)
                // Keep covers already shown; a row that never loaded goes away.
                if rows[key] == nil { rows[key] = Row(videos: [], date: Date()) }
            }
            if rows.count > 40, let oldest = rows.min(by: { $0.value.date < $1.value.date })?.key { rows[oldest] = nil }
        }
        chains[sourceKey] = task
    }
"""
    if old_load not in text:
        raise SystemExit("App/WatchNowTV.swift: could not find WatchNowRows.load")
    text = text.replace(old_load, new_load, 1)
    path.write_text(text, encoding="utf-8")
    return True

# BlackGold and Pink alternate icons are free for everyone (the 1.8.44 sync).
# AppIcons.proOnly used to cover blackGold and pink; it now covers nothing, so the
# picker shows them and nothing locks them. The icon art itself is upstream's.
def free_app_icons() -> bool:
    """BlackGold and Pink alternate icons are free for everyone, not Pro-only."""
    path = ROOT / "App/AppIcons.swift"
    text = path.read_text(encoding="utf-8")
    if "var proOnly: Bool { false }" in text:
        return False
    old = ("    /// Only Pro members can pick it, unless it's the app's own.\n"
           "    var proOnly: Bool { (self == .blackGold || self == .pink) && self != .standard }")
    new = ("    /// Free for everyone now: no icon is Pro-only in this build.\n"
           "    var proOnly: Bool { false }")
    if old not in text:
        raise SystemExit("App/AppIcons.swift: could not find the proOnly gate")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return True


# The Pro pages are dead (the 1.8.44 sync): no entry point reaches them any more,
# and their files go at build time so a later upstream sync cannot bring them back.
# The QA branches that opened the deleted pages go with them. AccountStore stays:
# its proAvailable/isPro still gate the music player skins, which are not part of
# this. (MemberTag used to move out to a fork-only file for the same reason; since
# the 1.8.46 sync the kept MemberCard.swift defines it again, so the fork-only
# copy goes at build time instead — see remove_pro_dead_code.)
# MemberCard.swift stays too (the 1.8.46 sync): upstream's new Audience views
# (App/AudienceViews.swift, App/AudienceProfileView.swift) need the MemberCard and
# AccountAvatar in it, display-only — the Account page that showed the card is
# still deleted, and no entry point reaches MemberCard directly. Deleting the file
# broke build #123 (cannot find 'MemberCard' / 'AccountAvatar' in scope).
PRO_VIEW_FILES = (
    "App/AccountView.swift",
    "App/ProTestFlightView.swift",
    "App/PointsGuideView.swift",
    "App/FeedbackView.swift",
)

QA_PRO_BRANCHES = (
    # (branch text, the view it opens: if the branch is gone but the view is still
    # named, upstream changed the shape and this must fail loudly, not skip.)
    ('        } else if section == self.section, page == "account" {\n'
     '            // `-qaPage account`: Settings › Account; `-qaAccounts <url>` for a local server (yingxia-accounts test/serve.mjs).\n'
     '            AccountView()\n',
     'AccountView()'),
    ('        } else if section == self.section, page == "account-feedback" {\n'
     '            // `-qaPage account-feedback`: Settings › Account › Your Feedback (with `-qaAccounts` and `-qaAccountToken`).\n'
     '            QAAccountFeedback()\n',
     'QAAccountFeedback()'),
    ('        } else if section == self.section, page == "pro-testflight" {\n'
     '            // `-qaPage pro-testflight`: Settings › Account › Join Yingxia Pro on TestFlight (with `-qaAccounts` and `-qaAccountToken`).\n'
     '            #if !os(tvOS)\n'
     '            ProTestFlightView()\n'
     '            #endif\n',
     'ProTestFlightView()'),
    ('        } else if section == self.section, page == "points" {\n'
     '            // `-qaPage points`: How Points Work.\n'
     '            PointsGuideView()\n',
     'PointsGuideView()'),
    ('        } else if section == self.section, page == "feedback" {\n'
     '            // `-qaPage feedback`: Send Feedback, with or without a subscription.\n'
     '            FeedbackView()\n',
     'FeedbackView()'),
    ('            #if os(tvOS)\n'
     '            case "telegram": TelegramGroupView()\n'
     '            #endif\n',
     'TelegramGroupView()'),
)


def remove_pro_dead_code() -> list:
    """The dead Pro pages go, with the QA branches that opened them.
    Runs after hide_upstream_accounts, which already takes the Settings rows that
    named the deleted pages (the account card, the feedback tiles, the TV section)."""
    done = []
    path = ROOT / "App/QALaunch.swift"
    text = path.read_text(encoding="utf-8")
    before = text
    for branch, view in QA_PRO_BRANCHES:
        if branch in text:
            text = text.replace(branch, "", 1)
        elif re.search(r"\b" + re.escape(view), text):
            raise SystemExit(f"App/QALaunch.swift: the {view} QA branch changed shape; remove it by hand")
        # Else already gone on a second run: the script is idempotent.
    if text != before:
        path.write_text(text, encoding="utf-8")
        done.append("qa branches")
    for name in PRO_VIEW_FILES:
        path = ROOT / name
        if path.exists():
            path.unlink()
            done.append(name)
    # MemberTag moves back in (the 1.8.46 sync): the kept MemberCard.swift defines
    # it again, so the fork-only copy made in 1.8.44 — when the card was deleted and
    # Settings still needed the tag — would now be a duplicate definition (build
    # #124 failed on the redeclaration). It goes at build time, like the Pro pages.
    path = ROOT / "App/MemberTag.swift"
    if path.exists():
        path.unlink()
        done.append("App/MemberTag.swift")
    return done


# The iOS app's bundle ID is com.yingli.player (the 1.8.44 sync): upstream's
# com.jo32.yingxia.ios collides with the Yingxia app on the same phone, so the
# two cannot coexist. The widget extension's ID has to follow: Xcode refuses an
# embedded binary whose bundle ID is not prefixed with the parent app's, so
# YingxiaWidgets-iOS gets com.yingli.player.widgets (build #113 failed with the
# widget still on com.jo32.yingxia.ios.widgets). Only the two
# PRODUCT_BUNDLE_IDENTIFIER lines change; the App Group stays
# group.$(YINGXIA_APP_ID), so the app and the widget still share it.
def use_yingli_bundle_id() -> bool:
    """The iOS app's bundle ID is com.yingli.player, and its widget's is com.yingli.player.widgets."""
    path = ROOT / "project.yml"
    text = path.read_text(encoding="utf-8")
    changed = False
    if "PRODUCT_BUNDLE_IDENTIFIER: com.yingli.player\n" not in text:
        old = ("      YINGXIA_APP_ID: com.jo32.yingxia.ios\n"
               "      YINGXIA_APP_GROUP: group.$(YINGXIA_APP_ID)\n"
               "      PRODUCT_BUNDLE_IDENTIFIER: $(YINGXIA_APP_ID)")
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"project.yml: expected 1 iOS bundle ID block, found {count}")
        new = ("      YINGXIA_APP_ID: com.jo32.yingxia.ios\n"
               "      YINGXIA_APP_GROUP: group.$(YINGXIA_APP_ID)\n"
               "      PRODUCT_BUNDLE_IDENTIFIER: com.yingli.player")
        text = text.replace(old, new, 1)
        changed = True
    if "PRODUCT_BUNDLE_IDENTIFIER: com.yingli.player.widgets" not in text:
        old = ("  YingxiaWidgets-iOS:\n"
               "    templates: [WidgetExtension]\n"
               "    platform: iOS\n"
               "    settings:\n"
               "      YINGXIA_APP_ID: com.jo32.yingxia.ios\n"
               "      YINGXIA_APP_GROUP: group.$(YINGXIA_APP_ID)\n"
               "      CODE_SIGN_ENTITLEMENTS: Config/iOS/Widgets.entitlements\n"
               "      TARGETED_DEVICE_FAMILY: '1,2'")
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"project.yml: expected 1 iOS widget block, found {count}")
        new = ("  YingxiaWidgets-iOS:\n"
               "    templates: [WidgetExtension]\n"
               "    platform: iOS\n"
               "    settings:\n"
               "      YINGXIA_APP_ID: com.jo32.yingxia.ios\n"
               "      YINGXIA_APP_GROUP: group.$(YINGXIA_APP_ID)\n"
               "      PRODUCT_BUNDLE_IDENTIFIER: com.yingli.player.widgets\n"
               "      CODE_SIGN_ENTITLEMENTS: Config/iOS/Widgets.entitlements\n"
               "      TARGETED_DEVICE_FAMILY: '1,2'")
        text = text.replace(old, new, 1)
        changed = True
    if changed:
        path.write_text(text, encoding="utf-8")
    return changed


# Upstream 1.8.50's TVCore links two new vendor frameworks: libmpv (the second
# player engine, TVMPV) and sherpa-onnx (Read Aloud's Kokoro voice). Package.swift
# declares both as binary targets at Vendor/MPV/MPV.xcframework and
# Vendor/SherpaOnnx/SherpaOnnx.xcframework — symlinks into build/, where
# Scripts/build-apple-mpv.sh and Scripts/build-apple-sherpa-onnx.sh put what they
# compile. Snapshot pushes cannot carry symlinks, and the build workflow predates
# both frameworks, so it has no steps that build them. This makes the links, and
# hooks the two builds onto the libass step the workflow does run: the block goes
# at the top of build-apple-libass.sh (before its cached early exit), guarded by
# an environment flag because build-apple-mpv.sh calls the libass script itself.
# Only the iOS slice of mpv is built; the package is iPhone/iPad only.
VENDOR_MARKER = "# yingli: build the MPV and SherpaOnnx vendor frameworks (the 1.8.50 sync)"
VENDOR_BLOCK = VENDOR_MARKER + """
if [ -z "${YINGLI_VENDOR_BUILT:-}" ]; then
  export YINGLI_VENDOR_BUILT=1
  command -v cmake >/dev/null || brew install cmake
  command -v pkg-config >/dev/null || command -v pkgconf >/dev/null || brew install pkg-config
  Scripts/build-apple-sherpa-onnx.sh
  MPV_SLICES=ios Scripts/build-apple-mpv.sh
fi
"""


def vendor_frameworks() -> list:
    """The MPV and SherpaOnnx vendor links, and their builds hooked onto the libass step."""
    done = []
    # Snapshot pushes strip the executable bit, and the workflow only restores it
    # for Scripts/*.sh. The .py build phases Xcode runs directly (the new
    # embed-script-keys.py) need it too.
    for script in sorted((ROOT / "Scripts").glob("*")):
        if script.suffix in (".py", ".sh") and not script.stat().st_mode & 0o111:
            script.chmod(0o755)
            done.append(f"{script.name} executable")
    for name in ("MPV", "SherpaOnnx"):
        link = ROOT / "Vendor" / name / f"{name}.xcframework"
        if link.is_symlink() or link.exists():
            continue
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(f"../../build/{name}/{name}.xcframework")
        done.append(f"{name} link")
    path = ROOT / "Scripts/build-apple-libass.sh"
    text = path.read_text(encoding="utf-8")
    if VENDOR_MARKER not in text:
        anchor = 'cd "$(dirname "$0")/.."\n'
        if anchor not in text:
            raise SystemExit("Scripts/build-apple-libass.sh: could not find the cd to the repo root")
        path.write_text(text.replace(anchor, anchor + VENDOR_BLOCK, 1), encoding="utf-8")
        done.append("vendor build steps")
    return done


if __name__ == "__main__":
    print(f"renamed {rename_interface_strings()} strings")
    print("widened the file importer" if accept_any_file() else "file importer already widened")
    picked = pick_files_through_uikit()
    print("Add from File now uses DocumentPicker" if picked else "Add from File already uses DocumentPicker")
    phones, tvs = hide_upstream_accounts()
    print(f"removed {phones} account/feedback block(s) and {tvs} on Apple TV")
    channel, feed = turn_off_updates()
    print(f"update checks off (channel {channel}, feed {feed})")
    look = rex_look()
    print(f"Rex look applied ({', '.join(look)})" if look else "Rex look already applied")
    skin = rex_skin()
    print(f"Rex chrome applied ({', '.join(skin)})" if skin else "Rex chrome already applied")
    icons = recolor_settings_icons()
    print(f"Settings icons recoloured ({', '.join(icons)})" if icons else "Settings icons already recoloured")
    glow = dim_settings_glow()
    print("Settings glow dimmed" if glow else "Settings glow already dimmed")
    account = remove_yingxia_account()
    print(f"Yingxia account removed ({', '.join(account)})" if account else "Yingxia account already removed")
    thanks = remove_supporters_contributors()
    print(f"Supporters and contributors removed ({', '.join(thanks)})" if thanks else "Supporters and contributors already removed")
    about = remove_about_and_search_entries()
    print(f"About removed ({', '.join(about)})" if about else "About already removed")
    trakt = remove_trakt()
    print(f"Trakt removed ({', '.join(trakt)})" if trakt else "Trakt already removed")
    doubles = fix_1841_merge_duplicates()
    print(f"1.8.41 merge duplicates fixed ({', '.join(doubles)})" if doubles else "1.8.41 merge duplicates already fixed")
    tiles = tile_library_and_advanced()
    print(f"Library and Advanced tiled ({', '.join(tiles)})" if tiles else "Library and Advanced already tiled")
    quiet = silence_dead_feed_checks()
    print("Dead feed checks silenced" if quiet else "Dead feed checks already silenced")
    print("Discover's toolbar opens the following calendar"
          if add_watch_calendar() else "Discover's toolbar already has the calendar")
    print("Global Search button added to Discover's toolbar"
          if add_global_search_button() else "Discover's toolbar already has Global Search")
    print("Source last-answer lookup added" if add_source_last_success() else "Source last-answer lookup already there")
    section = add_library_section()
    print(f"Library section added ({', '.join(section)})" if section else "Library section already there")
    glyphs = add_library_glyphs()
    print(f"Library glyphs added ({', '.join(glyphs)})" if glyphs else "Library glyphs already there")
    tab = add_library_tab()
    print(f"Library tab removed ({', '.join(tab)})" if tab else "Library tab already gone")
    print("Watch Now switch opens the library"
          if open_library_from_switch() else "Watch Now switch already opens the library")
    search = remove_search_tab()
    print(f"Search and library removed from tabs and More ({', '.join(search)})" if search else "Search and library already removed")
    words = localize_library()
    print(f"Library words added ({', '.join(words)})" if words else "Library words already there")
    print("Watch Now shows eight rows"
          if watch_now_eight_rows() else "Watch Now already shows eight rows")
    print("Watch Now rows load one at a time per source"
          if watch_now_rows_serialize() else "Watch Now rows already load one at a time per source")
    print("BlackGold and Pink icons are free"
          if free_app_icons() else "BlackGold and Pink icons already free")
    pro = remove_pro_dead_code()
    print(f"Pro dead code removed ({', '.join(pro)})" if pro else "Pro dead code already removed")
    print("iOS bundle ID is com.yingli.player, widget com.yingli.player.widgets"
          if use_yingli_bundle_id() else "iOS bundle ID already com.yingli.player, widget already com.yingli.player.widgets")
    vendor = vendor_frameworks()
    print(f"Vendor frameworks wired ({', '.join(vendor)})" if vendor else "Vendor frameworks already wired")

