#!/usr/bin/env node
// Drive the SPIKE App 3 web version (spike.legoeducation.com) in Korean, the reference for mission blocks (ADR 0006).
//   node spike-app.mjs open DIR --out OUT [--profile DIR]   open every project in DIR/expected.json, compare lines
//   node spike-app.mjs palette --out OUT [--profile DIR]    every palette block: opcode and its Korean words
// Needs the network and a global playwright with Chromium. No login. Exits 0 only when every check passed.
import { createRequire } from "node:module";
import { execSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require(path.join(execSync("npm root -g").toString().trim(), "playwright"));
const argv = process.argv.slice(2);
const opt = (name, fallback) => { const i = argv.indexOf(`--${name}`); return i > 0 ? argv[i + 1] : fallback; };
const [cmd, dir] = argv;
const out = opt("out");
if (!["open", "palette"].includes(cmd) || !out || (cmd === "open" && !dir)) {
  console.error(fs.readFileSync(new URL(import.meta.url)).toString().split("\n").slice(1, 5).join("\n"));
  process.exit(2);
}
fs.mkdirSync(out, { recursive: true });
const profile = opt("profile", path.join(out, "profile"));
const APP = "https://spike.legoeducation.com/prime/lobby/";
// Korean UI: the app follows the browser language. Its dialogs are outside the accessibility tree.
const ctx = await chromium.launchPersistentContext(profile, { viewport: { width: 1280, height: 900 }, locale: "ko-KR" });
const page = ctx.pages()[0] ?? await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));

async function lobby() {
  await page.goto(APP, { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.waitForTimeout(9000);
  await page.getByRole("button", { name: /^OK$|확인|Got it/ }).click({ timeout: 3000 }).catch(() => {});
}

// Block lines of each stack on the canvas, top to bottom: each block's own texts in on-screen order (icons are
// images, left out). A reporter in a slot (a variable, an operator) is part of the line of the block that holds it.
const canvasStacks = () => page.evaluate(() => {
  const canvas = document.querySelector(".blocklySvg > .blocklyWorkspace > .blocklyBlockCanvas");
  const isRow = (g) => g.tagName === "g" && g.classList.contains("blocklyDraggable") && !g.classList.contains("blocklyShadow")
    && !(g.getAttribute("data-shapes") || "").startsWith("reporter");
  const stacks = [];
  for (const top of canvas ? [...canvas.children].filter((g) => g.tagName === "g") : []) {
    const rows = [];
    for (const g of [top, ...top.querySelectorAll("g.blocklyDraggable")].filter(isRow)) {
      const toks = [];
      const collect = (node) => {
        for (const el of node.children) {
          if (isRow(el)) continue;
          if (el.tagName === "text") toks.push([el.getBoundingClientRect().x, el.textContent.trim()]);
          else if (el.tagName === "g") collect(el);
        }
      };
      collect(g);
      toks.sort((a, b) => a[0] - b[0]);
      const y = Math.min(...[...g.querySelectorAll(":scope > text, :scope > g > text")].map((t) => t.getBoundingClientRect().y), g.getBoundingClientRect().y);
      rows.push([y, toks.map((t) => t[1]).filter(Boolean).join(" ")]);
    }
    stacks.push(rows.sort((a, b) => a[0] - b[0]).map((r) => r[1]));
  }
  return stacks;
});

let ok = true;
if (cmd === "open") {
  // 프로젝트 열기 calls showOpenFilePicker; a replacement hands it the file, as a person picking it would.
  const expected = JSON.parse(fs.readFileSync(path.join(dir, "expected.json"), "utf8"));
  const norm = (s) => s.replace(/[↑↓↻↺▾\s]/g, "");
  const results = [];
  for (const [file, want] of Object.entries(expected)) {
    await lobby();
    const b64 = fs.readFileSync(path.join(dir, file)).toString("base64");
    await page.evaluate(([b64, name]) => {
      const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
      window.showOpenFilePicker = async () => [{ kind: "file", name, async getFile() { return new File([bytes], name); },
        async queryPermission() { return "granted"; }, async requestPermission() { return "granted"; } }];
    }, [b64, want.title]);
    await page.getByRole("button", { name: "프로젝트 열기" }).first().click();
    await page.waitForTimeout(7000);
    // The mission is the stack under its hat; any other stack must be a My Block definition (ADR 0007).
    const stacks = await canvasStacks();
    const lines = stacks.find((st) => st.length && norm(st[0]) === norm(want.lines[0])) ?? [];
    const definitions = stacks.filter((st) => st !== lines);
    const stray = definitions.filter((st) => !/정의하기$/.test(st[0] ?? ""));
    const match = !stray.length && lines.length === want.lines.length && lines.every((l, i) => norm(l) === norm(want.lines[i]));
    ok &&= match;
    await page.screenshot({ path: path.join(out, file.replace(/\.llsp3$/, ".png")) });
    results.push({ file, ok: match, app: lines, card: want.lines, definitions });
    console.log(`${match ? "ok  " : "FAIL"} ${file}`);
    for (const d of definitions) console.log(`     with ${d[0]} (${d.length} blocks)`);
    if (!match) console.log(`   app:  ${JSON.stringify(lines)}\n   card: ${JSON.stringify(want.lines)}\n   other stacks: ${JSON.stringify(stray.map((st) => st[0]))}`);
  }
  fs.writeFileSync(path.join(out, "result.json"), JSON.stringify({ results, errors }, null, 1));
  console.log(`${results.filter((r) => r.ok).length} / ${results.length} match the cards (icons: check the screenshots)`);
} else {
  // A new word-blocks project; each palette block carries its opcode in data-id.
  await lobby();
  await page.getByRole("button", { name: "새 프로젝트" }).first().click();
  await page.waitForTimeout(1500);
  await page.mouse.click(640, 367);
  await page.keyboard.type("Palette");
  await page.mouse.click(640, 465); // 워드 블록
  await page.mouse.click(640, 567); // 만들기
  await page.waitForTimeout(10000);
  const blocks = await page.evaluate(() => [...document.querySelectorAll(".blocklyFlyout .blocklyBlockCanvas > g[data-id]")]
    .map((g) => ({ opcode: g.getAttribute("data-id"), words: [...g.querySelectorAll("text")].map((t) => t.textContent.trim()).filter(Boolean).join(" | ") })));
  fs.writeFileSync(path.join(out, "palette.json"), JSON.stringify(blocks, null, 1));
  await page.screenshot({ path: path.join(out, "palette.png") });
  ok = blocks.length > 0;
  console.log(`${blocks.length} palette blocks -> ${path.join(out, "palette.json")} (words in DOM order, not screen order)`);
}
if (errors.length) console.log(`page errors: ${errors.join("; ")}`);
await ctx.close();
process.exit(ok && !errors.length ? 0 : 1);
