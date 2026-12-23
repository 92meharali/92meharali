import json
import subprocess
from html import escape
from pathlib import Path


AUTHOR = "92meharali"
PROJECTS = {
    "qiskit": ("IBM Qiskit", 30696987),
    "rizinorg": ("Rizin Cutter", 72097027),
    "nvidia": ("NVIDIA", 1728152),
    "google-deepmind": ("Google DeepMind", 8596759),
    "nasa": ("NASA", 848102),
    "microsoft": ("Microsoft", 6154722),
    "quantinuum": ("Quantinuum", 15688781),
}
# The review section features the projects specifically requested for it.
REVIEW_OWNERS = ("nvidia", "google-deepmind", "nasa", "microsoft", "quantinuum")


def search_pull_requests(status, owners):
    organizations = " ".join(f"org:{owner}" for owner in owners)
    query = f"author:{AUTHOR} is:pr is:public is:{status} {organizations}"
    response = subprocess.check_output(
        [
            "gh", "api", "--method", "GET", "--paginate", "--slurp", "search/issues",
            "-f", f"q={query}", "-f", "sort=created", "-F", "per_page=100",
        ],
        text=True,
    )
    pages = json.loads(response)
    results = [item for page in pages for item in page["items"]]
    if any(
        page["incomplete_results"] or page["total_count"] != len(results)
        for page in pages
    ):
        raise RuntimeError(f"GitHub returned incomplete {status} PR results")
    return results


def group_by_owner(pull_requests):
    grouped = {owner: [] for owner in PROJECTS}
    for pr in pull_requests:
        owner = pr["repository_url"].split("/")[-2].lower()
        grouped[owner].append(pr)
    return grouped


def render_section(heading, grouped):
    cards = []
    for owner, pull_requests in grouped.items():
        if not pull_requests:
            continue
        name, avatar = PROJECTS[owner]
        links = []
        for pr in pull_requests:
            url = escape(pr["html_url"], quote=True)
            repo = escape(pr["repository_url"].rsplit("/", 1)[1])
            title = escape(pr["title"]).replace("\n", " ").replace("|", "&#124;")
            links.append(f'<a href="{url}">{repo} #{pr["number"]}</a> · {title}')
        count = len(pull_requests)
        count_label = "PR" if count == 1 else "PRs"
        cards.append(
            '    <td width="50%" valign="top">\n'
            '      <p align="center">'
            f'<img src="https://avatars.githubusercontent.com/u/{avatar}?s=96" '
            'width="40" height="40" alt=""><br>'
            f'<strong>{name}</strong><br><sub>{count} {count_label}</sub></p>\n'
            f'      <p>{"<br>".join(links)}</p>\n'
            '    </td>'
        )
    if not cards:
        return ""
    rows = [
        "  <tr>\n" + "\n".join(cards[index:index + 2]) + "\n  </tr>"
        for index in range(0, len(cards), 2)
    ]
    return f"\n#### {heading}\n\n<table>\n" + "\n".join(rows) + "\n</table>\n"


def main():
    opened = search_pull_requests("open", REVIEW_OWNERS)
    merged = search_pull_requests("merged", PROJECTS)
    merged_ids = {pr["id"] for pr in merged}
    under_review = [
        pr for pr in opened if not pr["draft"] and pr["id"] not in merged_ids
    ]
    readme = "### Open-source contributions\n"
    readme += render_section("Merged", group_by_owner(merged))
    readme += render_section("Under review", group_by_owner(under_review))
    Path("README.md").write_text(readme, encoding="utf-8")


if __name__ == "__main__":
    main()
