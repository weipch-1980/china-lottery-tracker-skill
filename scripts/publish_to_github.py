from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lottery_tracker import __version__

DEFAULT_REPOSITORY = "weipch-1980/china-lottery-tracker-skill"


def run(*args: str, check: bool = True, capture: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=ROOT,
        check=check,
        text=True,
        capture_output=capture,
    )


def ensure_clean_release() -> None:
    run(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v")
    run(sys.executable, "scripts/build_release.py")


def repository_exists(repository: str) -> bool:
    result = run("gh", "repo", "view", repository, check=False, capture=True)
    return result.returncode == 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate, initialize, and publish this repository and its version tag to GitHub."
    )
    parser.add_argument("--repository", default=DEFAULT_REPOSITORY)
    parser.add_argument("--private", action="store_true", help="Create a private repository instead of public.")
    parser.add_argument("--apply", action="store_true", help="Perform remote GitHub writes. Without this flag, only validate and print the plan.")
    args = parser.parse_args()

    ensure_clean_release()
    tag = f"v{__version__}"
    visibility = "private" if args.private else "public"

    print(f"Repository: {args.repository}")
    print(f"Visibility if created: {visibility}")
    print(f"Release tag: {tag}")
    if not args.apply:
        print("Preview complete. Re-run with --apply after reviewing the repository name and visibility.")
        return 0

    run("gh", "auth", "status")

    if not (ROOT / ".git").exists():
        run("git", "init", "-b", "main")

    if not run("git", "config", "user.name", check=False, capture=True).stdout.strip():
        run("git", "config", "user.name", "weipch-1980")
    if not run("git", "config", "user.email", check=False, capture=True).stdout.strip():
        run("git", "config", "user.email", "307447860+weipch-1980@users.noreply.github.com")

    run("git", "add", "--all")
    status = run("git", "status", "--porcelain", capture=True).stdout.strip()
    if status:
        run("git", "commit", "-m", f"Release {tag}")

    if repository_exists(args.repository):
        remotes = run("git", "remote", capture=True).stdout.split()
        remote_url = f"https://github.com/{args.repository}.git"
        if "origin" in remotes:
            run("git", "remote", "set-url", "origin", remote_url)
        else:
            run("git", "remote", "add", "origin", remote_url)
    else:
        run(
            "gh",
            "repo",
            "create",
            args.repository,
            f"--{visibility}",
            "--description",
            "双色球与超级大乐透兑奖、周报和独立档案 Codex Plugin",
            "--source",
            str(ROOT),
            "--remote",
            "origin",
        )

    existing_tag = run("git", "tag", "--list", tag, capture=True).stdout.strip()
    if not existing_tag:
        run("git", "tag", "-a", tag, "-m", f"China Lottery Tracker Plugin {tag}")

    run("git", "push", "-u", "origin", "main")
    run("git", "push", "origin", tag)
    print("Source and release tag were pushed. GitHub Actions will validate and create the GitHub Release.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
