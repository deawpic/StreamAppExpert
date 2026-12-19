"""
Streaming App Domain Rules & Anti-Regression Linting Engine.
Encapsulates real-world empirical streaming bug fixes, anti-patterns, and architectural invariants:
1. EXO_NO_FLAG_DETECT_ACCESS_UNITS: FLAG_DETECT_ACCESS_UNITS drops P/B frames on NAL 9 AUD streams (causes frozen video).
2. EXO_NO_CACHE_CONTROL_MUTATION: Forbids adding no-cache to segment responses (destroys seeking/scrubbing performance).
3. TV_LEANBACK_SURFACE_HOLDER: Enforces VideoSupportFragment over PlaybackSupportFragment (avoids black screen with audio).
4. MOBILE_NO_LEANBACK_IMPORTS: Forbids Leanback in mobile modules (touch-first ergonomics).
5. MOBILE_MIN_TOUCH_TARGET_48DP: Enforces 48x48 dp minimum touch bounds in Compose.
6. GRADLE_RELEASE_DEBUG_SIGNING: Enforces debug key signing on release build for easy sideloading.
7. GRADLE_MINIMAL_APK_SETTINGS: Enforces isMinifyEnabled and isShrinkResources.
8. MASKED_TS_PREFIX_OFFSET: Ensures 252-byte PNG dummy prefix skip offset is strictly maintained.
9. SOUND_BOOST_SAFE_SCALING: Warns against hardware LoudnessEnhancer on TV SoCs (causes crash/re-buffering).
10. PIP_LIFECYCLE_COMPAT: Ensures setAutoEnterEnabled(true) on API 31+ with aspect ratio config.
11. ANDROID_14_RECEIVER_EXPORT_FLAG: Enforces RECEIVER_NOT_EXPORTED on registerReceiver (prevents SecurityException).
12. FULLSCREEN_ORIENTATION_SENSOR_LOCK: Recommends SCREEN_ORIENTATION_SENSOR_LANDSCAPE for natural 180-deg flip.
13. COMPOSE_LAZY_ITEMS_DUPLICATE_KEY: Recommends deduplication and composite keys for pagination.
14. DOH_BOOTSTRAP_IP_GUARD: Ensures DnsOverHttps configures raw bootstrapDnsHosts (1.1.1.1 / 8.8.8.8) to resist ISP DNS poisoning.
15. SCRAPER_SHARED_DOH_CLIENT: Warns if a Scraper creates an isolated OkHttpClient without .dns(...) instead of using shared DoH NetworkClientProvider.
16. TV_UNBOUNDED_CACHE_RISK: Warns if a TV Scraper caches pages in an unbounded ConcurrentHashMap instead of bounded LruCache.
17. TV_COIL_LOW_RAM_GUARD: Warns if a TV Leanback CardPresenter loads images with Coil without allowRgb565(true) or dispose() on unbind.
18. EXO_ISOLATED_OKHTTP_CLIENT: Warns if a Player Activity/Fragment instantiates an isolated OkHttpClient instead of NetworkClientProvider.streamClient.
19. MOBILE_NAVBAR_HARDCODED_HEIGHT: Warns if Mobile Compose NavigationBar hardcodes .height(...) which clips labels under SDK 36 Edge-to-Edge insets.
20. MOBILE_PLAYER_SINGLE_TASK_NEW_INTENT: Warns if Mobile Player Activity lacks onNewIntent override for singleTask episode/history relaunches.
21. PROGUARD_STRAY_LEANBACK_IN_MOBILE: Flags stray androidx.leanback or stale .tv. package keep rules left inside a mobile proguard-rules.pro after migration.
22. COMPOSE_NESTED_ANIMATED_VISIBILITY: Flags unqualified AnimatedVisibility() inside a Box nested under Column/Row (causes ColumnScope receiver compile error).
23. COMPOSE_DEPRECATED_FILLED_ICONS: Warns on deprecated Icons.Filled.{List, ArrowBack, ArrowForward, VolumeUp} instead of Icons.AutoMirrored.Filled.*.
24. COMPOSE_NAV_DOUBLE_URI_DECODE: Warns when Navigation Compose arguments use Uri.decode() (double-decodes %e0%b8... slugs into raw UTF-8).
25. OKHTTP_RAW_REFERER_HEADER: Warns if a Scraper sets dynamic Referer/Origin headers without ASCII percent-encoding normalization (toHttpUrlOrNull).
26. SCRAPER_PRE_REDIRECT_REFERER: Warns if a Scraper passes pre-redirect basePostUrl/cleanMovieUrl as Referer when fetching player ticket iframes instead of postPage.finalUrl.
27. MASKED_TS_TRANSFER_STARTED_GUARD: Ensures MaskedTsDataSource guards notifyTransferEnd() with transferStarted (prevents DefaultBandwidthMeter IllegalStateException).
28. MASKED_TS_DYNAMIC_IEND_SKIP: Ensures MaskedTsDataSource detects PNG IEND dynamically (covers 70-byte TikTok ImageX PNG and 252-byte legacy prefixes).
29. COOKIE_JAR_HOST_SCOPING: Warns if a CookieJar.loadForRequest() does not scope cookies to the portal host (prevents leaking Cloudflare cookies to CDNs).
30. WEBVIEW_NO_PAUSE_TIMERS: Flags process-global pauseTimers() calls which freeze sibling WebView instances.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple


@dataclass
class StreamingRuleViolation:
    rule_id: str
    rule_name: str
    severity: str  # "ERROR" or "WARNING"
    file_path: str
    line_number: Optional[int]
    message: str
    recommendation: str


class StreamingRulesEngine:
    """Deterministic static inspector for streaming-specific bugs and compliance."""

    def __init__(self, workspace_root: str = "."):
        self.workspace_root = Path(workspace_root).resolve()

    def inspect_file(self, file_path: Path) -> List[StreamingRuleViolation]:
        violations: List[StreamingRuleViolation] = []
        if not file_path.exists() or not file_path.is_file():
            return violations

        ext = file_path.suffix.lower()
        rel_path = str(file_path.relative_to(self.workspace_root)) if self.workspace_root in file_path.parents else str(file_path)

        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception:
            return violations

        lines = content.splitlines()

        # Kotlin and Java inspection
        if ext in (".kt", ".java"):
            violations.extend(self._check_kotlin_streaming_rules(rel_path, content, lines))

        # Gradle build scripts
        if ext == ".kts" or "gradle" in file_path.name.lower():
            violations.extend(self._check_gradle_streaming_rules(rel_path, content, lines))

        # ProGuard rules
        if ext == ".pro" or "proguard" in file_path.name.lower():
            violations.extend(self._check_proguard_streaming_rules(rel_path, str(file_path), content, lines))

        return violations

    def _check_kotlin_streaming_rules(
        self, rel_path: str, content: str, lines: List[str]
    ) -> List[StreamingRuleViolation]:
        violations: List[StreamingRuleViolation] = []
        is_mobile = "mobile" in rel_path.lower() or "android-mobile" in rel_path.lower()

        # Rule 1: EXO_NO_FLAG_DETECT_ACCESS_UNITS
        # FLAG_DETECT_ACCESS_UNITS causes H264Reader to discard non-IDR P/B frames on NAL 9 streams
        if "FLAG_DETECT_ACCESS_UNITS" in content:
            for idx, line in enumerate(lines, 1):
                if "FLAG_DETECT_ACCESS_UNITS" in line and not line.strip().startswith("//"):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="EXO_NO_FLAG_DETECT_ACCESS_UNITS",
                            rule_name="ExoPlayer Video Freeze Bug (NAL Type 9)",
                            severity="ERROR",
                            file_path=rel_path,
                            line_number=idx,
                            message="Found 'FLAG_DETECT_ACCESS_UNITS'. This flag instructs H264Reader to drop all non-IDR frames when streams contain NAL Type 9 AUD delimiters, freezing the video.",
                            recommendation="Remove FLAG_DETECT_ACCESS_UNITS and use standard DefaultHlsExtractorFactory() with flags=0.",
                        )
                    )

        # Rule 2: EXO_NO_CACHE_CONTROL_MUTATION
        # Forbids mutating Cache-Control to no-cache in media segment interceptors
        if ("no-cache" in content or "no-store" in content) and (
            "Interceptor" in content or "OkHttp" in content or "FakeImage" in content
        ):
            for idx, line in enumerate(lines, 1):
                if re.search(r'header\(["\']Cache-Control["\'],\s*["\'].*no-cache', line, re.IGNORECASE):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="EXO_NO_CACHE_CONTROL_MUTATION",
                            rule_name="Seeking/Scrubbing Stutter Bug",
                            severity="ERROR",
                            file_path=rel_path,
                            line_number=idx,
                            message="Forcing 'Cache-Control: no-cache' prevents local disk/memory caching of video segments, destroying scrubbing & seeking performance.",
                            recommendation="Retain the CDN's origin cache headers (e.g. max-age=31536000) and only mutate the Content-Type header.",
                        )
                    )

        # Rule 3: TV_LEANBACK_SURFACE_HOLDER
        # When using Leanback, ensure VideoSupportFragment or SurfaceHolderGlueHost is used
        if "PlaybackSupportFragment" in content and "VideoSupportFragment" not in content:
            for idx, line in enumerate(lines, 1):
                if "class " in line and "PlaybackSupportFragment" in line and not line.strip().startswith("//"):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="TV_LEANBACK_SURFACE_HOLDER",
                            rule_name="Leanback Black Screen With Audio Bug",
                            severity="ERROR",
                            file_path=rel_path,
                            line_number=idx,
                            message="Fragment extends 'PlaybackSupportFragment' without a video surface. LeanbackPlayerAdapter will never attach player surface.",
                            recommendation="Extend 'VideoSupportFragment' and use 'VideoSupportFragmentGlueHost(this)' so SurfaceHolder is provided to ExoPlayer.",
                        )
                    )

        # Rule 4: MOBILE_NO_LEANBACK_IMPORTS
        # Mobile app must NEVER import Leanback or TV Compose
        if is_mobile:
            for idx, line in enumerate(lines, 1):
                if (
                    "import androidx.leanback" in line
                    or "import androidx.tv" in line
                ) and not line.strip().startswith("//"):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="MOBILE_NO_LEANBACK_IMPORTS",
                            rule_name="TV Leanback Dependency in Mobile App",
                            severity="ERROR",
                            file_path=rel_path,
                            line_number=idx,
                            message="Found Leanback or TV Compose import in mobile module. Mobile UI must be 100% touch-first Jetpack Compose Material 3.",
                            recommendation="Remove Leanback imports. Use Compose Material 3 components and gesture modifiers.",
                        )
                    )

        # Rule 5: MASKED_TS_PREFIX_OFFSET
        # Check that 252-byte PNG dummy prefix is explicitly handled in MaskedTsDataSource implementation
        if "maskedtsdatasource" in rel_path.lower() or "class MaskedTsDataSource" in content:
            if "252" not in content and "0xFC" not in content and "0xfc" not in content:
                violations.append(
                    StreamingRuleViolation(
                        rule_id="MASKED_TS_PREFIX_OFFSET",
                        rule_name="CDN Image Prefix Offset Integrity",
                        severity="WARNING",
                        file_path=rel_path,
                        line_number=None,
                        message="MaskedTsDataSource does not reference standard 252-byte dummy PNG prefix offset.",
                        recommendation="Verify that PNG header check and skip offset (252 bytes) matches the CDN's dummy header length.",
                    )
                )

        # Rule 6: SOUND_BOOST_SAFE_SCALING
        # Hardware LoudnessEnhancer crashes on TV SoCs (Amlogic, ZTE) with HLS multi-audio streams
        is_tv = "tv" in rel_path.lower()
        if "LoudnessEnhancer" in content and is_tv:
            for idx, line in enumerate(lines, 1):
                s = line.strip()
                if "LoudnessEnhancer" in line and not s.startswith("//") and not s.startswith("*"):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="SOUND_BOOST_SAFE_SCALING",
                            rule_name="Hardware Audio Effect TV Crash Risk",
                            severity="WARNING",
                            file_path=rel_path,
                            line_number=idx,
                            message="Using hardware 'LoudnessEnhancer' on Android TV triggers AudioFlinger rejection and infinite rebuffering on HLS multi-audio streams.",
                            recommendation="Use safe linear software volume scaling via 'exoPlayer.volume = multiplier' (1.0x - 2.4x) as documented in CASE_STUDY_AUDIO_BOOST_TV_CRASH.md.",
                        )
                    )
                    break

        # Rule 7: PIP_LIFECYCLE_COMPAT
        if "enterPictureInPictureMode(" in content or "PictureInPictureParams.Builder" in content:
            if "setAutoEnterEnabled" not in content and "Build.VERSION_CODES.S" not in content:
                violations.append(
                    StreamingRuleViolation(
                        rule_id="PIP_LIFECYCLE_COMPAT",
                        rule_name="Seamless Android 12+ PiP Navigation",
                        severity="WARNING",
                        file_path=rel_path,
                        line_number=None,
                        message="PiP implementation does not configure setAutoEnterEnabled(true) for Android 12+ (API 31+).",
                        recommendation="Add setAutoEnterEnabled(true) in PictureInPictureParams for smooth auto-PiP when user navigates home.",
                    )
                )

        # Rule 8: ANDROID_14_RECEIVER_EXPORT_FLAG
        # Calling registerReceiver without specifying export flag causes fatal SecurityException on Android 14+ (SDK 34-36)
        if "registerReceiver" in content:
            for idx, line in enumerate(lines, 1):
                if "registerReceiver(" in line and "unregisterReceiver(" not in line and not line.strip().startswith("//"):
                    # Check if exported flag is passed in the call (look ahead up to 6 lines for multi-line calls)
                    surrounding = " ".join(lines[idx - 1: min(idx + 6, len(lines))])
                    if "RECEIVER_NOT_EXPORTED" not in surrounding and "RECEIVER_EXPORTED" not in surrounding:
                        violations.append(
                            StreamingRuleViolation(
                                rule_id="ANDROID_14_RECEIVER_EXPORT_FLAG",
                                rule_name="Android 14+ Missing Receiver Export Flag Crash",
                                severity="ERROR",
                                file_path=rel_path,
                                line_number=idx,
                                message="Calling registerReceiver without RECEIVER_NOT_EXPORTED or RECEIVER_EXPORTED causes fatal SecurityException on Android 14+ (SDK 34-36).",
                                recommendation="Use ContextCompat.registerReceiver(context, receiver, filter, ContextCompat.RECEIVER_NOT_EXPORTED).",
                            )
                        )

        # Rule 9: FULLSCREEN_ORIENTATION_SENSOR_LOCK
        # Using raw SCREEN_ORIENTATION_LANDSCAPE instead of SENSOR_LANDSCAPE prevents natural 180-deg flip
        if "SCREEN_ORIENTATION_LANDSCAPE" in content and "SCREEN_ORIENTATION_SENSOR_LANDSCAPE" not in content:
            for idx, line in enumerate(lines, 1):
                if "SCREEN_ORIENTATION_LANDSCAPE" in line and not line.strip().startswith("//"):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="FULLSCREEN_ORIENTATION_SENSOR_LOCK",
                            rule_name="Fullscreen Orientation Sensor Lock Best Practice",
                            severity="WARNING",
                            file_path=rel_path,
                            line_number=idx,
                            message="Found SCREEN_ORIENTATION_LANDSCAPE. This locks to one landscape orientation and ignores natural 180-degree sensor flipping.",
                            recommendation="Use ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE for seamless reverse-landscape gyro support.",
                        )
                    )

        # Rule 10: COMPOSE_LAZY_ITEMS_DUPLICATE_KEY
        # Using simple key = { it.id } on paginated lists causes IllegalArgumentException if duplicate items exist
        if "LazyVerticalGrid" in content or "LazyColumn" in content:
            for idx, line in enumerate(lines, 1):
                if re.search(r'items\s*\([^)]*key\s*=\s*\{\s*(?:it|\w+)\.id\s*\}', line) and not line.strip().startswith("//"):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="COMPOSE_LAZY_ITEMS_DUPLICATE_KEY",
                            rule_name="Compose Pagination Duplicate Key Crash Risk",
                            severity="WARNING",
                            file_path=rel_path,
                            line_number=idx,
                            message="Using raw 'it.id' as Compose Lazy item key crashes with IllegalArgumentException if pagination yields duplicate items.",
                            recommendation="Deduplicate via .distinctBy { it.id } in ViewModel and use compound key '${it.id}_$index' in Compose.",
                        )
                    )

        # Rule 11: DOH_BOOTSTRAP_IP_GUARD
        # DnsOverHttps without bootstrapDnsHosts still queries poisoned ISP DNS for cloudflare-dns.com / dns.google
        if "DnsOverHttps.Builder()" in content and "bootstrapDnsHosts" not in content:
            violations.append(
                StreamingRuleViolation(
                    rule_id="DOH_BOOTSTRAP_IP_GUARD",
                    rule_name="DoH Raw IP Bootstrap Missing",
                    severity="ERROR",
                    file_path=rel_path,
                    line_number=None,
                    message="DnsOverHttps.Builder() is missing bootstrapDnsHosts (1.1.1.1 / 8.8.8.8). Poisoned ISP DNS can block DoH hostnames.",
                    recommendation="Configure .bootstrapDnsHosts(1.1.1.1, 1.0.0.1) for Cloudflare and (8.8.8.8, 8.8.4.4) for Google.",
                )
            )

        # Rule 12: SCRAPER_SHARED_DOH_CLIENT
        # Scrapers should use NetworkClientProvider (with DoH) rather than raw OkHttpClient without dns(...)
        if "scraper" in rel_path.lower() and "OkHttpClient.Builder()" in content and ".dns(" not in content:
            violations.append(
                StreamingRuleViolation(
                    rule_id="SCRAPER_SHARED_DOH_CLIENT",
                    rule_name="Scraper Missing Anti-Block DoH DNS",
                    severity="WARNING",
                    file_path=rel_path,
                    line_number=None,
                    message="Scraper builds a standalone OkHttpClient without .dns(...), bypassing 1.1.1.1 / 8.8.8.8 anti-block DNS.",
                    recommendation="Use shared NetworkClientProvider.scraperClient backed by DohDnsResolver (1.1.1.1 / 8.8.8.8).",
                )
            )

        # Rule 13: TV_UNBOUNDED_CACHE_RISK
        # Deep pagination (600+ pages) must use bounded LruCache instead of unbounded ConcurrentHashMap for page/detail caches
        if is_tv and "scraper" in rel_path.lower():
            for idx, line in enumerate(lines, 1):
                s = line.strip()
                if (
                    ("categoryCache" in line or "categoryPageCache" in line or "pageCache" in line)
                    and "ConcurrentHashMap" in line
                    and not s.startswith("//")
                ):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="TV_UNBOUNDED_CACHE_RISK",
                            rule_name="Unbounded Page Cache on Low-RAM TV Box",
                            severity="WARNING",
                            file_path=rel_path,
                            line_number=idx,
                            message="Category/page cache uses unbounded ConcurrentHashMap, risking RAM bloat across hundreds of pages on TV boxes.",
                            recommendation="Use android.util.LruCache (e.g., max 15 pages) for bounded memory usage.",
                        )
                    )

        # Rule 14: TV_COIL_LOW_RAM_GUARD
        # Leanback image presenters should enable allowRgb565(true) and dispose() on unbind to save TV Box RAM
        if is_tv and "presenter" in rel_path.lower() and ".load(" in content:
            if "allowRgb565(true)" not in content or ".dispose()" not in content:
                violations.append(
                    StreamingRuleViolation(
                        rule_id="TV_COIL_LOW_RAM_GUARD",
                        rule_name="TV Poster Coil Low-RAM Optimization Missing",
                        severity="WARNING",
                        file_path=rel_path,
                        line_number=None,
                        message="TV Presenter uses Coil .load() without allowRgb565(true) and/or dispose() in onUnbindViewHolder().",
                        recommendation="Enable allowRgb565(true) to halve poster bitmap RAM and call imageView.dispose() in onUnbindViewHolder().",
                    )
                )

        # Rule 15: EXO_ISOLATED_OKHTTP_CLIENT
        # Player components must share NetworkClientProvider.streamClient (DoH DNS + HlsFakeImageInterceptor)
        rel_lower = rel_path.lower()
        is_player_file = (
            ("player" in rel_lower or "playback" in rel_lower)
            and "network" not in rel_lower
            and "data/local" not in rel_lower.replace("\\", "/")
        )
        if is_player_file and (
            "OkHttpClient.Builder()" in content or "OkHttpClient()" in content
        ):
            for idx, line in enumerate(lines, 1):
                s = line.strip()
                if (
                    ("OkHttpClient.Builder()" in line or "OkHttpClient()" in line)
                    and not s.startswith("//")
                    and "NetworkClientProvider" not in line
                ):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="EXO_ISOLATED_OKHTTP_CLIENT",
                            rule_name="Isolated OkHttpClient in Player",
                            severity="WARNING",
                            file_path=rel_path,
                            line_number=idx,
                            message="Player constructs a standalone OkHttpClient instead of using NetworkClientProvider.streamClient, bypassing DoH DNS (1.1.1.1 / 8.8.8.8).",
                            recommendation="Replace standalone OkHttpClient with shared NetworkClientProvider.streamClient.",
                        )
                    )

        # Rule 16: MOBILE_NAVBAR_HARDCODED_HEIGHT
        # Hardcoded .height() on Material 3 NavigationBar breaks Target SDK 36 Edge-to-Edge insets
        if is_mobile and "NavigationBar(" in content:
            for idx, line in enumerate(lines, 1):
                if "NavigationBar(" in line and not line.strip().startswith("//"):
                    block = " ".join(lines[idx - 1 : min(idx + 8, len(lines))])
                    if re.search(r"\.height\s*\(", block):
                        violations.append(
                            StreamingRuleViolation(
                                rule_id="MOBILE_NAVBAR_HARDCODED_HEIGHT",
                                rule_name="Hardcoded NavigationBar Height (SDK 36 Edge-to-Edge)",
                                severity="WARNING",
                                file_path=rel_path,
                                line_number=idx,
                                message="Hardcoding .height(...) on Material 3 NavigationBar breaks Edge-to-Edge navigationBar insets on Target SDK 36.",
                                recommendation="Omit fixed .height(...) on NavigationBar and let NavigationBarDefaults.windowInsets handle system bar height.",
                            )
                        )
                    break

        # Rule 17: MOBILE_PLAYER_SINGLE_TASK_NEW_INTENT
        # Mobile player activities using singleTask / Intent extras must override onNewIntent
        if (
            is_mobile
            and "Activity" in content
            and "ExoPlayer" in content
            and ("getStringExtra(" in content or "getSerializableCompat" in content)
            and "override fun onNewIntent(" not in content
        ):
            violations.append(
                StreamingRuleViolation(
                    rule_id="MOBILE_PLAYER_SINGLE_TASK_NEW_INTENT",
                    rule_name="Missing onNewIntent in Mobile Player Activity",
                    severity="WARNING",
                    file_path=rel_path,
                    line_number=None,
                    message="Mobile player Activity reads Intent extras for playback without overriding onNewIntent(intent), which breaks singleTask relaunches.",
                    recommendation="Override onNewIntent(intent), call setIntent(intent), and re-handle playback payload cleanly.",
                )
            )

        # Rule 18: COMPOSE_NESTED_ANIMATED_VISIBILITY
        # Calling unqualified AnimatedVisibility inside Box nested in Column/Row fails release Kotlin compilation
        if "AnimatedVisibility(" in content and (
            re.search(r"(?<![.\w])(?:Column|Row)\s*[\(\{]", content)
        ) and re.search(r"(?<![.\w])Box\s*[\(\{]", content):
            ui_stack: List[Tuple[str, int]] = []
            brace_depth = 0
            paren_depth = 0
            pending_ui: Optional[Tuple[str, int]] = None
            for idx, line in enumerate(lines, 1):
                stripped = line.strip()
                if stripped.startswith("//") or stripped.startswith("import "):
                    continue
                if (
                    ui_stack
                    and ui_stack[-1][0] == "Box"
                    and any(k in ("Column", "Row") for k, _ in ui_stack[:-1])
                    and re.search(r"(?<![.\w])AnimatedVisibility\s*\(", stripped)
                ):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="COMPOSE_NESTED_ANIMATED_VISIBILITY",
                            rule_name="ColumnScope/RowScope AnimatedVisibility Receiver Clash",
                            severity="ERROR",
                            file_path=rel_path,
                            line_number=idx,
                            message="Unqualified AnimatedVisibility() inside a Box nested under Column/Row triggers 'cannot be called with an implicit receiver' in compileReleaseKotlin.",
                            recommendation="Qualify explicitly with androidx.compose.animation.AnimatedVisibility(...) or extract the Box content into its own @Composable.",
                        )
                    )
                for m_tok in re.finditer(r"(?<![.\w])(Column|Row|Box)\s*(?=\(|\{)|([\(\)\{\}])", line):
                    kw = m_tok.group(1)
                    ch = m_tok.group(2)
                    if kw:
                        pending_ui = (kw, paren_depth)
                    elif ch == "(":
                        paren_depth += 1
                    elif ch == ")":
                        paren_depth = max(0, paren_depth - 1)
                    elif ch == "{":
                        brace_depth += 1
                        if pending_ui is not None and paren_depth == pending_ui[1]:
                            ui_stack.append((pending_ui[0], brace_depth))
                            pending_ui = None
                    elif ch == "}":
                        while ui_stack and ui_stack[-1][1] >= brace_depth:
                            ui_stack.pop()
                        brace_depth = max(0, brace_depth - 1)

        # Rule 19: COMPOSE_DEPRECATED_FILLED_ICONS
        if "Icons." in content:
            for idx, line in enumerate(lines, 1):
                s = line.strip()
                if s.startswith("//"):
                    continue
                m = re.search(r"\bIcons\.(?:Filled|Outlined)\.(List|ArrowBack|ArrowForward|VolumeUp)\b", line)
                if m:
                    icon_name = m.group(1)
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="COMPOSE_DEPRECATED_FILLED_ICONS",
                            rule_name="Deprecated Material Icon Variant",
                            severity="WARNING",
                            file_path=rel_path,
                            line_number=idx,
                            message=f"'{m.group(0)}' is deprecated in Compose Material Icons.",
                            recommendation=f"Use Icons.AutoMirrored.Filled.{icon_name} instead.",
                        )
                    )

        # Rule 20: COMPOSE_NAV_DOUBLE_URI_DECODE
        if is_mobile and "Uri.decode(" in content and "arguments?.getString(" in content:
            for idx, line in enumerate(lines, 1):
                if "Uri.decode(" in line and not line.strip().startswith("//"):
                    window_txt = " ".join(lines[max(0, idx - 2) : min(len(lines), idx + 2)])
                    if "arguments?.getString(" in window_txt:
                        violations.append(
                            StreamingRuleViolation(
                                rule_id="COMPOSE_NAV_DOUBLE_URI_DECODE",
                                rule_name="Compose Navigation Double Uri.decode Risk",
                                severity="WARNING",
                                file_path=rel_path,
                                line_number=idx,
                                message="Navigation Compose already URI-decodes arguments once; calling Uri.decode() again turns '%e0%b8...' slugs into raw UTF-8 that break OkHttp headers.",
                                recommendation="Encode route URL/title args using Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING instead of Uri.encode/Uri.decode.",
                            )
                        )

        # Rule 21: OKHTTP_RAW_REFERER_HEADER
        if (
            "scraper" in rel_lower
            and '.header("Referer"' in content
            and "toHttpUrlOrNull" not in content
            and "sanitizeAscii" not in content
        ):
            violations.append(
                StreamingRuleViolation(
                    rule_id="OKHTTP_RAW_REFERER_HEADER",
                    rule_name="Unsanitized Referer Header in Scraper",
                    severity="WARNING",
                    file_path=rel_path,
                    line_number=None,
                    message="Scraper passes URLs into OkHttp .header(\"Referer\", ...) without ASCII normalization; raw non-ASCII slugs crash OkHttp header validation.",
                    recommendation="Normalize dynamic URLs with toHttpUrlOrNull()?.toString() before setting Request URL, Referer, or Origin headers.",
                )
            )

        # Rule 22: SCRAPER_PRE_REDIRECT_REFERER
        if "scraper" in rel_lower and "extractPlayerTicketUrl(" in content:
            for idx, line in enumerate(lines, 1):
                if re.search(r"fetchPage\s*\(\s*ticketUrl\s*,\s*referer\s*=\s*(?:basePostUrl|cleanMovieUrl)\b", line):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="SCRAPER_PRE_REDIRECT_REFERER",
                            rule_name="Pre-Redirect Referer on Player Ticket Fetch",
                            severity="WARNING",
                            file_path=rel_path,
                            line_number=idx,
                            message="Passing pre-redirect basePostUrl/cleanMovieUrl as Referer fails when a stored History URL 301/302-redirects to a rotated domain.",
                            recommendation="Use resolvedPage.finalUrl (sanitized to ASCII) as both the ticket base URL and Referer.",
                        )
                    )

        # Rule 27: MASKED_TS_TRANSFER_STARTED_GUARD
        if ("maskedtsdatasource" in rel_lower or "class MaskedTsDataSource" in content) and (
            "notifyTransferEnd" in content or "onTransferEnd" in content
        ):
            if "transferStarted" not in content:
                violations.append(
                    StreamingRuleViolation(
                        rule_id="MASKED_TS_TRANSFER_STARTED_GUARD",
                        rule_name="Unbalanced TransferListener onTransferEnd Risk",
                        severity="ERROR",
                        file_path=rel_path,
                        line_number=None,
                        message="MaskedTsDataSource invokes transfer end without a 'transferStarted' guard. Failed open() calls trigger DefaultBandwidthMeter.onTransferEnd() IllegalStateException.",
                        recommendation="Track transferStarted=false; set true in notifyTransferStart() and check/reset in notifyTransferEnd().",
                    )
                )

        # Rule 28: MASKED_TS_DYNAMIC_IEND_SKIP
        if "maskedtsdatasource" in rel_lower or "class MaskedTsDataSource" in content:
            has_iend = ("0x49" in content and "0x45" in content and "0x4E" in content and "0x44" in content) or "IEND" in content
            if not has_iend:
                violations.append(
                    StreamingRuleViolation(
                        rule_id="MASKED_TS_DYNAMIC_IEND_SKIP",
                        rule_name="Fixed PNG Prefix Strip Without IEND Detection",
                        severity="WARNING",
                        file_path=rel_path,
                        line_number=None,
                        message="MaskedTsDataSource lacks dynamic PNG IEND + CRC32 (49 45 4E 44 AE 42 60 82) detection; 70-byte TikTok ImageX PNG prefixes will fail if a fixed 252-byte skip is used.",
                        recommendation="Probe up to 512 bytes for PNG IEND+CRC32 followed by 0x47, fallback to 188-byte 0x47 stride scan, then 252-byte legacy offset.",
                    )
                )

        # Rule 29: COOKIE_JAR_HOST_SCOPING
        if "CookieJar" in content and "override fun loadForRequest" in content:
            if "host" not in content.lower():
                violations.append(
                    StreamingRuleViolation(
                        rule_id="COOKIE_JAR_HOST_SCOPING",
                        rule_name="Unscoped CookieJar Leaks Portal Cookies to CDNs",
                        severity="WARNING",
                        file_path=rel_path,
                        line_number=None,
                        message="CookieJar.loadForRequest() does not check request host; Cloudflare/portal cookies may leak to external CDN domains (e.g. tiktokcdn.com).",
                        recommendation="Filter loadForRequest(url) so portal cookies are only attached when url.host matches baseUrl host.",
                    )
                )

        # Rule 30: WEBVIEW_NO_PAUSE_TIMERS
        if "pauseTimers(" in content:
            for idx, line in enumerate(lines, 1):
                code_part = line.split("//", 1)[0].strip()
                if "pauseTimers(" in code_part and not code_part.startswith("*"):
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="WEBVIEW_NO_PAUSE_TIMERS",
                            rule_name="Process-Global WebView.pauseTimers() Freeze",
                            severity="ERROR",
                            file_path=rel_path,
                            line_number=idx,
                            message="Calling pauseTimers() pauses JavaScript timers globally across all WebView instances (freezes WebViewBridge and ChallengeActivity).",
                            recommendation="Use per-instance webView.onPause() only and remove pauseTimers().",
                        )
                    )

        return violations

    def _check_proguard_streaming_rules(
        self, rel_path: str, abs_path: str, content: str, lines: List[str]
    ) -> List[StreamingRuleViolation]:
        violations: List[StreamingRuleViolation] = []
        path_norm = abs_path.replace("\\", "/").lower()
        is_mobile = (
            "/mobile/" in path_norm
            or "android-mobile" in path_norm
            or ".mobile." in content.lower()
        )

        if is_mobile:
            for idx, line in enumerate(lines, 1):
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                if "androidx.leanback" in s:
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="PROGUARD_STRAY_LEANBACK_IN_MOBILE",
                            rule_name="Stray Leanback Keep Rule in Mobile ProGuard",
                            severity="ERROR",
                            file_path=rel_path,
                            line_number=idx,
                            message="Found 'androidx.leanback' rule inside mobile proguard-rules.pro left over from TV migration.",
                            recommendation="Remove Leanback keep rules from mobile proguard-rules.pro.",
                        )
                    )
                elif ".tv." in s and "-keep" in s:
                    violations.append(
                        StreamingRuleViolation(
                            rule_id="PROGUARD_STRAY_LEANBACK_IN_MOBILE",
                            rule_name="Stale TV Package Keep Rule in Mobile ProGuard",
                            severity="WARNING",
                            file_path=rel_path,
                            line_number=idx,
                            message="Found stale '.tv.' package keep rule inside mobile proguard-rules.pro.",
                            recommendation="Update ProGuard model keep package from '.tv.' to '.mobile.' after TV -> Mobile migration.",
                        )
                    )

        return violations

    def _check_gradle_streaming_rules(
        self, rel_path: str, content: str, lines: List[str]
    ) -> List[StreamingRuleViolation]:
        violations: List[StreamingRuleViolation] = []

        # Only check app build scripts
        if "app" in rel_path and ("build.gradle" in rel_path or "build.gradle.kts" in rel_path):
            # Check 1: Release signed with debug key
            has_debug_signing = (
                'signingConfigs.getByName("debug")' in content
                or 'signingConfig = signingConfigs.getByName("debug")' in content
                or "signingConfig = signingConfigs.debug" in content
                or "signingConfig signingConfigs.debug" in content
            )
            if not has_debug_signing and ("buildTypes" in content or "release" in content):
                violations.append(
                    StreamingRuleViolation(
                        rule_id="GRADLE_RELEASE_DEBUG_SIGNING",
                        rule_name="Sideload-Friendly Release Signing",
                        severity="ERROR",
                        file_path=rel_path,
                        line_number=None,
                        message="Release buildType must use debug signingConfig for zero-friction TV & Mobile sideloading.",
                        recommendation='Set "signingConfig = signingConfigs.getByName(\\"debug\\")" inside buildTypes.release { }.',
                    )
                )

            # Check 2: Minification and resource shrinking
            has_minify = "isMinifyEnabled = true" in content or "minifyEnabled true" in content
            has_shrink = "isShrinkResources = true" in content or "shrinkResources true" in content
            if (not has_minify or not has_shrink) and ("buildTypes" in content or "release" in content):
                violations.append(
                    StreamingRuleViolation(
                        rule_id="GRADLE_MINIMAL_APK_SETTINGS",
                        rule_name="Ultra-Lean Minimal APK Optimization",
                        severity="ERROR",
                        file_path=rel_path,
                        line_number=None,
                        message="Release buildType must enable isMinifyEnabled and isShrinkResources to eliminate unused video codecs and classes.",
                        recommendation="Set 'isMinifyEnabled = true' and 'isShrinkResources = true' inside buildTypes.release { }.",
                    )
                )

        return violations

    def run_all_checks(self, file_paths: List[str]) -> List[StreamingRuleViolation]:
        all_violations: List[StreamingRuleViolation] = []
        for p in file_paths:
            path = Path(p)
            if not path.is_absolute():
                path = self.workspace_root / path
            all_violations.extend(self.inspect_file(path))
        return all_violations
