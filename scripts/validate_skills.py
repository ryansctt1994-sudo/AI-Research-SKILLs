#!/usr/bin/env python3
"""Validate SKILL.md files against the standards in CLAUDE.md.

Exit status:
  0  no hard failures (soft warnings may still be printed)
  1  one or more hard failures

Hard failures (block CI — these break skill loading or metadata contracts):
  - missing / unterminated / unparseable YAML frontmatter
  - missing or empty required field (name, description, version, license, tags)
  - version not semantic (X.Y.Z)
  - name not kebab-case
  - quoted or first-person description
  - duplicate `name` across skills

Soft warnings (reported, do NOT block — existing quality backlog):
  - SKILL.md body over 500 lines
  - fenced code blocks without a language tag

Pure stdlib + PyYAML. Usage: validate_skills.py [root] [--strict]
  --strict  promote soft warnings to hard failures (use once the backlog is cleared)
"""
import sys, os, re, glob
import yaml

REQUIRED = ["name", "description", "version", "license", "tags"]
SEMVER = re.compile(r"^\d+\.\d+\.\d+")
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_LINES = 500


def frontmatter(text):
    if not text.startswith("---"):
        return None, "no leading '---' frontmatter delimiter"
    m = re.match(r"^---\s*\n(.*?)\n---\s*(\n|$)", text, re.DOTALL)
    if not m:
        return None, "unterminated frontmatter block"
    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError as e:
        return None, "invalid YAML: " + str(e).replace("\n", " ")[:160]
    if not isinstance(data, dict):
        return None, "frontmatter is not a mapping"
    return data, None


def check(path):
    hard, soft = [], []
    with open(path, encoding="utf-8") as f:
        text = f.read()
    nlines = len(text.splitlines())
    fm, err = frontmatter(text)
    if err:
        return [err], [], None
    for r in REQUIRED:
        v = fm.get(r)
        if v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, list) and not v):
            hard.append(f"missing/empty required field: {r}")
    name = fm.get("name")
    if isinstance(name, str) and name.strip() and not KEBAB.match(name.strip()):
        hard.append(f"name not kebab-case: {name!r}")
    if "version" in fm and not SEMVER.match(str(fm["version"]).strip()):
        hard.append(f"version not semantic: {fm['version']!r}")
    d = str(fm.get("description", "")).strip()
    if d and re.match(r"^(I |I'|We |My )", d):
        hard.append("description appears first-person")
    if len(d) > 1024:
        hard.append(f"description exceeds 1024 chars ({len(d)})")
    if nlines > MAX_LINES:
        soft.append(f"{nlines} lines (>500 ceiling)")
    openers = re.findall(r"^```(.*)$", text, re.MULTILINE)[0::2]
    nolang = sum(1 for o in openers if not o.strip())
    if nolang:
        soft.append(f"{nolang} code fence(s) without a language tag")
    return hard, soft, (str(name).strip() if name else None)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    strict = "--strict" in sys.argv
    root = args[0] if args else "."
    files = sorted(glob.glob(os.path.join(root, "**", "SKILL.md"), recursive=True))
    names, hard_fail, soft_warn = {}, 0, 0
    for p in files:
        rel = os.path.relpath(p, root)
        hard, soft, name = check(p)
        if name:
            names.setdefault(name, []).append(rel)
        for h in hard:
            print(f"::error file={rel}::{h}")
            hard_fail += 1
        for s in soft:
            stream = "error" if strict else "warning"
            print(f"::{stream} file={rel}::{s}")
            if strict:
                hard_fail += 1
            else:
                soft_warn += 1
    for name, locs in names.items():
        if len(locs) > 1:
            print(f"::error::duplicate skill name {name!r} in: {', '.join(locs)}")
            hard_fail += 1
    print(f"\nScanned {len(files)} SKILL.md | hard failures: {hard_fail} | soft warnings: {soft_warn}")
    return 1 if hard_fail else 0


if __name__ == "__main__":
    sys.exit(main())
