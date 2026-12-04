# Nimbus Analytics — High-Level Design Document

## 1. System Overview

Nimbus Analytics is a B2B SaaS reporting and dashboard platform used by mid-size
companies (50-500 employees) to track revenue, operations, and team performance
metrics in one place. Customers connect their internal data sources, build
dashboards, export reports for stakeholders, and receive automated alerts when
key metrics cross defined thresholds. The platform is sold on a per-seat
subscription model with SSO required for all Business-tier and above customers.

## 2. Core Modules

- **Dashboard Service**: Renders the main revenue/ops dashboard, including
  widget composition, real-time metric aggregation display, and per-user
  layout persistence. Reads from the Analytics Engine's materialized views
  rather than querying raw event tables directly.

- **Analytics Engine**: Aggregates raw event and metrics data into
  pre-computed rollups (daily/weekly/monthly) so dashboards load without
  scanning raw tables. Materialized views are refreshed on an hourly
  schedule via a Celery beat job, not in real time. Also powers the Custom
  Report Builder's underlying queries.

- **Export Service**: Generates PDF and CSV exports of dashboards and
  custom reports. PDF rendering currently goes through a legacy
  server-side pipeline built on `wkhtmltopdf`, which has known stability
  issues under concurrent load and on large, widget-heavy dashboards — it
  can hang or terminate without a clear error. A migration to a
  headless-Chromium-based renderer has been scoped but not started.

- **Auth & SSO Service**: Handles authentication for all customers, with
  SAML 2.0 as the primary protocol for Business-tier+ accounts (commonly
  integrated with Okta or Azure AD) and email/password for smaller
  accounts. Known edge cases exist around session timeout handling and
  clock-skew tolerance between Nimbus and certain customer identity
  providers, which can cause intermittent re-authentication failures.

- **Custom Report Builder Service**: Lets users compose ad-hoc reports
  from the Analytics Engine's data. Currently supports basic column
  selection and single-field sorting; it does not yet support grouping,
  saved filter presets, or multi-select filtering — these are common
  gaps raised by customers.

- **Mobile API Gateway**: Serves a dedicated API surface for the mobile
  apps. The iOS and Android clients are built on React Native; the mobile
  codebase has not been upgraded to the latest React Native release in
  over a year, and several open layout/crash bugs are believed to be tied
  to this version gap rather than the API layer itself.

- **Alerting & Notification Service**: Monitors metric thresholds
  configured by customers and pushes alerts via email and Slack when
  thresholds are crossed. Runs independently of the Dashboard Service and
  reads directly from the Analytics Engine's rollups.

## 3. Data Layer & Infrastructure

- **Primary datastore**: PostgreSQL (AWS RDS), one schema per service
- **Cache / queue broker**: Redis, used both for query result caching and
  as the Celery task broker
- **Background jobs**: Celery workers handle export generation, hourly
  materialized view refresh, and scheduled alert evaluation
- **File storage**: Generated PDF/CSV exports are written to S3 and served
  via signed URLs through CloudFront
- **Hosting**: AWS ECS for application services, RDS for Postgres, S3 +
  CloudFront for static/export assets

## 4. Tech Stack

- **Frontend (web)**: React + TypeScript
- **Frontend (mobile)**: React Native (iOS/Android), on an older release
  line pending upgrade
- **Backend**: Python microservices on FastAPI
- **Data**: PostgreSQL, Redis
- **Task queue**: Celery + Redis broker
- **Export rendering**: `wkhtmltopdf` (legacy — flagged for replacement)
- **Auth protocol**: SAML 2.0 (primary), email/password (fallback)

## 5. Known Constraints & Tech Debt

- Export Service's `wkhtmltopdf` renderer is the leading suspect for
  export crashes and hangs under load; replacing it is a scoped but
  unstarted initiative.
- Materialized views refresh hourly, not in real time, which is the
  likely source of "stale dashboard data" reports during high-activity
  periods.
- The mobile app's outdated React Native version is the likely root
  cause of several layout and crash issues reported on iOS/Android.
- SSO session-timeout and clock-skew edge cases with certain customer
  identity providers can cause intermittent, hard-to-reproduce login
  failures.
- The Custom Report Builder was built as a minimum-viable version and
  intentionally deferred grouping, saved filters, and multi-select
  filtering to a later phase.
