import assert from "node:assert/strict";
import test from "node:test";
import { buildApiUrl, normalizeApiBase } from "./url.ts";

const PROD_ORIGIN = "https://atlas-backend-sage.vercel.app";
const ENDPOINTS = [
  "/api/v1/auth/register",
  "/api/v1/auth/login",
  "/api/v1/auth/refresh",
  "/api/v1/auth/logout",
  "/api/v1/users/me",
];

test("normalizeApiBase strips trailing slashes and accidental /api/v1 suffixes", () => {
  assert.equal(normalizeApiBase(PROD_ORIGIN), PROD_ORIGIN);
  assert.equal(normalizeApiBase(`${PROD_ORIGIN}/`), PROD_ORIGIN);
  assert.equal(normalizeApiBase(`${PROD_ORIGIN}/api/v1`), PROD_ORIGIN);
  assert.equal(normalizeApiBase(`${PROD_ORIGIN}/api/v1/`), PROD_ORIGIN);
  assert.equal(normalizeApiBase(`${PROD_ORIGIN}/api/v1/api/v1/`), PROD_ORIGIN);
  assert.equal(normalizeApiBase(""), "http://127.0.0.1:8000");
});

test("auth and users/me URLs contain /api/v1 exactly once for all base formats", () => {
  const bases = [
    PROD_ORIGIN,
    `${PROD_ORIGIN}/`,
    `${PROD_ORIGIN}/api/v1`,
    `${PROD_ORIGIN}/api/v1/`,
  ];

  for (const base of bases) {
    for (const endpoint of ENDPOINTS) {
      const url = buildApiUrl(base, endpoint);
      assert.equal(url, `${PROD_ORIGIN}${endpoint}`);
      const matches = url.match(/\/api\/v1/g) || [];
      assert.equal(matches.length, 1, `Expected /api/v1 exactly once in ${url}`);
    }
  }
});
