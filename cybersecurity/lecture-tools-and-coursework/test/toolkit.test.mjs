import assert from "node:assert/strict";
import test from "node:test";
import { createServer } from "node:http";
import { mkdtemp, readFile, rm, writeFile, access } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import {
  checkedUrl, digest, discover, main, normalizeEvents, panoptoAdapter,
  parseArgs, permitted, recover, scopedClient, textOnly, validateScope, validateDuration, words,
} from "../toolkit.mjs";

const recording = "https://school.example/Panopto/Pages/Viewer.aspx?id=dff6e47b-e241-43b7-856e-ae2101258817";
const adapter = panoptoAdapter(recording);
const scope = (origin = "https://school.example") => ({
  authorized: true, authorizedBy: "Local fixture owner",
  expiresAt: new Date(Date.now() + 60000).toISOString(),
  targets: [{ origin, pathPrefix: "/Panopto" }],
  actions: ["inspect", "search"], maxRequests: 10, maxBytes: 100000, delayMs: 100,
});
const event = (id, time, text, type = "MachineTranscript") => ({
  PublicId: id, Time: time, Data: text, EventTargetType: type,
});

test("tokenizes distinct Unicode words and numbers", () => {
  assert.deepEqual(words("TCP tcp café 3 it's"), ["3", "café", "it's", "tcp"]);
});
test("preserves encoded literal markup while decoding highlight entities", () => {
  assert.equal(textOnly('<b>TCP</b> &amp; &#x33; &lt;tag&gt;'), "TCP & 3 <tag>");
  assert.throws(() => textOnly("&#x110000;"));
});
test("requires explicit authorization, targets, valid actions, expiry and budgets", () => {
  for (const changes of [{ authorized: false }, { authorizedBy: "" }, { expiresAt: "2000-01-01" }, { targets: [] }, { maxRequests: 0 }, { maxBytes: 1e9 }, { delayMs: 0 }, { actions: ["exploit"] }]) {
    assert.throws(() => validateScope({ ...scope(), ...changes }));
  }
});
test("scope enforces exact origin and path segment boundaries", () => {
  permitted(scope(), `${recording}`, "inspect");
  for (const url of ["https://other.example/Panopto", "https://school.example/PanoptoOther", "https://school.example/Panopto/../admin", "https://school.example/Panopto/%252e%252e/admin", "https://school.example/Panopto/%2fadmin"]) {
    assert.throws(() => permitted(scope(), url, "inspect"));
  }
  assert.throws(() => permitted({ ...scope(), actions: ["inspect"] }, recording, "search"));
});
test("rejects embedded credentials and non-HTTP URLs", () => {
  for (const url of ["file:///tmp/a", "https://name:secret@example.com", "https://example.com/#a"]) assert.throws(() => checkedUrl(url));
});
test("requires HTTPS except for numeric loopback fixtures", () => {
  assert.throws(() => checkedUrl("http://example.com/resource"), /HTTPS is required/);
  assert.throws(() => checkedUrl("http://localhost/resource"), /HTTPS is required/);
  assert.doesNotThrow(() => checkedUrl("http://127.0.0.1/resource"));
  assert.doesNotThrow(() => checkedUrl("http://[::1]/resource"));
  assert.doesNotThrow(() => checkedUrl("https://example.com/resource"));
});
test("Panopto adapter derives correct endpoint and recording identity", () => {
  assert.equal(adapter.endpoint, "https://school.example/Panopto/Pages/Viewer/Search/Results.aspx");
  assert.equal(adapter.parameters.id, "dff6e47b-e241-43b7-856e-ae2101258817");
  assert.throws(() => panoptoAdapter("https://school.example/Panopto/Pages/Viewer.aspx?id=bad"));
});
test("full Data field is extracted instead of Caption snippet", () => {
  const row = normalizeEvents([{ ...event("one", 2, "Complete sentence."), Caption: "Complete..." }], adapter.fields);
  assert.equal(row[0].text, "Complete sentence.");
  assert.throws(() => normalizeEvents(null, adapter.fields));
  assert.throws(() => normalizeEvents([event("one", -1, "Invalid")], adapter.fields));
});
test("search expands words, deduplicates events, sorts and separates source types", async () => {
  const rows = [event("two", 20, "TCP packet"), event("one", 0, "Hello TCP"), event("slide", 1, "Slide", "OCR Output")];
  const result = await recover("hello", adapter, async () => ({ Error: false, Events: rows }));
  assert.deepEqual(result.queries.map((q) => q.query).sort(), ["hello", "packet", "tcp"]);
  assert.equal(result.events.length, 3);
  assert.deepEqual(result.events.map((row) => row.seconds), [0, 1, 20]);
  assert.equal(result.queryLimitHit, false);
  assert.equal(result.completeness, "NOT_VERIFIED");
  assert.equal(result.humanVerified, false);
});
test("generic declarative adapter supports another index schema", async () => {
  const generic = {
    endpoint: "https://example.com/index", parameters: { recording: "one" },
    queryField: "q", eventsField: "segments",
    fields: { id: "key", time: "start", text: "body", type: "kind" }, speechTypes: ["speech"],
  };
  const result = await recover("hello", generic, async () => ({
    segments: [{ key: "1", start: 0, body: "hello", kind: "speech" }],
  }));
  assert.equal(result.events[0].text, "hello");
});
test("search reports bounded closure and rejects errors/malformed inputs", async () => {
  const limited = await recover("hello", adapter, async () => ({ Error: false, Events: [event("1", 0, "new words")] }), 1);
  assert.equal(limited.queryLimitHit, true);
  await assert.rejects(recover("", adapter, async () => ({})), /nonempty/);
  await assert.rejects(recover("a", adapter, async () => ({ Error: true, Events: [] })), /reported error/);
  await assert.rejects(recover("a", adapter, async () => ({ Error: false })), /array/);
});
test("redirects, unauthorized URLs and response byte overflow fail explicitly", async () => {
  let calls = 0;
  const forbidden = scopedClient(scope(), async () => { calls++; return new Response("ok"); });
  await assert.rejects(forbidden.request("https://other.example/", "inspect"), /scope/);
  assert.equal(calls, 0);
  await assert.rejects(scopedClient(scope(), async () => new Response(null, { status: 302 })).request(recording, "inspect"), /Redirect blocked/);
  await assert.rejects(scopedClient({ ...scope(), maxBytes: 2 }, async () => new Response("large")).request(recording, "inspect"), /byte limit/);
  await assert.rejects(scopedClient(scope(), async () => new Response("no", { status: 403 })).request(recording, "inspect"), /403/);
});
test("client request budget stops additional calls and uses GET/POST only", async () => {
  const methods = [];
  const client = scopedClient({ ...scope(), maxRequests: 2 }, async (_, opts) => {
    methods.push(opts.method);
    assert.equal(opts.redirect, "manual");
    return new Response("ok");
  });
  await client.request(recording, "inspect");
  await client.request(adapter.endpoint, "search", new URLSearchParams({ q: "word" }));
  await assert.rejects(client.request(recording, "inspect"), /budget/);
  assert.deepEqual(methods, ["GET", "POST"]);
});
test("discovers caption/media/PDF references without fetching candidates", () => {
  const result = discover('<track src="captions.vtt"><a href="/a.pdf">PDF</a><source src="data:video/mp4;base64,AAA"><video src="https://name:secret@example.com/a.mp4">', recording);
  assert.equal(result.length, 2);
  assert(result[0].url.endsWith("/Pages/captions.vtt"));
});
test("CLI rejects unknown, duplicate and missing options", () => {
  assert.equal(parseArgs(["--help"]).command, "help");
  for (const args of [["explode"], ["inspect", "--url"], ["inspect", "--url", "a", "--url", "b"], ["inspect", "--unsafe", "yes"]]) assert.throws(() => parseArgs(args));
});

test("duration validation catches the original truncated-audio failure", () => {
  validateDuration(1751.350272, 1751.295438);
  assert.throws(() => validateDuration(1751.35, 8.96), /duration/);
  assert.throws(() => validateDuration(NaN, 20), /duration/);
  assert.throws(() => validateDuration(0, 0), /duration/);
});

test("local HTML ingestion persists source hashes and refuses overwrite", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "evidence-test-"));
  try {
    const file = path.join(root, "input.html");
    const out = path.join(root, "run");
    await writeFile(file, "<p>Hello &amp; class</p><script>ignore()</script>");
    await main(["ingest", "--file", file, "--out", out]);
    assert.equal((await readFile(path.join(out, "text.txt"), "utf8")).trim(), "Hello & class");
    const manifest = JSON.parse(await readFile(path.join(out, "manifest.json"), "utf8"));
    assert.equal(manifest.requests, 0);
    assert.equal(manifest.sourceSha256, digest(await readFile(file)));
    await assert.rejects(main(["ingest", "--file", file, "--out", out]), /EEXIST/);
  } finally { await rm(root, { recursive: true }); }
});

test("CLI authorized HTTP inspection and indexed search run end-to-end on a loopback fixture", async () => {
  const root = await mkdtemp(path.join(tmpdir(), "evidence-http-test-"));
  let requests = 0;
  const server = createServer((request, response) => {
    requests++;
    if (request.method === "GET") {
      response.writeHead(200, { "content-type": "text/html" });
      response.end('<track src="/Panopto/captions.vtt">');
    } else {
      request.resume();
      request.on("end", () => {
        response.writeHead(200, { "content-type": "application/json" });
        response.end(JSON.stringify({ Error: false, Events: [event("a", 0, "hello")] }));
      });
    }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  try {
    const origin = `http://127.0.0.1:${server.address().port}`;
    const auth = path.join(root, "scope.json");
    await writeFile(auth, JSON.stringify(scope(origin)));
    const url = recording.replace("https://school.example", origin);
    await main(["inspect", "--url", url, "--scope", auth, "--out", path.join(root, "inspect")]);
    const seed = path.join(root, "seed.txt");
    await writeFile(seed, "hello");
    await main(["search", "--url", url, "--scope", auth, "--seed", seed, "--out", path.join(root, "search")]);
    assert.equal(requests, 2);
    const result = JSON.parse(await readFile(path.join(root, "search", "manifest.json"), "utf8"));
    assert.equal(result.status, "complete");
    assert.equal(result.events, 1);
    assert.match(await readFile(path.join(root, "search", "speech.txt"), "utf8"), /hello/);
    const failure = path.join(root, "failed");
    await assert.rejects(main(["search", "--url", url, "--scope", auth, "--seed", seed, "--max-queries", "0", "--out", failure]), /maxQueries/);
    assert.equal(JSON.parse(await readFile(path.join(failure, "manifest.json"), "utf8")).status, "failed");
    const blocked = path.join(root, "blocked");
    await assert.rejects(main(["inspect", "--url", `${origin}/elsewhere`, "--scope", auth, "--out", blocked]), /scope/);
    await assert.rejects(access(blocked));
  } finally {
    await new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
    await rm(root, { recursive: true });
  }
});
