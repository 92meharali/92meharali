import json
import subprocess
from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path
from urllib.parse import urlencode


AUTHOR = "92meharali"
PROJECTS = {
    "qiskit": "IBM Qiskit",
    "rizinorg": "Rizin Cutter",
    "nvidia": "NVIDIA",
    "google-deepmind": "Google DeepMind",
    "nasa": "NASA",
    "microsoft": "Microsoft",
    "quantinuum": "Quantinuum",
}
FEATURED_REPOSITORIES = {"nuqs-org/nuqs": "Nuqs"}
HIDDEN_REPOSITORIES = {"stfc/qiskit-machine-learning"}
FEATURED_DRAFTS = {("microsoft/qdk", 4545)}
CARD_DIR = Path(".github/contribution-cards")
LOGO_DIR = Path(".github/contribution-logos")
CARD_WIDTH, CARD_HEIGHT, CARD_SPLIT = 170, 65, 74
HEADER_HEIGHT = 39
DESKTOP_CARD_WIDTH = 24.5
DISCOVERY_START = "2026-12-23T19:28:08+00:00"
SPDX_LICENSES = "repos/spdx/license-list-data/contents/json/licenses.json?ref=v3.29.0"


def github_api(*args):
    return json.loads(subprocess.check_output(["gh", "api", *args], text=True))


def pull_request_query(status, qualifiers):
    return f"author:{AUTHOR} is:pr is:public is:{status} {qualifiers}"


def search_pull_requests(status, qualifiers):
    pages = github_api(
        "--method", "GET", "--paginate", "--slurp", "search/issues",
        "-f", f"q={pull_request_query(status, qualifiers)}",
        "-f", "sort=created", "-F", "per_page=100",
    )
    results = [item for page in pages for item in page["items"]]
    if any(
        page["incomplete_results"] or page["total_count"] != len(results)
        for page in pages
    ):
        raise RuntimeError(f"GitHub returned incomplete {status} PR results")
    return [pr for pr in results if repository(pr).lower() not in HIDDEN_REPOSITORIES]


def repository(pr):
    return pr["repository_url"].removeprefix("https://api.github.com/repos/")


def eligible_repositories(pull_requests):
    repositories = {repository(pr) for pr in pull_requests}
    eligible = set()
    needs_license_check = set()
    for slug in repositories:
        owner = slug.split("/")[0].lower()
        if owner in PROJECTS:
            eligible.add(slug)
        elif owner != AUTHOR:
            needs_license_check.add(slug)
    if not needs_license_check:
        return eligible

    licenses = github_api(SPDX_LICENSES, "-H", "Accept: application/vnd.github.raw+json")
    approved = {entry["licenseId"] for entry in licenses["licenses"] if entry["isOsiApproved"]}
    for slug in sorted(needs_license_check):
        repo = github_api(f"repos/{slug}")
        license_info = repo["license"] or {}
        if not repo["private"] and license_info.get("spdx_id") in approved:
            eligible.add(slug)
    return eligible


def card_url(status, owner, pull_requests, repositories):
    if len(pull_requests) == 1:
        return pull_requests[0]["html_url"]
    repositories = sorted({repository(pr) for pr in pull_requests} or repositories)
    scopes = []
    if status == "open" and not any(pr["draft"] for pr in pull_requests):
        scopes.append("draft:false")
    elif (
        status == "merged"
        and owner not in PROJECTS
        and not all(slug.lower() in FEATURED_REPOSITORIES for slug in repositories)
    ):
        scopes.append(f"merged:>={DISCOVERY_START}")
    if len(repositories) == 1:
        query = pull_request_query(status, " ".join(scopes)).strip()
        return f"https://github.com/{repositories[0]}/pulls?" + urlencode({"q": query})
    scopes.extend(f"repo:{slug}" for slug in repositories)
    query = pull_request_query(status, " ".join(scopes))
    return "https://github.com/search?" + urlencode({"q": query, "type": "pullrequests"})


def logo_data(owner):
    path = LOGO_DIR / (f"{owner}.png" if owner == "quantinuum" else f"{owner}.svg")
    if not path.is_file():
        path = LOGO_DIR / "github.svg"
    mime = "image/png" if path.suffix == ".png" else "image/svg+xml"
    return f"data:{mime};base64,{b64encode(path.read_bytes()).decode('ascii')}"


def card_artwork(surface_x, surface_y, surface_width, contents):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%">\n'
        '  <style>\n'
        '    .surface{fill:#f6f8fa;stroke:#d8dee4}.title{fill:#1f2328}'
        '.merged{fill:#1a6349}.open{fill:#544180}.empty{fill:#59636e}\n'
        '    @media (prefers-color-scheme: dark){'
        '.surface{fill:#161b22;stroke:#30363d}.title{fill:#e6edf3}'
        '.merged{fill:#7ee2ba}.open{fill:#c5b1ff}.empty{fill:#a0aab5}}\n'
        '  </style>\n'
        f'  <rect class="surface" style="x:{surface_x};width:{surface_width}" y="{surface_y}" '
        f'height="{CARD_HEIGHT - 7}" rx="10"/>\n'
        f'{contents}</svg>\n'
    )


def card_header(owner, name):
    logo_size = 38 if owner == "nasa" else 30
    logo_x, logo_y = 24 - logo_size // 2, 23 - logo_size // 2
    title = name if len(name) <= 21 else name[:20].rstrip() + "…"
    contents = (
        f'  <image x="{logo_x}" y="{logo_y}" width="{logo_size}" height="{logo_size}" '
        f'href="{logo_data(owner)}"/>\n'
        '  <text class="title" x="46" y="28" font-size="12" '
        'font-family="Arial, Helvetica, sans-serif" font-weight="600">'
        f'{escape(title)}</text>\n'
    )
    return card_artwork("0.5px", 2.5, "calc(100% - 1px)", contents)


def card_status(status, label, count):
    left = status == "merged"
    surface_x = "0.5px" if left else "calc(-100% - 0.5px)"
    contents = (
        f'    <text class="{status if count else "empty"}" x="{11 if left else 7}" '
        f'y="{50 - HEADER_HEIGHT}" font-size="11" '
        f'font-family="Arial, Helvetica, sans-serif" font-weight="600">{label} {count}</text>\n'
    )
    return card_artwork(surface_x, 2.5 - HEADER_HEIGHT, "200%", contents)


def card_link(images, key, svg, url, alt, width, height):
    # New artwork gets a new URL, so cached pieces cannot mix with revised ones.
    revision = sha256(svg.encode("utf-8")).hexdigest()[:12]
    path = CARD_DIR / f"{key}-{revision}.svg"
    images[path] = svg
    desktop_width = DESKTOP_CARD_WIDTH * width / CARD_WIDTH
    src = path.as_posix()
    return (
        f'<a href="{escape(url, quote=True)}"><picture>'
        f'<source media="(max-width: 1000px)" srcset="{src}" width="{width}" height="{height}">'
        f'<img src="{src}" width="{desktop_width:.3f}%" height="{height}" '
        f'alt="{escape(alt, quote=True)}"></picture></a>'
    )


def render_grid(merged, opened, images):
    groups = {}
    for status, pull_requests in (("merged", merged), ("open", opened)):
        for pr in sorted(pull_requests, key=lambda item: item["created_at"], reverse=True):
            slug = repository(pr)
            owner = slug.split("/")[0].lower()
            name = PROJECTS.get(owner, FEATURED_REPOSITORIES.get(slug.lower(), slug))
            groups.setdefault((owner, name), {"merged": [], "open": []})[status].append(pr)

    cards = []
    ordered_groups = sorted(groups.items(), key=lambda group: -len(group[1]["merged"]))
    for (owner, name), by_status in ordered_groups:
        repositories = {repository(pr) for prs in by_status.values() for pr in prs}
        opens = by_status["open"]
        open_label = "Under review"
        if any(pr["draft"] for pr in opens):
            open_label = "Draft" if all(pr["draft"] for pr in opens) else "Open"
        labels = (("merged", "Merged", len(by_status["merged"])), ("open", open_label, len(opens)))
        key = owner if owner in PROJECTS else min(repositories).lower().replace("/", "--")
        links = []
        # Each count has its own HTML link. The project name lives only in the header.
        for (status, label, count), width in zip(
            labels, (CARD_SPLIT, CARD_WIDTH - CARD_SPLIT)
        ):
            links.append(
                card_link(
                    images, f"{key}-{status}", card_status(status, label, count),
                    card_url(status, owner, by_status[status], repositories),
                    f"{name}, {count} {label.lower()}", width, CARD_HEIGHT - HEADER_HEIGHT,
                )
            )
        primary_status = "open" if opens else "merged"
        header = card_link(
            images, f"{key}-header", card_header(owner, name),
            card_url(primary_status, owner, by_status[primary_status], repositories),
            name, CARD_WIDTH, HEADER_HEIGHT,
        )
        # GitHub preserves ruby groups, which keep each header above its two counts.
        cards.append("<ruby>" + "".join(links) + f"<rt>{header}</rt></ruby>")
    if not cards:
        return ""
    return '\n<p align="center"><br>\n' + "\n".join(cards) + "\n</p>\n"


def main():
    organizations = " ".join(f"org:{owner}" for owner in PROJECTS)
    opened = [
        pr for pr in search_pull_requests("open", f"-user:{AUTHOR}")
        if not pr["draft"] or (repository(pr).lower(), pr["number"]) in FEATURED_DRAFTS
    ]
    discovered_merges = search_pull_requests(
        "merged", f"-user:{AUTHOR} merged:>={DISCOVERY_START}"
    )
    eligible = eligible_repositories(opened + discovered_merges)
    featured_repos = " ".join(f"repo:{slug}" for slug in FEATURED_REPOSITORIES)
    historical_merges = (
        search_pull_requests("merged", organizations)
        + search_pull_requests("merged", featured_repos)
    )
    merged = {pr["id"]: pr for pr in historical_merges}
    merged.update(
        (pr["id"], pr) for pr in discovered_merges if repository(pr) in eligible
    )
    under_review = [
        pr for pr in opened
        if pr["id"] not in merged and repository(pr) in eligible
    ]
    images = {}
    readme = "### Open-source contributions\n" + render_grid(merged.values(), under_review, images)
    CARD_DIR.mkdir(exist_ok=True)
    for path, svg in images.items():
        path.write_text(svg, encoding="utf-8")
    for path in CARD_DIR.glob("*.svg"):
        if path not in images:
            path.unlink()
    Path("README.md").write_text(readme, encoding="utf-8")


if __name__ == "__main__":
    main()
