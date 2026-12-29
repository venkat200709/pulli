import { createServer } from "node:http";
import { readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { extname, join, resolve } from "node:path";

const { chromium } = createRequire(import.meta.url)("playwright");
const root = resolve(import.meta.dirname, "../..");
const types = { ".html": "text/html", ".js": "text/javascript" };

const server = createServer(async (request, response) => {
  const path = join(root, new URL(request.url, "http://localhost").pathname);
  const body = await readFile(path).catch(() => null);
  response.writeHead(body ? 200 : 404, { "Content-Type": types[extname(path)] ?? "text/plain" }).end(body);
}).listen(0, "127.0.0.1");
await new Promise((done) => server.once("listening", done));

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));
await page.goto(`http://127.0.0.1:${server.address().port}/proofs/phase-0/kolam.html`);
await page.waitForSelector("body[data-ready=yes]");
const drawn = await page.$$eval("figure", (figures) =>
  figures.map((figure) => ({ label: figure.querySelector("h2").textContent, arcs: Number(figure.dataset.arcs) })));
const grain = await page.$eval("feDisplacementMap", (node) => Number(node.getAttribute("scale")));
await page.screenshot({ path: join(root, "proofs/phase-0/results/kolam.png"), fullPage: true });
await browser.close();
server.close();

const expected = [8, 12, 24, 84, 96, 236];
const ok = errors.length === 0 && grain < 0.085 && drawn.every(({ arcs }, i) => arcs === expected[i]);
await writeFile(join(root, "proofs/phase-0/results/kolam.json"), JSON.stringify({ ok, drawn, errors }, null, 2) + "\n");
console.log(JSON.stringify({ ok, drawn, errors }));
process.exit(ok ? 0 : 1);
