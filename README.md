# WinterAid

**Every resource. The right destination. At the right time.**

A winter relief operations platform using global resource matching, transaction-safe inventory and verified handovers. CodeXora / AWS Winter Hacks 2026.

**Current build:** phone-first AWS app with verified signup, private messages, branded email setup and guarded repair of uncollected deliveries. Live API smoke tests passed on 17 December 2026. All supplied data is fictional.

All deployed application capabilities use AWS services. Email notifications use DynamoDB Streams, Lambda and SES, with SQS for exhausted retries. SES production approval is blocked pending additional information requested by AWS Support; Cognito managed email handles signup verification and password recovery meanwhile. Local development tools remain on the developer machine; future deployed features must use AWS as well.

**Live app:** https://demo.d1ofopcilxg799.amplifyapp.com/

Sign in with the privately provisioned demo accounts. Scheduled recovery remains disabled; in-transit redirection and real route lookup are not implemented.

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
