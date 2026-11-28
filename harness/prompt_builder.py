"""
Prompt on Demand Builder (JIT Context Assembler) for StreamAppExpert.
Constructs minimal, token-optimized, grounded prompts just-in-time for the target agent
with Strict / Opinionated Mode enforcements and Streaming Domain Knowledge.
"""

from __future__ import annotations
import json
from pathlib import Path
from typing import Dict, List, Optional

from harness.schemas import TaskFrame, StrictLevel, StreamingDomain
from harness.git_diff import GitDeltaExtractor


ROLE_SKILL_MAP: Dict[str, str] = {
    "stream_pm_agent": ".agents/skills/software-architecture/SKILL.md",
    "pm_agent": ".agents/skills/software-architecture/SKILL.md",
    "stream_architect_agent": ".agents/skills/software-architecture/SKILL.md",
    "architect_agent": ".agents/skills/software-architecture/SKILL.md",
    "stream_mobile_agent": ".agents/skills/stream-android-mobile/SKILL.md",
    "stream_tv_agent": ".agents/skills/stream-android-tv/SKILL.md",
    "stream_player_agent": ".agents/skills/stream-player-media3/SKILL.md",
    "stream_scraper_agent": ".agents/skills/stream-reverse-engineer/SKILL.md",
    "stream_backend_agent": ".agents/skills/stream-backend-gateway/SKILL.md",
    "stream_reviewer_agent": ".agents/skills/code-review-sensei/SKILL.md",
    "reviewer_agent": ".agents/skills/code-review-sensei/SKILL.md",
    "stream_qa_agent": ".agents/skills/qa-automation/SKILL.md",
    "qa_agent": ".agents/skills/qa-automation/SKILL.md",
    "compose_agent": ".agents/skills/android-jetpack-compose-expert/SKILL.md",
    "coroutines_agent": ".agents/skills/kotlin-coroutines-expert/SKILL.md",
    "apk_reverse_agent": ".agents/skills/apk-reverse/SKILL.md",
    "protocol_agent": ".agents/skills/protocol-reverse-engineering/SKILL.md",
    "mobile_design_agent": ".agents/skills/mobile-design/SKILL.md",
    "fastapi_agent": ".agents/skills/python-fastapi-development/SKILL.md",
    "redis_agent": ".agents/skills/redis/SKILL.md",
    "web_scraper_agent": ".agents/skills/web-scraper/SKILL.md",
    "android_dev_agent": ".agents/skills/android-dev/SKILL.md",
    "dns_mirror_agent": ".agents/skills/anti-block-dns-mirror/SKILL.md",
    "stream_migration_agent": ".agents/skills/tv-mobile-migration/SKILL.md",
    "migration_agent": ".agents/skills/tv-mobile-migration/SKILL.md",
}


STRUCTURED_OUTPUT_INSTRUCTIONS = """
### 📋 MANDATORY STRUCTURED OUTPUT FORMAT
You MUST respond with a single valid JSON object adhering to this schema:
```json
{
  "action": "complete | pop_task | push_task | request_review | submit_review | fail",
  "status": "completed | in_progress | changes_requested | approved | failed",
  "summary": "Ultra-concise 1 sentence summary (max 250 characters, zero conversational fluff)",
  "artifacts": [
    "path/to/created_or_modified_file.kt"
  ],
  "subtasks": [
    {
      "task_id": "SUBTASK-xxx",
      "title": "Subtask title",
      "assigned_agent": "stream_mobile_agent | stream_tv_agent | stream_player_agent | stream_scraper_agent | stream_backend_agent | stream_qa_agent",
      "domain": "exoplayer | mobile_touch | tv_leanback | scraper_resolver | backend_gateway | apk_optimization | general",
      "description": "Details",
      "allowed_files": ["path/to/file.kt"]
    }
  ],
  "review_feedback": null,
  "metrics": {
    "tokens_estimated": 500
  }
}
```
* Note: 'subtasks' is only required when action is 'push_task'.
* 'review_feedback' is required when status is 'changes_requested' (max 1000 characters).
"""


class PromptOnDemandBuilder:
    """Assembles fresh, zero-bloat JIT prompts for agents with Strict Mode & Streaming Domain constraints."""

    def __init__(self, workspace_root: str = "."):
        self.workspace_root = Path(workspace_root).resolve()
        self.delta_extractor = GitDeltaExtractor(str(self.workspace_root))

    def load_skill_template(self, agent_role: str) -> str:
        """Loads persona and guidelines from .agents/skills/<role>/SKILL.md."""
        skill_rel_path = ROLE_SKILL_MAP.get(agent_role)
        if skill_rel_path:
            skill_path = self.workspace_root / skill_rel_path
            if skill_path.exists():
                try:
                    with open(skill_path, "r", encoding="utf-8") as f:
                        return f.read().strip()
                except Exception:
                    pass

        return f"You are {agent_role}, a specialized streaming application engineer."

    def build_prompt(
        self,
        task: TaskFrame,
        target_agent: Optional[str] = None,
        extra_instructions: Optional[str] = None,
        include_diff: bool = True,
        strict_level: StrictLevel = StrictLevel.STRICT,
    ) -> str:
        agent = target_agent or task.assigned_agent
        template = self.load_skill_template(agent)

        prompt_parts: List[str] = []

        # 1. System/Skill Header
        prompt_parts.append(f"# ROLE PROFILE: {agent}")
        prompt_parts.append(template)
        prompt_parts.append("\n---\n")

        # 2. Strict Mode Banner & Streaming Invariants
        if strict_level in (StrictLevel.STRICT, StrictLevel.HARDCORE):
            is_design_role = agent in ("stream_pm_agent", "stream_architect_agent", "pm_agent", "architect_agent")
            rule_two = (
                "2. **Design Completeness & Atomic Decomposition**: Write complete, fully specified Markdown design documents "
                "(exempt from the 200-line code cap). When decomposing implementation work, use `push_task` to push atomic subtasks.\n"
                if is_design_role
                else f"2. **Atomic Decomposition**: Keep code changes under {task.max_lines_changed} lines. If task is large, `push_task` smaller subtasks first.\n"
            )
            prompt_parts.append("## 🚨 STRICT / OPINIONATED MODE ACTIVE")
            prompt_parts.append(
                "1. **Hyper-Disciplined Stack Hygiene**: NEVER touch or edit files outside `Allowed Files` below. "
                "The harness runs deterministic boundary checks and will REJECT unauthorized file modifications.\n"
                + rule_two
                + "3. **Mandatory Verification before Pop**: Never claim completion without empirical proof (exit code 0).\n"
                "4. **Zero Fluff & Extreme Brevity**: Do not include conversational pleasantries, greetings, or apologies. "
                "Keep `summary` strictly under 250 characters.\n"
            )

        # 3. Non-Negotiable Streaming Laws
        prompt_parts.append("## 🛡️ NON-NEGOTIABLE STREAMING LAWS")
        prompt_parts.append(
            "- **NO GRADLE DEBUG BUILDS**: Autonomous execution of `./gradlew assembleDebug` is strictly forbidden. The user builds in Android Studio.\n"
            "- **RELEASE SIGNED WITH DEBUG KEY**: Release buildType MUST use `signingConfig = signingConfigs.getByName(\"debug\")` for frictionless sideloading.\n"
            "- **EXOPLAYER VIDEO FREEZE**: NEVER use `FLAG_DETECT_ACCESS_UNITS` on NAL Type 9 streams (causes frozen frame with audio). Use flags=0.\n"
            "- **CACHE-CONTROL PRESERVATION**: NEVER add `no-cache` to media segment responses. Preserve CDN origin cache headers for smooth seeking/scrubbing.\n"
            "- **LEANBACK VIDEO SURFACE**: Never extend raw `PlaybackSupportFragment` without a surface. Use `VideoSupportFragment` + `VideoSupportFragmentGlueHost`.\n"
            "- **MOBILE TOUCH ERGONOMICS**: Mobile UI must be 100% Jetpack Compose Material 3 with 48×48 dp minimum touch targets. Zero Leanback imports in mobile.\n"
            "- **AUDIO BOOST**: Default to Safe Software Volume Scaling via `exoPlayer.volume = multiplier` (1.0x - 2.4x). Avoid hardware `LoudnessEnhancer` on Android TV.\n"
            "- **ANTI-BLOCK DoH DNS & MIRROR**: Share `DohDnsResolver` (`1.1.1.1` / `8.8.8.8` with raw IP bootstrap) across Scraper, Coil, and Media3; support runtime `baseUrl` mirror override + connection test UI.\n"
            "- **TV BOX PAGINATION & LOW-RAM**: Use Single-Page Window + Jump-to-Page (no infinite-scroll accumulation across 100+ pages), bounded `LruCache`, Coil `allowRgb565(true)`, and `dispose()` on unbind.\n"
            "- **TV <-> MOBILE MIGRATION PARITY**: Keep network/scraper/storage/unmasking/SoundBoost 100% shared (`configVersion` Flow, `FavoritesManager.removeFavorite`, `WatchHistoryManager` poster preservation/backfill), verify `getMovieDetail()` independently of TV card extras, never isolate `OkHttpClient` in player, override `onNewIntent` on `singleTask` MobilePlayerActivity, omit hardcoded `.height()` on SDK 36 `NavigationBar`, use Base64 URL-Safe nav args + ASCII `Referer` guard (`toHttpUrlOrNull()`), qualify `androidx.compose.animation.AnimatedVisibility` inside nested `Box`, use `Icons.AutoMirrored.Filled.*`, and strip Leanback rules from Mobile `proguard-rules.pro`.\n"
            "- **ZERO-TEST BY DEFAULT**: Focus 100% on production code. Do NOT write or execute tests unless explicitly ordered.\n"
        )

        # 4. Top of Stack Focus
        prompt_parts.append("## 🎯 CURRENT TASK (Top of Stack)")
        prompt_parts.append(f"- **Task ID**: {task.task_id}")
        if task.parent_id:
            prompt_parts.append(f"- **Parent Task**: {task.parent_id}")
        prompt_parts.append(f"- **Title**: {task.title}")
        prompt_parts.append(f"- **Domain**: {task.domain.value}")
        prompt_parts.append(f"- **Current Status**: {task.status.value}")
        prompt_parts.append(f"- **Retry Attempt**: {task.budget.current_retries} / {task.budget.max_retries}")

        if task.allowed_files:
            prompt_parts.append(f"- **🔒 Allowed Files Boundary**: {', '.join(task.allowed_files)} (STRICT: modifications outside this list are forbidden)")
        else:
            prompt_parts.append("- **Allowed Files Boundary**: Any relevant workspace files")

        prompt_parts.append(f"\n### Task Description:\n{task.description}\n")

        # 5. Artifacts & Git Unified Diff
        if task.artifacts:
            prompt_parts.append("### 📦 Associated Artifacts:")
            for art in task.artifacts:
                prompt_parts.append(f"- `{art}`")

            if include_diff:
                diff_content = self.delta_extractor.get_diff(task.artifacts)
                if diff_content:
                    prompt_parts.append("\n### 🔍 Git Delta (Unified Diff):")
                    prompt_parts.append(f"```diff\n{diff_content}\n```")
                else:
                    prompt_parts.append("\n### 📄 File Snippets:")
                    for art in task.artifacts[:2]:
                        snippet = self.delta_extractor.get_file_content_snippet(art, max_lines=60)
                        prompt_parts.append(f"**{art}:**\n```\n{snippet}\n```")

        # 6. Extra instructions / Feedback
        if extra_instructions:
            prompt_parts.append(f"### ⚠️ Special Instructions / Reviewer Feedback:\n{extra_instructions}\n")

        # 7. Mandatory Structured Output Contract
        prompt_parts.append(STRUCTURED_OUTPUT_INSTRUCTIONS)

        return "\n".join(prompt_parts)
