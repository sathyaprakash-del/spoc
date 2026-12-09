# ROIzor Studio — End-to-End UI Reference

**Scope update, 9 December 2026:** this reference documents the starter UI inspected before Media integration. The connected Media path is now described in [Media implementation](media/MEDIA_IMPLEMENTATION.md); other starter paths retain their prototype behavior.

Reviewed: 8 December 2026. Scope: the frontend prototype in `frontend/roizor-studio`.

This document describes the current UI, the complete user journey, the controls and states on each screen, the underlying frontend structure, and the areas a team will need to connect to a backend. It is a reference for building our project on top of this Studio.

Evidence comes from inspecting the running application in a separate browser context and reading the owning source files. Runtime observations and source-derived behavior are distinguished where that matters. All business data, AI responses, approvals, sandbox activity, and live activity remain simulated. Labels that mention real data describe the intended product experience; they do not establish a working integration.

## Contents

1. [Product model and navigation](#1-product-model-and-navigation)
2. [Entry routes and sign-in](#2-entry-routes-and-sign-in)
3. [New use-case setup](#3-new-use-case-setup)
4. [Studio shell and navigation rail](#4-studio-shell-and-navigation-rail)
5. [Design: library, data, and outline](#5-design-library-data-and-outline)
6. [Design: workflow canvas](#6-design-workflow-canvas)
7. [Step properties and block catalogue](#7-step-properties-and-block-catalogue)
8. [Validation and test runs](#8-validation-and-test-runs)
9. [Report screen](#9-report-screen)
10. [Runs screen](#10-runs-screen)
11. [Manage screen and lifecycle](#11-manage-screen-and-lifecycle)
12. [Assistant](#12-assistant)
13. [Templates](#13-templates)
14. [Appearance, responsive behavior, and accessibility](#14-appearance-responsive-behavior-and-accessibility)
15. [Component reference screen](#15-component-reference-screen)
16. [State and persistence](#16-state-and-persistence)
17. [Frontend implementation map](#17-frontend-implementation-map)
18. [Backend integration map](#18-backend-integration-map)
19. [Current gaps and behavior to preserve or revisit](#19-current-gaps-and-behavior-to-preserve-or-revisit)
20. [Review evidence and walkthrough checklist](#20-review-evidence-and-walkthrough-checklist)

## 1. Product model and navigation

ROIzor Studio lets someone define a business use case and compose the work as connected blocks. The business specification, graph editor, output preview, run inspection, and lifecycle management are presented as parts of the same use case.

| Concept | Meaning in this UI |
| --- | --- |
| Kind | Whether the use case reports, recommends a decision, automates an action, or optimizes a process. Determines setup fields and canvas stage names. |
| Business area | The function accountable for the outcome: Marketing, Merchandising, or Finance. |
| Subject area | A data domain within the business area, with its own gold tables, KPIs, and specialist blocks. |
| Spec | The goal, scope, owner, cadence, recipients, safety settings, and other kind-specific fields. |
| Block type | A reusable definition: title, kind, description, icon, and editable settings. |
| Step / node | One instance of a block placed on the canvas. |
| Connection / edge | A directed link between nodes, including an optional failure path. |
| Run | A simulated traversal of the current graph, or a generated sandbox/live preview. |
| Lifecycle | Draft, a derived Tested presentation, Sandbox, and Live; live use cases can be paused or switched off locally. |

```mermaid
flowchart TD
    A[Open Studio] --> B[Sign in with email]
    B --> C{Existing use case?}
    C -->|No| D[Pick kind and business area]
    D --> E[Define the use case]
    E --> F[Choose subject area]
    C -->|Yes| G[Design: edit blocks and connections]
    F --> G
    D -->|Open sample| G
    G --> H[Validate and test on sample data]
    H --> I[Report: inspect output preview]
    H --> J[Runs: inspect execution]
    G --> K[Manage: owner and readiness]
    K --> L[Sandbox preview]
    L --> M[Live state preview]
```

All stages after sign-in still execute entirely in the frontend. No scheduling, external reads, notifications, target-system writes, or model inference are performed by this prototype.

## 2. Entry routes and sign-in

| Route | Screen | Entry behavior |
| --- | --- | --- |
| `/login` | Sign-in | Email-only local session. A signed-in visitor is redirected toward the Studio. |
| `/new` | New use case | Pick the kind and define the use case. Requires a local session. |
| `/` | Studio | Requires both a local session and a saved spec; otherwise redirects to sign-in or setup. |
| `/components` | Component reference | Accessible without sign-in; loaded lazily. |

The app uses a small browser-history router. Design, Report, Runs, and Manage are modes of the Studio at `/`, rather than separate URL routes. The current implementation falls through to the Studio for other authenticated paths; there is no dedicated not-found screen.

The sign-in screen contains the ROIzor logo, the heading **Sign in to ROIzor Studio**, a **Work email** field, **Continue with email**, and a theme toggle. Empty or malformed emails produce inline feedback. Submission shows a short signing-in state, stores the normalized address locally, and derives an account name from the address.

There is no password, OAuth flow, identity verification, server session, or authorization check. **Log out** removes the local session and returns to sign-in. It does not explicitly delete the saved use-case draft.

Sources: [App](../frontend/roizor-studio/src/App.tsx), [router](../frontend/roizor-studio/src/lib/router.tsx), [Login](../frontend/roizor-studio/src/pages/Login/index.tsx), [session](../frontend/roizor-studio/src/lib/session.ts).

## 3. New use-case setup

### 3.1 Layout and progression

The setup page has the top bar, the navigation rail, a progress sidebar, the current form, and an Assistant when open. The sidebar presents four milestones:

1. **Pick a kind**.
2. **Define it**.
3. **Subject area** — completed in the Studio's left panel.
4. **Compose the flow** — completed on the canvas or from a template.

Only the first two are setup form pages. The final two milestones belong to the Studio. The page remembers the in-progress intake in browser storage.

### 3.2 Pick a kind

Four radio-style cards explain what each kind does, what it changes, and who is intended to switch it on.

| Kind | Intended behavior | Canvas stages | Activation role shown in setup |
| --- | --- | --- | --- |
| Analytics Automation | Analyse, monitor, explain; produce reports or notifications | Intake → Understand → Check → Report | The author |
| Decision Intelligence | Recommend a change for a person to approve | Sense → Decide → Approve → Act | Someone other than the author |
| Process Automation | Execute a defined action within limits | Sense → Check → Approve → Act | Admin |
| Process Optimization | Tune a process toward a KPI objective | Sense → Optimize → Approve → Act | Admin |

These role descriptions communicate the intended policy; the prototype does not enforce identities or roles.

The **Or describe it** input and **Draft it** action can infer a kind and draft fields from a sentence. This is local keyword matching. **Continue** opens the second setup page. **Skip – open the sample use case** creates the sample weekly gross-margin use case and enters the Studio.

### 3.3 Define it

Choose the business area first, then fill the fields belonging to the kind. Field groups include ownership, what the use case covers, timing and recipients, and approval/safety where applicable. A description input can also fill recognized values here.

| Kind | Main fields |
| --- | --- |
| Analytics Automation | Goal, KPIs, Analyse by, Compare with, Recipients, Channel, Frequency, Alert condition |
| Decision Intelligence | Goal, The decision, Cadence, Guardrails, Approver, If no response, Target system |
| Process Automation | Goal, The action, Change limit per run, Guardrails, Rollback plan |
| Process Optimization | Goal, Objective, Scope of records, Change limit per run, Guardrails, Rollback plan |

The form uses text fields, expanding text areas, tag inputs, and selects. For example, analytics delivery offers Email, Microsoft Teams, or Dashboard only; the decision target starts with dry-run-oriented choices.

### 3.4 Field-state language

| State | What the user sees / does |
| --- | --- |
| Needed | A required value still needs input; gold attention styling identifies it. |
| Proposed | A suggested value is available; inspect and choose **Accept**. |
| Default | A built-in initial value is available and can be changed. |
| Set | The user entered or accepted the value. |

**Continue to the Studio** requires a kind and business area. Other missing fields may be deferred to the Studio; a nearby message explains that the use case cannot validate until they are filled. Finishing setup creates a spec, starts an appropriate graph from the entered values, suggests a subject area, and asks for confirmation of that subject area in the library. The initial owner is empty.

Opening `/new` can coexist with an existing saved use case; completing a new setup or opening the sample replaces the single saved spec. There is no multi-use-case project list in this prototype.

Sources: [Onboarding](../frontend/roizor-studio/src/pages/Onboarding/index.tsx), [taxonomy](../frontend/roizor-studio/src/data/taxonomy.ts), [SpecFields](../frontend/roizor-studio/src/components/studio/SpecFields.tsx), [intake logic](../frontend/roizor-studio/src/lib/intake.ts).

## 4. Studio shell and navigation rail

The persistent top bar contains the logo, breadcrumb, editable use-case name, **Draft/Sandbox/Live · v1**, four mode tabs, **Assistant**, **Share**, and **Go live**. Renaming edits the saved use-case title. The version label is a prototype presentation, not a version-history system.

| Mode | Primary job |
| --- | --- |
| Design | Build the graph and edit its spec and settings. |
| Report | Inspect generated sample KPIs, narrative, recommendations, and provenance. |
| Runs | Inspect test activity and sandbox/live preview states. |
| Manage | Check readiness, owner, lifecycle, and stage history. |

**Share** opens a link field and **Copy link**. Clipboard copying is implemented, but the generated link does not retrieve a shared use case or grant access.

**Go live** opens a list of blockers when required values are missing. Selecting an actionable blocker returns to the relevant design field or node. When the blocker list is empty, a confirmation can update the local stage to Live.

The far-left navigation expands from icons to labeled groups:

| Group | Items | Current availability |
| --- | --- | --- |
| Ungrouped | Playground | Disabled |
| Set up | Configure, KPIs | Disabled |
| Build | Optimization studio, Automation studio | Only Optimization studio opens this prototype |
| Run & prove | Deployments, Monitor | Disabled |

The bottom of the rail has alerts, the light/dark toggle, and the account menu. Alerts show three sample notices initially; they can be dismissed for the mounted UI's lifetime. **Settings** in the account menu currently closes the menu without opening a settings screen. **Log out** is functional for the local session.

Sources: [TopBar](../frontend/roizor-studio/src/components/studio/TopBar.tsx), [IconRail](../frontend/roizor-studio/src/components/studio/IconRail.tsx), [Studio](../frontend/roizor-studio/src/pages/Studio/index.tsx).

## 5. Design: library, data, and outline

Design uses three main panes: the library on the left, workflow canvas in the center, and step properties or Assistant on the right. Dragging separators resizes the panes. A test-run panel can open below the canvas.

### 5.1 Blocks tab and subject areas

The Blocks tab first presents subject areas within the selected business area. A subject area's details explain the data domain and list its tables, KPIs, and blocks. Confirming it opens its palette. The scope header/back action lets the user change the subject area.

| Business area | Subject areas in the current sample taxonomy |
| --- | --- |
| Marketing | Campaign performance; Channel & traffic; Customer & loyalty; Promotions & offers; Email & lifecycle; Content & social |
| Merchandising | Sales & stock cover; Transfers & logistics; Pricing & promotions; Demand context |
| Finance | Margin & sales; Plan & forecast; Payments |

The scoped palette offers subject-specific blocks, **Sources**, collapsible **Core blocks**, **Output**, and a conditional **Write** section. Analytics shows that write blocks are not used for its kind. Core blocks include comparison, aggregation, joins, threshold rules, approvals, and explanation.

Interactions:

- Search blocks using the search field.
- Click a palette item to read its details in a docked panel.
- Double-click to add it after the selected step.
- Drag it onto the canvas to place it.
- Use the details panel's add action or the compact block picker as alternatives.

### 5.2 Data tab

Shows the selected subject area's gold tables and its KPI coverage, followed by **KPIs in this use case**. KPI cards identify registry IDs and indicate when a KPI is outside the selected subject area. This is catalogue metadata; there is no query editor, actual database browsing, or live table preview here.

In the Finance sample, the selected domain lists `sales_daily` and `margin_by_category`. The use-case KPI list also includes Net sales alongside Gross margin % and Margin vs plan.

### 5.3 Outline tab

**Run order** presents the ordinary workflow steps with ready/needs-input indicators. Selecting a row selects that node. **Spec** contains the use-case title, goal, owner, scope, and kind-specific fields. The foldout surfaces counts of needed and proposed values and offers **Accept all** for proposals.

The scope includes the kind, business area, approving role, and subject area. Editing the spec changes the browser-local use case. It should not be assumed that every later spec edit regenerates or synchronizes all individual block settings; inspect the corresponding node configuration as well.

Sources: [LibraryPanel](../frontend/roizor-studio/src/components/studio/LibraryPanel.tsx), [taxonomy](../frontend/roizor-studio/src/data/taxonomy.ts), [SpecFields](../frontend/roizor-studio/src/components/studio/SpecFields.tsx).

## 6. Design: workflow canvas

The canvas lays nodes out against four stage columns named for the selected kind. A trigger begins the flow; an **ON FAILURE** area represents an exception path. Wires show directed connections. A minimap helps navigate a large flow.

Each node card shows its icon, title, kind, readiness/execution state, short description, configured values or missing-input actions, and a simulated execution time when available. Selecting it opens its properties.

| Operation | UI behavior |
| --- | --- |
| Add | Drag a block in, double-click a library item, or use an add-step picker. |
| Position | Drag a node; positions snap to the canvas grid. |
| Connect | Drag the source node's right-edge port to the target, or use the properties connection selector. |
| Inspect | Select a node; a missing-setting action leads to the relevant properties. |
| Remove | Delete the selected node or connection. Removing a node removes attached connections. |
| Duplicate | Duplicate the selected step from its properties header. |
| Navigate | Pan, zoom, fit the flow, and use the minimap. |
| Recover edits | Undo and redo graph edits, including template replacement. |
| Check / simulate | Use **Validate** or **Test run**. |

The toolbar provides add, Select/Pan tools, undo/redo, fit-to-view, zoom/reset, minimap toggle, Validate, and Test run. Templates are available separately on the canvas.

### 6.1 Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `V` | Select and move |
| `H`, or hold `Space` and drag | Pan |
| `Ctrl` + scroll on Windows | Zoom |
| `+` / `-` | Zoom in / out |
| `Shift+1` | Fit the whole flow |
| `Ctrl+Z` / `Ctrl+Shift+Z` on Windows | Undo / redo |
| `Delete` | Remove selected step or connection |
| `Alt` + arrow keys | Nudge selected step; Shift increases the movement |
| `Esc` | Close properties |

The on-canvas keyboard button lists the shortcuts. Some visible shortcut labels use macOS symbols; Ctrl is used for the platform-equivalent editing shortcuts on Windows.

### 6.2 Counts and ordering

The displayed ordinary-step count excludes trigger and exception cards. The sample therefore shows **9 steps**, but its test-run breakdown contains **11 nodes**. Run ordering walks graph edges from triggers, then includes otherwise unreached nodes left to right. This is a local graph traversal, not a production orchestration engine or a full DAG validation service.

Sources: [Canvas](../frontend/roizor-studio/src/components/studio/Canvas.tsx), [CanvasToolbar](../frontend/roizor-studio/src/components/studio/CanvasToolbar.tsx), [StepNode](../frontend/roizor-studio/src/components/studio/StepNode.tsx), [useFlow](../frontend/roizor-studio/src/lib/useFlow.ts), [flow logic](../frontend/roizor-studio/src/lib/flow.ts).

## 7. Step properties and block catalogue

### 7.1 Properties panel

The right panel is one surface divided into sections:

1. Header with node name/kind and duplicate, delete, and close controls.
2. **Settings**, generated from that block type's field definitions. Missing required settings have inline guidance.
3. **About this step**: display name, description, and **Step active** toggle. Switched-off steps are skipped during simulation.
4. **Connections**: incoming/outgoing links, navigation to connected nodes, remove-link controls, and a connect-to selector.
5. **Output**, initially folded: schema and example output in code views. These are sample contracts, not captured executor output.
6. **Back / Next** navigation between graph nodes.

Supported settings controls are select, tags, number, and text. Numeric controls can define units, min/max, and increments. Requiredness is explicitly declared per field; a sensible-looking optional value is not automatically required.

### 7.2 Built-in block types

The registry contains the following reusable types. Palette availability depends on scope and kind; not every registered type appears in every library group.

| Block | Kind | Main settings / purpose |
| --- | --- | --- |
| Trigger | Trigger | Required schedule; optional time zone. Starts the flow. |
| Runs | Automated | Unattended or ask-before-run mode. |
| Browse existing data | Automated | Required table choice from sample catalogue metadata. |
| Reads 2 KPIs | Automated | KPI IDs and time window; legacy sample title. |
| Upload a file | Automated | Required file-name text. This does not upload bytes. |
| Connect a source | Automated | Required source choice: Google Drive, SharePoint, Postgres, Snowflake. No connection is established. |
| Computes the breakdown | Automated | Breakdown dimensions. |
| Compares | Automated | Required comparison baseline. |
| Aggregate | Automated | Required aggregation grain. |
| Join sources | Automated | Required join key. |
| Explains | AI step | Audience and requested word length. No model is called. |
| Checks the narrative | Check | Numeric rounding tolerance. No real fact-checking engine runs. |
| Threshold rule | Check | Percentage threshold. |
| Freshness guard | Check | Maximum data age in hours. |
| Approval | Approval | Required approver text. No human approval workflow is contacted. |
| If a figure isn't in the numbers | Exception | Failure-path description; no editable settings. |
| Records provenance | Automated | Sample provenance output; no settings. |
| Renders the report | Automated | Output format and report title. The block itself does not create a PDF. |
| Delivers the report | Automated | Required recipient tags. No email is sent. |
| Send a flag | Automated | Required channel and recipients. No notification is sent. |
| Dashboard | Automated | Required dashboard name. |
| Write to target system | Automated | Required Outbox/ERP/Pricing-engine target and dry-run/write mode. No external write is performed. |

Subject-area blocks are also generated into the registry from the taxonomy. Their types include reads, aggregation, comparison, checks, AI, approval, and delivery, with domain-specific titles and settings.

Sources: [PropertiesPanel](../frontend/roizor-studio/src/components/studio/PropertiesPanel.tsx), [block definitions](../frontend/roizor-studio/src/data/studio-mock.ts), [block details](../frontend/roizor-studio/src/lib/blockInfo.ts).

## 8. Validation and test runs

### 8.1 Validate

Validate marks the canvas as checked and selects the first enabled node needing input. Node readiness checks inspect explicitly required settings and whether a non-trigger node has an incoming connection. Gold indicators and missing-input actions help locate the problem.

This canvas action is narrower than the complete lifecycle checklist. Spec fields, owner, output availability, approval policy, and test state are handled in other readiness logic. Validation is not proof that a real executor can run the graph.

### 8.2 Test run

Test run opens the lower panel and walks the graph using a sample payload. Steps show queued, running, done, or skipped states, with simulated durations. AI steps deliberately take longer. No block implementation, database operation, model call, or outgoing delivery executes.

Skip rules from the current source:

- Switched-off nodes are skipped.
- Exception nodes are skipped with **Only runs on failure**.
- Ordinary nodes missing required settings/connections are skipped.
- A trigger may execute in a test even without a schedule because the test uses an explicit sample payload.

A completed run is **Passed** or **Passed with skips**. Run rows expand to show node sequence, kind, timing, and skip reason. Clicking a step returns to it on the canvas.

### 8.3 Lower-panel tabs

| Tab | Contents |
| --- | --- |
| Payload | Copyable sample JSON: use case, trigger schedule/time zone, fixed example dates, KPI IDs, and sample marker. |
| Triggers | Trigger configuration, schedule status, and a jump-to-step action. |
| Errors | Missing settings and connections; explains test skips and distinguishes an unset trigger's live requirement. |
| Timeline | The latest run's steps on a time axis, with done/skipped/running indicators. |
| Runs | Test history in the mounted Studio, newest first, expandable into steps. |

The panel includes its close control and a start-test action. Changing the graph stops showing the previous completed run as the current graph's execution result. Test history itself is React state and is lost when the Studio unmounts or reloads.

### 8.4 Observed sample behavior

In the weekly gross-margin sample, Validate identified the unset Trigger, Compares baseline, and Deliver recipients. A test run completed with skips: Compares and Delivers were skipped for missing settings; the failure-path node was skipped normally; the unset trigger still ran from the sample payload. This confirms a simulation only.

Sources: [useTestRuns](../frontend/roizor-studio/src/lib/useTestRuns.ts), [RunPanel](../frontend/roizor-studio/src/components/studio/RunPanel.tsx), [flow readiness](../frontend/roizor-studio/src/lib/flow.ts).

## 9. Report screen

Report explains what the current flow would produce. It derives a sample report from the use-case spec, graph, and selected period.

| Area | UI / interaction |
| --- | --- |
| Header | Use-case title, business/subject area, Week/Month/Quarter control, Export. |
| Preview/live note | Describes the displayed lifecycle presentation. All figures remain sample figures in this repository. |
| Missing-output notice | Lists gaps in what the flow can produce and offers Fix navigation. |
| KPI cards | Current values, signed changes, comparison context, and small trends; selecting one changes the main chart. |
| Trend | Area/Bars switch, Compare toggle, hover/keyboard figures, and high/low annotation. |
| Breakdowns | Top categories/channels or other dimensions, with values and changes. |
| Narrative | Sample summary and checked/not-checked presentation based on available graph steps. |
| What's changed | A compact change summary for the selected period. |
| Waiting for approval | For system-changing kinds, sample recommendation cards with Approve/Reject actions. |
| Delivery & provenance | Recipients, channel, trigger schedule, baseline, and the graph steps responsible for each report section. |

**Export** creates an actual browser download of a CSV containing the displayed sample KPI and breakdown values. It does not execute the render block or produce the PDF mentioned in sample block configuration.

Provenance buttons such as **From**, **Written by**, **Checked by**, and **Sent by** return to Design and select the responsible node. Missing nodes can show **No step yet** or a gap notice. A missing trigger schedule is shown separately from the frequency requested in the spec.

Recommendation decisions are local component interactions, not durable backend approval records. A Live badge does not replace the report generator with real data.

Sources: [ReportView](../frontend/roizor-studio/src/components/studio/ReportView.tsx), [sample report generator](../frontend/roizor-studio/src/lib/report.ts), [Dashboard primitives](../frontend/roizor-studio/src/components/studio/Dashboard.tsx), [DecisionInbox](../frontend/roizor-studio/src/components/ui/decision-inbox.tsx).

## 10. Runs screen

Runs has three summary-card tabs: **Test runs**, **Sandbox runs**, and **Live runs**. A start-test action is available. The latest finished test also feeds a **Where the time goes** breakdown and slowest-step insight.

### Test runs

Shows the number of runs, clean-pass count, average duration, run history, and timing trends when available. Expand a run to inspect nodes and navigate back to their configuration. An empty state offers **Start test run**.

### Sandbox runs

Before promotion, shows an empty state with **Go to Manage**. After local promotion, sample report logic generates the recent scheduled-slot previews and their status, counts, timing, and intended outcomes. The copy describes replaying the last six scheduled runs on real data; the implementation generates sample records and performs no replay.

### Live runs

Before going live, shows **Not live yet** and a Manage link. Once the local stage is Live, it presents the sample scheduled-run experience and report links. There is no scheduler, executor event stream, persisted run database, or actual report delivery behind it.

Source: [RunsView](../frontend/roizor-studio/src/components/studio/RunsView.tsx), [report and sandbox sample logic](../frontend/roizor-studio/src/lib/report.ts).

## 11. Manage screen and lifecycle

Four summary cards select the content area: **Lifecycle**, **Readiness**, **Owner**, and **History**. Owner corresponds to the settings section in the implementation. The screen also surfaces **What to do next**, ordering unresolved required items before recommended work.

### 11.1 Lifecycle

The visual sequence is Draft → Tested → Sandbox → Live. It offers **Start a test run**, **Promote to sandbox**, or **Go live** according to the current presentation and blockers. Live adds pause/resume and switch-off actions. Switching off returns the saved stage to Draft.

Only Draft, Sandbox, and Live are stored stage values. Tested is derived from the in-memory test result. Stage-change timestamps and history entries are saved locally. There is no real deployment or scheduled-job operation.

### 11.2 Readiness

| Check | Classified in the checklist |
| --- | --- |
| The spec is complete | Required |
| A subject area is picked | Recommended |
| Every step is set up | Required |
| It sends its results / writes or sends results | Required |
| Nothing is written without approval, for system-changing kinds | Required |
| The AI narrative is checked, when an explanation exists | Recommended |
| It has an owner | Required |
| A test run passed | Recommended |

Fix actions open the appropriate design node, Outline/spec field, subject-area chooser, block library, or test runner.

Important implementation distinction: the checklist and the Go-live blocker list are separate calculations. The blocker list currently checks needed spec fields, enabled node configuration, owner, and certain write/approval conditions. Some checks labeled Required in the checklist, such as output existence, are not independently enforced by that blocker list. Do not treat either UI indicator as backend policy enforcement.

### 11.3 Owner and settings

Allows owner editing and summarizes schedule, recipients, kind, and version. **Edit the spec** returns to the design specification. The schedule comes from the trigger node, rather than merely from the setup frequency text.

### 11.4 History

Displays creation and local lifecycle events newest first. It is not a full graph-edit audit trail or an immutable server log.

Sources: [ManageView](../frontend/roizor-studio/src/components/studio/ManageView.tsx), [lifecycle rules](../frontend/roizor-studio/src/lib/lifecycle.ts), [Studio actions](../frontend/roizor-studio/src/pages/Studio/index.tsx).

## 12. Assistant

The sparkle/Assistant action is available during setup and throughout the Studio. In Design it shares the right side with the selected step's properties; where both are available, **Step / Assistant** switches the content. Narrow layouts overlay the panel instead of allocating a permanent third pane.

The panel includes conversation messages, contextual suggestions, a text composer, Ask, and proposed-action buttons. It can display inspection/tool-style cards and application feedback. Enter submits; Shift+Enter creates a new line.

| Context | Example capabilities |
| --- | --- |
| Setup | Explain kinds/business areas/fields, draft recognized values, suggest missing input, open the sample. |
| Design | Explain the graph or selected step, find missing values, propose configuration or graph edits, validate, and suggest approval placement. |
| Report / Runs / Manage | Explain the current page and readiness or direct the user to relevant graph/spec information. |

Suggestions include **What's on this page?**, **Which steps need input?**, **Fix what's missing**, **Explain this flow**, and **Is it ready to go live?** Contextual questions can refer to the selected node.

The current engines use local keyword/phrase matching and graph inspection. They do not call an LLM. Proposed changes are applied through explicit user actions; graph edits can be undone. Capability text and responses should be revisited when connecting a real model so that the UI reflects actual tool results.

Sources: [AssistantPanel](../frontend/roizor-studio/src/components/studio/AssistantPanel.tsx), [Studio assistant engine](../frontend/roizor-studio/src/lib/assistant.ts), [setup assistant engine](../frontend/roizor-studio/src/lib/setupAssistant.ts).

## 13. Templates

**Templates** opens **Start from a template** on the canvas. Cards are grouped by kind, mark the current kind/area, show a description and step count, and offer **Use**.

| Template | Kind | Business area |
| --- | --- | --- |
| Weekly gross margin report | Analytics Automation | Finance |
| Campaign overspend alert | Analytics Automation | Marketing |
| Paid social bounce watch | Analytics Automation | Marketing |
| Stuck stock: transfer, discount or wait | Decision Intelligence | Merchandising |
| Email send-time tuning | Process Optimization | Marketing |

Using a template replaces the graph; undo restores the previous canvas. It does not constitute a new saved project or a guaranteed update of the whole spec. The current Studio loader updates subject-area selection when the template belongs to the spec's business area, while preserving the surrounding spec/kind. Cross-kind template availability therefore needs deliberate product decisions when adapting this prototype.

Sources: [template definitions](../frontend/roizor-studio/src/data/taxonomy.ts), [Canvas template picker](../frontend/roizor-studio/src/components/studio/Canvas.tsx), [Studio template loading](../frontend/roizor-studio/src/pages/Studio/index.tsx).

## 14. Appearance, responsive behavior, and accessibility

The UI uses bundled Inter, Lucide icons, and affectUI primitives. Brand and semantic colors are centralized in the light/dark token sets. Purple identifies actions, selection, and AI; gold identifies required attention and the STUDIO badge. Panels/cards use 12px corners and controls generally 10px.

The theme initially follows the operating system. A manual selection is stored locally; selecting the system's current theme clears the override and resumes system following. The dark mode applies a class to the root element and swaps tokens.

Source-derived responsive behavior includes:

- At widths up to 1100px, properties and Assistant use overlays rather than taking permanent canvas space.
- Setup's Assistant starts open on sufficiently wide screens, using a 1280px initial-open check.
- The rail can collapse to icons; the default differs between setup and Studio until the user saves a preference.
- Dashboard grids and lifecycle/action layouts reduce columns at narrower breakpoints.
- Separators let desktop users resize panes.

Accessibility features include labeled regions, tabs/radio groups, focus styles, field errors, status messages, keyboard-operable controls, tooltip labels, and chart keyboard interaction. Fix navigation attempts to focus the destination field and opens folded spec sections when needed.

The README sets contrast targets of 4.5:1 for text and 3:1 for field edges, wires, ports, and focus indicators. These are design requirements, not the results of a full accessibility audit. This review did not perform exhaustive mobile, zoom, assistive-technology, or pixel-level contrast testing.

Sources: [theme](../frontend/roizor-studio/src/lib/theme.ts), [rail preferences](../frontend/roizor-studio/src/lib/rail.ts), [tokens](../frontend/roizor-studio/src/styles/tokens.css), [layout](../frontend/roizor-studio/src/styles/layout.css), [README](../frontend/roizor-studio/README.md).

## 15. Component reference screen

`/components` is an unlinked reference route for developers. It has a component navigation list, affectUI examples, and Studio-specific parts. It is not the business user's workflow and does not require sign-in.

The examples cover primitives such as avatars, badges, breadcrumbs, buttons, cards, code blocks, empty states, icon buttons, number inputs, popovers/profile menus, notifications, resizable panes, scroll areas, segmented controls, switches, tags, text controls, and tooltips. Studio examples include palette items/groups, panel sections/headers, stage headers, step cards, kind tiles/statuses, block pickers/details, subject details, spec fields, KPI cards, flow rows, and rail buttons.

States include default, selected, disabled, loading, empty, error, missing input, off, running, done, skipped, hover, and keyboard focus where relevant. Use this screen when introducing or changing a shared visual pattern.

Source: [Components page](../frontend/roizor-studio/src/pages/Components/index.tsx).

## 16. State and persistence

| State | Storage / lifetime | Practical consequence |
| --- | --- | --- |
| Signed-in email | `localStorage`, `roizor-session` | Remains until logout or site-data deletion; no trusted identity boundary. |
| Intake and saved spec/graph | `localStorage`, `roizor-usecase` | One browser-local use case; no collaboration or server recovery. |
| Theme override | `localStorage`, `roizor-theme` | Appearance persists for the origin unless following system. |
| Rail preference | `localStorage`, `roizor-rail` | Open/closed choice persists. |
| Current mode, selection, undo/redo | React state | Does not form durable editing history across reloads. |
| Test runs and Tested presentation | React state | Lost when Studio unmounts/reloads. |
| Assistant chat | React state | No server conversation history. |
| Dismissed notices | Component state | No durable notification-read record. |
| Sandbox/live stage and stage history | Saved spec | Survives reload, but only as local prototype data. |
| Approval-card decisions | Component state | No durable approval record or external write. |

Browser storage is scoped to the origin. Using `localhost` versus `127.0.0.1`, a different port, another browser profile, or an isolated review context gives a different saved workspace. Logging out does not partition the saved spec per account. Never infer multi-user isolation from this storage model.

Core data shapes are a spec with kind, area, values, touched fields, subjects, title, owner, graph, lifecycle fields, and timestamps; and a graph with nodes and directed edges. Nodes hold type, title, description, canvas coordinates, configuration, and optional off state. The frontend contracts are useful integration starting points, not a finalized backend API schema.

Sources: [spec store](../frontend/roizor-studio/src/lib/spec.ts), [session store](../frontend/roizor-studio/src/lib/session.ts), [graph definitions](../frontend/roizor-studio/src/data/studio-mock.ts), [useFlow](../frontend/roizor-studio/src/lib/useFlow.ts).

## 17. Frontend implementation map

| Location | Responsibility |
| --- | --- |
| `src/App.tsx`, `src/lib/router.tsx` | Entry routing and session/spec guards. |
| `src/pages/Login/` | Email-only sign-in. |
| `src/pages/Onboarding/` | Kind selection, definition form, sample entry. |
| `src/pages/Studio/` | Composes modes, graph state, tests, Assistant actions, and lifecycle updates. |
| `src/pages/Components/` | Component reference. |
| `src/components/studio/` | Canvas, library, properties, top bar, rail, reports, runs, management, and Assistant UI. |
| `src/components/ui/` | Imported affectUI primitives; regeneration can overwrite edits here. |
| `src/data/taxonomy.ts` | Kinds, fields, business/subject areas, KPIs, core groups, templates. |
| `src/data/studio-mock.ts` | Block registry, sample graph, example outputs, notices. |
| `src/lib/intake.ts` | Field values/status, scope, starter graph, templates. |
| `src/lib/flow.ts`, `src/lib/useFlow.ts` | Geometry, readiness, ordering, outputs, graph editing, undo/redo. |
| `src/lib/useTestRuns.ts` | Timed sample execution simulation. |
| `src/lib/report.ts` | Sample figures, report composition, sandbox previews. |
| `src/lib/lifecycle.ts` | Blockers, checklist, stage labels, trigger schedule. |
| `src/lib/assistant.ts`, `src/lib/setupAssistant.ts` | Local conversational matching and suggested actions. |
| `src/styles/tokens.css` | Light/dark color tokens and semantic styles. |
| `src/styles/layout.css` | Layout, spacing, and responsive rules. |
| `scripts/` | affectUI component-import tooling. |

When adding a block, define its fields in the registry, expose it through a subject area or core group, add explanatory details, and ensure the output preview and simulation make sense. When adding a business field, change the taxonomy so setup and Outline use the same definition.

Do not edit generated `src/components/ui/` primitives for feature-specific behavior. Wrap or compose them in the Studio layer. Keep colors in tokens, preserve both themes, and register icons through `src/lib/icons.ts`.

## 18. Backend integration map

The following are proposed integration responsibilities, not existing endpoints or completed work.

| UI surface | Backend capability needed | Integration starting point |
| --- | --- | --- |
| Sign-in/account | Authentication, account/workspace identity, permissions | Session store and route guards |
| Setup/Outline | Create/read/update use cases, validation, revisions | Spec store and taxonomy-backed forms |
| Subject areas/Data | Real catalogue, table metadata, KPI definitions/access | Taxonomy, scope and library |
| Canvas | Persist graph revisions and validate executable graph contracts | Graph types, useFlow and readiness logic |
| Upload/source blocks | Real uploads, source configuration and connection status | Block settings and properties wrappers |
| Test run | Submit execution and stream/poll real node outcomes | useTestRuns and RunPanel |
| Report | Query real run outputs and provenance; generate exports | reportOf and ReportView |
| Approvals | Durable approval requests, authorized decisions, pending/expired states | Approval blocks and DecisionInbox |
| Runs | Paginated execution history, logs, timing, retries/cancellation | RunsView and run data model |
| Manage/Go live | Authoritative readiness checks, scheduler/deployment lifecycle | lifecycle rules and Studio actions |
| Target writes | Dry-run outbox, approved execution, idempotency and result reporting | Write block and output contracts |
| Assistant | Model-backed reasoning, constrained tools, explicit edit proposals | Assistant engines and action dispatcher |
| Share | Resolve a saved use case with access-controlled links | SharePanel |
| Alerts/History | User-specific notifications and durable audit events | IconRail notices and Manage history |

Preserve useful interaction patterns: configure first, surface missing input close to the field, keep graph changes reviewable/undoable, link outputs back to producing nodes, show run skips/errors explicitly, and put actionable readiness feedback next to lifecycle actions.

The backend must be authoritative for permissions, approval order, graph validity, deployment, and external side effects. Client-side badges, role text, and local toggles are presentation only.

## 19. Current gaps and behavior to preserve or revisit

1. **Sample data throughout.** There are no backend calls, model calls, actual approvals, scheduled runs, or external writes. Live/sandbox copy can sound operational even though it remains sample output.
2. **Single local workspace.** There is one saved spec per browser origin, without user-account partitioning, project browsing, collaboration, or server persistence.
3. **Known incomplete sample configuration.** The sample spec requests a Monday schedule, but its trigger starts unset. Compares and Deliver also need configuration. Keep this distinction visible when demonstrating validation.
4. **Readiness wording differs from execution truth.** A completed test with skips currently sets the derived tested flag; Manage can then say a test passed. A clean successful execution and a completed simulation are different outcomes.
5. **Go-live policy is incomplete.** Checklist and blocker calculations are separate; roles and production safety rules are not enforced. Some required-looking checklist failures do not independently block the top-bar action.
6. **Graph checks are basic.** A non-trigger incoming edge and populated required fields do not establish reachability, acyclicity, type compatibility, or correct approval dominance over every write path.
7. **Spec/node configuration can diverge.** The sample and later edits can show planned spec values that differ from executable node settings; the report already calls out the trigger example.
8. **Templates replace graphs, not the whole business definition.** Cross-kind/area template behavior needs decisions before supporting arbitrary combinations.
9. **Temporary UI state.** Test history, undo/redo, conversation history, and approval-card interactions do not survive like a server record would.
10. **Placeholder surfaces.** Wider-app rail destinations are disabled; account Settings has no screen; Share does not load a shared draft; source and upload blocks only edit sample settings.
11. **Mock contracts and units.** Output examples, KPI IDs, field options, dates, currency, and domain figures need reconciliation with our real schema. Keep exact identifiers/types stable when implementing that mapping.
12. **Build size.** The setup build passed with the documented warning about a JavaScript chunk over 500 kB. Component reference loading and vendor chunk separation exist, but the app chunk still exceeds the warning threshold.

These are baseline observations for implementation planning, not changes made as part of this documentation task.

## 20. Review evidence and walkthrough checklist

### 20.1 What was checked

| Area | Evidence |
| --- | --- |
| Setup/environment | Dependencies installed; Node meets requirement; production build including type checking passed; local server returned HTTP 200. |
| Sign-in/setup | Running sign-in and setup screens inspected; route guards, fields, kind variants, and completion behavior read in source. |
| Design | Separate sample session opened; library, Data, Outline, canvas, selected-node settings, and Assistant inspected in browser. |
| Report | Sample KPI cards, chart controls, breakdowns, narrative, and provenance inspected; export and decision behavior read in source. |
| Runs | Test, pre-promotion sandbox, and pre-live screens inspected. |
| Test panel | Sample run executed; Payload, Triggers, Errors, Timeline, and Runs tabs inspected. Completed with the expected skips. |
| Manage | Lifecycle, Readiness, Owner, and History inspected; stage transitions and rules read in source. |
| Templates/Go live | Template picker and missing-input go-live popover inspected; replacement and activation logic read in source. |
| Themes | Dark toggle changed the review context's root theme class; theme/storage implementation inspected. |
| Component reference | Reference route and component/state inventory inspected in source; lazy rendering requires waiting for the page content. |
| Limits | No real provider/backend flow was tested; no exhaustive mobile, accessibility, drag/drop, or every-block permutation test was performed. |

Browser exploration used an isolated context for the sample flow, separate from the user's in-progress form. The baseline application behavior was not changed for this document.

### 20.2 Repeatable end-to-end walkthrough

1. Open the local Studio and sign in with a sample email.
2. Review all four kinds, then choose one and a business area.
3. Enter/accept the necessary specification values; continue into Studio.
4. Confirm a subject area and inspect its tables, KPIs, and blocks.
5. Add and connect a block; edit its settings and output preview.
6. Inspect Outline/spec and confirm the owner and required fields.
7. Validate; follow missing-input actions to the relevant node.
8. Test run; inspect payload, skips/errors, timeline, and expanded run steps.
9. Open Report; change KPI, period/chart controls, and inspect provenance links.
10. Open Runs; inspect test history and sandbox/live empty states or sample previews.
11. Open Manage; review the checklist, owner, and history.
12. Inspect Go live blockers; treat any subsequent activation as a local preview.
13. Ask the Assistant a contextual question and review a proposed action before applying it.
14. Try a template, undo replacement, and check light/dark behavior.
15. Reload to distinguish saved draft/lifecycle state from temporary test/chat state.

### 20.3 Running the frontend

```powershell
cd "C:\Users\suganeshwaran\Desktop\gradient_starter_repo\frontend\roizor-studio"
npm install
npm run dev
```

Open `http://localhost:5173` (or `http://127.0.0.1:5173` when using that origin consistently). Node 20.19 or newer is required. `npm run build` type-checks and writes the static production build to `dist/`. A deployed static host must fall back to `index.html` for app routes.

Further reading: [Studio walkthrough](../frontend/roizor-studio/HACKATHON.md) and [frontend README](../frontend/roizor-studio/README.md).
