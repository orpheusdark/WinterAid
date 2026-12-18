# WinterAid 2.0

Bring warmth. Make it count.

## Architecture and audit

WinterAid uses React 19, TypeScript and Vite. The application controller owns campaign selection, session renewal, overview refreshes and idempotent commands. Screens use typed, campaign-scoped API requests. A local development API serves disposable fixtures for testing. The deployed app uses Cognito, API Gateway, Lambda, DynamoDB, private S3 uploads, SES and Amplify Hosting. Amazon Location is feature-flagged. GitHub Actions runs the backend suite, frontend view checks and build.

Before the redesign, dashboard navigation and campaign selection shared a single controller and the interface styling was spread across two CSS files. Global navigation, status colors and form layouts varied across screens. The redesign introduces an application shell, semantic theme tokens, reusable dashboard metrics and progress, responsive request lists, and shared avatars and dialogs. Feature screens load in separate bundles. The existing API contracts, authorization checks, infrastructure template and deployment scripts were preserved.

## Working in a campaign

| Role | Everyday workflow |
| --- | --- |
| Donor | Find a campaign and its checked collection center. Post goods with quantity, condition and optional photos. Drop them off and follow intake, allocation and confirmed receipt in Donations. Profile shows confirmed contributions and the donor leaderboard. |
| Volunteer | Browse available deliveries, explicitly confirm that you can carry a load, collect the checked goods, then record arrival and complete the in-person handover. My assignments and completed journeys have separate views. Profile shows verified helping points and the volunteer leaderboard. |
| Shelter | Create a supply request and filter requirements by status or priority. Follow committed quantities and fulfillment, open delivery alerts, and confirm the exact receipt after handover verification when required. Update the shelter handover location through the existing review workflow. |
| Coordinator | Create a campaign with a checked collection center and a cover image. Review member approvals, intake donations, compare allocation coverage, approve a plan, confirm physical pickup and monitor receipts. Review activity and the donor and volunteer leaderboards. |

The application has no separate administrator role. Coordinators with the existing campaign-creation permission can manage campaigns in the campaign browser. Membership and access stay campaign-specific.

## Design system

- `frontend/src/design.css` holds semantic colors, spacing, radii, elevation, typography, focus, motion and application shell styles. It loads after the existing feature styles. The heading stack prefers Manrope and the interface stack prefers Inter, with system fallbacks. There is no external font request.
- `AppShell.tsx` brings together the collapsible desktop rail, bottom navigation, campaign picker, account menu and notification entry point. `Dashboard.tsx` provides the hero, stat cards, progress, recent updates and loading skeletons. `Requests.tsx` adapts the same request data to a desktop table and expandable smaller-screen cards.
- Light, Dark and System preferences apply before the application mounts. The launch animation remains visible, respects reduced motion and releases the app after initialization. Conversations adapt to the visual viewport when a phone keyboard opens.
- Both WebP variants of the original winter-relief illustration are bundled locally. The smaller variant is used on dashboards and the larger one on desktop sign-in. The built-in ImageGen prompt follows.

> Create an original portrait 4:5 editorial illustration for WinterAid, a premium humanitarian winter-relief website. A dignified community volunteer's gloved hands neatly folding a warm honey-amber wool blanket into a deep evergreen reusable donation crate inside a winter collection centre. Close framing focused on the caring gesture, no faces, no beneficiaries, no readable text, no logos. Subtle snowfall seen through a window, quiet pine-and-glacier palette, gentle cream daylight, printmaking grain mixed with high-end editorial illustration, simple shapes and a calm human mood. Strong focal subject in center, medium-dark evergreen corners so the artwork pairs with cream type outside the image. Avoid stock-photo staging, sentimentality, religious symbols, red cross emblems and any lettering or marks.

## Verification

Run the standard checks from the repository root.

```powershell
.venv\Scripts\python.exe -m unittest discover -s backend/tests -t backend -q
npm.cmd run check:views --prefix frontend
npm.cmd run build --prefix frontend
```

For the optional Chromium workflow test, run `backend/local.py` and `npm.cmd run dev --prefix frontend` in separate sessions, then run `node frontend/scripts/check-browser.mjs`. Use `WINTERAID_BROWSER_URL` for a different local URL and `WINTERAID_CHROMIUM` to specify the browser executable. The browser test creates campaign data and messages only in the local demo API. Restart that API to clear the data. Set `WINTERAID_AUTH_BROWSER_URL` to include the optional auth interface test against a separate local frontend started with `VITE_MODE=cloud` and a test Cognito client ID. That test intercepts Cognito requests and exercises the UI with synthetic accounts and codes.

The workspace evidence is under `artifacts/validation/winteraid-2`. It includes coordinator captures at 390 and 1440 CSS pixels before and after the redesign and new sign-in captures, in Light and Dark. The dashboard images use local demo records. Lighthouse JSON preserves the audit settings, scores and diagnostics.

| Check | Result |
| --- | --- |
| Backend suite | 86 passed, covering authorization boundaries, campaign isolation, handover verification, stock accounting and scoring |
| Frontend static views and type-checked production build | Passed |
| Coordinator dashboard viewport checks | 320, 360, 390, 430, 768, 1024, 1280, 1440 and 1920 CSS pixels in both themes, with no page overflow |
| Chromium workflow, 390 CSS pixels | Passed campaign creation and switching, donation, intake, shelter requests, allocation, claim, pickup, exact delivery alert tracking, receipt, messaging, profile and theme persistence using the local API |
| Chromium account forms | Passed password visibility, sign-in error handling, sign-up, code confirmation, recovery and session handling using synthetic Cognito responses |
| Sign-in, Chrome Lighthouse 13.9.0, local production preview | Mobile default throttling and desktop preset. Performance 100 and accessibility 100 in both runs. LCP 1.8 s mobile and 0.5 s desktop. CLS 0 in both runs. |
| Coordinator dashboard, Chrome Lighthouse 13.9.0, local demo | Accessibility 100 for Light desktop and Dark mobile after fixing the metric description markup |

The Lighthouse results are automated measurements under these conditions. The application has not undergone an independent WCAG conformance audit or testing on a physical phone keyboard.

## Deployment and data boundaries

The existing Amplify deployment takes the Vite production bundle and its current Cognito and API configuration. The AWS-backed campaign, intake, allocation, messaging, community recognition and receipt rules remain authoritative. The image files and browser tests require no new AWS services.

Campaign directory cards show saved covers, status and checked collection details when provided. Dates and counts appear for the selected campaign when the authorized overview supplies them. Equivalent summaries for unopened campaigns would require an additional backend response. Active delivery tracking shows recorded milestones and timestamps. Map controls remain behind the existing flag. The application continues to use the existing in-app notification and AWS SES configuration.
