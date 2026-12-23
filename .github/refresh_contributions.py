import json
import subprocess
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
SIMPLE_ICONS = "https://cdn.simpleicons.org"
LOGOS = {
    "qiskit": f"{SIMPLE_ICONS}/qiskit/6929C4",
    "rizinorg": "https://raw.githubusercontent.com/rizinorg/cutter/dev/src/img/cutter.svg",
    "nvidia": f"{SIMPLE_ICONS}/nvidia/76B900",
    "google-deepmind": (
        "https://storage.googleapis.com/gdm-deepmind-com-prod-public/icons/google_deepmind_48dp.svg"
    ),
    "nasa": "https://www.nasa.gov/wp-content/themes/nasa/assets/images/nasa-logo.svg",
    "quantinuum": (
        "https://cdn.prod.website-files.com/669960f53cd73aedb80c8eea/"
        "66a27a37f62ba0a84127843e_quantinuum_favicon.png"
    ),
}
DEFAULT_LOGO = f"{SIMPLE_ICONS}/github/818B98"
HIDDEN_REPOSITORIES = {"nuqs-org/nuqs", "stfc/qiskit-machine-learning"}
BADGE_DIR = Path(".github/contribution-badges")
STATUSES = {
    "merged": ("Merged", 62, "#E7F5EE", "#176448"),
    "open": ("Under review", 91, "#F0ECFA", "#574390"),
}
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
    if status == "open":
        scopes.append("draft:false")
    elif owner not in PROJECTS:
        scopes.append(f"merged:>={DISCOVERY_START}")
    if len(repositories) == 1:
        query = pull_request_query(status, " ".join(scopes)).strip()
        return f"https://github.com/{repositories[0]}/pulls?" + urlencode({"q": query})
    scopes.extend(f"repo:{slug}" for slug in repositories)
    query = pull_request_query(status, " ".join(scopes))
    return "https://github.com/search?" + urlencode({"q": query, "type": "pullrequests"})


def status_badge(status, count, badges):
    label, base_width, background, color = STATUSES[status]
    if not count:
        background, color = "#ECEFF3", "#505C6B"
    width = base_width + 7 * (len(str(count)) - 1)
    path = BADGE_DIR / f"{status}-{count}.svg"
    badges[path] = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" '
        f'viewBox="0 0 {width} 20">\n'
        f'  <rect width="{width}" height="20" rx="10" fill="{background}"/>\n'
        f'  <text x="{width / 2}" y="13.5" text-anchor="middle" fill="{color}" '
        'font-family="Arial, Helvetica, sans-serif" font-size="10" font-weight="600">'
        f'{label} {count}</text>\n</svg>\n'
    )
    return f'<img src="{path.as_posix()}" width="{width}" height="20" alt="{count} {label.lower()}">'


def render_grid(merged, opened, badges):
    groups = {}
    for status, pull_requests in (("merged", merged), ("open", opened)):
        for pr in sorted(pull_requests, key=lambda item: item["created_at"], reverse=True):
            slug = repository(pr)
            owner = slug.split("/")[0].lower()
            name = PROJECTS.get(owner, slug)
            groups.setdefault((owner, name), {"merged": [], "open": []})[status].append(pr)

    cards = []
    ordered_groups = sorted(groups.items(), key=lambda group: -len(group[1]["merged"]))
    for (owner, name), by_status in ordered_groups:
        logo = LOGOS.get(owner, DEFAULT_LOGO)
        repositories = {repository(pr) for prs in by_status.values() for pr in prs}
        links = []
        for status, prs in by_status.items():
            url = escape(card_url(status, owner, prs, repositories), quote=True)
            links.append(f'<a href="{url}">{status_badge(status, len(prs), badges)}</a>')
        cards.append(
            '    <td valign="top" width="175">\n'
            f'      <img src="{logo}" width="20" height="20" alt="">&nbsp; '
            f'<strong>{escape(name)}</strong><br>\n'
            f'      {" ".join(links)}\n'
            '    </td>'
        )

    # GitHub shades every second row within each tbody.
    row_groups = [
        "  <tbody><tr>\n" + "\n".join(cards[index:index + 3]) + "\n  </tr></tbody>"
        for index in range(0, len(cards), 3)
    ]
    if not row_groups:
        return ""
    return "\n<table>\n" + "\n".join(row_groups) + "\n</table>\n"


def main():
    organizations = " ".join(f"org:{owner}" for owner in PROJECTS)
    opened = search_pull_requests("open", f"-user:{AUTHOR} draft:false")
    discovered_merges = search_pull_requests(
        "merged", f"-user:{AUTHOR} merged:>={DISCOVERY_START}"
    )
    eligible = eligible_repositories(opened + discovered_merges)
    merged = {pr["id"]: pr for pr in search_pull_requests("merged", organizations)}
    merged.update(
        (pr["id"], pr) for pr in discovered_merges if repository(pr) in eligible
    )
    under_review = [
        pr for pr in opened
        if not pr["draft"] and pr["id"] not in merged and repository(pr) in eligible
    ]
    badges = {}
    readme = "### Open-source contributions\n" + render_grid(merged.values(), under_review, badges)
    BADGE_DIR.mkdir(exist_ok=True)
    for path, svg in badges.items():
        path.write_text(svg, encoding="utf-8")
    for path in BADGE_DIR.glob("*.svg"):
        if path not in badges:
            path.unlink()
    Path("README.md").write_text(readme, encoding="utf-8")


if __name__ == "__main__":
    main()
