"""Docs/contract tests required by AUDIT_FINDINGS.md (items 24-28).

Guards the committed documentation contracts:
- `.agents/skills/...` links in AGENTS.md resolve through the directory
  symlink layout,
- no private infrastructure values in committed docs,
- no stale `install.sh` / `jj-install.sh` references,
- the EFF-large wordlist contract,
- exactly one `name:` frontmatter line per skill.
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
# AGENTS.md and skills/ live in the sibling bag-of-skills repo since the split.
SKILLS_REPO = (REPO_ROOT.parent / "bag-of-skills").resolve()
AGENTS_MD = SKILLS_REPO / "AGENTS.md"
README_MD = REPO_ROOT / "README.md"
DOCS_DIR = REPO_ROOT / "docs"
SKILLS_DIR = SKILLS_REPO / "skills"
WORDLIST = REPO_ROOT / "lib/python/dev_bootstrap/wordlists/eff-large-words.txt"

SKILL_LINK_RE = re.compile(r"\]\((?:\./)?(\.agents/skills/[^)\s]+)\)")
PRIVATE_INFRA_RE = re.compile(
    r"192\.168\."
    r"|10\."
    r"|172\.(?:1[6-9]|2[0-9]|3[01])\."
    r"|\b(?:lake|pond|monk8|thyme|doombox)\b"
)
STALE_INSTALLER_RE = re.compile(r"install\.sh")
FRONTMATTER_NAME_RE = re.compile(r"^name:", re.MULTILINE)


def _frontmatter_text(skill_file: Path) -> str:
    """Return only the YAML frontmatter block (between the first two `---`)."""
    lines = skill_file.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    end = next(
        (i for i in range(1, len(lines)) if lines[i].strip() == "---"), len(lines)
    )
    return "\n".join(lines[1:end])


WORD_RE = re.compile(r"[a-z]+(?:-[a-z]+)*")

# Paths exempt from the stale-installer scan per AUDIT_FINDINGS.md item 26,
# plus this test module itself (it names the stale patterns literally).
SCAN_SKIP_DIRS = {".git", "__pycache__", ".ruff_cache", "to-be-deleted", "tests"}
SCAN_SKIP_FILES = {"PROBLEMS-FOR-FUTURE-ME.md", "AUDIT_FINDINGS.md"}


def _iter_repo_text_files():
    """Yield (path, text) for scannable text files under the repo root."""
    for path in sorted(REPO_ROOT.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(REPO_ROOT)
        if any(part in SCAN_SKIP_DIRS for part in rel.parts):
            continue
        if rel.name in SCAN_SKIP_FILES:
            continue
        try:
            yield rel, path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue


class TestDocsContract(unittest.TestCase):
    def test_agents_skill_links_resolve(self):
        """Every ](.agents/skills/...) target in bag-of-skills' AGENTS.md exists.

        The contract is a single `.agents/skills -> skills` directory
        symlink inside bag-of-skills, so each link is resolved through that
        layout; we do not assert that individual per-skill symlinks exist.
        """
        skills_link = SKILLS_REPO / ".agents" / "skills"
        self.assertTrue(
            skills_link.is_symlink(),
            "bag-of-skills .agents/skills must be a directory symlink",
        )
        text = AGENTS_MD.read_text(encoding="utf-8")
        links = SKILL_LINK_RE.findall(text)
        self.assertTrue(links, "expected .agents/skills links in AGENTS.md")
        missing = [link for link in links if not (SKILLS_REPO / link).exists()]
        self.assertEqual(missing, [])

    def test_no_private_infra_in_docs(self):
        """No private IPs/hostnames in AGENTS.md, README.md, docs/, skills/."""
        targets = [AGENTS_MD, README_MD]
        targets.extend(sorted(DOCS_DIR.rglob("*")))
        targets.extend(sorted(SKILLS_DIR.rglob("*")))
        hits = []
        for path in targets:
            if not path.is_file():
                continue
            for lineno, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if PRIVATE_INFRA_RE.search(line):
                    hits.append(f"{path}:{lineno}: {line.strip()}")
        self.assertEqual(hits, [])

    def test_no_stale_installer_names(self):
        """No `install.sh`/`jj-install.sh` outside approved locations."""
        hits = []
        for rel, text in _iter_repo_text_files():
            for lineno, line in enumerate(text.splitlines(), start=1):
                if STALE_INSTALLER_RE.search(line):
                    hits.append(f"{rel}:{lineno}: {line.strip()}")
        self.assertEqual(hits, [])

    def test_wordlist_contract(self):
        """EFF-large wordlist: 7776 lines, lowercase alpha words (hyphens allowed)."""
        lines = WORDLIST.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 7776)
        bad = [line for line in lines if not WORD_RE.fullmatch(line)]
        self.assertEqual(bad, [])

    def test_skills_frontmatter_unique(self):
        """Each skills/*/SKILL.md contains exactly one `^name:` line."""
        skill_files = sorted(SKILLS_DIR.glob("*/SKILL.md"))
        self.assertTrue(skill_files, "expected skills/*/SKILL.md files")
        for skill_file in skill_files:
            count = len(FRONTMATTER_NAME_RE.findall(_frontmatter_text(skill_file)))
            self.assertEqual(
                count,
                1,
                f"{skill_file} has {count} 'name:' lines",
            )


if __name__ == "__main__":
    unittest.main()
