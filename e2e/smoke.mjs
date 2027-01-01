import puppeteer from "puppeteer-core";
import fs from "fs";
import { fileURLToPath } from "url";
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
  console.error("Chrome not found. Set CHROME_PATH to chrome.exe");
  process.exit(2);
}
const USER = "e2e" + Date.now().toString().slice(-7);
let failed = 0;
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
await p.setViewport({ width: 1280, height: 1000 });
const errs = [];
p.on("pageerror", (e) => errs.push("pageerror " + e.message));
p.on("console", (m) => {
  const t = m.text();
  if (m.type() === "error" || /Content Security Policy|Refused to/.test(t))
    errs.push("console " + t.slice(0, 200));
});
p.on("response", (r) => {
  if (r.status() >= 500) errs.push("HTTP " + r.status() + " " + r.url());
});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log(...a);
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
  if (!el) throw new Error("no label " + re);
  await el.focus();
  await p.keyboard.down("Control");
  await p.keyboard.press("KeyA");
  await p.keyboard.up("Control");
  await p.keyboard.press("Backspace");
  await el.type(val);
}
async function step(n, fn) {
  try {
    await fn();
    log("OK  ", n);
  } catch (e) {
    failed++;
    log("FAIL", n, e.message.slice(0, 170));
    await p.screenshot({
      path: "e2e-fail-" + n.replace(/\W+/g, "_") + ".png",
      fullPage: true,
    });
  }
}
const resp = await p.goto(BASE, { waitUntil: "networkidle0" });
const h = resp.headers();
log(
  "headers:",
  [
    "content-security-policy",
    "x-frame-options",
    "x-content-type-options",
    "permissions-policy",
  ]
    .map((k) => k + "=" + (h[k] ? "yes" : "MISSING"))
    .join(" "),
);
await step("register", async () => {
  await clickText("[role=tab]", "^Register$");
  await typeLabel("^Username", USER);
  await typeLabel("^Email", USER + "@example.com");
  await typeLabel("^Password", "Goodpass1");
  await typeLabel("Confirm password", "Goodpass1");
  await p.waitForFunction(() =>
    /Your guide or faculty can see/.test(document.body.innerText),
  );
  await clickText("button", "Create account");
  await waitText("Save your recovery code");
  await p.click("[data-testid=recovery-code] input[type=checkbox]");
  await clickText("button", "Continue to the app");
  await waitText("Start here");
});
await step("camera + preview under CSP (blob media)", async () => {
  await clickText("nav button", "^🎤 Mock Interview");
  await waitText("Camera [(]optional[)]");
  await clickText("button", "Turn on camera");
  await waitText("Camera is ON");
  await sleep(1200);
  const ok = await p.evaluate(() => {
    const v = document.querySelector("video");
    return v && v.videoWidth > 0;
  });
  if (!ok) throw new Error("video not playing");
});
await step("timed test: timer counts, palette, auto-submit", async () => {
  await clickText("nav button", "Timed Test");
  await p.waitForSelector('select[aria-label="Test format"]');
  await p.select('select[aria-label="Test format"]', "custom");
  const mins = await p.evaluateHandle(() =>
    [...document.querySelectorAll("label")]
      .find((l) => /Minutes/.test(l.textContent))
      .querySelector("input"),
  );
  await mins.asElement().focus();
  await p.keyboard.down("Control");
  await p.keyboard.press("KeyA");
  await p.keyboard.up("Control");
  await p.keyboard.type("3");
  await clickText("button", "Start the timed test");
  await p.waitForSelector("[data-testid=timer]");
  const t1 = await p.$eval("[data-testid=timer]", (e) => e.innerText);
  await sleep(2300);
  const t2 = await p.$eval("[data-testid=timer]", (e) => e.innerText);
  log("   timer", t1.split("\\n")[0], "->", t2.split("\\n")[0]);
  await p.click("input[type=radio]");
  await clickText("button", "Mark for review");
  await clickText("button", "Next");
  await p.click("input[type=radio]");
  await p.evaluate(() => {
    window.confirm = () => true;
  });
  await clickText("button", "Submit test");
  await p.waitForSelector("[data-testid=timed-result]");
  log(
    "   ",
    await p.$eval(
      "[data-testid=timed-result]",
      (e) => e.innerText.split("\\n")[0],
    ),
  );
});
await step("resume ATS preview", async () => {
  await clickText("nav button", "Resume Analyzer");
  await p.waitForSelector("input[type=file]");
  const f = await p.$("input[type=file]");
  await f.uploadFile(
    fileURLToPath(new URL("./sample_resume.pdf", import.meta.url)),
  );
  await clickText("button", "Analyze Resume");
  await p.waitForSelector("[data-testid=ats-preview]", { timeout: 20000 });
  log(
    "   ",
    await p.$eval("[data-testid=ats-preview]", (e) =>
      e.innerText.replace(/\\n+/g, " | ").slice(0, 260),
    ),
  );
});
await step("faculty view (admin) + csv", async () => {
  await clickText("nav button", "Faculty view");
  await waitText("Readiness distribution");
  log(
    "   ",
    (await p.evaluate(() => document.body.innerText))
      .match(/Students[\\s\\S]{0,60}/)[0]
      .replace(/\\n+/g, " | "),
  );
  const csv = await p.evaluate(async () => {
    const t = localStorage.getItem("iai_token");
    const r = await fetch("/api/faculty/batch.csv", {
      headers: { Authorization: "Bearer " + t },
    });
    return [r.status, (await r.text()).split("\\n")[0]];
  });
  log("   csv", JSON.stringify(csv));
});
await step("simulation timer visible", async () => {
  await clickText("nav button", "Placement Simulation");
  await p.waitForFunction(() => {
    const s = document.querySelector('select[aria-label="Simulation role"]');
    return s && s.value;
  });
  await clickText("button", "Start the simulation");
  await p.waitForSelector("[data-testid=timer]");
  log(
    "   ",
    await p.$eval("[data-testid=timer]", (e) => e.innerText.split("\\n")[0]),
  );
});
log("console/CSP/page errors:", JSON.stringify(errs, null, 1));
await b.close();
if (failed || errs.length) {
  console.log("E2E FAILED");
  process.exit(1);
}
console.log("E2E PASSED");
