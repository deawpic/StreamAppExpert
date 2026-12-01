# 🪶 Lean & High-Efficiency WebView Fallback Architecture
## Resource-Bounded Playback Guide for Service-Worker / MSE-Only Video Hosts (Mobile, Tablet & Android TV Box)

This document defines the production engineering standard for implementing a **WebView Player Fallback** inside `StreamAppExpert` apps when a secondary video host cannot be played directly by Media3 ExoPlayer (for example, Service-Worker / IndexedDB / AES-CTR chunk-assembled players such as **AbyssPlayer**).

---

## 1. When to Use (and When NOT to Use) WebView Fallback

1. **Primary ExoPlayer First (Always)**:
   - Native Media3 ExoPlayer (`MaskedTsDataSource` + `NetworkClientProvider.streamClient`) MUST remain the default and preferred engine for all direct HLS/MP4 sources (`vdohls.com`, `fembed`, presigned CDN streams).
   - Native ExoPlayer supports DoH (`1.1.1.1` / `8.8.8.8`), `SoundBoostManager` (`1.0x–2.4x`), custom gestures, `LoadControl` buffering, PiP parity, and uses significantly less RAM than a Chromium renderer process.
2. **Scoped Fallback Trigger (`playerType == "webview_iframe"`)**:
   - Instantiate `WebView` **only** when:
     1. The movie/episode has **no working native ExoPlayer source**, OR
     2. Auto-fallback / manual source switcher selects the WebView-only source (e.g. `abyss`).
   - **Zero Idle Footprint Rule**: NEVER pre-create, pre-warm, or keep a hidden `WebView` alive in `Application`, `HomeScreen`, `DetailScreen`, or during active native ExoPlayer playback.

---

## 2. Case Study: Why AbyssPlayer Needs an `<iframe>` Wrapper & Tight Governance

Inspected behavior from AbyssPlayer (`https://iamcdn.net/player-v2/lite.bundle.js` and `sw.bundle.v3.js`):
- **Not HLS (`.m3u8`)**: Assembles progressive `video/mp4` (`Accept-Ranges: bytes`) client-side via a **Service Worker** (`/sw.import.v3.js`), **IndexedDB** (`files`, `caches`, `errors`), **Cache Storage** (`SoTrym-v1`), **WebCrypto AES-CTR**, and `wss://.../future` / `wss://wss.morphify.net`.
- **In-Memory & Disk Buffers**: `TransformStream` uses `preBufferSize = 10 MB` (`0xa00000`) with `2 MB`–`5 MB` segments and caches up to `maxPartCache = 10` parts (touch devices) or `60` parts (non-touch devices such as TV boxes).
- **Anti-Direct-Open Check**: `window.SoTrym` checks `top.location != self.location` (or `.abyss.to`). Opening `https://abyssplayer.com/{slug}` directly at top level triggers `"Notification: What are you doing here?"`.
  - **Solution**: Wrap `https://abyssplayer.com/{slug}` inside a minimal local HTML `<iframe>` loaded via `webView.loadDataWithBaseURL(portalBaseUrl, html, "text/html", "utf-8", null)` so `top.location != self.location` holds cleanly while bypassing intermediate ad-gate pages (like `stream.php` pre-roll ads).

---

## 3. Five-Point Lean WebView Governance

### 1. Mutual Exclusion with ExoPlayer (Never Run Both Decoders)
- Before inflating/creating the fallback `WebView`, **stop, clear, and release** ExoPlayer (`exoPlayer.stop(); exoPlayer.clearMediaItems(); exoPlayer.release()`) or suspend its surface/buffers so hardware `MediaCodec` instances and audio tracks are never contended.
- Conversely, if the user switches back to a native source (`fembed`), **destroy the `WebView` completely first**, then initialize ExoPlayer.

### 2. Strict Teardown & RAM Reclamation
Failure to detach and destroy `WebView` leaks the Chromium renderer context and holds hundreds of MB until process death. Follow this exact teardown order in `onDestroy()` / `DisposableEffect.onDispose`:
```kotlin
fun destroyWebViewCleanly(webView: WebView?) {
    webView ?: return
    (webView.parent as? ViewGroup)?.removeView(webView)
    webView.apply {
        onPause()
        stopLoading()
        loadUrl("about:blank")
        clearHistory()
        removeAllViews()
        destroy()
    }
}
```
> **Warning (Global Timer Trap):** **NEVER call `pauseTimers()`** in `destroyWebViewCleanly()`, `onStop()`, or audio-noisy callbacks. On Android, `WebView.pauseTimers()` pauses JavaScript/ServiceWorker timers **globally across the entire app process**; if the next Activity's `onResume()` runs before Compose inflates the new `WebView`, timers remain permanently frozen until process restart. Always use per-instance `onPause()` / `onResume()`, and call `resumeTimers()` when creating/updating any new WebView.

### 3. Aggressive Network & Popup Stripping (`shouldInterceptRequest` + `onCreateWindow`)
Reduce CPU wakeups, JS heap churn, and data waste by intercepting non-essential third-party traffic inside `WebViewClient.shouldInterceptRequest`:
- **Block known overhead hosts/paths** (return empty `WebResourceResponse("text/plain", "utf-8", ByteArrayInputStream(ByteArray(0)))`):
  - Ad scripts & trackers: `googlesyndication.com`, `doubleclick.net`, `static.cloudflareinsights.com`, `pixel.morphify.net`, `wss.morphify.net` (if blocked via CSP/host filter)
  - Optional heavy overlays if unneeded: `/player-v2/danmu/` (`danmu/app.js`, `danmu/style.css`)
- **Allow core playback origins**: portal domain, embed host (`abyssplayer.com`), asset CDN (`iamcdn.net`), and chunk CDN (`sssrr.org`).
- **Block all popups & external redirects**:
  - Enable `settings.setSupportMultipleWindows(true)` and return `false` inside `WebChromeClient.onCreateWindow` so popup tabs never spawn secondary `WebView`s or steal focus.
  - Override `WebViewClient.shouldOverrideUrlLoading` to allow only the embed host / `about:blank` and silently drop third-party ad clickthrough URLs.

### 4. Security & Hardware Decode Settings
```kotlin
webView.settings.apply {
    javaScriptEnabled = true
    domStorageEnabled = true            // Required for IndexedDB / ServiceWorker state
    mediaPlaybackRequiresUserGesture = false
    useWideViewPort = true
    loadWithOverviewMode = true
    allowFileAccess = false
    allowContentAccess = false
    mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
    cacheMode = WebSettings.LOAD_DEFAULT
}
```
- Keep **Hardware Acceleration enabled** on the Activity/View so `<video>` inside Chromium still decodes via device `MediaCodec` instead of software CPU decoding.
- Manage **WakeLock (`FLAG_KEEP_SCREEN_ON`)**, **Audio Focus**, and **`AudioBecomingNoisyReceiver` (`ContextCompat.RECEIVER_NOT_EXPORTED`)** at the host `Activity` level (inside WebView fallback mode, call `evaluateJavascript` to pause the web player on becoming-noisy or audio-focus loss).

### 5. UI Control Honesty & Cache Hygiene
- **Hide ExoPlayer-Only Controls When WebView Active**: Controls that strictly rely on `ExoPlayer` internals (e.g., `SoundBoost` `1.0x–2.4x`, `DefaultLoadControl` `BufferMode`, Media3-only HLS track switcher) MUST be hidden while WebView mode is active instead of showing dead controls. On Android TV, **Speed (`setPlaybackRate`)**, **Aspect Ratio (`.jw-stretch-*` / `video.style.objectFit`)**, **SeekBar / Watch-History Resume (`getPosition`/`getDuration`/`seek`)**, **Quality (`getQualityLevels`/`setCurrentQuality`)**, and **Subtitles (`getCaptionsList`/`setCurrentCaptions`)** SHOULD be bridged via Native D-Pad UI + `evaluateJavascript`. Always keep `Back`, `Source Switcher`, `Sleep Timer`, `Clear WebView Cache`, and Mobile `Screen Lock` / `Fullscreen` chrome working.
- **Storage Cache Cap / Cleanup**: Because `sw.bundle.v3.js` stores video chunks in Service Worker Cache Storage (`maxPartCache = 60` on TV / `10` on mobile), clear WebView cache (`webView.clearCache(true)` or `WebStorage.getInstance().deleteAllData()` periodically / on user "Clear Cache" action in Settings) so low-storage TV boxes do not fill up `/data`.

---

## 4. Platform-Specific Considerations

### 📱 Mobile & Tablet (RAM 4–12 GB+)
- Runs smoothly via modern updatable Android System WebView.
- Keep `DisplayCutout` safe insets on host overlays (`Back` / `Source Switcher` buttons `>= 48.dp` touch target) so native controls never collide with camera notches or JWPlayer corners.
- Orientation toggle (`SCREEN_ORIENTATION_SENSOR_LANDSCAPE`) and `BackHandler` remain controlled by the host `Activity`.

### 📺 Android TV Box (Low-RAM 1–2 GB / 32-bit / D-Pad Remotes)
- **Strict Memory Ceiling**: Never hold leanback background card bitmaps alongside an active WebView (`trimMemory` / Coil `allowRgb565(true)` + strict single-WebView lifecycle + immediate `destroyWebViewCleanly()` on Back).
- **D-Pad Key Bridge & Cursor-Free Native Option Dialogs**: Web players like JWPlayer target touch/mouse, so keep `webView.isFocusable = false` and NEVER rely on web spatial focus or slow virtual mouse cursors as the primary UX. Intercept remote keys in the TV `PlaybackActivity` (`dispatchKeyEvent`) and bridge clean commands + options via `webView.evaluateJavascript(...)` into `<iframe id="abyss_frame">`'s `jwplayer()` and `<video>`:
  - `KEYCODE_DPAD_CENTER` / `KEYCODE_MEDIA_PLAY_PAUSE` → toggle `jwplayer().getState()` (`play(true)` / `pause(true)`, with fallback click on `.jw-display-icon-container`)
  - `KEYCODE_DPAD_LEFT` / `KEYCODE_MEDIA_REWIND` & `KEYCODE_DPAD_RIGHT` / `KEYCODE_MEDIA_FAST_FORWARD` → unified Native Fast-Seek HUD + `jwplayer().seek(targetSeconds)` when duration is known (fallback `±10s`)
  - `KEYCODE_DPAD_UP` / `KEYCODE_DPAD_DOWN` / `KEYCODE_MENU` → open D-pad focusable native overlay (`เปลี่ยนแหล่งเล่น`, `ความชัด`, `ซับไตเติ้ล`, `สปีด`, `สัดส่วนจอ`, `ตั้งเวลาปิด`, `ล้างแคชตัวเล่น`, และแถบ `SeekBar`) so the user is never trapped inside the web focus tree:
    - **Quality Dialog**: query `getQualityLevels()` + `getCurrentQuality()`, apply via `setCurrentQuality(index)`
    - **Subtitles Dialog**: query `getCaptionsList()` + `getCurrentCaptions()`, apply via `setCurrentCaptions(index)`
    - **Playback Speed**: apply via `jwplayer().setPlaybackRate(speed)` and `video.playbackRate = speed`
    - **Aspect Ratio**: map TV `ScreenRatio` (`FIT`, `FILL_16_9`, `ZOOM_CROP`, `FIXED_HEIGHT`) to `.jw-stretch-{uniform,exactfit,fill,none}` classes and `video.style.objectFit`
    - **Timeline & Watch-History Resume**: poll `getPosition()`, `getDuration()`, `getState()` every 500 ms to drive the native `SeekBar`, sync saved preferences once ready, seek automatically to `savedPositionMs` once `duration > 0`, save progress every 5 s / on pause / on destroy, and trigger next-episode countdown near completion.
- **Legacy WebView Guard**: Cheap/older Android TV boxes may ship outdated System WebView lacking ServiceWorker or AV1 support; wrap fallback initialization in error handling and surface a clear Thai fallback message if WebView fails to initialize.

---

## 5. Production Hardening Lessons (`core.bundle.js`, First-Party SW & DoH Proxy)

1. **Avoid Cross-Origin `loadDataWithBaseURL` Partitioning**:
   - Loading `<iframe src="https://abyssplayer.com/...">` inside a `loadDataWithBaseURL("https://portal...", ...)` synthetic document puts AbyssPlayer in a cross-origin/third-party iframe where Android WebView storage partitioning can break or stall `ServiceWorker` registration (causing `core.bundle.js` to fall back to `404` `/sora/` endpoints).
   - Instead, load a same-origin virtual HTTPS URL (e.g., `https://abyssplayer.com/__ninemov_embed__`) and serve the `<iframe>` wrapper HTML from `WebViewClient.shouldInterceptRequest`. This satisfies `top.location != self.location` while keeping the `<iframe>` **first-party same-origin** with `https://abyssplayer.com`.
2. **DoH Proxying Across Both `WebViewClient` and `ServiceWorkerController`**:
   - Android `WebView` and its `ServiceWorker` threads bypass `OkHttpClient` DoH (`1.1.1.1` / `8.8.8.8`) unless explicitly intercepted.
   - Proxy `GET`/`HEAD` requests for embed/CDN hosts (`abyssplayer.com`, `sssrr.org`, `iamcdn.net`) through `NetworkClientProvider.scraperClient` inside BOTH `WebViewClient.shouldInterceptRequest` and `ServiceWorkerController.getInstance().setServiceWorkerClient(...)`, preserving HTTP `206` status codes, `Content-Range`, `cf-cache-status`, and `Access-Control-Allow-Origin: *`, while leaving virtual SW URLs (`storage.googleapis.com/mediastorage/`) untouched (`return null`). Guard `ServiceWorkerClient` ownership with `AtomicReference` (`compareAndSet(ownedTarget, null)`) so a finishing previous Activity's `onDestroy`/`onDispose` never clears a newly launched player's `ServiceWorkerClient`, and append `?v=<encodedEmbedUrl>` to the wrapper URL so consecutive plays trigger fresh navigation.
   - **Critical DoH Proxy Header Hygiene (`"Connecting…"` Freeze Prevention)**: Always store `WebResourceResponse` headers in `TreeMap<String, String>(String.CASE_INSENSITIVE_ORDER)` (or strip case-variants before writing) — OkHttp HTTP/2 responses return lowercase `access-control-allow-origin: *` and `access-control-expose-headers`, so writing `"Access-Control-Allow-Origin"` into a case-sensitive `LinkedHashMap` emits duplicate headers and causes Chromium ServiceWorker `fetch()` to reject every CDN request (`TypeError: Failed to fetch`), freezing AbyssPlayer permanently on `"Connecting…"`. Also preserve `Content-Length` on `HEAD` responses (for `sw.bundle.v3.js` `getSize()`), and inject a browser `User-Agent` / `Referer` / `Origin` when omitted by `ServiceWorkerClient.shouldInterceptRequest` so Cloudflare CDN (`*.sssrr.org`) does not return HTTP `403`.
3. **Neutralize Popup Traps in HTML Without Touching `window.open` Native Signature**:
   - Pages using `core.bundle.js` embed inline popup arrays (`var urls = [...]`) and check `window.open(...).focus()`. When `onCreateWindow` returns `false`, `window.open()` returns `null`, throwing `TypeError` -> incrementing `track.window++` -> triggering `jwplayer().remove()` (*"Due to certain reasons (AdBlock/Sandbox)..."*).
   - Do NOT monkey-patch `window.open` in JS (`isUseExtension` checks `window.open.toString()`). Instead, sanitize the fetched embed HTML before returning it from `shouldInterceptRequest`: rewrite `urls = []` and hide `#overlay` (`style="display:none"`). Also return HTTP `200` empty responses for blocked analytics/ads (`googlesyndication.com`) so `no-cors` ad checks do not raise errors.
