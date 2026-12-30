import test from "node:test";
import assert from "node:assert/strict";
import { resolveApiBase } from "./apiBase.js";

test("live site hosts call the API on the same origin", () => {
  assert.equal(resolveApiBase("www.maramedu.com", "https://api.maramedu.com/api"), "/api");
  assert.equal(resolveApiBase("maramedu.com", "https://api.maramedu.com/api"), "/api");
});

test("local and preview hosts keep the configured API URL", () => {
  assert.equal(
    resolveApiBase("localhost", "http://127.0.0.1:8010/api"),
    "http://127.0.0.1:8010/api",
  );
  assert.equal(
    resolveApiBase("karim-khaled-2.vercel.app", "https://api.maramedu.com/api"),
    "https://api.maramedu.com/api",
  );
});
