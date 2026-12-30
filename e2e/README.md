# Browser smoke test (real Chrome)

Runs the app in a real Chrome with a FAKE webcam and microphone and checks: security headers (CSP), registration with recovery code,
camera preview, timed test + countdown, resume upload with ATS preview, faculty view and CSV, simulation timer.
It fails if the browser console shows any error or a Content-Security-Policy violation.

1. Start the app in another terminal:  `uvicorn api.main:app --app-dir backend --port 8000`  (use a fresh/test database if you care about your data:
   `set DATABASE_URL=sqlite:///test_e2e.db` first in PowerShell: `$env:DATABASE_URL="sqlite:///test_e2e.db"`)
2. In this folder:  `npm install`  then  `npm test`
3. If Chrome is not found, set the path:  `$env:CHROME_PATH="C:\Program Files\Google\Chrome\Application\chrome.exe"`

The first user registered in an empty database becomes admin, which the faculty-view step needs: use an empty test database.

## Accessibility audit (axe-core)
`npm run a11y` opens every main screen in Chrome and runs axe-core (WCAG 2 A/AA and best practices). It exits with an error if any rule is violated. Last result: 0 violations on 11 screens (login, register, recovery code, home, resume form and results, mock interview, timed test, dashboard, faculty, admin). Automated checks find about a third of accessibility problems: still test with the keyboard (Tab / Enter) and a screen reader.
