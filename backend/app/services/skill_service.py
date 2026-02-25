"""Skill management service — install, uninstall, list Agent Skills."""

import logging
import os
import re
import shutil
import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Patterns considered suspicious in skill scripts
_SUSPICIOUS_PATTERNS: list[tuple[str, str]] = [
    (r"\bsubprocess\b", "subprocess module usage"),
    (r"\bos\.system\b", "os.system call"),
    (r"\beval\b\s*\(", "eval() call"),
    (r"\bexec\b\s*\(", "exec() call"),
    (r"\b__import__\b", "dynamic __import__"),
    (r"\brequests\.(get|post|put|delete|patch)\b", "HTTP request via requests library"),
    (r"\bhttpx\.", "HTTP request via httpx"),
    (r"\burllib\.", "HTTP request via urllib"),
    (r"\bsocket\b", "raw socket usage"),
    (r"\bshutil\.rmtree\b", "recursive directory deletion"),
    (r"\bos\.remove\b", "file deletion via os.remove"),
    (r"\bos\.unlink\b", "file deletion via os.unlink"),
    (r"\bopen\s*\(.*(\/etc|\/var|\/tmp|~\/)", "access to sensitive system paths"),
]

# Preset skill names that cannot be uninstalled
_PRESET_SKILLS = {
    "aws-cost-optimization",
    "aws-architecture-review",
    "competitor-analysis",
    "client-weekly-report",
    "solution-document",
    "html-presentation",
}


def _get_skill_directory() -> str:
    """Resolve the skill directory path."""
    settings = get_settings()
    skill_dir = settings.skill_directory
    if not os.path.isabs(skill_dir):
        # Relative paths are resolved from the project root
        skill_dir = os.path.join(os.path.dirname(__file__), "..", "agent", "skills", "installed")
    return os.path.realpath(skill_dir)


def parse_frontmatter(content: str) -> dict:
    """Extract YAML frontmatter from SKILL.md content.

    Returns dict with parsed key-value pairs, or empty dict if invalid.
    """
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if not match:
        return {}

    frontmatter: dict[str, str] = {}
    for line in match.group(1).strip().split("\n"):
        line = line.strip()
        if ":" in line:
            key, _, value = line.partition(":")
            frontmatter[key.strip()] = value.strip()
    return frontmatter


def validate_skill_md(content: str) -> tuple[bool, str, dict]:
    """Validate SKILL.md format compliance.

    Returns (is_valid, error_message, frontmatter_dict).
    """
    if not content or not content.strip():
        return False, "SKILL.md content is empty", {}

    fm = parse_frontmatter(content)
    if not fm:
        return False, "SKILL.md must start with YAML frontmatter (--- delimited block)", {}

    if "name" not in fm:
        return False, "SKILL.md frontmatter must contain 'name' field", {}

    if "description" not in fm:
        return False, "SKILL.md frontmatter must contain 'description' field", {}

    name = fm["name"]
    if not re.match(r"^[a-z0-9][a-z0-9\-]*[a-z0-9]$", name) and len(name) > 2:
        # Allow single/double char names too
        if not re.match(r"^[a-z0-9\-]+$", name):
            return False, f"Skill name '{name}' must be kebab-case (lowercase letters, numbers, hyphens)", {}

    if not fm["description"].strip():
        return False, "Skill description must not be empty", {}

    return True, "", fm


def audit_security(content: str, resources: Optional[dict[str, str]] = None) -> tuple[bool, list[str]]:
    """Perform security audit on skill content and resources.

    Checks for suspicious patterns like network requests, file system
    operations, and code execution in scripts.

    Returns (passed, list_of_issues).
    """
    issues: list[str] = []

    # Audit all content: SKILL.md + resource files
    files_to_check: list[tuple[str, str]] = [("SKILL.md", content)]
    if resources:
        for path, file_content in resources.items():
            files_to_check.append((path, file_content))

    for filename, file_content in files_to_check:
        # Only deep-audit script files and Python files
        is_script = filename.endswith((".py", ".sh", ".bash")) or "scripts/" in filename
        if not is_script:
            continue

        for pattern, description in _SUSPICIOUS_PATTERNS:
            matches = re.findall(pattern, file_content)
            if matches:
                issues.append(f"{filename}: {description} detected")

    return len(issues) == 0, issues


def list_skills() -> list[dict]:
    """List all installed skills with metadata."""
    skill_dir = _get_skill_directory()

    if not os.path.isdir(skill_dir):
        return []

    skills: list[dict] = []
    for entry in sorted(os.listdir(skill_dir)):
        entry_path = os.path.join(skill_dir, entry)
        skill_md_path = os.path.join(entry_path, "SKILL.md")

        if not os.path.isfile(skill_md_path):
            continue

        try:
            with open(skill_md_path, "r", encoding="utf-8") as f:
                content = f.read()

            fm = parse_frontmatter(content)
            name = fm.get("name", entry)
            description = fm.get("description", "No description")
            source = "preset" if entry in _PRESET_SKILLS else "custom"

            skills.append({
                "name": name,
                "description": description,
                "source": source,
                "has_references": os.path.isdir(os.path.join(entry_path, "references")),
                "has_templates": os.path.isdir(os.path.join(entry_path, "templates")),
                "has_scripts": os.path.isdir(os.path.join(entry_path, "scripts")),
            })
        except Exception as e:
            logger.warning(f"Failed to read skill {entry}: {e}")

    return skills


def install_skill(
    skill_md_content: str,
    resources: Optional[dict[str, str]] = None,
) -> tuple[bool, str, Optional[dict]]:
    """Install a custom Agent Skill.

    1. Validate SKILL.md format
    2. Security audit
    3. Write files to Skill_Directory

    Returns (success, error_or_empty, skill_info_or_none).
    """
    # Step 1: Validate SKILL.md
    is_valid, error, fm = validate_skill_md(skill_md_content)
    if not is_valid:
        return False, error, None

    skill_name = fm["name"]

    # Prevent overwriting preset skills
    if skill_name in _PRESET_SKILLS:
        return False, f"Cannot overwrite preset skill '{skill_name}'", None

    # Step 2: Security audit
    passed, issues = audit_security(skill_md_content, resources)
    if not passed:
        issue_text = "; ".join(issues)
        return False, f"Security audit failed: {issue_text}", None

    # Step 3: Write to Skill_Directory
    skill_dir = _get_skill_directory()
    os.makedirs(skill_dir, exist_ok=True)

    target_dir = os.path.join(skill_dir, skill_name)

    # Prevent path traversal in skill name
    real_target = os.path.realpath(target_dir)
    real_skill_dir = os.path.realpath(skill_dir)
    if not real_target.startswith(real_skill_dir + os.sep):
        return False, "Invalid skill name (path traversal detected)", None

    try:
        os.makedirs(target_dir, exist_ok=True)

        # Write SKILL.md
        with open(os.path.join(target_dir, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write(skill_md_content)

        # Write resource files
        if resources:
            for rel_path, file_content in resources.items():
                # Security: prevent path traversal in resource paths
                full_path = os.path.join(target_dir, rel_path)
                real_full = os.path.realpath(full_path)
                if not real_full.startswith(real_target + os.sep):
                    logger.warning(f"Skipping resource with path traversal: {rel_path}")
                    continue

                os.makedirs(os.path.dirname(full_path), exist_ok=True)
                with open(full_path, "w", encoding="utf-8") as f:
                    f.write(file_content)

        skill_info = {
            "name": skill_name,
            "description": fm["description"],
            "source": "custom",
            "has_references": os.path.isdir(os.path.join(target_dir, "references")),
            "has_templates": os.path.isdir(os.path.join(target_dir, "templates")),
            "has_scripts": os.path.isdir(os.path.join(target_dir, "scripts")),
        }
        logger.info(f"Installed skill: {skill_name}")
        return True, "", skill_info

    except Exception as e:
        logger.error(f"Failed to install skill {skill_name}: {e}")
        # Clean up on failure
        if os.path.isdir(target_dir) and skill_name not in _PRESET_SKILLS:
            shutil.rmtree(target_dir, ignore_errors=True)
        return False, f"Installation failed: {str(e)}", None


def uninstall_skill(skill_name: str) -> tuple[bool, str]:
    """Uninstall a custom Agent Skill.

    Returns (success, error_or_empty).
    """
    if skill_name in _PRESET_SKILLS:
        return False, f"Cannot uninstall preset skill '{skill_name}'"

    skill_dir = _get_skill_directory()
    target_dir = os.path.join(skill_dir, skill_name)

    # Path traversal check
    real_target = os.path.realpath(target_dir)
    real_skill_dir = os.path.realpath(skill_dir)
    if not real_target.startswith(real_skill_dir + os.sep):
        return False, "Invalid skill name"

    if not os.path.isdir(target_dir):
        return False, f"Skill '{skill_name}' not found"

    skill_md = os.path.join(target_dir, "SKILL.md")
    if not os.path.isfile(skill_md):
        return False, f"Skill '{skill_name}' has no SKILL.md — not a valid skill"

    try:
        shutil.rmtree(target_dir)
        logger.info(f"Uninstalled skill: {skill_name}")
        return True, ""
    except Exception as e:
        logger.error(f"Failed to uninstall skill {skill_name}: {e}")
        return False, f"Uninstall failed: {str(e)}"


def _parse_github_url(url: str) -> tuple[str, str, str, str]:
    """Parse a GitHub URL into (owner, repo, branch, path).

    Supports formats:
    - https://github.com/owner/repo
    - https://github.com/owner/repo/tree/branch/path/to/skill
    - https://github.com/owner/repo/tree/branch

    Returns (owner, repo, branch, subpath).
    """
    import urllib.parse

    parsed = urllib.parse.urlparse(url.strip().rstrip("/"))
    if parsed.hostname not in ("github.com", "www.github.com"):
        raise ValueError("URL must be a github.com URL")

    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) < 2:
        raise ValueError("URL must include owner and repo (e.g. github.com/owner/repo)")

    owner, repo = parts[0], parts[1]
    # Remove .git suffix if present
    if repo.endswith(".git"):
        repo = repo[:-4]

    branch = "main"
    subpath = ""

    # /owner/repo/tree/branch/optional/path  (also accept blob URLs)
    if len(parts) >= 4 and parts[2] in ("tree", "blob"):
        branch = parts[3]
        if len(parts) > 4:
            subpath = "/".join(parts[4:])

    return owner, repo, branch, subpath


async def install_from_github(url: str) -> tuple[bool, str, dict | None]:
    """Install an Agent Skill from a GitHub repository URL.

    Fetches SKILL.md and resource files from the repo via GitHub API,
    then delegates to install_skill().

    Returns (success, error_or_empty, skill_info_or_none).
    """
    import httpx

    try:
        owner, repo, branch, subpath = _parse_github_url(url)
    except ValueError as e:
        return False, str(e), None

    api_base = f"https://api.github.com/repos/{owner}/{repo}"
    contents_path = f"{api_base}/contents/{subpath}" if subpath else f"{api_base}/contents"
    headers = {"Accept": "application/vnd.github.v3+json", "User-Agent": "zmead-skill-installer"}

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            # List directory contents
            resp = await client.get(contents_path, params={"ref": branch}, headers=headers)
            if resp.status_code == 404:
                return False, f"Repository or path not found: {owner}/{repo}/{subpath}", None
            if resp.status_code == 403:
                return False, "GitHub API rate limit exceeded. Try again later.", None
            resp.raise_for_status()

            items = resp.json()
            if not isinstance(items, list):
                return False, "URL does not point to a directory", None

            # Check SKILL.md exists
            skill_md_item = next((i for i in items if i["name"] == "SKILL.md" and i["type"] == "file"), None)
            if not skill_md_item:
                return False, "No SKILL.md found in the specified path", None

            # Fetch SKILL.md content
            raw_resp = await client.get(skill_md_item["download_url"], headers={"User-Agent": "zmead-skill-installer"})
            raw_resp.raise_for_status()
            skill_md_content = raw_resp.text

            # Fetch resource files (references/, templates/ — skip scripts/ for security)
            resources: dict[str, str] = {}
            resource_dirs = [i for i in items if i["type"] == "dir" and i["name"] in ("references", "templates")]

            for dir_item in resource_dirs:
                dir_resp = await client.get(dir_item["url"], params={"ref": branch}, headers=headers)
                if dir_resp.status_code != 200:
                    continue
                for file_item in dir_resp.json():
                    if file_item["type"] != "file":
                        continue
                    # Only fetch text-like files
                    if file_item.get("size", 0) > 500_000:
                        continue
                    file_resp = await client.get(file_item["download_url"], headers={"User-Agent": "zmead-skill-installer"})
                    if file_resp.status_code == 200:
                        rel_path = f"{dir_item['name']}/{file_item['name']}"
                        resources[rel_path] = file_resp.text

        # Delegate to existing install_skill
        return install_skill(skill_md_content=skill_md_content, resources=resources or None)

    except httpx.HTTPStatusError as e:
        return False, f"GitHub API error: {e.response.status_code}", None
    except httpx.RequestError as e:
        return False, f"Failed to connect to GitHub: {str(e)}", None
    except Exception as e:
        logger.error(f"GitHub install failed: {e}")
        return False, f"GitHub import failed: {str(e)}", None


# ---------------------------------------------------------------------------
# Per-user skill enable/disable (DB-backed)
# ---------------------------------------------------------------------------

async def get_user_enabled_skills(db: AsyncSession, user_id: str) -> list[str]:
    """Return list of skill names that the user has enabled.

    If the user has no rows in skill_configs, ALL installed skills are
    returned (opt-out model: everything enabled by default).
    """
    from app.models.skill_config import SkillConfig

    result = await db.execute(
        select(SkillConfig).where(SkillConfig.user_id == user_id)
    )
    rows = result.scalars().all()

    if not rows:
        # No preferences yet — all skills enabled by default
        return [s["name"] for s in list_skills()]

    return [r.skill_name for r in rows if r.is_enabled]


async def enable_skill(db: AsyncSession, user_id: str, skill_name: str) -> None:
    """Enable a skill for a user (insert or update)."""
    from app.models.skill_config import SkillConfig

    result = await db.execute(
        select(SkillConfig).where(
            SkillConfig.user_id == user_id,
            SkillConfig.skill_name == skill_name,
        )
    )
    row = result.scalar_one_or_none()

    if row:
        row.is_enabled = True
    else:
        row = SkillConfig(
            id=str(uuid.uuid4()),
            user_id=user_id,
            skill_name=skill_name,
            source="preset" if skill_name in _PRESET_SKILLS else "custom",
            is_enabled=True,
        )
        db.add(row)

    await db.commit()


async def disable_skill(db: AsyncSession, user_id: str, skill_name: str) -> None:
    """Disable a skill for a user (insert or update)."""
    from app.models.skill_config import SkillConfig

    result = await db.execute(
        select(SkillConfig).where(
            SkillConfig.user_id == user_id,
            SkillConfig.skill_name == skill_name,
        )
    )
    row = result.scalar_one_or_none()

    if row:
        row.is_enabled = False
    else:
        row = SkillConfig(
            id=str(uuid.uuid4()),
            user_id=user_id,
            skill_name=skill_name,
            source="preset" if skill_name in _PRESET_SKILLS else "custom",
            is_enabled=False,
        )
        db.add(row)

    await db.commit()


async def list_skills_for_user(db: AsyncSession, user_id: str) -> list[dict]:
    """Return all available skills with per-user is_enabled status.

    Skills with no user preference row are considered enabled (opt-out model).
    """
    from app.models.skill_config import SkillConfig

    all_skills = list_skills()

    # Fetch user preferences
    result = await db.execute(
        select(SkillConfig).where(SkillConfig.user_id == user_id)
    )
    prefs = {r.skill_name: r.is_enabled for r in result.scalars().all()}

    for skill in all_skills:
        # If user has a preference, use it; otherwise default to enabled
        skill["is_enabled"] = prefs.get(skill["name"], True)

    return all_skills

