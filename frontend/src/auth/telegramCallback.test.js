import assert from "node:assert/strict";
import test from "node:test";
import {
  decodeTgAuthResult,
  readTelegramCallbackParams,
  telegramCompleteBody,
} from "./telegramCallback.js";

test("reads OIDC code from the query string", () => {
  const params = readTelegramCallbackParams(
    "?code=abc&state=xyz",
    "",
  );
  assert.equal(params.code, "abc");
  assert.equal(params.state, "xyz");
});

test("reads OIDC code from the hash when query is empty", () => {
  const params = readTelegramCallbackParams("", "#code=fromhash&state=s1");
  assert.equal(params.code, "fromhash");
  assert.equal(params.state, "s1");
});

test("reads tgAuthResult widget fallback from the hash", () => {
  const params = readTelegramCallbackParams("", "#tgAuthResult=eyJpZCI6MX0");
  assert.equal(params.tgAuthResult, "eyJpZCI6MX0");
});

test("decodes tgAuthResult JSON", () => {
  const raw = Buffer.from(
    JSON.stringify({ id: 42, first_name: "Karim", hash: "abc" }),
    "utf8",
  ).toString("base64");
  const data = decodeTgAuthResult(raw);
  assert.equal(data.id, 42);
  assert.equal(data.first_name, "Karim");
});

test("prefers OIDC code over widget in the complete body", () => {
  const body = telegramCompleteBody({
    code: "c",
    state: "s",
    widget: { id: 1 },
  });
  assert.deepEqual(body, { code: "c", state: "s" });
});
