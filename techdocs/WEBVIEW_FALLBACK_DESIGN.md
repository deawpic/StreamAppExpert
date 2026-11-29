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
        pauseTimers()
        stopLoading()
        loadUrl("about:blank")
        clearHistory()
        removeAllViews()
        destroy()
    }
}
```
> **Note:** On multi-window/Activity navigation, call `onResume()`/`resumeTimers()` only while this player is active, and pause in `onStop()` unless in Picture-in-Picture.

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
- **Hide ExoPlayer-Only Controls When WebView Active**: Controls that rely on `ExoPlayer` APIs (e.g., `SoundBoost` `1.0x–2.4x`, playback speed selector, HLS track switcher, custom ExoPlayer scrub bar) MUST be hidden or adapted while WebView mode is active instead of showing dead controls. Keep native `Back`, `Source Switcher` (so users can switch back if primary source recovers), and `Screen Lock` / `Fullscreen` chrome working.
- **Storage Cache Cap / Cleanup**: Because `sw.bundle.v3.js` stores video chunks in Service Worker Cache Storage (`maxPartCache = 60` on TV / `10` on mobile), clear WebView cache (`webView.clearCache(true)` or `WebStorage.getInstance().deleteAllData()` periodically / on user "Clear Cache" action in Settings) so low-storage TV boxes do not fill up `/data`.

---

## 4. Platform-Specific Considerations

### 📱 Mobile & Tablet (RAM 4–12 GB+)
- Runs smoothly via modern updatable Android System WebView.
- Keep `DisplayCutout` safe insets on host overlays (`Back` / `Source Switcher` buttons `>= 48.dp` touch target) so native controls never collide with camera notches or JWPlayer corners.
- Orientation toggle (`SCREEN_ORIENTATION_SENSOR_LANDSCAPE`) and `BackHandler` remain controlled by the host `Activity`.

### 📺 Android TV Box (Low-RAM 1–2 GB / 32-bit / D-Pad Remotes)
- **Strict Memory Ceiling**: Never hold leanback background card bitmaps alongside an active WebView (`trimMemory` / Coil `allowRgb565(true)` + strict single-WebView lifecycle + immediate `destroyWebViewCleanly()` on Back).
- **D-Pad Key Bridge**: Web players like JWPlayer target touch/mouse. Intercept remote keys in the TV player Activity/Fragment (`onKeyDown` / `dispatchKeyEvent`) and forward clean commands via `webView.evaluateJavascript(...)`:
  - `KEYCODE_DPAD_CENTER` / `KEYCODE_MEDIA_PLAY_PAUSE` → toggle `jwplayer().getState()` (`play()` / `pause()`)
  - `KEYCODE_DPAD_LEFT` / `KEYCODE_MEDIA_REWIND` → `jwplayer().seek(Math.max(0, jwplayer().getPosition() - 10))`
  - `KEYCODE_DPAD_RIGHT` / `KEYCODE_MEDIA_FAST_FORWARD` → `jwplayer().seek(jwplayer().getPosition() + 10)`
  - Keep a lightweight D-pad focusable native top bar (`เปลี่ยนแหล่งเล่น`, `ปิด`) above or toggled via `KEYCODE_DPAD_UP` / `KEYCODE_MENU` so the user is never trapped inside the web focus tree.
- **Legacy WebView Guard**: Cheap/older Android TV boxes may ship outdated System WebView lacking ServiceWorker or AV1 support; wrap fallback initialization in error handling and surface a clear Thai fallback message if WebView fails to initialize.
