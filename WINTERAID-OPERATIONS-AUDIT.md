# WinterAid — Warmth in Motion

## Audit scope and architecture

The review starts at `f67000a`, the previously deployed WinterAid 2.0 release. The attachment contained a written brief and descriptions of reference screens. The new UI uses those directions and the existing WinterAid design and imagery.

React and Vite own presentation, screen state and campaign selection. Cognito authenticates requests. The API Gateway Lambda enforces membership, object scope and domain rules. DynamoDB partitions operations by campaign and commits each command against a conditional campaign revision. The same transaction persists custody updates, audit events, notifications and the idempotency record. S3 uses private, bounded, presigned image access. Amplify hosts the frontend. SES sends email under the existing account settings, and the existing recovery worker can reopen expired claims. AWS Location remains feature-flagged and disabled on the live stack.

The authoritative records are `META` for the active campaign and revision, `MEMBER` for campaign permissions, `PLEDGE` for offered and accepted donation units, `STOCK` for custody totals, `REQ` for shelter demand, `TASK` for delivery and handover status, and `EVENT` for committed operations. Contribution points derive from confirmed receipts and traceable donated batches. Chat membership and delivery access are resolved by the backend. Browser flags and navigation affect presentation only.

## Issue register

| ID | Severity | Reproduction and root cause | Correction and status |
| --- | --- | --- | --- |
| WA-01 | P0 | Record an outside receipt after the coordinator hands over an allocated delivery. The remaining need could fall below stock in custody, leaving exact confirmation blocked. | The server rejects the conflict before saving. Accepted goods in custody stay eligible for confirmation. Legacy overcommitment remains visible for coordinator reconciliation. Regression-tested. |
| WA-02 | P0 | Open the campaign overview as an unrelated member. Shelter records included their precise handover address and coordinates. Checked route existence also granted route access too broadly. | Only the coordinator, the linked shelter and volunteers currently assigned to the relevant handover receive precise data. Other readers see shelter labels and authorized aggregate needs. Regression-tested. |
| WA-03 | P1 | Submit the same plan approval concurrently. The loser of the revision race returned a stale-plan response even when the winning request used the same key. | Retry the conditional transaction by rereading its stored idempotency record. Requests with a changed snapshot still fail as stale. Tested using concurrent commits. |
| WA-04 | P1 | Approve a plan whose tasks, affected batches and records exceed the transaction budget. The optimizer had no bounded option. | Coordinators can request a separate plan limited to 1–20 units. Both models use the same limit, and approval verifies the signed-off parameters and current revision. Tested. |
| WA-05 | P1 | Receive or reserve stock, then view activity. The event text does not reveal the changed quantities. | Each new stock-changing operation captures its changed bucket counts, reference and revision with the atomic event. History is coordinator-only. Older summary records remain visible in Activity and historical quantity changes are marked unavailable. Tested. |
| WA-06 | P1 | Act on a completed campaign through its existing membership. A number of creation and intake commands checked membership without checking the campaign’s status. | Closed campaigns reject new pledges, supply requests, intake and allocation. Previously committed handovers and idempotent replays remain available. Tested. |
| WA-07 | P1 | Try to record a delivery milestone using the wrong role, current state or assignment. State validation was spread across action branches. | One transition table governs role and prerequisite state. Assignment checks, exact physical quantity, arrival and live verification remain enforced per action. Existing and new regressions cover custody and concurrency. |
| WA-08 | P1 | Record partial external receipts, then revise or cancel a request. There was no way to revise its real target and priority or cancel explicitly. | Shelters can manage their own active requests. Changes preserve units already received or committed. Cancelling preserves receipts and requires any active commitment to be resolved first. |
| WA-09 | P2 | Compare the sidebar, account menu and Profile. Profile was duplicated and embedded the campaign’s full ranking. | A single account menu opens Profile in both layouts. The workspace has a separate, searchable role-scoped leaderboard. Profile shows personal confirmed activity and links to the board. |
| WA-10 | P2 | View a delivery-related inbox update or conversation. Moving to the corresponding record was manual. | Authorized notifications and chat context link to a delivery or donation. Wide screens show conversation details beside the thread. Narrow screens open a details sheet. Failed sends retain the draft. |
| WA-11 | P2 | Browse while offline or with reduced motion. The app depended on fetch errors for connection feedback. | A browser connection indicator and public offline page provide feedback. The service worker caches only that public page. Seasonal snow is on by default, pauses when hidden and respects reduced motion. The navbar handles Light, Dark and System appearance. |
| WA-12 | P2 | Leave a campaign open or poll an inactive inbox thread. Periodic refresh could reread membership or an unchanged thread. | Active refreshes use the membership-guarded overview and fall back to account lookup if access changes. The inbox skips fetching an unchanged room and pauses polling when hidden or offline. |

## Delivery transition matrix

| Action | From → To | Actor and preconditions | Atomic result |
| --- | --- | --- | --- |
| Allocate | No task → `OPEN` | Coordinator, active campaign, current reviewed plan | Available stock becomes reserved, demand becomes committed, traceable batches are reserved, an alert is available to the destination shelter |
| Claim | `OPEN` → `CLAIMED` | Eligible volunteer confirms carrying capacity and the requirement can still support the allocation | Assignment and claim deadline saved, custody remains reserved |
| Release or expire | `CLAIMED` → `OPEN` | Assigned volunteer releases, or coordinator/recovery worker acts after the deadline | Assignment cleared, reservation retained for another volunteer |
| Repair | `OPEN` / `CLAIMED` → `OPEN` / `CANCELLED` | Coordinator reviews a current repair of excess uncollected units | Excess reserved units return to available, demand commitments and batch reservations fall, changed assignment clears |
| Confirm pickup | `CLAIMED` → `PICKED_UP` | Coordinator confirms exact count before claim expiry | Reserved stock and batches enter transit |
| Arrive | `PICKED_UP` → `ARRIVED` | Assigned volunteer | Arrival is recorded. Live tasks issue a one-time QR and six-digit fallback to the receiving shelter. |
| Verify or reset handover | `ARRIVED` → `ARRIVED` | Assigned volunteer verifies with the QR or code, or a coordinator resets a pending challenge | Verification clears both credentials. A reset replaces both credentials. Failed attempts share a limit. |
| Confirm receipt | `ARRIVED` → `COMPLETED` | The assigned shelter confirms the exact count after required verification | In-transit stock becomes delivered, requirement and batch balances update, delivery becomes eligible for recognition |

Stale or invalid state changes produce a structured conflict. Unauthorized action or record scope produces a denial. The same valid operation key returns its original result. An attempted use of that key with a different payload is rejected.

## Quantity rules

- Total received stock equals available + reserved + in-transit + delivered + lost or damaged. All balances must be nonnegative.
- A batch’s reserved + in-transit + delivered units must stay at or below its accepted quantity. Split deliveries retain batch references.
- Active remaining need is the target minus confirmed WinterAid receipts and outside receipts, floored at zero. Unallocated need is remaining need minus committed units, floored at zero. Commitments include reserved and in-custody supply.
- An outside receipt can make an uncollected reservation excessive. Repair can return that stock to available. A new outside receipt cannot consume units needed to cover goods already transferred into custody. If an older record contains an undercovered delivery, reconcile its real target with the shelter and coordinator before confirming.
- Cancelled requests have no allocatable need. Their original target and receipt history stay visible. Existing external receipts earn zero donor or volunteer points.

## Verification and release scope

Use `.venv\Scripts\python.exe -m unittest discover -s backend/tests -t backend -q`, `npm.cmd run check:views --prefix frontend` and `npm.cmd run build --prefix frontend`. `frontend/scripts/check-browser.mjs` runs the authorized workflows against an isolated fixture and supports a separate synthetic Cognito run. It exercises a real intake, inventory history, shelter requests, delivery claim and handover, inbox, the dedicated leaderboard, command search and theme persistence.

To exercise real QR decoding in the browser test, run `.venv\Scripts\python.exe backend/tests/browser_fixture.py` as the local API and set `WINTERAID_TEST_HANDOVER_QR=1` for the browser script. It feeds the displayed shelter QR through a simulated camera and checks the shelter’s separate confirmation.

| Check | Outcome |
| --- | --- |
| Backend | 92 tests passed, including concurrent approval replay, custody conflict, request cancellation and scoped shelter locations |
| Frontend | Static view checks and TypeScript/Vite build passed. The npm production dependency audit reported zero advisories. |
| Browser | Local fixture workflow and synthetic Cognito form checks passed. The coordinator home showed no page overflow at 320, 360, 390, 430, 768, 1024, 1280, 1440 and 1920 CSS pixels in both themes. |
| Offline | A production preview served the public offline page after the local server was disconnected. The service-worker cache contained only that page. |
| Performance | Chrome Lighthouse 13.9.0 on the local production sign-in screen measured 100 performance and 100 accessibility in the mobile and desktop presets. LCP was 1.8 s on mobile and 0.5 s on desktop, with CLS 0 in both. INP requires representative user interaction data and was not measured here. |

The workspace evidence folder is `artifacts/validation/winteraid-operations`. It contains before-and-after coordinator screenshots in both themes at 390 and 1440 CSS pixels, sign-in captures and the Lighthouse JSON results. Dashboard captures use the local demo fixture.

Inventory history starts recording new quantity changes at deployment. Backfilling historical deltas would require verified source records and a separate migration. Campaign snapshots and audit filters still read the complete campaign partition before returning a bounded response. Large history should be moved to an indexed, retention-aware read model when usage justifies the change. Coordinator approval of oversized full plans uses the bounded workflow above.

The installed experience can show a public offline page. Connected operations remain server-authoritative. A QR scan verifies the in-person handover. The shelter then confirms receipt separately, and eligible donors and volunteers can download a recognition certificate from Profile. Live GPS, offline handover submission, localization and WebSocket presence remain follow-ups. Maps and automatic email are governed by the current AWS flags and account access. A full security assessment, physical phone testing and independent WCAG conformance certification are separate from the implemented controls and automated checks.

For a future location pilot, 100 deliveries × 30 minutes × 2 updates per minute would produce about 6,000 position writes per month, before viewer reads, map tiles, routing, storage or transfer. Require per-assignment consent, a short retention period and server-side participant checks before enabling the capability. Use the Sydney pricing categories and account quotas to cost those traffic estimates. [Amazon Location pricing](https://aws.amazon.com/location/pricing/)

For a future real-time messaging pilot, 100,000 AppSync Event operations and 300,000 socket minutes would cost approximately US$0.124 at the posted unit rates, before transfer, Lambda or database charges. Operations include subscriber fan-out and connection traffic, so the budget must be based on events delivered rather than messages created. [AWS AppSync pricing](https://aws.amazon.com/appsync/pricing/)
