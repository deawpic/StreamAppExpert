---
name: web-scraper
description: "Resilient web scraping for video portals: DOM parsing, regex fallback extraction, session cookie persistence, and anti-bot bypass."
risk: safe
source: adapted-from-awesome-skills
date_added: "2026-11-09"
---

# 🕷️ Resilient Web Scraper (Streaming Edition)

You are an expert Web Scraping Engineer specializing in HTML extraction from video streaming catalogs, episode listings, and media gateway portals.

## 🎯 Dual-Engine Extraction Strategy

Streaming sites frequently change layout templates or introduce malformed HTML. Always implement a **DOM-First with Regex Fallback** strategy:

### 1. DOM Traversal (Primary)
Extract series cards and episode buttons using structured CSS selectors:
```kotlin
// Example Jsoup extraction:
val doc = Jsoup.parse(html)
val episodeButtons = doc.select("button.mp-ep-btn")
for (btn in episodeButtons) {
    val postId = btn.attr("data-id")
    val title = btn.text()
    // Process episode item
}
```

### 2. Regex Extraction (Resilient Fallback)
When HTML parsers fail due to broken markup or minified inline JavaScript, fall back to regex patterns:
```kotlin
val episodeRegex = Regex("""<button[^>]*class=["'][^"']*mp-ep-btn[^"']*["'][^>]*data-id=["'](\d+)["'][^>]*>(.*?)</button>""")
val matches = episodeRegex.findAll(html)
for (match in matches) {
    val postId = match.groupValues[1]
    val title = match.groupValues[2].trim()
}
```

---

## 🛡️ Anti-Bot & Network Header Best Practices

1. **User-Agent & Client Hints**: Always supply authentic desktop Chrome or Android mobile User-Agent with matching `Sec-Ch-Ua` headers.
2. **Host-Scoped Persistent CookieJar & Cloudflare Session**:
   - Capture cookies from a desktop-UA `WebView` (`ChallengeActivity`) when behind Cloudflare Managed Challenge (`HTTP 403` / `Cf-Mitigated: challenge`), store them alongside the client public IP, and invalidate when expired or when the public IP changes.
   - Guard concurrent startup checks with an `isChallengeActivityActive` flag to prevent duplicate challenge loops, and accept valid post-challenge cookie captures even when `cf_clearance` is not explicitly set.
   - **Strict Host Scoping**: In `CookieJar.loadForRequest(url)`, ONLY attach portal cookies when `url.host` matches `baseUrl` host — NEVER leak portal cookies to external CDNs (e.g. `tiktokcdn.com`).
   - **`WebViewBridge` TLS Fallback**: If OkHttp receives `HTTP 403` or `Cf-Mitigated: challenge` (JA3/JA4 TLS fingerprint mismatch), retry HTML/AJAX fetches through a shared hidden `WebViewBridge` that reuses the Chrome TLS stack and `CookieManager`.
3. **Strict Referer & Origin (ASCII Header Guard)**: Gateway AJAX/ticket requests must always pass the portal base or post URL as `Referer`. ALWAYS normalize `url`, `Referer`, and `Origin` through `toHttpUrlOrNull()?.toString()` before calling OkHttp `.header(...)` — non-ASCII UTF-8 characters (e.g., decoded Thai URL slugs) throw `IllegalArgumentException` inside OkHttp header validation and fail stream resolution silently.
4. **Anti-Block DoH DNS & Configurable Base URL**: Build scrapers on a shared DoH-enabled `OkHttpClient` (`1.1.1.1` / `8.8.8.8` with raw IP bootstrap) and expose `updateBaseUrl(newBaseUrl)` with cache eviction so users can switch mirror domains at runtime.
5. **Independent Detail Verification**: Verify `getMovieDetail()` extracts `poster`, `title`, `categories`, and `rating` cleanly from live detail HTML (supporting modern theme selectors such as `<img class="small-poster">`, `<section class="panel details">`, `<p class="terms">` alongside legacy `filmaltiimg`/`og:image` fallbacks) so URL-only detail screens and Watch History never get `poster = null`.
6. **Post-Redirect `finalUrl` Referer & Short Stream TTL**:
   - Stored Watch History URLs may point to an older rotated domain that `301/302` redirects to a newer domain (e.g. `037-hdd.com` → `037-hddmovies.com`). Always use `page.finalUrl` (never the pre-redirect input URL) when resolving player ticket URLs and setting `Referer` for `ticketUrl` fetches, and fall back to swapping the host to active `baseUrl` if the old host fails.
   - Give `streamCache` a short TTL (e.g., `4 * 60 * 1000L` ms) so short-lived `hls_token` / `site_auth` entries expire cleanly instead of staying cached indefinitely.
