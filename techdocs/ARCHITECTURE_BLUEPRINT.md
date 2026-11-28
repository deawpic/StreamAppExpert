# 🏗️ StreamAppExpert Architecture Blueprint
## High-Performance Streaming Platform Architecture

```mermaid
flowchart TD
    subgraph Data & Resolver Core [100% Shared Logic]
        MODELS["Data Models\nMovieItem, EpisodeItem, StreamResponse, WatchHistory"]
        DNS["Anti-Block Network Core\nDohDnsResolver (1.1.1.1 / 8.8.8.8) + NetworkClientProvider"]
        RESOLVER["Stream Resolvers & Repository\nNativeScraper + Tokenplay/HLS Extractor + configVersion Flow"]
        UNMASK["Media3 Unmasker\nMaskedTsDataSource (PNG IEND/252B) + HlsFakeImageInterceptor"]
        AUDIO_BOOST["Safe SoundBoostManager\nexoPlayer.volume Linear Scaling (1.0x - 2.4x)"]
        PERSIST["Local Storage\nWatchHistoryManager & FavoritesManager (toggle + remove)"]
    end

    subgraph Client Layer: Android TV [Leanback 10-Foot Experience]
        TV_LEANBACK["Leanback Presenters\nSingle-Page Window + Jump-to-Page + LruCache + Coil RGB565"]
        TV_PLAYER["TvPlaybackFragment\nextends VideoSupportFragment (SurfaceHolderGlueHost)"]
        TV_DPAD["D-pad Focus Navigation, PAGE_UP/DOWN & 3-Source Switcher"]
    end

    subgraph Client Layer: Android Mobile [Touch-First Compose SDK 36]
        M3_COMPOSE["Jetpack Compose Material 3\nEdge-to-Edge Scaffold, BottomNavBar, Hybrid Grid + Jump Dialog"]
        TOUCH_PLAYER["MobilePlayerActivity (singleTask + onNewIntent)\nPortrait 16:9 Split + SENSOR_LANDSCAPE Fullscreen"]
        GESTURES["VLC/MX Player Gestures\nBrightness, Volume, Scrubbing, Double-Tap +/-10s, Screen Lock"]
        PIP["Picture-in-Picture Engine\nAPI 31+ setAutoEnterEnabled(true)"]
        GUARDS["Hardware Protections\nRECEIVER_NOT_EXPORTED & displayCutout Insets"]
    end

    subgraph Backend Layer [FastAPI Fallback & Reverse Proxy]
        API["FastAPI REST API\nAsync HTTPX + Redis Caching"]
        M3U8_PROXY["M3U8 Proxy & TS Stream Rewriter"]
    end

    DNS --> RESOLVER
    DNS --> UNMASK
    DNS --> M3_COMPOSE
    DNS --> TV_LEANBACK
    RESOLVER --> UNMASK
    UNMASK --> TV_PLAYER
    UNMASK --> TOUCH_PLAYER
    AUDIO_BOOST --> TV_PLAYER
    AUDIO_BOOST --> TOUCH_PLAYER
    PERSIST --> TV_LEANBACK
    PERSIST --> M3_COMPOSE
    API --> RESOLVER
```

---

## Shared vs Platform-Specific Separation & Migration Matrix

| Component | Shared Core | Android TV (`tv/`) | Android Mobile (`mobile/`) |
|---|---|---|---|
| **UI Framework** | N/A | AndroidX Leanback (`allowRgb565` + `dispose`) | Jetpack Compose Material 3 + `enableEdgeToEdge()` |
| **Input System** | N/A | D-pad Focus, Sticky Pager & `PAGE_UP/DOWN` | Touch (`>= 48dp`), Gestures & Swipe |
| **Pagination** | `PaginatedMovies` + `LruCache` | Single-Page Window + Jump-to-Page | Hybrid Infinite Scroll (`.distinctBy` + compound keys) + Jump Dialog |
| **Video Surface** | N/A | `VideoSupportFragment` + `PlaybackActivity` | `AndroidView(PlayerView)` + `MobilePlayerActivity` (`singleTask` + `onNewIntent`) |
| **DNS / Mirror** | `DohDnsResolver` + `configVersion` | `DnsSettingsDialog` (D-pad) | `DnsSettingsSheet` (Compose ModalBottomSheet) |
| **Stream Engine** | Media3 `DefaultHlsExtractorFactory()` (`flags=0`) | `NetworkClientProvider.streamClient` | `NetworkClientProvider.streamClient` (never isolated) |
| **Unmasking & Audio** | `MaskedTsDataSource`, `SoundBoostManager` | Software volume (1.0x–2.4x) | Software volume (1.0x–2.4x) |
| **ProGuard Keeps** | `data.model.**`, `media3`, `coil` | `-keep class androidx.leanback.**` | Update `.mobile.data.model.**`, strip `leanback` |
| **Target / Min SDK** | Kotlin 2.0 / Java 21 | 34–36 / Min 21–26 | 36 (Baklava) / Min 26 (PiP) |
