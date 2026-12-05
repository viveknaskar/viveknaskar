"""Refresh the newsletter section of README.md from the Substack feed.

Substack blocks requests from GitHub Actions runners, so the feed is fetched
through the rss2json proxy. On any failure the README is left untouched.
"""
import json
import re
import sys
import urllib.parse
import urllib.request

FEED_URL = "https://savvymonk.substack.com/feed"
PROXY_URL = "https://api.rss2json.com/v1/api.json?rss_url=" + urllib.parse.quote(FEED_URL, safe="")
README = "README.md"
START = "<!-- NEWSLETTER-POST-LIST:START -->"
END = "<!-- NEWSLETTER-POST-LIST:END -->"
MAX_POSTS = 6


def main() -> int:
    try:
        with urllib.request.urlopen(PROXY_URL, timeout=30) as resp:
            data = json.load(resp)
    except Exception as exc:
        print(f"Could not fetch the feed through the proxy: {exc}")
        return 0

    items = data.get("items") or []
    if data.get("status") != "ok" or not items:
        print(f"Proxy returned no posts (status={data.get('status')}, message={data.get('message')})")
        return 0

    lines = []
    for item in items[:MAX_POSTS]:
        title = " ".join(item["title"].split()).replace("[", "\\[").replace("]", "\\]")
        link = item["link"].split("?")[0]
        lines.append(f"- [{title}]({link})")

    with open(README, encoding="utf-8") as f:
        readme = f.read()

    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
    if not pattern.search(readme):
        print("Newsletter markers not found in README.md")
        return 1

    updated = pattern.sub(lambda _: START + "\n" + "\n".join(lines) + "\n" + END, readme)
    if updated == readme:
        print("Newsletter issues are already up to date")
        return 0

    with open(README, "w", encoding="utf-8") as f:
        f.write(updated)
    print(f"Updated the newsletter section with {len(lines)} posts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
