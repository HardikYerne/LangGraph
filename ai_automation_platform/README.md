# AI Personal Automation Agent Platform

Describe a task in plain language and AI agents do it: write, schedule and publish social media posts, sort your inbox, prepare a daily email briefing and draft replies.

Built with LangGraph, LangChain, MCP, FastAPI and Celery.

**Nothing is published or sent without your click.** The MCP servers refuse any post or reply you have not approved, and editing a post cancels its approval.

## Start

Run these from the repository root.

```bash
venv\Scripts\activate            # macOS / Linux: source venv/bin/activate
pip install -r ai_automation_platform/requirements.txt
copy ai_automation_platform\.env.example ai_automation_platform\.env
python -m ai_automation_platform
```

Open http://localhost:8010. One command starts the web page, the Celery worker and Celery Beat. Redis is not needed.

The agents use Gemini. Set `GEMINI_API_KEY` in `ai_automation_platform/.env` or in the repository's root `.env`. Prompts and emails are sent to Google.

The first start is safe to try: it uses a **sample inbox** and **simulated publishing**.

## Try

- `Research electric buses and write a LinkedIn and an X post about them`
- `Make the X post shorter and schedule it for tomorrow at 10:00`
- `Turn post 3 into an Instagram post`
- `Draft a LinkedIn post about Python every Monday and Thursday at 9:00`
- `Check my inbox and give me a briefing`
- `Which emails still need my reply?`
- `Remember that I never use emojis`

## How it works

```mermaid
flowchart LR
    U[Web page] --> S[Supervisor]
    S --> R[Research] & P[Social media] & C[Scheduling] & E[Email] & M[Memory]
    R -->|MCP| R1[Wikipedia, Google News]
    E -->|MCP| E1[Gmail, Calendar]
    P --> D[(Drafts)]
    D -->|you approve| C
    B[Celery Beat, every 30 s] --> C
    C -->|MCP| X[LinkedIn, Facebook, Instagram, X]
```

The Supervisor turns a request into up to eight steps from a fixed list, and LangGraph routes each step to its agent. Conversations are kept by a LangGraph checkpointer.

| Folder | Contents |
|---|---|
| [agents/](agents) | Supervisor, social media, email, scheduling and research agents |
| [mcp_servers/](mcp_servers) | Gmail, social media, calendar and research MCP servers |
| [services/](services) | Gmail, publishing APIs, images and research sources |
| [workers/](workers) | Celery worker and beat schedule |
| [api/](api) | FastAPI endpoints |
| [frontend/](frontend) | HTML, CSS and JavaScript page |
| [sample_data/](sample_data) | Sample inbox |
| [tests/](tests) | Tests |
| `var/` | Your database, images and Gmail token. Created at first start, ignored by git |

## Connect real accounts

### Gmail and Google Calendar

1. In [Google Cloud Console](https://console.cloud.google.com), create a project and enable the Gmail API and the Google Calendar API.
2. Configure the OAuth consent screen and add yourself as a test user.
3. Create an OAuth client of type **Desktop app**. Save its file as `ai_automation_platform/var/google_client.json`.
4. Run `python -m ai_automation_platform.connect_gmail` and allow access.
5. Set `EMAIL_MODE=gmail` and restart.

Access covers reading mail, sending mail and reading the calendar. While the consent screen is in testing, Google ends access after 7 days; run step 4 again.

If you tried the sample inbox first, delete `var/platform.db` to remove the sample emails. This also removes your posts and schedules.

### Social media

Open **Accounts**, choose a platform, paste its access keys and press **Check and connect**. The app finds the account name itself. You can connect several accounts per platform.

| Platform | You need |
|---|---|
| LinkedIn | App with *Share on LinkedIn* and *Sign In with LinkedIn using OpenID Connect*; token with `openid`, `profile`, `w_member_social`. Company pages need `w_organization_social` |
| Facebook | A Page token with `pages_manage_posts` and `pages_read_engagement`. Personal profiles are not supported by Facebook |
| Instagram | A professional account linked to a Facebook Page, and a Page token with `instagram_basic` and `instagram_content_publish` |
| X | App with read and write access and its four OAuth 1.0a keys. X may charge for API use |

Each post shows its account. New posts use the first connected account of the platform, or the one you name: `Write a post for my Team page`. A post with an account is **really published** after you approve it. A post without one is only simulated. Choosing another account cancels the approval.

On Windows the keys are encrypted for your Windows user. On other systems they are stored unencrypted in `var/`, so protect that folder. Tokens expire (LinkedIn after about 60 days): connect the account again to replace them.

Instagram downloads the image itself, so host only the `var/media` folder at a public address. Never expose the whole app: it has no login.

### Images

By default each image is a text card drawn on your computer. For AI images, set `IMAGE_PROVIDER=huggingface` and `HUGGINGFACEHUB_API_TOKEN`.

## Good to know

- Scheduled work runs only while the app is running. Work missed while it was off runs once at the next start.
- Recurring post jobs create drafts for you to review.
- If the app stops while publishing, the post is marked as failed and never retried automatically, so it cannot appear twice.
- Emails are treated as untrusted. The model that reads them has no tools, so text in an email cannot trigger an action.

## Tests

```bash
python -m pytest ai_automation_platform/tests
```

The tests use a fake language model and the sample inbox. They need no keys and send nothing.
