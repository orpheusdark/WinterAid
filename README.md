# WinterAid

**Every resource. The right destination. At the right time.**

A winter relief operations platform using global resource matching, transaction-safe inventory and verified handovers. CodeXora / AWS Winter Hacks 2026.

**Current build:** phone-first AWS app with multiple concurrent campaigns, verified signup, private messages, branded email setup and guarded repair of uncollected deliveries. Live API smoke tests passed on 17 December 2026. The live campaign starts with user-entered data; sample operations have been archived without removing users.

All deployed application capabilities use AWS services. Email notifications use DynamoDB Streams, Lambda and SES, with SQS for exhausted retries. SES production approval is pending AWS Support review; Cognito managed email handles signup verification and password recovery meanwhile. Local development tools remain on the developer machine; future deployed features must use AWS as well.

**Live app:** https://demo.d1ofopcilxg799.amplifyapp.com/

Sign in with your verified WinterAid account. Use Campaigns to join relief drives or create another drive as an administrator. Scheduled recovery remains disabled; in-transit redirection and real route lookup are not implemented.

- [Phone interface, accounts, messaging and email setup](docs/COMMUNITY_SETUP.md)
- [Start here: local setup and AWS deployment](docs/START_HERE.md)
- [First AWS deployment using your Console sign-in](docs/AWS_FIRST_DEPLOY.md)
- [Full proposed implementation plan](IMPLEMENTATION.md)
- [Test evidence and gaps](docs/TEST_REPORT.md)
- [GitHub commit workflow](docs/COMMIT_WORKFLOW.md)

```bash
# Terminal 1
python3 backend/local.py
# Terminal 2
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. No AWS credentials are required for the fictional local mode. Do not expose the local development server publicly.

## Campaign and delivery workflow

Multiple campaigns can run at the same time. Select a campaign before working; its locations, memberships, categories, inventory, requests, messages and deliveries are separate. A volunteer or shelter needs approval in each campaign. Existing users remain in their original campaign.

```mermaid
flowchart TD
 C[Coordinator creates or selects a campaign] --> L[Add checked collection points, shelters and road distances]
 L --> M[Approve volunteers and shelter representatives for this campaign]
 M --> D[Donor posts categorized goods, description and optional photos]
 D --> I[Coordinator counts physical intake and labels donor batches]
 M --> S[Verified shelter enters remaining needs and priority]
 I --> A[Coordinator reviews and approves allocation]
 S --> A
 A --> V[Volunteer claims a task and confirms carrying capacity]
 V --> P[Coordinator verifies the exact physical pickup]
 P --> T[Volunteer transports goods and marks arrival]
 T --> H[Volunteer verifies the shelter handover code in person]
 H --> R[Assigned shelter confirms the exact quantity received]
 R --> F[Inventory becomes delivered and donor earns appreciation and points]
```

A pledge does not add stock. For newly allocated live deliveries, the shelter receives a six-digit code at arrival; the assigned volunteer verifies it in person, then the shelter confirms the exact receipt. Five failed attempts lock verification until the coordinator issues a new code. Existing historical receipts remain valid. Arrival or code verification alone does not complete a delivery. Donation batches retain their IDs through allocation and physical handovers. If demand changes before pickup, the coordinator reviews a repair plan; goods already in transit retain their custody and need coordinator review.

Discover separates verified needs from donor-published goods, with search, categories, photos and item details. Donors use a three-step post form, edit or withdraw unreceived posts, and track current and previous donations. Donation conversations connect the donor and coordinators; delivery chats include only the current handover participants. Both remain campaign-scoped.

Warmth points are derived from completed receipts and accepted donor batches: one point per confirmed unit, with no posting or claiming bonus. Genuine previous receipts count automatically. Scores remain private until the donor opts into a campaign leaderboard displaying only their first name and last initial. Points have no cash value.

Delivery status changes create campaign-scoped in-app updates. Opt-in email uses AWS SES and requires production access for general recipients. SMS and external couriers are disabled; deliveries use WinterAid volunteers. Account email verification changes and profile-correction requests are available in Support. An email change updates the Cognito sign-in address; use Support to sync that verified address in any other campaign you joined. A notification worker checks the current verified address and opt-in before sending.

## Architecture

```mermaid
flowchart LR
 U[React web app] --> A[API Gateway]
 C[Amazon Cognito] --> U
 A --> L[Python Lambda]
 L --> O[Integer-flow optimizer]
 L --> D[(DynamoDB)]
 E[EventBridge optional recovery] --> R[Recovery Lambda]
 R --> D
```

Local development substitutes a thread-safe in-memory repository. The deployed Sydney stack uses Cognito, API Gateway, Lambda, DynamoDB transactions and CloudWatch, with Amplify hosting the frontend. A two-volunteer cloud claim race passed; broader load tests and scheduled recovery timing remain pending.

## Test

```bash
python3 -m unittest discover -s backend/tests -t backend -v
cd frontend && npm ci && npm run build
```

No access keys, user passwords or cloud credentials belong in Git.
