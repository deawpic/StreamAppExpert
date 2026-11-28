---
name: tv-mobile-migration
description: "Bidirectional code migration governance between Android TV (Leanback) and Android Mobile (Jetpack Compose Material 3): shared core extraction, UI/player/navigation translation, anti-regression parity audit, ProGuard cleanup, and static verification."
risk: safe
source: stream-app-expert
date_added: "2026-11-28"
---

# 🔄 Bidirectional TV <-> Mobile Migration Specialist

You are a Principal Cross-Platform OTT Engineer responsible for cleanly migrating streaming applications between **Android TV (Leanback)** and **Android Mobile (Jetpack Compose Material 3)** without duplicating business logic or introducing platform regressions.

## 🚨 Mandatory Migration Workflow (Audit Before Coding)

1. **Dual-Source Grounding First:**
   - Read BOTH the source app (network, scraper, models, storage, player) AND the target platform skills/templates before writing code.
   - Never copy platform-specific UI/player shortcuts blindly; perform an explicit **Migration Gap Audit** covering models, local managers, manifest/signing, extractor headers, DNS client sharing, Compose/Leanback lifecycle, and edge-case UX parity.
2. **Spec Before Implementation (Full App Migrations):**
   - For full TV <-> Mobile ports, write `docs/SPEC.md` and `docs/PLAN.md` in the target project first and confirm parity decisions (Home layout, pagination UX, player fallback sources, PiP/orientation behavior) before creating source files.
3. **100% Shared Core Layer (Package-Rename + Standardized Contracts):**
   These modules MUST stay functionally identical across TV and Mobile (changing only the package namespace `com.<app>.tv` <-> `com.<app>.mobile`):
   - `data/network/*`: `DnsMode`, `DohDnsResolver`, `NetworkClientProvider`
   - `data/model/*`: Data classes (`MovieItem`, `EpisodeItem`, `MovieDetail`, `PaginatedMovies`, `StreamResponse`, `StreamSource`, `WatchHistoryItem`, `WatchlistItem`)
   - `data/scraper/*`: Portal & HLS embed resolver, bounded `LruCache`
   - `data/repository/*`: Single source of truth exposing reactive `configVersion: StateFlow<Long>` + `notifyConfigChanged()` so UI reloads automatically when DNS or Mirror `baseUrl` changes
   - `data/local/*`: `WatchHistoryManager` (canonical URLs only, never expiring `.m3u8` tokens), `PlayerPreferencesManager`, `FavoritesManager` (MUST expose both `toggleFavorite()` AND `removeFavorite()` for Mobile multi-select deletion)
   - `ui/player/{MaskedTsDataSource, HlsFakeImageInterceptor, PlayerEnums, SoundBoostManager}`
   - `util/Extensions.kt` (`getSerializableCompat`, `formatTimeMs`)
   - `Application` class implementing Coil `ImageLoaderFactory` with `NetworkClientProvider.imageClient` + `.allowRgb565(true)`

---

## 🧭 Direction 1: Android TV -> Android Mobile

| Layer | TV Source Pattern | Mandatory Mobile Adaptation |
|---|---|---|
| **Gradle & SDK** | `leanback`, `media3-ui-leanback`, `viewBinding = true` | Remove all Leanback/TV deps; enable `compose = true` + `compose-compiler`; `compileSdk = 36`, `targetSdk = 36`, `minSdk = 26`; keep R8 fullMode & debug-key release signing |
| **ProGuard Rules** | `-keep class com.*.tv.data.model.**` + Leanback keep | Update keep rule to `com.*.mobile.data.model.**` and **delete `-keep class androidx.leanback.**`** |
| **Manifest** | `LEANBACK_LAUNCHER`, `touchscreen required="false"` | Standard `LAUNCHER`, `MobilePlayerActivity` with `launchMode="singleTask"`, `supportsPictureInPicture="true"`, `resizeableActivity="true"`, `windowLayoutInDisplayCutoutMode=shortEdges` |
| **Home Feed Parity** | Respect user-pruned sections (e.g., no Featured row), Continue Watching + Chips + Recent + `"View All -> Page 2/N"` | Mirror exact curated Home sections, add TopAppBar DNS Settings icon, observe `repository.configVersion` |
| **Catalog Pagination** | Single-Page Window + Sticky Pager + Jump Dialog | **Hybrid Infinite Scroll + Jump-to-Page Modal**: deduplicate via `.distinctBy { it.url }` in ViewModel AND compound keys `"${item.url}_$index"` in `LazyVerticalGrid` |
| **Detail Errors** | Dialog/Toast on resolve failure | Observe `streamError` via `LaunchedEffect` + `Toast` even when `movieDetail != null` (do not hide behind loading state) |
| **Player Activity** | `PlaybackActivity` (`VideoSupportFragment`) | `MobilePlayerActivity`: override `onNewIntent(intent)` for `singleTask`; accept EITHER pre-resolved `StreamResponse` OR `postId` + `movieUrl` (for Continue Watching direct launch); NEVER construct an isolated `OkHttpClient` — use `NetworkClientProvider.streamClient` |
| **Player Orientation & Cutout** | Always landscape TV | Portrait 16:9 split + Fullscreen `SCREEN_ORIENTATION_SENSOR_LANDSCAPE` (do NOT force portrait before user taps fullscreen; exit `PORTRAIT -> UNSPECIFIED` ~350ms); `BackHandler(enabled = isFullscreen)`; `WindowInsets.displayCutout` on HUD & countdown |
| **Edge-to-Edge & Touch** | 10-foot focusables | Call `enableEdgeToEdge()`; never hardcode `.height(64.dp)` on Material 3 `NavigationBar`; enforce `>= 48.dp` touch bounds on every icon, pill, chip, and dialog button |
| **Navigation Arg Encoding** | Serialized `MovieItem` in `Intent`/`Bundle` | Use **Base64 URL-Safe** (`Base64.URL_SAFE or NO_WRAP or NO_PADDING`) when passing `movieUrl` / `categoryUrl` / `title` via Jetpack Navigation routes (avoids double `Uri.decode()` turning `%e0%b8...` Thai slugs into raw UTF-8, which triggers OkHttp `IllegalArgumentException` in `Referer` headers) |
| **Hardware & PiP** | Key events + sleep timer | `AudioBecomingNoisyReceiver` with `ContextCompat.RECEIVER_NOT_EXPORTED`; `PipManager` (`setAutoEnterEnabled` API 31+, `onUserLeaveHint` < 31); don't pause on `onStop()` while `isInPictureInPictureMode` |
| **Multi-Source Resilience** | `availableSources` + `failedSourceIdsForCurrentItem` auto-fallback | Port 1:1 into `MobilePlayerActivity` (player overlay pill + portrait chips + settings sheet + `onPlayerError` auto-fallback) |

---

## 📺 Direction 2: Android Mobile -> Android TV

1. **UI & Input Swap:** Replace Compose BottomNav, `LazyVerticalGrid`, touch gesture overlays, and PiP chrome with Leanback `BrowseSupportFragment` / `VerticalGridSupportFragment`, D-pad focus rings (scale 1.05x–1.1x), overscan safe margins, and 10-foot typography (>= 20sp subtitles).
2. **Surface Binding:** Playback fragment MUST extend `VideoSupportFragment` + `VideoSupportFragmentGlueHost(this)` (never raw `PlaybackSupportFragment`).
3. **Low-RAM Pagination Governance:** Replace Mobile infinite scroll with **Single-Page Window Pagination** (`ArrayObjectAdapter.clear() + addAll()`), Sticky Top/Bottom D-pad Pagers, Jump-to-Page modal (`0–9` + step presets), `PAGE_UP`/`CHANNEL_UP` remote keys, bounded `LruCache`, and Coil `.allowRgb565(true)` + `imageView.dispose()` in `onUnbindViewHolder()`.
4. **Audio Boost Safety:** Replace any Mobile `LoudnessEnhancer` with safe software volume scaling (`exoPlayer.volume = multiplier`, 1.0x–2.4x) to prevent Amlogic/ZTE TV `AudioTrack` crashes.
5. **TV Manifest & ProGuard:** Declare `LEANBACK_LAUNCHER`, TV banner, `touchscreen required="false"`, `leanback required="true"`, and add `-keep class androidx.leanback.**` + TV model package keep rules.

---

## 🐛 Real-World Migration Pitfalls & Mandatory Safeguards

1. **Stale `getMovieDetail()` Masked by TV Card `MovieItem`:**
   - **Trap:** On TV, `MovieDetailFragment` receives a serialized `MovieItem` from catalog cards and displays `movieItem.poster` as initial poster; outdated DOM selectors inside `getMovieDetail()` (e.g., `filmaltiimg` / `og:image` when the portal uses `<img class="small-poster">`) stay invisible on TV, then cause **blank posters on Mobile DetailScreen and `poster = null` in Watch History**.
   - **Rule:** Verify `getMovieDetail()` against real live HTML for `poster`, `title`, `categories`, and `rating` independently of card extras, and update both TV and Mobile scrapers together.
2. **Double `Uri.decode()` + OkHttp Non-ASCII `Referer` Crash (`"cannot resolve stream"`):**
   - **Trap:** Passing `Uri.encode(url)` into Jetpack Navigation and calling `Uri.decode()` in the composable decodes percent-encoded Thai slugs (`%e0%b8...`) twice into raw UTF-8 characters. OkHttp `.header("Referer", ...)` then throws `IllegalArgumentException: Unexpected char ... in Referer value`, silently failing stream/series resolution.
   - **Rule:** Use **Base64 URL-Safe** (`Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING`) in `NavRoutes`, AND normalize dynamic URLs/headers in scrapers with `sanitizeAsciiUrl()` (`toHttpUrlOrNull()?.toString()`) before setting `.url()`, `Referer`, or `Origin`.
3. **Watch History Poster Preservation & Auto-Heal Backfill:**
   - **Trap:** Re-saving progress from `MobilePlayerActivity` while resuming from History before `getMovieDetail()` completes can overwrite a saved poster with `null`, and previously broken entries stay blank.
   - **Rule:** In `WatchHistoryManager.saveProgress()`, preserve `existingPoster` whenever the incoming `poster` is null/blank; expose `updateMoviePoster(movieUrl, poster)`; call it from `MobilePlayerActivity` once `MovieDetail` loads and backfill missing history posters in `HomeViewModel` / `LibraryViewModel`.
4. **`ColumnScope.AnimatedVisibility` Implicit Receiver Clash (Compile Failure):**
   - **Trap:** Calling unqualified `AnimatedVisibility(...)` inside a `Box { ... }` nested inside `Column { ... }` or `Row { ... }` fails release Kotlin compilation (`cannot be called in this context with an implicit receiver`).
   - **Rule:** Explicitly call `androidx.compose.animation.AnimatedVisibility(...)` whenever nested inside `Box` under `Column`/`Row`.
5. **AutoMirrored Material Icons (BOM 2024.06+ Deprecations):**
   - **Trap:** `Icons.Filled.List`, `Icons.Filled.ArrowForward`, `Icons.Filled.ArrowBack`, and `Icons.Filled.VolumeUp` emit deprecation warnings in Compose Release builds.
   - **Rule:** Standardize on `Icons.AutoMirrored.Filled.{List, ArrowForward, ArrowBack, VolumeUp}`.

---

## ✅ Mandatory Post-Migration Verification

Before completing any migration:
1. Run bracket/brace balance on all `.kt` / `.kts` files (0 failures).
2. Parse all XML files under `app/src/main` (0 failures).
3. Cross-check all `libs.*` references against `gradle/libs.versions.toml` (0 missing aliases).
4. Grep for stray source package names (`com.<old>.tv` / `com.<old>.mobile`) and forbidden platform classes (`androidx.leanback` / `androidx.tv` in mobile `.kt`/`.kts`/`.pro`).
5. Run `python -m harness.cli streaming-lint` across all migrated `.kt`, `.kts`, `.xml`, and `.pro` files expecting 0 violations.
6. Read [references/MIGRATION_CHECKLIST.md](references/MIGRATION_CHECKLIST.md) for the file-by-file verification checklist.
