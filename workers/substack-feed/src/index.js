// Serves the SavvyMonk Substack RSS feed from Cloudflare, because Substack
// blocks requests from GitHub Actions runners. It only ever fetches this one
// feed, so it cannot be used as an open proxy.
//
// Substack also rate-limits Cloudflare at times, so a cron trigger refreshes
// the feed every 30 minutes and stores the last good copy in KV, which every
// Cloudflare location can read. Requests are served from that copy.
const FEED_URL = "https://savvymonk.substack.com/feed";
const KV_KEY = "feed";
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
    });
    if (res.ok) {
      const body = await res.text();
      if (body.includes("<item>")) return { body };
      status = 502;
      continue;
    }
    status = res.status;
    if (status !== 429 && status < 500) break;
  }
  return { status };
}

async function refresh(env) {
  const result = await fetchFeed();
  if (result.body) {
    await env.FEED.put(KV_KEY, result.body, { metadata: { fetchedAt: new Date().toISOString() } });
  }
  return result;
}

export default {
  async fetch(request, env, ctx) {
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
    }

    let { value: body, metadata } = await env.FEED.getWithMetadata(KV_KEY);
    if (!body) {
      const result = await refresh(env);
      if (!result.body) return new Response(`Upstream feed returned ${result.status}`, { status: 502 });
      body = result.body;
      metadata = { fetchedAt: new Date().toISOString() };
    }

    return new Response(request.method === "HEAD" ? null : body, {
      headers: {
        "Content-Type": "application/rss+xml; charset=utf-8",
        "Cache-Control": "public, max-age=900",
        "X-Feed-Fetched-At": metadata?.fetchedAt ?? "unknown",
      },
    });
  },

  async scheduled(controller, env, ctx) {
    const result = await refresh(env);
    if (!result.body) console.error(`Feed refresh failed with status ${result.status}`);
  },
};
