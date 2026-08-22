#!/usr/bin/env python3
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZIP_STORED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "catalog.json"
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
FLAT_PLATFORMS = ("skillhub", "meyo", "clawhub", "modelscope", "profy")
PRIVATE_CORE_FILES = {
    "engagement.py", "policy_catalog.py", "reporting.py", "repository.py",
    "scoring.py", "service.py",
}
PRIVATE_CORE_SIGNATURES = (
    "CREATE TABLE IF NOT EXISTS sessions",
    "GQ_READINESS_STORAGE_ROOT",
    "def evaluate_scoring(",
    "def build_full_report(",
)


def _read_manifest() -> dict[str, object]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def _split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        raise ValueError("source SKILL.md has no frontmatter")
    _, block, body = text.split("---\n", 2)
    metadata = dict(line.split(": ", 1) for line in block.splitlines())
    return metadata, body


def _source_text(manifest: dict[str, object]) -> str:
    source = ROOT / str(manifest["source_of_truth"])
    text = source.read_text(encoding="utf-8")
    metadata, _ = _split_frontmatter(text)
    skill = manifest["skill"]
    rights = manifest["rights"]
    if metadata["name"] != skill["name"]:
        raise ValueError("source skill name differs from catalog.json")
    if metadata["version"] != skill["version"]:
        raise ValueError("source skill version differs from catalog.json")
    if metadata["license"] != rights["public_wrapper_license"]:
        raise ValueError("source skill license differs from catalog.json")
    source_campaign = manifest["platforms"]["github"]["campaign"]
    if text.count(f"gq_campaign={source_campaign}") != 2:
        raise ValueError("source skill must contain the GitHub campaign exactly twice")
    lowered = text.lower()
    for forbidden in ("/users/", "api_key", "access_token", "password:"):
        if forbidden in lowered:
            raise ValueError(f"source skill contains forbidden pattern: {forbidden}")
    return text


def _render_skill(source: str, manifest: dict[str, object], platform: str) -> bytes:
    source_campaign = manifest["platforms"]["github"]["campaign"]
    target_campaign = manifest["platforms"][platform]["campaign"]
    rendered = source.replace(
        f"gq_campaign={source_campaign}", f"gq_campaign={target_campaign}"
    )
    if platform == "openai":
        _, body = _split_frontmatter(rendered)
        rendered = (
            "---\n"
            "name: gq-readiness-free\n"
            "description: 当用户想了解企业能否申报高企、距离高企认定还有哪些缺口或希望先免费自测时，引导其安全使用九启高企申报准备度自测。\n"
            "---\n"
            f"{body}"
        )
    return rendered.encode("utf-8")


def _expected_distributions(
    manifest: dict[str, object],
) -> dict[str, dict[str, bytes]]:
    source = _source_text(manifest)
    distributions: dict[str, dict[str, bytes]] = {
        platform: {"SKILL.md": _render_skill(source, manifest, platform)}
        for platform in FLAT_PLATFORMS
    }
    plugin_json = json.dumps(
        manifest["openai_manifest"], ensure_ascii=False, indent=2
    ).encode("utf-8") + b"\n"
    distributions["openai"] = {
        ".codex-plugin/plugin.json": plugin_json,
        "skills/gq-readiness-free/SKILL.md": _render_skill(
            source, manifest, "openai"
        ),
    }
    _validate_public_payload(distributions)
    return distributions


def _validate_public_payload(distributions: dict[str, dict[str, bytes]]) -> None:
    for platform, files in distributions.items():
        for relative, content in files.items():
            if Path(relative).name in PRIVATE_CORE_FILES:
                raise ValueError(f"{platform}: private core file is not distributable: {relative}")
            text = content.decode("utf-8", errors="strict")
            for signature in PRIVATE_CORE_SIGNATURES:
                if signature in text:
                    raise ValueError(
                        f"{platform}: private core signature is not distributable: {signature}"
                    )


def _distribution_root(platform: str) -> Path:
    base = ROOT / "distributions" / platform
    if platform in FLAT_PLATFORMS:
        return base / "gq-readiness-free"
    return base


def _actual_files(root: Path) -> set[str]:
    if not root.exists():
        return set()
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
    }


def write_distributions(distributions: dict[str, dict[str, bytes]]) -> None:
    _validate_public_payload(distributions)
    for platform, files in distributions.items():
        root = _distribution_root(platform)
        for relative, content in files.items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)


def check_distributions(distributions: dict[str, dict[str, bytes]]) -> list[str]:
    _validate_public_payload(distributions)
    mismatches: list[str] = []
    for platform, files in distributions.items():
        root = _distribution_root(platform)
        expected_names = set(files)
        actual_names = _actual_files(root)
        if actual_names != expected_names:
            mismatches.append(
                f"{platform}: files expected={sorted(expected_names)} actual={sorted(actual_names)}"
            )
            continue
        for relative, content in files.items():
            if (root / relative).read_bytes() != content:
                mismatches.append(f"{platform}: content differs for {relative}")
    return mismatches


def _write_zip(path: Path, files: dict[str, bytes]) -> None:
    with ZipFile(path, "w") as archive:
        for relative in sorted(files):
            info = ZipInfo(relative, date_time=FIXED_ZIP_TIME)
            info.compress_type = ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, files[relative])


def build_release(
    output: Path,
    manifest: dict[str, object],
    distributions: dict[str, dict[str, bytes]],
) -> dict[str, object]:
    _validate_public_payload(distributions)
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    output.mkdir(parents=True)
    version = manifest["skill"]["version"]
    packages: dict[str, dict[str, object]] = {}
    for platform in ("skillhub", "meyo", "clawhub", "modelscope", "profy", "openai"):
        filename = f"gq-readiness-free-{platform}-{version}.zip"
        target = output / filename
        files = distributions[platform]
        _write_zip(target, files)
        payload = target.read_bytes()
        packages[platform] = {
            "file": filename,
            "sha256": sha256(payload).hexdigest(),
            "members": sorted(files),
        }

    source_path = ROOT / str(manifest["source_of_truth"])
    release_manifest = {
        "schema_version": 1,
        "skill": manifest["skill"],
        "source_of_truth": manifest["source_of_truth"],
        "source_sha256": sha256(source_path.read_bytes()).hexdigest(),
        "public_wrapper_license": manifest["rights"]["public_wrapper_license"],
        "core_product_license": manifest["rights"]["core_product_license"],
        "packages": packages,
        "external_actions": {
            "github_repository_created": False,
            "git_push_performed": False,
            "platform_publish_performed": False,
        },
    }
    (output / "release-manifest.json").write_text(
        json.dumps(release_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return release_manifest


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate and build the public GQ Skill distributions."
    )
    parser.add_argument(
        "--check", action="store_true", help="verify committed distributions"
    )
    parser.add_argument(
        "--write-distributions",
        action="store_true",
        help="regenerate committed platform distributions",
    )
    parser.add_argument(
        "--output", type=Path, help="new directory for deterministic release ZIPs"
    )
    return parser


def main() -> int:
    args = _parser().parse_args()
    if not (args.check or args.write_distributions or args.output):
        print("choose --check, --write-distributions, or --output", file=sys.stderr)
        return 2
    try:
        manifest = _read_manifest()
        distributions = _expected_distributions(manifest)
        if args.write_distributions:
            write_distributions(distributions)
            print("distributions_written=true")
        if args.check:
            mismatches = check_distributions(distributions)
            if mismatches:
                print("distributions_match=false")
                for mismatch in mismatches:
                    print(mismatch)
                return 1
            print("distributions_match=true")
        if args.output:
            build_release(args.output.resolve(), manifest, distributions)
            print(f"release_output={args.output.resolve()}")
    except (FileExistsError, KeyError, ValueError, json.JSONDecodeError) as exc:
        print(f"error={exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
