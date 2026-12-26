import re
import subprocess
import unittest
from pathlib import Path

from tools.build_distributions import PRIVATE_CORE_FILES, PRIVATE_CORE_SIGNATURES


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_URLS = {
    "https://github.com/alexfengrui/ai-skills-public",
    "https://051297.com/",
    *(
        "https://" "gq.051297.com/gq-readiness.html?gq_source=skill_market&gq_campaign="
        f"{platform}-gq-free-v1"
        for platform in ("github", "skillhub", "meyo", "clawhub", "modelscope", "profy", "openai")
    ),
}
URL = re.compile(r"""[a-z][\w+.-]*://[^\s"'<>]+""", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", re.I)
PRIVATE_PATH = re.compile(
    r"(^|[./_-])(env|credentials?|secrets?|clients?|customers?|scoring|score_rules|"
    r"private|database|id_rsa|id_ed25519|客户资料|评分规则)([./_-]|$)", re.I
)
PATTERNS = {
    "credential assignment": (
        r"(?i)\b[\w-]*(?:api[_-]?key|token|secret|password|passwd|credential|private_key)"
        r"""["']?\s*[:=]\s*["']?[\w./+~!@#%-]+"""
    ),
    "credential material": r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-|AKIA|ASIA)[\w-]{16,}|(?i:Bearer\s+[\w.-]{8,})",
    "client contact": r"(?<!\d)1[3-9]\d{9}(?!\d)|(?:客户姓名|客户名称|联系人|手机号|client_name|customer_id)[\"']?\s*[:=：]",
    "database": r"(?i)\b(?:create\s+table|insert\s+into)\s+",
    "internal rules": r"(?i)(?:scoring_rules|score_weights|scoring_weights|评分细则|评分规则|评分权重)[\"']?\s*[:=：]",
    "private route": r"(?i)/(?:api|internal|admin|private)/",
}


def violations(path, content):
    allowed_types = {".md", ".json", ".yml", ".yaml", ".py"}
    if path not in (Path(".gitignore"), Path("docs/index.html")) and path.suffix.lower() not in allowed_types:
        yield "unreviewed file type"
    if PRIVATE_PATH.search(path.as_posix()) or path.name.lower() in PRIVATE_CORE_FILES:
        yield "private path"
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        yield "non-text data"
        return
    if "\0" in text:
        yield "binary data"

    # The builder declares these literal signatures to deny them in packages.
    for signature in PRIVATE_CORE_SIGNATURES:
        if path == Path("tools/build_distributions.py"):
            text = text.replace(f'    "{signature}",\n', "", 1)
        if signature in text:
            yield "private core signature"
    if set(URL.findall(text)) - PUBLIC_URLS:
        yield "unapproved endpoint"
    if set(EMAIL.findall(text)) - {"75410638@qq.com"}:
        yield "unapproved email"
    # GitHub Actions OIDC permission, not a token value.
    text = re.sub(r"(?m)^  id-token: (write|read|none)$", "", text)
    for reason, pattern in PATTERNS.items():
        if re.search(pattern, text):
            yield reason


class PublicBoundaryTests(unittest.TestCase):
    def test_public_files(self):
        files = subprocess.check_output(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT
        )
        for filename in files.decode().split("\0"):
            if not filename:
                continue
            path = ROOT / filename
            with self.subTest(path=filename):
                self.assertFalse(path.is_symlink(), "unreviewed symlink")
                # Report only categories, never the offending lines or values.
                self.assertEqual(list(violations(Path(filename), path.read_bytes())), [])

    def test_rejects_private_paths(self):
        for name in (".env", ".env.local", "data/store.sqlite", "scoring.py",
                     "clients/export.json", "credentials.json", "backup.zip"):
            with self.subTest(path=name):
                self.assertTrue(list(violations(Path(name), b"")))

    def test_rejects_private_content(self):
        samples = {
            "credential assignment": "api_" + "key = example",
            "credential material": "-----BEGIN " + "PRIVATE KEY-----",
            "client contact": "手机号" + "：示例",
            "unapproved email": "sample" + "@example.invalid",
            "unapproved endpoint": "https" + "://example.invalid/",
            "private route": "/api" + "/example",
            "internal rules": "score_" + "weights = {}",
            "database": "CREATE " + "TABLE example",
            "private core signature": PRIVATE_CORE_SIGNATURES[-1],
            "binary data": "\0",
        }
        for category, sample in samples.items():
            with self.subTest(category=category):
                self.assertIn(category, list(violations(Path("notes.md"), sample.encode())))
