"""Whether the shipped data is behind the game's build (the daily "Data refresh" job, 1.4.10).

The game's live build comes from Blizzard's public version list for the product (the same `.build.info` version
`agps gen-addon-data` reads from the local client, extract/casc.py), no client needed:
    https://us.version.battle.net/v2/products/wowf/versions
The data's build is the newest of:
  - the client build in the addon's generated data files' headers (`-- GENERATED ... from client 1.60.1.N`, Roads.lua's
    `-- build 1.60.1.N` lines): gen-addon-data writes every file, but a file whose only change is its date line is
    reverted (CLAUDE.md), so one file at the new build means the data was regenerated from it;
  - the pin, app/azerothgps/data/client_build.json: the build the data was last regenerated or checked from
    (gen-addon-data writes it; `agps data-refresh pin` after checking a patch that changed nothing we ship).
Behind: the live build is newer than both. The job (.github/workflows/data-refresh.yml) keeps one open issue labeled
`data-refresh` while it is, and closes it once it isn't. Standard library only: the job runs it without installing
the dev tools (`python -P -m azerothgps.datarefresh`).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ADDON_DIR = REPO / "addon" / "AzerothGPS"
PIN = Path(__file__).resolve().parent / "data" / "client_build.json"
PRODUCT = "wowf"
REGION = "us"
VERSIONS_URL = "https://{region}.version.battle.net/v2/products/{product}/versions"
LABEL = "data-refresh"
TITLE = "Data refresh: baked maps are behind the game build"
RETRY_WAIT = 30  # seconds before the one retry of a failed fetch
USER_AGENT = "azerothgps-data-refresh"

BUILD_RE = re.compile(r"\b(\d+\.\d+\.\d+\.\d+)\b")
HEADER_RE = re.compile(r"^\s*--.*?\b(?:client|build)\s+(\d+\.\d+\.\d+\.\d+)\b")


class FetchError(RuntimeError):
    pass


def build_key(build: str) -> tuple[int, ...]:
    return tuple(int(p) for p in build.split("."))


def parse_versions(text: str, region: str = REGION) -> str:
    """The VersionsName of `region`'s row in a TACT versions table (pipe-separated, a typed header line)."""
    header, rows = None, []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("##"):
            continue
        cells = line.split("|")
        if header is None:
            header = [c.split("!")[0] for c in cells]
            continue
        rows.append(dict(zip(header, cells)))
    if not header or "VersionsName" not in header:
        raise FetchError("no VersionsName column in the versions list")
    for r in rows:
        if r.get("Region") == region and BUILD_RE.fullmatch(r.get("VersionsName", "")):
            return r["VersionsName"]
    for r in rows:  # (the region missing: any row's)
        if BUILD_RE.fullmatch(r.get("VersionsName", "")):
            return r["VersionsName"]
    raise FetchError("no build in the versions list")


def _http_get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def live_build(product: str = PRODUCT, region: str = REGION, get=_http_get, sleep=time.sleep,
               wait: float = RETRY_WAIT) -> str:
    """The game's live build; one retry after `wait` seconds, then FetchError."""
    url = VERSIONS_URL.format(region=region, product=product)
    err = None
    for attempt in range(2):
        if attempt:
            sleep(wait)
        try:
            return parse_versions(get(url), region)
        except (OSError, urllib.error.URLError, FetchError, ValueError) as e:
            err = e
    raise FetchError(f"{url}: {err}")


def file_builds(addon_dir: Path = ADDON_DIR) -> dict[str, str]:
    """{Data file name: the newest client build its header comments name}, for files that name one."""
    out = {}
    for p in sorted((addon_dir / "Data").glob("*.lua")):
        best = None
        with p.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                m = HEADER_RE.match(line)
                if m and (best is None or build_key(m.group(1)) > build_key(best)):
                    best = m.group(1)
        if best:
            out[p.name] = best
    return out


def read_pin(pin: Path = PIN) -> dict:
    try:
        return json.loads(pin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_pin(build: str, how: str, pin: Path = PIN) -> Path:
    doc = {"product": PRODUCT, "build": build, "date": time.strftime("%Y-%m-%d"), "how": how}
    pin.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    return pin


def status(live: str, addon_dir: Path = ADDON_DIR, pin: Path = PIN) -> dict:
    files = file_builds(addon_dir)
    p = read_pin(pin)
    candidates = list(files.values()) + ([p["build"]] if BUILD_RE.fullmatch(str(p.get("build", ""))) else [])
    baked = max(candidates, key=build_key) if candidates else None
    behind = baked is None or build_key(live) > build_key(baked)
    older = {f: b for f, b in files.items() if build_key(b) < build_key(live)}
    return {"live": live, "baked": baked, "pin": p.get("build"), "behind": behind, "files": files, "older": older}


def issue_body(st: dict) -> str:
    """The issue's text: the same for the same builds (no times), so a daily run edits it only when they change."""
    lines = [
        f"The game's live build ({PRODUCT}) is **{st['live']}**; the newest build the shipped data was made or checked "
        f"from is **{st['baked'] or 'unknown'}**.",
        "",
        "This issue stays open until the data catches up (the daily Data refresh job closes it). To catch up, on a PC "
        "with the game updated:",
        "",
        "1. `agps gen-addon-data` (it writes the pin, app/azerothgps/data/client_build.json); revert the files whose "
        "only change is the date line.",
        "2. Rebake what the patch changed (terrain, roads, grids: see CLAUDE.md's Commands) and open a PR.",
        "3. If the patch changed nothing we ship: `agps data-refresh pin` and commit the pin.",
        "",
        f"Data files older than {st['live']} ({len(st['older'])} of {len(st['files'])} that name a build):",
        "",
    ]
    for f, b in sorted(st["older"].items(), key=lambda kv: (build_key(kv[1]), kv[0])):
        lines.append(f"- `{f}`: {b}")
    return "\n".join(lines) + "\n"


class GitHub:
    """The few REST calls the job makes (never GraphQL: its budget is shared across the stack)."""

    def __init__(self, repo: str, token: str, api: str = "https://api.github.com"):
        self.repo, self.token, self.api = repo, token, api.rstrip("/")

    def call(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"{self.api}/repos/{self.repo}{path}", data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read().decode("utf-8")
        return json.loads(text) if text else None


def sync_issue(st: dict, gh) -> str:
    """One list call, then at most one write. Returns what it did."""
    open_ = [i for i in gh.call("GET", f"/issues?state=open&labels={LABEL}&per_page=10") or []
             if "pull_request" not in i]
    issue = open_[0] if open_ else None
    if st["behind"]:
        body = issue_body(st)
        if issue is None:
            made = gh.call("POST", "/issues", {"title": TITLE, "body": body, "labels": [LABEL]})
            return f"opened #{made.get('number')}"
        if (issue.get("body") or "").replace("\r\n", "\n") != body:
            gh.call("PATCH", f"/issues/{issue['number']}", {"body": body})
            return f"updated #{issue['number']}"
        return f"unchanged #{issue['number']}"
    if issue is not None:
        gh.call("PATCH", f"/issues/{issue['number']}", {"state": "closed", "state_reason": "completed"})
        return f"closed #{issue['number']}"
    return "none needed"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="agps data-refresh", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="what", required=True)
    c = sub.add_parser("check", help="the live build against the data's (exit 0; 2 when the build can't be fetched)")
    c.add_argument("--issue", action="store_true",
                   help="keep the data-refresh issue in GITHUB_REPOSITORY open/closed (GITHUB_TOKEN)")
    c.add_argument("--json", action="store_true", help="print the status as JSON")
    c.add_argument("--wait", type=float, default=RETRY_WAIT, help="seconds before the one retry of a failed fetch")
    pp = sub.add_parser("pin", help="record the build the data was checked against (default: the live build)")
    pp.add_argument("--build", help="the build (1.60.1.N); default: the live build")
    args = p.parse_args(argv)

    if args.what == "pin":
        build = args.build or live_build()
        if not BUILD_RE.fullmatch(build):
            p.error(f"not a build: {build}")
        print(f"wrote {write_pin(build, 'agps data-refresh pin')} ({build})")
        return 0

    try:
        live = live_build(wait=args.wait)
    except FetchError as e:
        # (the issue left as it is: a failed fetch never opens or closes it)
        print(f"couldn't read the live build: {e}", file=sys.stderr)
        return 2
    st = status(live)
    if args.json:
        print(json.dumps(st, indent=1))
    else:
        print(f"live {st['live']}, data {st['baked']} (pin {st['pin']}): "
              f"{'BEHIND' if st['behind'] else 'up to date'}; {len(st['older'])} files name an older build")
    if args.issue:
        repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
        if not (repo and token):
            print("--issue needs GITHUB_REPOSITORY and GITHUB_TOKEN", file=sys.stderr)
            return 2
        print("issue:", sync_issue(st, GitHub(repo, token)))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"### Data refresh: live {st['live']}, data {st['baked']}: "
                    f"{'behind' if st['behind'] else 'up to date'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
