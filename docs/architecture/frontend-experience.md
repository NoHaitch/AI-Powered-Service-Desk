# Frontend experience

The service desk has three navigation areas built on React, Vite, Tailwind CSS, and the existing shadcn/ui preset. The [frontend guide](../../frontend/README.md) covers local operation. The [M0 API contract](m0-authentication-design.md#api-contract) and [incident requirements](../requirements/incident-intake-and-triage.md) remain authoritative for integration.

## Sitemap and current scope

| Area | Route or route family | Current experience |
| --- | --- | --- |
| Public | `/`, `/login`, `/register` | Email and password sign-in and self-service employee registration. Administrators may sign in with their username. |
| Public | `/about`, `/help` | Service overview, sample contacts, and a categorized FAQ. |
| Public | `/error/401`, `/error/403`, `/error/404`, `/error/500`, `/error/503` | Safe error views. |
| Employee | `/portal`, `/portal/tickets` | Incident actions and a paginated list of owned incidents. |
| Employee | `/portal/incidents/new`, `/portal/tickets/:id` | Live intake, updates, and incident details. |
| Employee | `/portal/catalog`, `/portal/requests/new/:service` | Browse backend-served services and try versioned request forms. Submitting and tracking service requests are planned. |
| Employee | `/portal/knowledge`, `/portal/knowledge/:article` | Backend search, category filters, and published Markdown articles served by PostgreSQL. |
| Employee and management | `/{portal,workspace}/profile` | Live identity, role labels, browser-local appearance, and sign-out. |
| Management | `/workspace` | Role-scoped aggregate dashboard. Incident records require current agent queue access. |
| L1 agent | `/workspace/queue`, `/workspace/tickets/:id` | Live oldest-first intake, prompt-review filtering, authorized detail, and triage. |
| Planned | Notifications, assignment, conversations, user administration, knowledge editing, and AI assistance | These workflows wait for the server contracts in their respective milestones. |

## Layout and design system

Public and employee pages use a responsive top bar with account and theme controls. The management area uses the existing collapsible shadcn Sidebar and a top utility bar. Ticket lists offer 10, 20, 50, or 100 rows per page on desktop and mobile, starting at 10. Changing the page size returns to page one. Ticket table headers are labels. The separate Sort dropdown controls order where offered, and L1 intake remains oldest first. Native select controls share an inset down chevron in both themes. Live incident details show the reference, status, priority, report and update time. The earlier fixture layouts illustrate activity timelines and displaying assignees near the ticket reference for later workflows.

An app-wide theme provider follows the system's light or dark preference on first visit and tracks system changes until the user chooses a theme. The header button switches directly to the opposite theme. Its hover and keyboard-focus tooltip names the next action. The user's choice is stored in the browser and applied across routes and reloads.

Public, employee, and management pages share a footer. It shows ©, the current year calculated at runtime, the author name NoHaitch, and the application name AI-Powered Service Desk. The text-only links appear in the order About, Help, and GitHub. The footer can wrap at narrow widths. GitHub links to the [project repository](https://github.com/NoHaitch/AI-Powered-Service-Desk).

The About page opens with links to sign-in and the FAQ. Its four cards cover the workflow, use cases, technology, and sample contacts. Cards stack on smaller screens and use two columns on large screens. Body paragraphs and lists are justified, with left-aligned headings and contact details. The workflow walks through employee intake, L1 triage, and requester follow-up. It also shows use cases for the catalog, knowledge base, and staff workspace. Keep the technology summary aligned with the stack and identify the synthetic development data. The contact section displays `support@example.com` and `+1 (202) 555-0147` as sample details.

Raleway, the shared shadcn theme tokens, and Remix Icons form the visual baseline. Use existing shadcn inputs, buttons, cards, menus, alerts, badges, and overlays. Use semantic status and priority colors with text labels. Keep reduced-motion support, visible focus, accessible labels, and bounded mobile table scrolling. See the [frontend design standard](../../.agents/rules/FRONTEND_DESIGN_STANDARDS.md).

## Color palette

Use blue as the brand accent, with white and neutral gray surfaces in light mode and blue-tinted near-black surfaces in dark mode. Set colors in [the shared theme tokens](../../frontend/src/index.css) and consume them through semantic utilities such as `bg-card`, `text-muted-foreground`, and `text-primary`. Keep ordinary panels, navigation, forms, and tables on solid surfaces. Reserve the shared blue gradient for the About, sign-in, and employee home headers.

| Role | Light | Dark |
| --- | --- | --- |
| Page background / work area | `#FAFBFC` / `#F5F6F8` | `#10151E` / `#131B28` |
| Card / sidebar | `#FFFFFF` / `#F7F8FA` | `#182130` / `#141E2D` |
| Body / supporting text | `#17253D` / `#4D607B` | `#EAF1FC` / `#AABBD3` |
| Primary / primary button text | `#2456C4` / `#FFFFFF` | `#8CB7FF` / `#102341` |
| Selected accent / accent text | `#E3EDFF` / `#173971` | `#293D5B` / `#E6EFFF` |
| Form control fill / border | `#FFFFFF` / `#858C96` | `#182130` / `#737C88` |
| Gradient stops | `#EAF2FF` → `#F4F7FC` → `#FCFDFF` | `#203B63` → `#182B46` → `#141E2D` |

Use blue for links, primary actions, focus rings, selected states, and intentional callouts such as the article support card. Use subtle dividers between surfaces and stronger borders and focus colors for interactive controls. Check normal text against its actual surface for at least 4.5:1 contrast, including over gradients. Keep semantic colors for ticket priority, status, and destructive actions, paired with text labels.

## Help content

The Help & FAQ page starts with a search field and an On this page navigation list that jumps to category headings. Search matches every entered term across the category name, question, and answer, regardless of case. The page shows matching questions and category links, reports when there are no matches, and restores all categories when the search is cleared. It renders one accordion per category from the [FAQ JSON](../../frontend/src/features/help/faq.json). Each category has an ID, label, and scope. Use `preview` for documented preview behavior and `sample` for fictional workplace guidance. Each entry has a stable, unique ID, a question, and a plain-text answer. Keep IDs when editing wording. Keep the source public and synthetic.

The JSON is a candidate source for the future retrieval corpus. Review and import each question and answer together as one document, retaining its entry ID, category, and scope as metadata. Use scope to keep sample workplace guidance from being presented as application policy. Ingestion and automatic answers are tracked under [M3](../roadmap.md#m3-knowledge-and-grounded-assistance).

## Service catalog

The catalog keeps a grid of cards on the neutral work surface. Use solid card fills, subtle borders, muted category badges, and blue request links. Each service page loads metadata and generates fields from the [catalog API](service-catalog.md). It explains what the request covers and what to prepare. A Fill out request form link at the top jumps to the form below the details on the same page. Request forms use the same card treatment and shared input palette.

Every service page explains when to use it, when to report an incident where relevant, and the information needed for review. A left arrow precedes the Back to service catalog link. A clock icon and the estimated processing time appear beside the service subtitle and above Open request on each catalog card. The estimate is in business days after required details and any approvals are in place. All forms require a request subject and a business justification. Additional fields vary by service.

| Service | Required additional fields | Optional or conditional fields | Typical processing time |
| --- | --- | --- | --- |
| Software access | — | Access change, application role, needed-by date | 2–3 business days |
| Shared drive access | Permission level | Folder owner or team, needed-by date | 1–2 business days |
| IT equipment | Request type, delivery or pickup location | Needed-by date | 3–5 business days |
| Mailing list access | Join or leave | — | 1–2 business days |
| Work email | Mailbox change, department or team | Needed-by date | 2–3 business days |
| VPN access | Device type, access duration | End date required for temporary access | 2–4 business days |
| Shared mailbox access | Mailbox permission | Mailbox owner or team | 1–3 business days |
| Work phone enrollment | Device ownership, setup type | — | 2–4 business days |
| New starter IT setup | Start date, department or team, work arrangement | — | 5–7 business days |

The live catalog validates answers against the latest published form and submits them as a service request. My Tickets has separate incident and service request views. The request detail shows the REQ reference, submitted answers, and private attachment downloads. Staff fulfillment and scheduling remain separate work. [Catalog contract](service-catalog.md)

## Knowledge articles
The employee navigation and article index use **Guides**. The separate **Help & FAQ** page contains quick answers.

The employee knowledge index shows a vertical list with linked article titles, categories, summaries, and last-updated dates. Use the white card surface for the light page and the near-black background surface for the dark page. Search controls follow the shared form palette. Keep the brand blue on result links. Search applies after 300 ms without typing and matches titles, summaries, categories, and article bodies. Results show ten articles per page with Previous and Next controls. Applying a new search or changing the category returns to page one.

The [knowledge API](knowledge-base.md) serves published revisions of the 18 synthetic Markdown articles in the [backend corpus directory](../../backend/app/knowledge/corpus/). Each filename supplies the article slug used in URLs. Keep the filename when revising an article. Use a flat front matter block between `---` lines containing `title`, `category`, `summary`, and `updated` in `YYYY-MM-DD` format. Update the date when published content changes. The date appears on results and article pages. An optional `service` field must match an existing catalog ID and adds the corresponding request button below the article.

The employee article uses a centered reading column on the same white or near-black page surface as the knowledge index. Article text sits directly on the page. Tables use a muted header, and the support card uses the blue-tinted secondary surface with a subtle blue border. The sticky article toolbar opens a right-side On this page overlay on desktop and mobile. Outline links indent by heading level, close the panel, and move focus to the selected heading. Section URLs can be shared. A left arrow precedes the Back to Guides link. The article body supports paragraphs, headings from `##` through `######`, flat numbered and bulleted lists, and pipe tables with a separator row and optional column alignment markers. Use the front matter title as the page heading, keep heading labels stable for shared links, and separate blocks with blank lines. Tables can scroll horizontally within the article on narrow screens. The page renders these blocks as React elements and displays raw HTML as plain text. Search includes article titles, summaries, categories, and body text. Article text comes from the current published revision. Editorial workflows are planned for M3.

Every employee article ends with a Having Issues? card. It uses the same sample email and phone number as the About page and links to the device's email and phone apps. The card provides the preview's contact option while the chat assistant is planned.

The source files can be reviewed for future RAG ingestion. Uploads, indexing, and publishing are tracked under [M3](../roadmap.md#m3-knowledge-and-grounded-assistance).

## Navigation, integration, and user flows

Use browser links, lazy-loaded feature pages, and Vite's history fallback. Show a centered spinner with an accessible loading label while a lazy route loads. Local release routing must preserve API forwarding before the SPA fallback. Revisit a declarative router when nested routes or retained navigation state justify the dependency.

The employee navigation displays Home, My Tickets, Report, Service catalog, and Guides in that order on desktop and mobile.

The account area reserves a fixed width while the session loads. It shows a placeholder until the account is known and keeps the adjacent theme control in the same position. Long display names use an ellipsis where the name is shown, with the full name in the title attribute. Profile pictures use [private browser revalidation](profile-photos.md).

### Workspace overview

The collapsed sidebar centers the brand icon in its rail and keeps the sidebar header aligned with the workspace utility bar. The overview shows ticket counts and a status chart with labeled values.

`GET /api/v1/workspace/ticket-summary` requires a current agent or administrator role. Reviewers see totals by status for their authorized L1 queue and a count of tickets assigned to them that remain open. Reviewers without current queue membership see an empty scope. Administrators see organization-wide counts grouped by ticket type and status. The endpoint returns aggregates only. Existing incident and request record permissions continue to apply. [Approved scope](../decisions/0013-workspace-statistics-scope.md)

The release checks passed 28 HTTPS Python checks and all 11 Chromium journeys. Workspace cases compared each role’s totals with PostgreSQL, exercised direct queue and ticket denials, and measured the collapsed icon alignment for both roles.

### Employee home

The home page leads with Report an incident and My Tickets. Below those actions, the ticket overview shows submitted, reviewed, and resolved counts. An incident counts as reviewed once it is triaged. Resolved incidents also count as reviewed. Submitted service requests count as awaiting review until staff fulfillment ships. The status bar groups tickets into awaiting review, reviewed and still open, and resolved. Each group has a visible count.

`GET /api/v1/portal/ticket-summary` returns the signed-in employee's totals across incidents and service requests and up to five of their most recently updated tickets. Each entry shows its current status and last update time and links to its details. The list represents the latest ticket state. Conversation response counts and historical timelines remain separate features. The dashboard includes loading, empty, and retry states.

The HTTPS suite passed 26 Python checks and seven Chromium journeys, including dashboard ownership, updated review counts, and reopening a service request from the home page. The seeded local stack also passed a Chromium check for live totals at desktop and mobile widths.

Live routes obtain identity from `/auth/me` and incident data from the API. The browser coordinates refresh across tabs using Web Locks. Role-based navigation is a UI affordance. The server enforces incident ownership and current role and queue grants. CSRF stays in memory and the credential cookies are HttpOnly. Fixture models remain as development references and are outside the live sign-in and incident routing.

1. Sign in as Maya and select **Report** from the top or mobile navigation. Submit the form, then open the report from My Tickets. Reload to confirm the stored report is still visible.
2. Sign in as Alex in a separate browser profile to review the L1 intake queue. Optionally filter for prompt review, assess impact and urgency, and complete triage.
3. Return to Maya's browser to read the new status and priority. In another profile, sign in as Jordan and confirm the incident is unavailable.
4. Open Profile & preferences to upload or remove your profile photo, review your identity, and sign out. The account menu and ticket People section show the photo or initials. [Profile photo workflow](profile-photos.md)

The report form accepts optional attachments through a file picker or drag and drop. It shows upload progress, server validation, and per-file retry and removal. The incident detail lists authorized downloads with filenames and sizes. Limits come from the backend, and the attachment controls support English and Indonesian. [Incident attachment behavior](content-storage.md#incident-report-attachments)

## Workflow decisions pending

| Workflow | Proposed first policy | Earlier fixture design |
| --- | --- | --- |
| Assignment and resolution | The [backend supports L1 self-assignment and resolution](incident-lifecycle.md) with a required resolution summary. The live UI needs integration. Review closure, reopening, reassignment, and SLA timing separately. | Show seeded assignments, status, and resolution history. Triage remains the supported transition. |
| Escalation | Allow the assigned agent to hand off to the next tier with a reason. Clear individual assignment while preserving priority and elapsed SLA time. | Escalation mutations remain unavailable. |
| Service request fulfillment | Employee requests enter the fulfillment queue as Submitted. Staff routing, approvals, and SLAs remain open. | Submit and track requests as the employee. The L1 incident queue remains incident-only. |
| Knowledge lifecycle | Decide publication, versioning, access rules, and ingestion alongside M3. | Edit and discard administrator drafts while preserving employee-visible fixture content. |

## Priorities and verification

Run frontend lint, build, Bun regression tests, and the [HTTPS feature suite](m1-authentication.md#verification-workflow) for changes to authenticated journeys. The browser suite covers sign-in, session restoration, role denials, form validation, durable incident intake, and triage. Keep pending workflows aligned with their [roadmap milestones](../roadmap.md).
