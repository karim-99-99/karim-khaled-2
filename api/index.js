const UPSTREAM = "https://api.maramedu.com";

const HOP_BY_HOP = new Set([
  "connection",
  "content-encoding",
  "content-length",
  "host",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
]);

function headerValue(value) {
  if (Array.isArray(value)) return value.join(", ");
  return value;
}

function originalPath(req) {
  const candidates = [
    req.headers["x-forwarded-uri"],
    req.headers["x-invoke-path"],
    req.url,
  ];
  for (const candidate of candidates) {
    const raw = headerValue(candidate);
    if (!raw) continue;
    const path = raw.startsWith("http")
      ? new URL(raw).pathname + new URL(raw).search
      : raw;
    if (path.startsWith("/api/") || path === "/api" || path.startsWith("/api?")) {
      return path;
    }
  }
  const raw = headerValue(req.url) || "/api";
  return raw.startsWith("/") ? raw : `/${raw}`;
}

async function readBody(req) {
  if (req.method === "GET" || req.method === "HEAD") return undefined;
  if (req.body !== undefined && req.body !== null && req.body !== "") {
    if (Buffer.isBuffer(req.body)) return req.body;
    if (typeof req.body === "string") return req.body;
    return JSON.stringify(req.body);
  }
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  return chunks.length ? Buffer.concat(chunks) : undefined;
}

function copyResponseHeaders(upstream, res) {
  const cookies =
    typeof upstream.headers.getSetCookie === "function"
      ? upstream.headers.getSetCookie()
      : [];
  upstream.headers.forEach((value, key) => {
    const lower = key.toLowerCase();
    if (HOP_BY_HOP.has(lower) || lower === "set-cookie") return;
    res.setHeader(key, value);
  });
  if (cookies.length) res.setHeader("set-cookie", cookies);
}

module.exports = async function handler(req, res) {
  const path = originalPath(req);
  const target = `${UPSTREAM}${path.startsWith("/api") ? path : `/api${path}`}`;
  const headers = {};
  for (const [key, value] of Object.entries(req.headers || {})) {
    if (HOP_BY_HOP.has(key.toLowerCase()) || value == null) continue;
    headers[key] = headerValue(value);
  }

  const upstream = await fetch(target, {
    method: req.method,
    headers,
    body: await readBody(req),
    redirect: "manual",
  });

  res.statusCode = upstream.status;
  copyResponseHeaders(upstream, res);
  res.end(Buffer.from(await upstream.arrayBuffer()));
};
