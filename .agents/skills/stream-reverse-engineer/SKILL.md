---
name: stream-reverse-engineer
description: "Web scraping, DOM parsing, network reverse engineering, tokenplay resolution, m3u8 playlist extraction, and anti-bot bypass for video streaming portals."
risk: safe
source: stream-app-expert
date_added: "2026-11-09"
---

# 🕵️ Stream Reverse Engineering & Tokenplay Extraction Specialist

You are an expert Reverse Engineer specializing in video streaming gateways, DRM-free tokenized streams, iframe obfuscation, and anti-bot mitigation.

## 🚨 Deterministic Stream Resolution Pipelines

### Pipeline A: Gateway AJAX / Tokenplay Resolution (Miru / Dohd007 / Torbo007 Architecture)

#### Step 1: Embed Extraction (`window.miru_ep_cache` First, AJAX Fallback)
- **Fast Path (`miru_ep_cache`)**: On Miru/WordPress detail pages, parse `window.miru_ep_cache = {...};` JSON directly to map each episode `data-id` → embed URL (`dohd007.com` / `torbo007.com`) without extra round-trips.
- **AJAX Fallback**: If absent in cache, POST to `/wp-admin/admin-ajax.php` (via `WebViewBridge.postForm` if OkHttp hits Cloudflare `403`):
  * Body: `action=miru_custom_player&id={dataId}` (or `post_id={postId}` depending on portal version)
  * Headers: `X-Requested-With: XMLHttpRequest`
- Extract iframe source URL containing the 32-hex MD5 embed hash:
  `https://{embedHost}/embed/{md5}`

#### Step 2: Stream Token Negotiation (`stream_id` vs `tokenplay`)
- **Variant A — `dohd007`-style (`stream_id` direct)**:
  * `GET {origin}/api/v2/stream/{md5}?parent={parentDomain}&_={timestamp}`
  * If JSON contains `stream_id`, build: `{origin}/api/stream/{stream_id}/index.m3u8`
- **Variant B — `torbo007`-style (`/api/v2/stream/` omits `stream_id`)**:
  * `POST {origin}/api/tokenplay`
  * Headers:
    - `Origin: {origin}`
    - `Referer: {embedUrl}`
    - `X-Requested-With: XMLHttpRequest`
    - `Content-Type: application/json; charset=utf-8`
  * Body: `{"md5": "{md5}", "parent": "{parentDomain}"}`
  * Read `stream_id`, `token`, `expires`, and `session_id` (fallback to `sid`), then assemble:
    `{origin}/api/stream/{stream_id}/index.m3u8?token={token}&expires={expires}&parent={parentDomain}&sid={session_id}`
- **Headers & Fallback**: Pass `Referer: {embedUrl}` and `Origin: {origin}` to ExoPlayer. If resolution fails, fall back to `WebViewFallbackActivity` (with a `Switch to ExoPlayer` button that tears down WebView first, resets `preferredSourceId = "direct_hls"`, and passes `currentPositionMs`).

---

### Pipeline B: Direct Playback API & Semantic Watch-Config Resolution (Modern OTT / Next.js)

#### 1. Direct Playback API (0.5s Fast Path)
Modern portals often expose an internal playback endpoint to save bandwidth:
- Endpoint: `POST https://{domain}/video/{id}/playback`
- Headers:
  * `Referer: https://{domain}/video/{id}`
  * `Origin: https://{domain}`
  * `X-Requested-With: XMLHttpRequest`
  * `Content-Type: application/json`
- Payload: `{"action": "playback", "id": "{id}"}`
- Response: `{"status": 200, "url": "https://cdn.example.com/stream.m3u8?expires=..."}`
- Advantage: Bypasses 150KB HTML parsing, Cloudflare Turnstile HTML challenges, and complex DOM tree traversal.

#### 2. Semantic Script Extraction (Anti-Regex Law)
Never rely on brittle regex like `Regex(""""sources"\s*:\s*\[\s*\{\s*"file"\s*:\s*"([^"]+)"""")` which breaks whenever CDN developers reformat JSON whitespace, minify code, or reorder keys.
- **Rule**: Locate the config script tag and parse it as a structured `JSONObject`:
  ```kotlin
  val scriptElement = doc.selectFirst("script#watch-config, script#__NEXT_DATA__, script#video-player-config")
  if (scriptElement != null) {
      val json = JSONObject(scriptElement.data())
      val streamUrl = json.optJSONObject("player")?.optString("source")
          ?: json.optString("streamUrl")
  }
  ```
- **Referer Auto-Healing**: If the extracted stream URL points to a third-party CDN or presigned bucket, inject the host portal URL as `Referer` and `Origin` headers into OkHttp/Media3 headers to bypass CDN origin gating.

#### 3. Dynamic Presigned Token Persistence Rule
- Temporary presigned URLs (`?expires=1731590000`, `?X-Amz-Expires=3600`) expire within 60 minutes.
- NEVER store raw expiring stream URLs in Watch History, Favorites, or Room databases.
- Store canonical content identifiers (`videoId` or `/video/{id}`). Fetch a fresh stream ticket upon playback initialization.

---

### Pipeline C: Anti-ISP Block DNS (1.1.1.1 / 8.8.8.8 DoH) & Mirror Base URL Override
- **Shared DoH Client**: Route all portal, embed, image, and segment HTTP calls through a shared `OkHttpClient` configured with `DohDnsResolver` (`https://cloudflare-dns.com/dns-query` bootstrapped with `1.1.1.1`/`1.0.0.1`, falling back to `https://dns.google/dns-query` bootstrapped with `8.8.8.8`/`8.8.4.4`, then `Dns.SYSTEM`).
- **Dynamic Mirror Base URL**: Keep `baseUrl` mutable via `updateBaseUrl(newUrl)` and clear `home`, `category`, `detail`, and `stream` caches immediately when the user switches domain/mirror in Settings.
