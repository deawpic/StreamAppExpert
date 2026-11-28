# TV <-> Mobile Migration Checklist

Use this quick audit checklist whenever porting features or an entire client between Android TV and Android Mobile.

## 1. Shared Core Parity
- [ ] `NetworkClientProvider` uses `DohDnsResolver` (`1.1.1.1`/`8.8.8.8` raw IP bootstrap) across **all 3 consumers**: `scraperClient`, `imageClient` (Coil), and `streamClient` (ExoPlayer).
- [ ] Player Activity/Fragment does **NOT** instantiate a standalone `OkHttpClient()`.
- [ ] `Repository` exposes `configVersion: StateFlow<Long>` and increments it in `notifyConfigChanged()` when DNS mode or Mirror `baseUrl` is saved.
- [ ] `FavoritesManager` implements both `toggleFavorite()` and `removeFavorite(movieUrl)` so TV detail toggle and Mobile library multi-select both compile and sync cleanly.
- [ ] `WatchHistoryManager` persists canonical URL/postId pairs — never expiring `.m3u8` URLs — preserves `existingPoster` when incoming `poster` is null/blank, and exposes `updateMoviePoster()` for background History backfill.
- [ ] `Scraper` detail parser (`getMovieDetail`) verified against live HTML (`poster`, `title`, `categories`, `rating`) without relying on TV card `MovieItem` extras, and normalizes all dynamic URL/`Referer`/`Origin` headers to printable ASCII (`toHttpUrlOrNull()`).
- [ ] `MaskedTsDataSource` (dynamic PNG `IEND` / `0x47` sync + 252-byte fallback), `HlsFakeImageInterceptor` (preserves CDN `Cache-Control`), `DefaultHlsExtractorFactory()` (`flags = 0`), and `SoundBoostManager` (`exoPlayer.volume`) are preserved identically.

## 2. TV -> Mobile Specific Checks
- [ ] Navigation routes pass URLs/titles via **Base64 URL-Safe** (`Base64.URL_SAFE | NO_WRAP | NO_PADDING`, avoiding double `Uri.decode()` on `%e0%b8...` slugs).
- [ ] Calls to `AnimatedVisibility(...)` inside a `Box` nested under `Column`/`Row` are explicitly qualified as `androidx.compose.animation.AnimatedVisibility(...)`.
- [ ] Directional, list, and volume icons use `Icons.AutoMirrored.Filled.*` (never deprecated `Icons.Filled.{List, ArrowBack, ArrowForward, VolumeUp}`).
- [ ] `proguard-rules.pro` updated to `.mobile.data.model.**` and contains NO `androidx.leanback` keep rule.
- [ ] `libs.versions.toml` & `app/build.gradle.kts` have ZERO `leanback`, `androidx.tv`, or `media3-ui-leanback`; `compileSdk = 36`, `targetSdk = 36`, `minSdk = 26`, R8 fullMode, release signed with debug key.
- [ ] `BottomNavBar` uses `enableEdgeToEdge()` insets without hardcoded `.height(64.dp)`.
- [ ] All interactive composables (`IconButton`, chips, dialog buttons, overlay pills, bottom sheets) enforce `>= 48.dp` touch bounds.
- [ ] `LazyVerticalGrid` / `LazyColumn` deduplicates with `.distinctBy { it.url }` in ViewModel AND uses compound keys `"${item.url}_$index"`.
- [ ] `MobilePlayerActivity` declares `launchMode="singleTask"` + overrides `onNewIntent()`, handles direct Watch History launch (`postId` + `movieUrl`), locks `SCREEN_ORIENTATION_SENSOR_LANDSCAPE` in fullscreen, protects HUD with `WindowInsets.displayCutout`, configures PiP (`setAutoEnterEnabled` on API 31+ / `onUserLeaveHint` < 31), registers `AudioBecomingNoisyReceiver` with `RECEIVER_NOT_EXPORTED`, and implements 3-source switcher + auto-fallback.
- [ ] `DetailScreen` surfaces `streamError` via Toast even when `movieDetail != null`.

## 3. Mobile -> TV Specific Checks
- [ ] Playback extends `VideoSupportFragment` + `VideoSupportFragmentGlueHost(this)`.
- [ ] Deep pagination uses Single-Page Window (`clear() + addAll()`), Sticky Top/Bottom Pager, Jump-to-Page modal, `LruCache`, Coil `allowRgb565(true)` + `imageView.dispose()` on unbind.
- [ ] Hardware `LoudnessEnhancer` is never used on TV streams (`exoPlayer.volume` only).
- [ ] Manifest declares `LEANBACK_LAUNCHER`, banner, and `android.hardware.touchscreen required="false"`.
