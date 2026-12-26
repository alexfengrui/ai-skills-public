"""Run from the checkout with python3 -m tools.validate."""
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

from tests.test_public_boundary import EMAIL, violations
from tools import build_distributions as builder

ROOT = builder.ROOT
PHONE = re.compile(r"(?<![a-zA-Z0-9])(?:\+?\(?(?:\d[ ().-]*){8,14}\d|\d{3,4}[- ]\d{4})(?![a-zA-Z0-9])")
HOME_PATH = re.compile(r"(?i)(?:[/\\]+(?:users|home)[/\\]+|~[/])")
EXTRA_KEYS = re.compile(r"AIza[\w-]{30,}|(?:xox[baprs]-|sk_live_|glpat-|npm_)[\w-]{10,}")
CONTACT_FILES = {
    Path("README.md"), Path("catalog.json"), Path("tests/test_public_boundary.py"),
    Path("distributions/openai/.codex-plugin/plugin.json"),
}


def privacy(path, data):
    yield from violations(path, data)
    text = data.decode(errors="replace")
    # The boundary policy already checks the exact public support address.
    if len(EMAIL.findall(text)) > int(path in CONTACT_FILES):
        yield "unexpected email"
    if PHONE.search(text):
        yield "phone number"
    # The package builder contains the home directory prefix in its denylist.
    if path == Path("tools/build_distributions.py"):
        text = text.replace('"/' + 'users' + '/"', "", 1)
    if HOME_PATH.search(text):
        yield "home path"
    if EXTRA_KEYS.search(text):
        yield "credential material"


INVALID_PLAIN = re.compile(r"^(?:[-?:](?:\s|$)|[,\[\]{}#&*!|>'%@\x60])|:(?:\s|$)")
NON_STRING = re.compile(r"(?i)null|~|true|false|yes|no|on|off|[-+]?\d+(\.\d+)?")


def frontmatter(text):
    """Parse the flat YAML string mapping used by this repository."""
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError("missing frontmatter delimiters")
    fields = {}
    for line in lines[1:lines.index("---", 1)]:
        if re.search(r"[\x00-\x08\x0b-\x1f\x7f]", line):
            raise ValueError("control character")
        if not line.strip() or line.startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z_][\w-]*): +(.+)", line)
        if not match or match[1] in fields:
            raise ValueError("invalid or duplicate key")
        key, value = match[1], match[2].strip()
        if value.startswith('"'):
            value = json.loads(value)
        elif re.fullmatch(r"'(?:[^']|'')*'", value):
            value = value[1:-1].replace("''", "'")
        else:
            value = re.split(r"\s+#", value, 1)[0]
            if INVALID_PLAIN.search(value) or NON_STRING.fullmatch(value):
                raise ValueError("expected a YAML string")
        if not value.strip() or not value.isprintable():
            raise ValueError("invalid value")
        fields[key] = value
    if not {"name", "description"} <= fields.keys():
        raise ValueError("missing required field")
    return fields


LINK = re.compile(
    r"(?:\]\(\s*|^ {0,3}\[[^\]]+\]:\s*)(?:<([^>]+)>|((?:\\.|[^\s()\\]|\([^()]*\))+))",
    re.MULTILINE,
)


def markdown(text, keep_code=False):
    fence = None
    for line in text.splitlines():
        match = re.match(r"^ {0,3}(\x60{3,}|~{3,})", line)
        if fence:
            if match and match[1].startswith(fence) and not line[match.end():].strip():
                fence = None
        elif match:
            fence = match[1]
        else:
            yield re.sub(r"(\x60+)(.*?)\1", r"\2" if keep_code else "", line)


def anchors(text):
    ids = set()
    for line in markdown(text, keep_code=True):
        heading = re.match(r"^ {0,3}#{1,6}\s+(.+)", line)
        if heading:
            slug = re.sub(r"[^\w -]", "", heading[1].strip().lower()).replace(" ", "-")
            candidate = slug
            counter = 0
            while candidate in ids:
                counter += 1
                candidate = f"{slug}-{counter}"
            ids.add(candidate)
    return ids


def broken_links(path, documents):
    for match in LINK.finditer("\n".join(markdown(documents[path]))):
        url = urlsplit(re.sub(r"\\([()])", r"\1", match[1] or match[2]))
        if url.scheme or url.netloc:
            continue
        raw = unquote(url.path)
        target = path.parent / raw if raw else path
        try:
            target = (ROOT / target).resolve().relative_to(ROOT)
        except ValueError:
            yield "link outside repository"
            continue
        if target not in documents and not any(target in p.parents for p in documents):
            yield "missing link target"
        elif url.fragment and target.suffix.lower() == ".md" and target in documents:
            if unquote(url.fragment) not in anchors(documents[target]):
                yield "missing heading"


def validate(documents, copies):
    names = set()
    for path, text in sorted(documents.items()):
        if path.suffix.lower() == ".md":
            for reason in broken_links(path, documents):
                yield path, reason
        if path.name != "SKILL.md":
            continue
        try:
            name = frontmatter(text)["name"].casefold()
        except ValueError:
            yield path, "invalid skill frontmatter"
            continue
        if path in copies:
            if text.encode() != copies[path]:
                yield path, "distribution drift"
        elif name in names:
            yield path, "duplicate skill name"
        else:
            names.add(name)


def main():
    files = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT
    )
    documents = {}
    errors = []
    for filename in files.decode().split("\0"):
        if not filename:
            continue
        if EMAIL.search(filename) or PHONE.search(filename) or EXTRA_KEYS.search(filename):
            errors.append((Path("[redacted]"), "sensitive filename"))
            continue
        path = Path(filename)
        source = ROOT / path
        if source.is_symlink() or not source.is_file() or not source.resolve().is_relative_to(ROOT):
            errors.append((path, "missing or unsafe file"))
            continue
        data = source.read_bytes()
        errors.extend((path, reason) for reason in privacy(path, data))
        documents[path] = data.decode(errors="replace")
    if not errors:
        try:
            expected = builder._expected_distributions(builder._read_manifest())
            copies = {
                (builder._distribution_root(platform) / member).relative_to(ROOT): data
                for platform, members in expected.items()
                for member, data in members.items() if member.endswith("SKILL.md")
            }
            errors.extend(validate(documents, copies))
        except (KeyError, ValueError, OSError):
            errors.append((Path("catalog.json"), "invalid catalog, source or link"))
    for path, reason in errors:
        print(f"{path}: {reason}")
    if not errors:
        print(f"Validated {sum(p.name == 'SKILL.md' for p in documents)} skill files, links and privacy")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
