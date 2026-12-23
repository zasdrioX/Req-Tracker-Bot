# Movie & Series Request Tracker Bot

A Telegram bot built with **Pyrogram** for managing movie and series requests in a Telegram group or forum topic, with **Redis** cloud persistence and built-in **Render** Web Service support.

---

## Features

- **Guided DM Request Flow (`/request`, `/req`)**
  - Verifies user membership in the configured target group.
  - Collects request details step-by-step via inline keyboards (content type, language, quality, subtitles, release type, size, OTT/notes).
  - Enforces configurable active, daily, and monthly request limits.
  - Posts formatted request cards to your configured group or forum topic (`GROUP_ID` / `TOPIC_ID`).

- **Group Fulfillment & Approval Workflow**
  - Group members or admins can **Fulfill**, **Reject** (with DM reason), or **Cancel** requests directly from inline buttons on the group post.
  - Requesters can confirm (**Satisfied** / **Not Satisfied**) or admins can approve fulfilled requests.
  - **72-Hour Auto-Completion**: A background task checks every 10 minutes and automatically marks unanswered fulfilled requests as `Completed ✅` after 72 hours, notifying the requester via DM.

- **Admin & Owner Commands**
  - `/request` (or `/req`) — Submit a movie or series request
  - `/rs` (or `/reqstatus`) — View active requests status
  - `/close` — Close a request immediately *(Admins only)*
  - `/broadcast` (or `/bc`) — Broadcast a message to all users *(Admins only)*
  - `/promote` — Promote a user to admin *(Owner only)*
  - `/settings` — Interactive menu to configure request limits, cancel timer, and admins *(Owner only)*

- **Cloud Persistence with Redis**
  - Stores requests, request counter, and admin list under `movie_bot:db`.
  - Stores runtime settings (`REQ_PER_USER`, `REQ_PER_DAY`, `REQ_PER_MONTH`, `CANCEL_TIMER_ENABLED`, `CANCEL_TIMER_MINS`) under `movie_bot:settings` so changes made via `/settings` survive restarts and redeploys.
  - Uses Pyrogram's `in_memory=True` session mode so no local `.session` SQLite files are needed on ephemeral hosts like Render.

- **Render Web Service Ready**
  - Runs an async HTTP health-check server bound to `0.0.0.0:$PORT` (default `10000`) responding `200 OK` on `/` so Render's free Web Service port check passes.

---

## Project Structure

```text
├── main.py                  # Bot entrypoint, 72h auto-complete loop, HTTP health server
├── requirements.txt         # Python dependencies
├── render.yaml              # Render Web Service blueprint
├── .env                     # Local environment variables (git-ignored)
├── .gitignore
└── bot/
    ├── config.py            # Env/Redis-backed settings loader & saver
    ├── database.py          # Redis-backed database (with local db.json fallback)
    ├── states.py            # In-memory user conversation state manager
    ├── handlers/
    │   ├── request_flow.py  # /request DM workflow and rate-limit checks
    │   ├── group_actions.py # Fulfill, reject, cancel, approve callbacks
    │   ├── admin_cmds.py    # /promote, /rs, /close, /broadcast
    │   └── settings_cmds.py # /settings interactive configuration menu
    └── utils/
        ├── formatting.py    # Request message formatter
        └── keyboards.py     # Inline keyboard builders
```

---

## Environment Variables

Configure these in `.env` for local runs, or in the **Environment** tab on Render:

| Variable | Required | Description |
| :--- | :---: | :--- |
| `API_ID` | Yes | Telegram API ID from [my.telegram.org](https://my.telegram.org) |
| `API_HASH` | Yes | Telegram API Hash from [my.telegram.org](https://my.telegram.org) |
| `BOT_TOKEN` | Yes | Bot token from [@BotFather](https://t.me/BotFather) |
| `OWNER_ID` | Yes | Telegram user ID of the bot owner |
| `GROUP_ID` | Yes | Target Telegram group/supergroup ID (e.g. `-100...`) |
| `TOPIC_ID` | No | Forum topic/thread ID inside `GROUP_ID` (leave empty if not using topics) |
| `REDIS_URL` | Yes (Cloud) | Redis connection URL (e.g. `rediss://default:...@...upstash.io:6379`) |
| `PORT` | Auto on Render | HTTP health-check port (defaults to `10000`) |

Runtime settings (`REQ_PER_USER`, `REQ_PER_DAY`, `REQ_PER_MONTH`, `CANCEL_TIMER_ENABLED`, `CANCEL_TIMER_MINS`) are stored in Redis under `movie_bot:settings` and managed via `/settings`. Default values are:

- `REQ_PER_USER`: `1`
- `REQ_PER_DAY`: `5`
- `REQ_PER_MONTH`: `50`
- `CANCEL_TIMER_ENABLED`: `false`
- `CANCEL_TIMER_MINS`: `10`

---

## Running Locally

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
2. **Ensure `.env` is configured** with your Telegram credentials and `REDIS_URL`.
3. **Start the bot**:
   ```bash
   python main.py
   ```

---

## Deploying on Render (Free Web Service)

1. Push this repository to GitHub (`.env` is git-ignored and will not be committed).
2. On [Render](https://render.com), click **New +** → **Web Service** (or **Blueprint** to use `render.yaml`) and connect your repository.
3. Verify service settings:
   - **Runtime**: Python 3
   - **Plan**: Free
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python main.py`
4. Under **Environment**, add your variables (`API_ID`, `API_HASH`, `BOT_TOKEN`, `OWNER_ID`, `GROUP_ID`, `TOPIC_ID`, `REDIS_URL`) — or use **Add from .env** to paste them all at once.
5. Deploy! Render will detect the health-check server on `0.0.0.0:$PORT`.

> **Tip for Render Free Tier**: Render spins down free Web Services after 15 minutes of no incoming HTTP traffic. To keep the bot online 24/7, set up a free uptime monitor (such as UptimeRobot) to ping `https://<your-service>.onrender.com/` every 5–10 minutes.
