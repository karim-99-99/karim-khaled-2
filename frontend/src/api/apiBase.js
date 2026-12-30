/** On the live site, call the API through the same host the page already loaded. */
export function resolveApiBase(
  hostname = typeof window !== "undefined" ? window.location.hostname : "",
  fromEnv = typeof import.meta !== "undefined" ? import.meta.env?.VITE_API_URL : "",
) {
  if (hostname === "maramedu.com" || hostname === "www.maramedu.com") {
    return "/api";
  }
  return fromEnv || "http://127.0.0.1:8010/api";
}
