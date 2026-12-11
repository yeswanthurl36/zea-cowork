# Zea Cowork

**Version:** 0.13.5 (internal customization of Open WebUI).  
**Purpose:** A self-hosted AI productivity workspace for the company's internal team.

Zea Cowork combines an AI chat interface, workplace automations, company knowledge, task management and document generation in a single application. Local models can run through Ollama, and approved external model providers can be connected using their APIs.

For installation, development, deployment and troubleshooting, see [RUNNING.md](RUNNING.md).

## Current functionality

| Area            | Capabilities                                                                                                                               |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| AI chat         | Streaming responses, chat history, model selection, saved prompts, folders and memory                                                      |
| Cowork Home     | Productivity overview, quick AI work actions, and recurring automation templates                                                           |
| Tasks           | Kanban-style board, priorities, due dates, employee assignment and Excel export                                                            |
| EOD reports     | Daily drafts, task-based preparation, submitted report history, email drafting and exports                                                 |
| Generated files | Downloadable Excel, Word, PowerPoint, PDF and CSV files, including task summary charts                                                     |
| Code artifacts  | All fenced source languages, individual file downloads, multi-file ZIP export, HTML/CSS/JS, SVG, React/TSX and multi-page website previews |
| Knowledge       | File uploads, document collections and retrieval when an embedding model is configured                                                     |
| Integrations    | Ollama, external OpenAI-compatible providers, authenticated MCP and OpenAPI tool servers                                                   |
| Administration  | Users, permissions, model presets, analytics, evaluation, configuration and notifications                                                  |

Open **Cowork Home** at `/home` after signing in. Manual task management, EOD reporting and file generation do not require an LLM. AI-assisted workflows require a configured model; knowledge retrieval additionally requires embeddings. Email drafting does not send email automatically. Company connectors require their own authorized service endpoints and credentials.

### Code artifacts

Ask the model for complete fenced code blocks, with a language and optional relative filename in the fence header (for example, `tsx filename=app/page.tsx` or `json filename=package.json`). Use **Open artifact** on a generated code block, then copy, download the individual file, or download the source ZIP. Existing chat history supplies the source; no database migration is required.

HTML/CSS/JavaScript and SVG retain browser preview support. Standalone React/TSX client components, including recognizable unfenced components and basic Next.js client pages, can be rendered with **Open artifact → Run preview**. The local React, TypeScript and Tailwind runtime operates in a separate-origin browser iframe without access to the main app's session or database. External images and network requests are blocked, and only React, React DOM and a limited Next.js Link adapter are supported. Full Next.js routing, server components, arbitrary npm dependencies, Python, Java, Rust and other runtimes still require a separate development environment.

For a multi-page website, generate named Next.js App Router files such as `app/layout.tsx`, `app/page.tsx` and `app/shop/page.tsx`. File paths in Markdown headings or fence headers are recognized. The artifact panel assembles the latest named files from the active chat branch and provides **Run website**, which renders all supported client pages, shared layouts, local imports and internal navigation in an isolated preview. It does not start a Next.js server, execute shell instructions, install arbitrary packages or process real payments. Server routes, dynamic routes, external services and unprovided dependencies require a separate approved runtime.

### Website image assets

Configure an approved image provider in **Admin Settings → Images**, enable Image Generation and select a default image model. In the website artifact panel, **Generate images** detects literal image placeholders (product images, banners and backgrounds), generates up to six missing assets per click through the configured provider, and automatically reruns the preview with locally stored images. Existing matching assets are reused; repeated references share one image. The project currently supports up to 12 generated image slots per chat. Provider requests may incur charges; images are generated only after the user clicks the button.

Image mappings are stored with existing authenticated file records, scoped to the owning user and chat. **Download website ZIP** includes the assembled source files and generated images under `public/zea-assets/`, with source references rewritten to local asset paths. Original chat messages and source code remain unchanged. The preview does not fetch original remote URLs or grant generated code access to application credentials. Back up uploads as well as the database to retain these assets.

#### Cloudflare Workers AI (FLUX.1 Schnell)

In **Admin Settings → Images → Add Connection**, select **Cloudflare Workers AI**. Enter the Cloudflare account's 32-character Account ID and an account-scoped API token authorized for Workers AI (use Workers AI Write for generation). FLUX.1 Schnell is preselected. Use the verify button to check model availability through the account's model search API without generating an image. Save the connection, enable Image Generation and select it as the default generation model. The model is generation-only; editing and custom dimensions are not supported by this adapter. Optional steps range from 1–8 (provider default 4).

The adapter sends requests directly to the official Cloudflare endpoint, saves the returned raster in authenticated file storage, and supports the existing chat and website image-generation features. Cloudflare's free quota is account-wide and subject to provider pricing and limits; no paid inference is performed by connection verification. See [Cloudflare Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) and [FLUX.1 Schnell documentation](https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/).

## Development roadmap — full-stack Artifact Studio

**Status: Planned; deferred for later implementation (4 December 2026).**

The next major enhancement is an isolated, full-stack Next.js application runtime. The current browser preview remains available and does not execute server-side code. The future runtime will enable approved generated projects to operate as complete applications rather than frontend-only previews.

| Priority | Planned capability                    | Expected outcome                                                                                                                |
| -------- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| P1       | Project workspace and version history | Preserve named files, project revisions, configuration and downloadable source independently of the runtime                     |
| P1       | Isolated Node.js/Next.js runtime      | Build, start, stop and restart reviewed projects without running generated code inside Zea Cowork's main application container  |
| P1       | Server routes and API execution       | Support Next.js App Router `app/api/**/route.ts` handlers, server-rendered pages and server components                          |
| P1       | Build and runtime diagnostics         | Show dependency, compilation and application errors, build status, logs and a live preview                                      |
| P1       | Secure runtime lifecycle              | Require appropriate user permissions, approved dependencies, resource limits, timeouts and separate project storage             |
| P2       | Environment configuration and secrets | Allow authorized administrators to provision project-specific credentials without exposing them to chat output or browser code  |
| P2       | Project databases                     | Connect approved applications to separately provisioned test databases, with PostgreSQL support and least-privilege credentials |
| P2       | Business integrations                 | Enable approved APIs for inventory, authentication, notifications, and payment-provider test environments                       |
| P3       | Deployment management                 | Provide reviewed deployment workflows, version rollback, audit history and controlled production promotion                      |

### Security and acceptance criteria

- Keep generated application execution separate from Zea Cowork's authentication, API keys, persistent data volume and company production database.
- Do not expose the host filesystem, Docker socket, application secrets or unrestricted network access to generated projects. Dependency installation and external connections must be explicitly controlled.
- Preserve existing users, chats, configurations, files and project revisions. Create and verify required backups before deployment or schema migrations.
- Start with synthetic test data and payment-provider sandbox credentials. Real payments, external messages and production database writes require authorization and appropriate safeguards.
- Demonstrate a multi-page application with a working test API, isolated test database, visible errors, controlled runtime lifecycle and successful restoration of project state before considering the feature complete.

## Architecture

| Directory                        | Responsibility                                                               |
| -------------------------------- | ---------------------------------------------------------------------------- |
| `src/`                           | SvelteKit/TypeScript frontend, pages, components, API clients and state      |
| `backend/open_webui/`            | Python/FastAPI backend, AI integrations, authorization and application logic |
| `backend/open_webui/models/`     | SQLAlchemy database models                                                   |
| `backend/open_webui/migrations/` | Alembic database schema migrations                                           |
| `backend/open_webui/routers/`    | API routes                                                                   |
| `backend/data/`                  | Default local persistent data directory                                      |
| `static/`                        | Frontend assets and Zea branding                                             |
| `test/cowork/`                   | Productivity module and document-generation tests                            |

### Workplace module implementation

- Dashboard: `src/lib/components/home/Home.svelte`
- API client: `src/lib/apis/cowork/index.ts`
- Backend API: `backend/open_webui/routers/cowork.py`
- Database tables: `cowork_task`, `cowork_report`, `cowork_artifact` (migration `zc20261203a1`)
- File generator: `backend/open_webui/utils/cowork_artifacts.py`
- Native AI tools: `create_cowork_artifact`, `list_cowork_tasks`, `read_cowork_report`

Ordinary employees can view tasks they own or are assigned and manage their own reports and generated files. Administrators manage assignments and review submitted team reports; other employees' drafts remain private. The generated-files library supports up to 100 files per user, 10 MB per file, and spreadsheet input up to 1,000 rows and 40 columns. PDF generation uses standard Helvetica/Windows-1252 text; use DOCX for unsupported glyphs.

## Data and privacy

The default database is SQLite (`backend/data/webui.db`). PostgreSQL is supported through `DATABASE_URL` and is recommended for centralized company production hosting. Uploaded files, vector embeddings and cache data have separate storage locations; back them up as appropriate. Never commit secrets, database files, or company documents. External AI providers may receive prompt and document context, so use only approved providers.

## License and notices

Zea Cowork is an internal customization built on Open WebUI. Original copyright and third-party license terms remain applicable; see [LICENSE](LICENSE), [LICENSE_HISTORY](LICENSE_HISTORY) and [LICENSE_NOTICE](LICENSE_NOTICE). Branding customization is subject to the applicable license conditions. Runtime release history is retained in `CHANGELOG.md`; it is used by the application and build pipeline, not a separate setup guide.

Security reporting information is retained in [docs/SECURITY.md](docs/SECURITY.md).
