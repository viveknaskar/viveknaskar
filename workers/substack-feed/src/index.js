// Serves the SavvyMonk Substack RSS feed from Cloudflare, because Substack
// blocks requests from GitHub Actions runners. It only ever fetches this one
// feed, so it cannot be used as an open proxy.
const FEED_URL = "https://savvymonk.substack.com/feed";
const CACHE_SECONDS = 3600;
// A copy of the last good feed, served when Substack rate-limits or errors.
const LAST_GOOD_KEY = "https://substack-feed.internal/last-good";
const LAST_GOOD_SECONDS = 7 * 24 * 3600;
const ATTEMPTS = 3;

async function fetchFeed() {
  let status = 0;
  for (let attempt = 0; attempt < ATTEMPTS; attempt++) {
    if (attempt > 0) await new Promise((r) => setTimeout(r, 1000 * 2 ** attempt));
    const res = await fetch(FEED_URL, {
      headers: {
        "User-Agent": "Mozilla/5.0 (compatible; substack-feed-proxy/1.0)",
        Accept: "application/rss+xml, application/xml;q=0.9, */*;q=0.8",
      },
      // Cache successes at the edge, never errors such as 429.
      cf: { cacheTtlByStatus: { "200-299": CACHE_SECONDS, "300-599": 0 } },
    });
    if (res.ok) return { body: await res.text() };
    status = res.status;
    if (status !== 429 && status < 500) break;
  }
  return { status };
}

function feedResponse(body, method, source) {
  return new Response(method === "HEAD" ? null : body, {
    headers: {
      "Content-Type": "application/rss+xml; charset=utf-8",
      "Cache-Control": `public, max-age=${CACHE_SECONDS}`,
      "X-Feed-Source": source,
    },
  });
}

export default {
  async fetch(request, env, ctx) {
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
    }

    const cache = caches.default;
    const result = await fetchFeed();

    if (result.body) {
      const copy = new Response(result.body, {
        headers: {
          "Content-Type": "application/rss+xml; charset=utf-8",
          "Cache-Control": `public, max-age=${LAST_GOOD_SECONDS}`,
        },
      });
      ctx.waitUntil(cache.put(LAST_GOOD_KEY, copy));
      return feedResponse(result.body, request.method, "live");
    }

    const lastGood = await cache.match(LAST_GOOD_KEY);
    if (lastGood) {
      return feedResponse(await lastGood.text(), request.method, "last-good");
    }

    return new Response(`Upstream feed returned ${result.status}`, { status: 502 });
  },
};
