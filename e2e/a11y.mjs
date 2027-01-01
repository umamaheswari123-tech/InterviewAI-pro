import puppeteer from "puppeteer-core";
import fs from "fs";
import { fileURLToPath } from "url";
import { createRequire } from "module";
const require = createRequire(import.meta.url);
const axeSrc = fs.readFileSync(require.resolve("axe-core/axe.min.js"), "utf8");
const BASE = process.env.APP_URL || "http://localhost:8000";
const CHROME =
  process.env.CHROME_PATH ||
  [
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/tmp/chromium",
  ].find((x) => fs.existsSync(x));
if (!CHROME) {
  console.error("Chrome not found. Set CHROME_PATH");
  process.exit(2);
}
const USER = "ax" + Date.now().toString().slice(-7);
let total = 0;
const b = await puppeteer.launch({
  executablePath: CHROME,
  headless: true,
  args: [
    "--no-sandbox",
    "--use-fake-device-for-media-stream",
    "--use-fake-ui-for-media-stream",
  ],
});
const p = await b.newPage();
await p.setBypassCSP(true);
await p.setViewport({ width: 1280, height: 1000 });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function clickText(sel, re, t = 8000) {
  const end = Date.now() + t;
  while (Date.now() < end) {
    const ok = await p.evaluate(
      (sel, re) => {
        const r = new RegExp(re, "i");
        const el = [...document.querySelectorAll(sel)].find((e) =>
          r.test(e.textContent || e.getAttribute("aria-label") || ""),
        );
        if (el) {
          el.click();
          return true;
        }
        return false;
      },
      sel,
      re,
    );
    if (ok) return;
    await sleep(200);
  }
  throw new Error("no " + sel + " " + re);
}
async function waitText(re, t = 15000) {
  await p.waitForFunction(
    (re) => new RegExp(re, "i").test(document.body.innerText),
    { timeout: t },
    re,
  );
}
async function typeLabel(re, val) {
  const h = await p.evaluateHandle((re) => {
    const r = new RegExp(re, "i");
    const l = [...document.querySelectorAll("label")].find((l) =>
      r.test(l.textContent),
    );
    return l ? l.querySelector("input,textarea,select") : null;
  }, re);
  const el = h.asElement();
  await el.focus();
  await p.keyboard.down("Control");
  await p.keyboard.press("KeyA");
  await p.keyboard.up("Control");
  await p.keyboard.press("Backspace");
  await el.type(val);
}
const all = {};
async function audit(name) {
  await sleep(600);
  await p.evaluate((src) => {
    if (!window.axe) {
      const s = document.createElement("script");
      s.textContent = src;
      document.head.appendChild(s);
    }
  }, axeSrc);
  const r = await p.evaluate(
    async () =>
      await window.axe.run(document, {
        runOnly: {
          type: "tag",
          values: ["wcag2a", "wcag2aa", "wcag21aa", "best-practice"],
        },
      }),
  );
  const v = r.violations.map((x) => ({
    id: x.id,
    impact: x.impact,
    n: x.nodes.length,
    help: x.help,
    sample: x.nodes[0].target.join(" ").slice(0, 80),
    sum: ((x.nodes[0].any[0] && x.nodes[0].any[0].message) || "").slice(0, 110),
  }));
  all[name] = v;
  total += v.length;
  console.log(`\n## ${name}: ${v.length} rule(s) violated`);
  v.forEach((x) =>
    console.log(
      `  [${x.impact}] ${x.id} x${x.n} - ${x.help} | ${x.sample} | ${x.sum}`,
    ),
  );
}
await p.goto(BASE, { waitUntil: "networkidle0" });
await audit("login");
try {
  await clickText("[role=tab]", "^Register$");
  await audit("register");
} catch (e) {
  total++;
  console.log("STEP FAIL (counts as a failure):", e.message.slice(0, 100));
  await p.screenshot({ path: "a11y-fail.png" });
}
await typeLabel("^Username", USER);
await typeLabel("^Password", "Goodpass1");
await typeLabel("Confirm password", "Goodpass1");
await clickText("form button.primary", ".");
await waitText("Save your recovery code");
await audit("recovery code");
try {
  await p.click("[data-testid=recovery-code] input[type=checkbox]");
  await clickText("button", "Continue to the app");
  await waitText("Start here");
  await audit("home");
} catch (e) {
  total++;
  console.log("STEP FAIL (counts as a failure):", e.message.slice(0, 100));
  await p.screenshot({ path: "a11y-fail.png" });
}
try {
  await clickText("nav button", "Resume Analyzer");
  await p.waitForSelector("input[type=file]");
  await audit("resume form");
} catch (e) {
  total++;
  console.log("STEP FAIL (counts as a failure):", e.message.slice(0, 100));
  await p.screenshot({ path: "a11y-fail.png" });
}
try {
  const f = await p.$("input[type=file]");
  await f.uploadFile(
    fileURLToPath(new URL("./sample_resume.pdf", import.meta.url)),
  );
  await clickText("button", "Analyze Resume");
  await p.waitForSelector("[data-testid=ats-preview]", { timeout: 20000 });
  await audit("resume results");
} catch (e) {
  total++;
  console.log("STEP FAIL (counts as a failure):", e.message.slice(0, 100));
  await p.screenshot({ path: "a11y-fail.png" });
}
try {
  await clickText("nav button", "^🎤 Mock Interview");
  await waitText("Camera [(]optional[)]");
  await audit("mock interview setup");
} catch (e) {
  total++;
  console.log("STEP FAIL (counts as a failure):", e.message.slice(0, 100));
  await p.screenshot({ path: "a11y-fail.png" });
}
try {
  await clickText("nav button", "Timed Test");
  await p.waitForSelector('select[aria-label="Test format"]');
  await clickText("button", "Start the timed test");
  await p.waitForSelector("[data-testid=timer]");
  await audit("timed test running");
} catch (e) {
  total++;
  console.log("STEP FAIL (counts as a failure):", e.message.slice(0, 100));
  await p.screenshot({ path: "a11y-fail.png" });
}
try {
  await clickText("nav button", "Progress Dashboard");
  await p.waitForSelector("[data-testid=readiness]");
  await audit("dashboard");
} catch (e) {
  total++;
  console.log("STEP FAIL (counts as a failure):", e.message.slice(0, 100));
  await p.screenshot({ path: "a11y-fail.png" });
}
try {
  await clickText("nav button", "Faculty view");
  await waitText("Readiness distribution");
  await audit("faculty");
} catch (e) {
  total++;
  console.log("STEP FAIL (counts as a failure):", e.message.slice(0, 100));
  await p.screenshot({ path: "a11y-fail.png" });
}
try {
  await clickText("nav button", "Admin Panel");
  await waitText("Registered users|users");
  await audit("admin");
} catch (e) {
  total++;
  console.log("STEP FAIL (counts as a failure):", e.message.slice(0, 100));
  await p.screenshot({ path: "a11y-fail.png" });
}
await b.close();
console.log(
  total
    ? "\nACCESSIBILITY ISSUES FOUND: " + total
    : "\nACCESSIBILITY AUDIT PASSED (0 violations)",
);
process.exit(total ? 1 : 0);
