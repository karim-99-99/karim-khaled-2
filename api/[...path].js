const UPSTREAM = "https://api.maramedu.com";

function requestPath(req) {
  const raw = req.url || "/";
  if (raw.startsWith("http")) {
    const parsed = new URL(raw);
    return parsed.pathname + parsed.search;
  }
  return raw;
}

async function readBody(req) {
  if (req.method === "GET" || req.method === "HEAD") return undefined;
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  return Buffer.concat(chunks);
}

module.exports = async function handler(req, res) {
  const path = requestPath(req);
  const target = `${UPSTREAM}${path.startsWith("/api/") || path.startsWith("/api?") ? path : `/api${path.startsWith("/") ? path : `/${path}`}`}`;
  const headers = { ...req.headers };
  delete headers.host;
  delete headers.connection;
  delete headers["content-length"];

  const upstream = await fetch(target, {
    method: req.method,
    headers,
    body: await readBody(req),
    redirect: "manual",
  });

  res.statusCode = upstream.status;
  upstream.headers.forEach((value, key) => {
    const lower = key.toLowerCase();
    if (lower === "content-encoding" || lower === "transfer-encoding" || lower === "content-length") {
      return;
    }
    res.setHeader(key, value);
  });
  res.end(Buffer.from(await upstream.arrayBuffer()));
};
