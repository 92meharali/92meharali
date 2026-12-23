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


def discover_merges():
    candidates = search_pull_requests(
        "merged", f"-user:{AUTHOR} merged:>={DISCOVERY_START}"
    )
    candidates = [
        pr for pr in candidates
        if repository(pr).split("/")[0].lower() not in {*PROJECTS, AUTHOR}
    ]
    if not candidates:
        return []

    licenses = github_api(SPDX_LICENSES, "-H", "Accept: application/vnd.github.raw+json")
    approved = {entry["licenseId"] for entry in licenses["licenses"] if entry["isOsiApproved"]}
    open_source_repos = set()
    for slug in sorted({repository(pr) for pr in candidates}):
        repo = github_api(f"repos/{slug}")
        license_info = repo["license"] or {}
        if not repo["private"] and license_info.get("spdx_id") in approved:
            open_source_repos.add(slug)
    return [pr for pr in candidates if repository(pr) in open_source_repos]


def render_section(heading, pull_requests):
    if not pull_requests:
        return ""
    groups = {}
    for pr in sorted(pull_requests, key=lambda item: item["created_at"], reverse=True):
        slug = repository(pr)
        owner, _ = slug.split("/")
        name = PROJECTS.get(owner.lower(), slug)
        url = escape(pr["html_url"], quote=True)
        title = escape(" ".join(pr["title"].splitlines())).replace("@", "&#64;")
        link = f'<a href="{url}">#{pr["number"]}</a>'
        groups.setdefault(name, []).append(f"{link} {title}")
    rows = [
        f'  <li><strong>{escape(name)}</strong><br>\n    '
        + "<br>\n    ".join(links) + "\n  </li>"
        for name, links in groups.items()
    ]
    return f"\n#### {heading}\n\n<ul>\n" + "\n".join(rows) + "\n</ul>\n"


def main():
    organizations = " ".join(f"org:{owner}" for owner in PROJECTS)
    opened = search_pull_requests("open", organizations)
    merged = search_pull_requests("merged", organizations) + discover_merges()
    merged_ids = {pr["id"] for pr in merged}
    under_review = [
        pr for pr in opened if not pr["draft"] and pr["id"] not in merged_ids
    ]
    readme = "### Open-source contributions\n"
    readme += render_section("Merged", merged)
    readme += render_section("Under review", under_review)
    Path("README.md").write_text(readme, encoding="utf-8")


if __name__ == "__main__":
    main()
