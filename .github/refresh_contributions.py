import json
import subprocess
from html import escape
from pathlib import Path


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
DISCOVERY_START = "2026-12-23T19:28:08+00:00"
SPDX_LICENSES = "repos/spdx/license-list-data/contents/json/licenses.json?ref=v3.29.0"


def github_api(*args):
    return json.loads(subprocess.check_output(["gh", "api", *args], text=True))


def search_pull_requests(status, qualifiers):
    query = f"author:{AUTHOR} is:pr is:public is:{status} {qualifiers}"
    pages = github_api(
        "--method", "GET", "--paginate", "--slurp", "search/issues",
        "-f", f"q={query}", "-f", "sort=created", "-F", "per_page=100",
    )
    results = [item for page in pages for item in page["items"]]
    if any(
        page["incomplete_results"] or page["total_count"] != len(results)
        for page in pages
    ):
        raise RuntimeError(f"GitHub returned incomplete {status} PR results")
    return results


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


def render_section(heading, pull_requests):
    if not pull_requests:
        return ""
    groups = {}
    for pr in sorted(pull_requests, key=lambda item: item["created_at"], reverse=True):
        slug = repository(pr)
        owner = slug.split("/")[0].lower()
        name = PROJECTS.get(owner, slug)
        url = escape(pr["html_url"], quote=True)
        title = escape(" ".join(pr["title"].splitlines())).replace("@", "&#64;")
        link = f'<a href="{url}">#{pr["number"]}</a>'
        groups.setdefault((owner, name), []).append(f"{link} {title}")
    rows = [
        f'<p><img src="{LOGOS.get(owner, DEFAULT_LOGO)}" width="18" height="18" '
        f'valign="middle" alt="">&nbsp; <strong>{escape(name)}</strong><br>\n'
        + "<br>\n".join(links) + "\n</p>"
        for (owner, name), links in groups.items()
    ]
    return f"\n#### {heading}\n\n" + "\n\n".join(rows) + "\n"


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
    readme = "### Open-source contributions\n"
    readme += render_section("Merged", merged.values())
    readme += render_section("Under review", under_review)
    Path("README.md").write_text(readme, encoding="utf-8")


if __name__ == "__main__":
    main()
