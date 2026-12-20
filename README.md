<div align="center">

<img src="frontend/public/app-icon-192.png" width="100" alt="WinterAid logo">

# WinterAid – Warmth in Motion

### Every resource. The right destination. At the right time.

A cloud-native winter relief platform that connects donors, shelters, volunteers and coordinators to make every contribution count.

[![Launch WinterAid](https://img.shields.io/badge/Launch-WinterAid-155e52?style=for-the-badge)](https://winteraid.d1ofopcilxg799.amplifyapp.com/)
[![Built on AWS](https://img.shields.io/badge/Built%20on-AWS-ff9900?style=for-the-badge)](#built-with-aws)
[![Winter Hacks](https://img.shields.io/badge/Winter%20Hacks-2026-25647d?style=for-the-badge)](https://www.wemakedevs.org/aws/winter)
[![WinterAid CI](https://github.com/orpheusdark/WinterAid/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/orpheusdark/WinterAid/actions/workflows/ci.yml)

Built by **Team CodeXora** for AWS Winter Hacks 2026.

**[Open the live application](https://winteraid.d1ofopcilxg799.amplifyapp.com/)**

[Our mission](#our-mission) · [Features](#what-we-built) · [How it works](#from-donation-to-delivery) · [Screenshots](#inside-winteraid) · [Architecture](#system-architecture) · [AWS](#built-with-aws) · [Team](#meet-team-codexora)

</div>

<img src="readme-assets/coordinator-dashboard.png" alt="WinterAid coordinator workspace showing stock, requests, deliveries and pending actions" width="100%">

## Our mission

During winter, people donate blankets, warm clothing and other essential supplies to help vulnerable communities. Yet relief teams often struggle to coordinate all the moving pieces. One shelter might urgently need blankets while another collection center has enough stock sitting unused. Volunteers may have difficulty finding suitable delivery work, and donors may never know whether their contributions reached their destination.

As a team, we wanted to address this gap between the generosity of a community and the actual delivery of relief. We built WinterAid to connect people, verified needs, available supplies and physical handovers in one place.

We wanted a donor to see what a shelter truly needs, a coordinator to make informed allocation decisions, a volunteer to carry a clearly assigned load, and a shelter to confirm the goods that actually arrived. Our goal is to help relief organizations use their limited resources more efficiently while giving communities trust in the process.

> Bring warmth. Make it count.

## What we built

| Feature | What it makes possible |
| --- | --- |
| **Multiple relief campaigns** | Create and join independent drives, each with its own members, collection points, categories, supplies, requests and deliveries. |
| **Verified shelter needs** | Publish supply requirements by category, quantity and urgency. Track committed, received and outstanding units. |
| **Donation discovery** | Browse verified shelter needs and donor offers, search by category and inspect item descriptions and photographs. |
| **Physical intake and inventory** | Count accepted goods, record rejected quantities and preserve batch references through stock movements. |
| **Intelligent allocation** | Use an integer minimum-cost flow algorithm to match available goods with shelter needs, giving priority to urgent demands and considering checked transport distances. |
| **Volunteer coordination** | Browse available deliveries, confirm carrying capacity, claim assignments and follow pickup and handover milestones. |
| **Verified delivery handovers** | Scan a one-time QR code or enter a six-digit fallback, then obtain exact receipt confirmation from the assigned shelter. |
| **Private communication** | Message coordinators about donations and communicate with authorized delivery participants. |
| **Notifications and alerts** | Receive campaign-scoped in-app updates as donations and deliveries progress. Opt-in email has an AWS-backed notification pipeline. |
| **Recognition and certificates** | Earn Warmth Points for confirmed contributions, appear in role-specific leaderboards and download personalized contribution certificates. |
| **Responsive experience** | Use a mobile-first interface, desktop workspace, Light/Dark/System themes, reduced-motion support and an installable web app with an offline status page. |

## Who WinterAid is for

| Role | What they can do |
| --- | --- |
| **Donor** | Join campaigns, discover verified requests, post goods with quantities and photos, check in at a collection point, follow donation progress and download recognition certificates. |
| **Coordinator** | Manage campaigns and member approvals, establish collection points, verify physical intake, compare allocation plans, approve deliveries, confirm pickups, reconcile stock and review activity. |
| **Shelter representative** | Propose a handover location, request essential supplies, update demand and priority, monitor expected deliveries, verify in-person handovers and confirm actual receipt. |
| **Volunteer** | Join campaigns, view available tasks, confirm capacity, collect assigned goods, mark arrival, verify handovers and earn recognition after receipt is confirmed. |

Each campaign has its own membership boundaries. Shelters and volunteers undergo campaign-specific approval before carrying out their operational responsibilities.

## From donation to delivery

The platform follows the complete journey of a physical donation, with explicit ownership and verification at every handover.

```mermaid
flowchart TD
    A[Coordinator creates a relief campaign] --> B[Configure checked collection points and shelters]
    B --> C[Donor posts a donation]
    B --> D[Shelter submits a verified request]
    C --> E[Donor checks in at the collection point]
    E --> F[Coordinator counts and accepts physical goods]
    F --> G[Available stock and batch records]
    D --> H[Priority-aware allocation optimizer]
    G --> H
    H --> I[Coordinator reviews and approves plan]
    I --> J[Volunteer claims and confirms capacity]
    J --> K[Coordinator confirms physical pickup]
    K --> L[Volunteer transports goods and marks arrival]
    L --> M[QR or six-digit handover verification]
    M --> N[Shelter confirms exact receipt]
    N --> O[Update inventory, demand and contribution history]
    O --> P[Warmth Points and contribution recognition]
```

### 1. Discover needs and offer supplies

Donors explore campaign-specific shelter requests and post items with a category, title, condition, description, quantity and optional photos. The three-step form guides the donor through item details, handover information and review. Unreceived offers can be updated or withdrawn.

### 2. Verify physical inventory

A donation pledge records an intention to give. Stock enters the allocation pool when a coordinator counts and accepts physical goods at a collection center. Accepted donations receive traceable batch identifiers that follow the individual units through reservations and deliveries.

### 3. Prioritize demand and allocate resources

Shelters submit categorized needs with Normal, High or Critical urgency. Incoming needs are reviewed against available stock and existing commitments. Coordinators can generate, compare and approve allocation plans, including bounded plans of 1–20 units when needed.

### 4. Assign volunteers and transfer custody

Eligible volunteers claim open deliveries and explicitly confirm that they can carry the assigned load. The coordinator verifies the physical pickup quantity before the goods enter transit. Expired or released claims can reopen for another volunteer, with the stock reservation preserved.

### 5. Verify the arrival and confirm receipt

Upon arrival, the assigned shelter receives a one-time QR code and six-digit fallback for applicable live deliveries. The assigned volunteer verifies the challenge in person. The shelter then confirms the exact quantity received through a separate action. This records the completed custody transfer.

Five unsuccessful verification attempts lock the challenge until a coordinator resets it. A replacement challenge invalidates the previous one.

### 6. Recognize meaningful contributions

Confirmed receipts update shelter fulfillment, donor batch balances and volunteer contribution history. Donors and volunteers earn recognition based on completed, shelter-confirmed work.

## Inside WinterAid

The screenshots below show the working application with illustrative practice and test campaign data. The quantities, names and handover codes shown are for demonstration.

### Secure and welcoming access

<img src="readme-assets/sign-in.png" alt="WinterAid sign-in screen with branded winter relief design" width="100%">

### Mobile donation and shelter workflows

<table>
  <tr>
    <th>Donor · Post an offer</th>
    <th>Shelter · Request supplies</th>
    <th>Shelter · Verify handover</th>
  </tr>
  <tr>
    <td width="33%"><img src="readme-assets/donation.jpg" alt="Mobile donation form with item category, title, description and quantity"></td>
    <td width="33%"><img src="readme-assets/shelter-requests.jpg" alt="Mobile shelter requests showing a critical need for blankets"></td>
    <td width="33%"><img src="readme-assets/handover.jpg" alt="Demonstration QR code and six-digit handover verification screen"></td>
  </tr>
</table>

### Coordinator workspace and stock history

<table>
  <tr>
    <td width="50%"><img src="readme-assets/coordinator-dark.png" alt="Coordinator dashboard in dark theme"></td>
    <td width="50%"><img src="readme-assets/stock-history.png" alt="Inventory transaction history showing before and after quantities"></td>
  </tr>
  <tr>
    <td align="center"><strong>Dark-theme workspace</strong></td>
    <td align="center"><strong>Traceable inventory changes</strong></td>
  </tr>
</table>

### Secure conversations and community recognition

<img src="readme-assets/chats.png" alt="Campaign-scoped private conversation with related donation context" width="100%">

<table>
  <tr>
    <th>Verified receipt confirmation</th>
    <th>Contributor leaderboard</th>
  </tr>
  <tr>
    <td width="50%" align="center"><img src="readme-assets/receipt.jpg" width="280" alt="Shelter confirms the counted quantity after handover verification"></td>
    <td width="50%" align="center"><img src="readme-assets/leaderboard.png" width="280" alt="Mobile leaderboard recognizing verified campaign contributions"></td>
  </tr>
</table>

### A lasting record of helping

<img src="readme-assets/certificate.png" alt="Sample WinterAid seasonal contribution certificate showing three confirmed deliveries and 28 units carried" width="100%">

## The intelligence behind allocation

WinterAid's optimizer is a deterministic implementation of **integer minimum-cost flow**, using shortest augmenting paths. It builds a graph from physically available stock, item categories, outstanding shelter requirements, urgency and checked distances between collection points and shelters.

- Stock nodes limit allocation to available inventory.
- Requirement nodes limit supplied quantities to outstanding demand after existing commitments.
- Matching edges connect compatible item categories along checked routes.
- Shortage edges carry priority-weighted penalties so that critical unmet demand takes precedence over lower-priority demand.
- Transport cost uses distance per unit as the optimization proxy.

The optimizer first favors meeting higher-priority needs, then reduces the distance-weighted cost of eligible allocations. A greedy baseline is also available for comparison. The coordinator reviews the proposed plan and approves it against the current campaign state.

For example, if a collection point has 10 blankets and two eligible shelters request blankets, with an urgent requirement of 8 and a normal requirement of 6, the optimizer prioritizes the urgent units and allocates the remaining stock according to the available routes.

```mermaid
flowchart LR
    A[Accepted stock] --> G[Integer min-cost flow]
    B[Outstanding needs] --> G
    C[Critical / High / Normal] --> G
    D[Checked road distances] --> G
    G --> P[Proposed allocations]
    G --> U[Unmet demand]
    G --> M[Distance-weighted cost]
    P --> R[Coordinator approval]
```

The implementation lives in [backend/domain/optimizer.py](backend/domain/optimizer.py), with operational rules in [backend/service.py](backend/service.py).

## Inventory, trust and accountability

Managing physical relief supplies requires accurate records even when multiple people interact with the same campaign simultaneously.

### Custody model

| Inventory state | Meaning |
| --- | --- |
| Available | Physically accepted goods ready for allocation. |
| Reserved | Goods committed to an approved delivery. |
| In transit | Goods collected by the assigned volunteer. |
| Delivered | Goods confirmed by the receiving shelter. |
| Lost or damaged | Units recorded as unavailable due to a real stock adjustment. |

The total accepted quantity is accounted for across these stock states. Donor batch references remain attached so that recognition is based on traceable, confirmed contributions.

### Consistency and concurrent operations

We use DynamoDB transactions and conditional campaign revisions to commit stock changes, delivery changes, audit events and notification records together. Idempotency keys allow an interrupted operation to be safely retried and prevent repeated requests from applying the same change twice.

Delivery transitions enforce the assigned role, current status and exact physical quantity. If shelter demand changes before pickup, a coordinator can review a repair plan and release excess reserved stock. Goods already in transit retain their custody and require coordinator review.

### Privacy and access

- Amazon Cognito verifies user identity and handles account recovery.
- Backend authorization checks campaign membership, role and access to individual records.
- Precise shelter handover locations are available to authorized participants with an operational need.
- Donation and delivery chats are restricted to the relevant participants.
- S3 images use private storage and bounded, presigned access.
- Audit history records the committed operations and stock movements for coordinator review.

## System architecture

WinterAid is a serverless application. The browser uses a React and TypeScript interface, application commands reach the Python backend through API Gateway, and DynamoDB stores the authoritative relief records.

```mermaid
flowchart TB
    U[Donors · Coordinators · Shelters · Volunteers]
    U --> WEB[React + TypeScript web app]
    HOST[AWS Amplify Hosting] --> WEB
    AUTH[Amazon Cognito] <--> WEB
    WEB --> API[Amazon API Gateway]
    API --> FN[AWS Lambda / Python]
    FN --> OPT[Integer min-cost flow optimizer]
    FN --> DB[(Amazon DynamoDB)]
    FN --> S3[(Amazon S3 private images)]
    FN -. configured maps .-> LOC[Amazon Location Service]
    DB --> STREAM[DynamoDB Streams]
    STREAM --> MAIL[Notification Lambda]
    MAIL -. opt-in email .-> SES[Amazon SES]
    MAIL --> DLQ[Amazon SQS dead-letter queue]
    EVENT[Amazon EventBridge] -. optional schedule .-> REC[Recovery Lambda]
    REC --> DB
    FN --> LOG[Amazon CloudWatch]
    MAIL --> LOG
    REC --> LOG
```

### Application layers

| Layer | Technology |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, CSS |
| Backend | Python, AWS Lambda, HTTP API |
| Data | Amazon DynamoDB, conditional writes, transactions |
| Identity | Amazon Cognito |
| Mapping | Amazon Location Service, MapLibre GL |
| QR verification | react-qr-code and ZXing browser scanner |
| Certificates | Server-generated PDF files with multilingual font support |
| Infrastructure | AWS SAM templates, AWS CloudFormation, Boto3 |
| Hosting | AWS Amplify |

## Built with AWS

We chose AWS because our application brings together authenticated people, physical inventory, concurrent operations and event-driven notifications. Its serverless services enabled us to implement these capabilities while concentrating on the winter relief workflow.

| AWS service | How we use it |
| --- | --- |
| **AWS Amplify** | Hosts the production frontend at our branded HTTPS address. |
| **AWS Lambda** | Runs the Python HTTP backend, allocation logic, notification processing and recovery operations. |
| **Amazon API Gateway** | Exposes the authenticated application HTTP API. |
| **Amazon DynamoDB** | Stores campaign-isolated records and commits inventory, delivery and audit updates transactionally. |
| **Amazon Cognito** | Provides account registration, email verification, sign-in, password recovery and session handling. |
| **Amazon S3** | Stores donation, campaign and profile images with private access controls. |
| **Amazon Location Service** | Provides the configurable map, address and route-estimation integration. |
| **DynamoDB Streams** | Triggers asynchronous processing of committed email notification records. |
| **Amazon SES** | Supports opt-in application emails once account production access is approved. |
| **Amazon SQS** | Retains exhausted notification deliveries in a dead-letter queue. |
| **Amazon EventBridge** | Supports the configurable schedule for recovering expired delivery claims. |
| **Amazon CloudWatch** | Captures Lambda application logs for operational troubleshooting. |
| **AWS CloudFormation** | Provisions and maintains the resources defined in the infrastructure template. |

### AWS open-source tooling

- **AWS Serverless Application Model (SAM)** defines serverless infrastructure, permissions, APIs and event sources.
- **Boto3, the AWS SDK for Python,** connects the Python application and deployment tooling to AWS services.

The infrastructure definition is available in [infrastructure/template.yaml](infrastructure/template.yaml).

## Community, rewards and accessibility

### Warmth Points

Donors earn one point per confirmed donated unit. Volunteers receive 10 points per shelter-confirmed delivery plus one per confirmed carried unit. Posting an offer or claiming a task does not award points. Points have no monetary value.

Campaign leaderboards recognize donors and volunteers separately, with privacy controls for those who prefer to hide their entries. Eligible users can download a personalized contribution certificate based on their confirmed receipt history.

### Built for different devices

WinterAid uses a mobile-first layout with bottom navigation on phones and a collapsible sidebar on larger screens. Users can choose Light, Dark or System appearance, and reduced-motion preferences are respected. Seasonal snowfall pauses when the application is hidden.

An installable web app and public offline page provide connection feedback. Relief commands require a live connection to keep inventory and custody data accurate.

## Quality and verification

Our testing focused on the failure modes that matter most for relief operations: incorrect stock counts, concurrent claims, duplicate requests, access to unrelated campaigns, unauthorized handovers and inaccurate receipt confirmation.

The repository includes backend unit and integration tests, automated frontend checks, browser workflow checks and AWS smoke-test scripts. The browser workflows exercise demonstration donations, shelter needs, allocation, volunteer claims, pickup, handover, receipt, community recognition and messaging.

A documented earlier validation run passed 92 backend tests, the frontend view checks and production build. A deployed two-volunteer claim race also passed. The [operations audit](WINTERAID-OPERATIONS-AUDIT.md) records testing conditions, fixes and remaining work.

## Release scope and next steps

The deployed application runs on AWS infrastructure in the Sydney region.

- General-recipient SES email delivery is subject to AWS production access. Cognito managed email supports account verification and password recovery.
- Location functionality is feature-gated. The allocation algorithm uses coordinator-checked distances, and live GPS tracking and real-time route lookup are future work.
- Scheduled claim recovery is configurable and remains disabled in the documented live configuration. Coordinators have manual recovery workflows.
- In-transit redirection, offline submission of relief operations and broader load testing are areas for future development.

We would also like to extend WinterAid with broader localization, accessibility testing on physical devices, real-time delivery presence and integrations that help relief organizations operate at greater scale.

## Explore the implementation

| Directory | Contents |
| --- | --- |
| [frontend/src](frontend/src) | User interface, screens, navigation, authentication and responsive design |
| [backend](backend) | Domain logic, storage, authorization, notifications, image handling and certificates |
| [backend/domain](backend/domain) | Allocation optimization |
| [backend/tests](backend/tests) | Operational rules and automated regression coverage |
| [infrastructure](infrastructure) | AWS serverless infrastructure definition |
| [scripts](scripts) | AWS deployment, release checks and smoke tests |
| [.github/workflows](.github/workflows) | Continuous integration checks |

Read more in the [WinterAid 2.0 design overview](WINTERAID-2.md) and [operations audit](WINTERAID-OPERATIONS-AUDIT.md).

## Meet Team CodeXora

<div align="center">

We came together for AWS Winter Hacks 2026 to turn a shared idea into a platform that helps communities coordinate winter relief.

<table>
  <tr>
    <td align="center" width="25%"><a href="https://github.com/milapbhut"><img src="readme-assets/milapbhut-avatar.png" width="100" alt="milapbhut's GitHub avatar"><br><strong>@milapbhut</strong></a></td>
    <td align="center" width="25%"><a href="https://github.com/thetrishapatel07-oss"><img src="readme-assets/thetrishapatel07-oss-avatar.png" width="100" alt="thetrishapatel07-oss's GitHub avatar"><br><strong>@thetrishapatel07-oss</strong></a></td>
    <td align="center" width="25%"><a href="https://github.com/PragatiHarsola"><img src="readme-assets/PragatiHarsola-avatar.png" width="100" alt="PragatiHarsola's GitHub avatar"><br><strong>@PragatiHarsola</strong></a></td>
    <td align="center" width="25%"><a href="https://github.com/orpheusdark"><img src="readme-assets/orpheusdark-avatar.png" width="100" alt="orpheusdark's GitHub avatar"><br><strong>@orpheusdark</strong></a></td>
  </tr>
</table>

</div>

---

<div align="center">

<img src="frontend/public/app-icon-192.png" width="50" alt="WinterAid">

**Small acts of kindness deserve a reliable path to the people who need them.**

Built with care by Team CodeXora for AWS Winter Hacks 2026.

[Explore WinterAid](https://winteraid.d1ofopcilxg799.amplifyapp.com/)

</div>
