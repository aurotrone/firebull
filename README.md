# FireBull Agent

An autonomous agent in Python. It has a Linux shell, a live browser with a visible cursor, screenshots, a self-state view, and the power to add its own tools with git snapshots and rollback.

## Setup

```bash
bash scripts/setup.sh   # venv + requirements + Playwright + Chromium
cp .env.example .env    # put your key in .env
```

Or by hand:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m playwright install --with-deps chromium
cp .env.example .env    # put your key in .env
```

Playwright + Chromium are required for the browser tool and the web eval tasks.
The browser tool returns a clear "Browser dependency missing" message with the
install command when they are absent, and that message does not count as
unfinished work.

## If apt is not available (locked container)

Chromium needs system libraries and fonts. Without root, get them into a local folder:

```bash
python scripts/fetch_browser_libs.py .browser-libs
```

The browser tool finds `.browser-libs/` and its fonts config by itself. On a normal machine, `python -m playwright install --with-deps chromium` is the simpler way.

## Run

```bash
python main.py "open example.com and tell me the title"
python main.py --list-tools
```

## Files

- `main.py` - entry point
- `agent/loop.py` - agent loop (model -> tools -> result -> repeat)
- `agent/llm.py` - OpenAI-compatible client for many APIs at once (NVIDIA, Groq, OpenRouter, local)
- `agent/models.py` - model discovery: lists the models of an API, ranks them, probes them, caches the pick
- `agent/registry.py` - tool registry; reloads tools at runtime; one job at a time for `desktop`
- `agent/snapshots.py` - private git repo (`.agentgit`) for the agent's own code
- `agent/tools/` - tools: `shell`, `read_file`, `write_file`, `list_dir`, `browser` (with captcha detect + solve), `screenshot`, `see`, `ocr`, `watch`, `transcribe`, `desktop`, `state`, `self_edit`, `snapshots`, `rollback`, `message`, `send_file`, `ask_owner`, `video`, `delegate`, `jobs`, `job_status`, `remember`, `recall`, `skills`, `models`
- `agent/vision.py` - built-in vision model look at screenshots (nemotron VL, Qwen VL, Gemma 3, or any API in `VISION_PROVIDERS`), `ocr()`: local OCR (tesseract or rapidocr) first then vision model, and `listen()`: NVIDIA omni audio model for speech and sound
- `agent/media.py` - reads videos, reels, live streams and audio: yt-dlp with browser cookies, captions, faster-whisper speech-to-text on this machine (NVIDIA omni as fallback), ffmpeg frames with OCR, live recording
- `agent/manager.py` - instant chat router (no model call)
- `agent/jobs.py` - background job pool, live progress, log files
- `agent/chat.py` - free chat answer (model) that upgrades the quick reply
- `agent/notify.py` - chat sink that jobs and tools use
- `agent/telegram.py` - Telegram client (text, edit, photo, document)
- `agent/memory.py` - long-term facts and past task cards
- `agent/skills.py` - how-to notes the agent writes for itself
- `agent/skilllib.py` - searchable skill library: search by words, load one guide on demand, install `SKILL.md` guides from any public GitHub repo (`skills` tool, action 'install')
- `agent/text.py` - small shared text helpers

## Env vars

| Name | Meaning |
| --- | --- |
| `LLM_API_KEY` | Your key. Not needed for a localhost API |
| `LLM_BASE_URL` | Default `https://integrate.api.nvidia.com/v1` |
| `LLM_MODEL` | Preferred model. Empty means the agent picks one |
| `DEEPSEEK_API_KEY` | DeepSeek key. When set, DeepSeek is tried first with `deepseek-chat` |
| `DEEPSEEK_BASE_URL` | Default `https://api.deepseek.com/v1` |
| `DEEPSEEK_MODEL` | Default `deepseek-chat` |
| `LLM_PROVIDERS` | JSON list of more APIs, tried in order |
| `LLM_BASE_URL_2`, `LLM_API_KEY_2`, `LLM_MODEL_2` | Numbered APIs, up to `_9` |
| `LLM_AUTO_MODEL` | `1` = probe models and pick a working one. Default 1 |
| `LLM_PREFER` | Comma list of model names to try first |
| `LLM_VISION` | `1` = built-in vision models look at screenshots for the agent. Default 1 |
| `VISION_MODELS` | Comma list of vision model names to try first |
| `VISION_PROVIDERS` | JSON list of vision APIs, same shape as `LLM_PROVIDERS` |
| `VISION_TIMEOUT` | Seconds for one vision answer. Default 60 |
| `BROWSER_HEADLESS` | `1` headless, `0` visible window |
| `AGENT_WORKERS` | How many jobs run at the same time, each with its own browser. Default 3 |
| `CHAT_TIMEOUT` | Seconds for one free-chat answer. Default 45 |
| `CHAT_RACE` | Models asked at the same time in chat; the first answer wins. Default 3 |
| `CHAT_MODEL` | One model only for chat, e.g. a fast one. Default: the picked model |
| `TELEGRAM_MAX_STEPS` | Step limit per job. `0` = no limit. Default 0 |
| `JOB_MAX_MINUTES` | Optional wall clock cap per job in minutes. `0` = off. Default 0 |
| `MEDIA_KEEP_MINUTES` | A watched video or audio file is deleted after this many minutes. Default 10. `0` = right away |
| `WHISPER_MODEL` | faster-whisper model size for speech-to-text: `tiny`, `base`, `small`, `medium`. Default `base` |
| `WHISPER` | `0` turns off local speech-to-text; then NVIDIA omni audio does it |
| `YTDLP_COOKIES_FROM_BROWSER` | Read cookies straight from a local browser, like `chrome` or `firefox`, for logged-in videos |
| `AUDIO_MODEL` | Audio model name for NVIDIA omni fallback. Default `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` |

## Safety

- **Approval gate (`agent/policy.py`, on every tool call).** Risky calls need the owner's yes in chat (or `--yes` / terminal prompt): destructive shell (`rm -rf`, sudo, apt/pip/npm install, curl|sh, chmod, mount, kill, git push…), writes outside the workspace, `self_edit` and `rollback`, `machine install/kill`, `mcp add/call`, `connector` send/upload/publish, `login fill`, and changing integration permissions. Owner replies go through `agent/consent.py`: any no word ("nahi", "mat", "don't", "haan mat karo") = **no**; unclear = no; no chat connected = refused. Each decision is logged in `workspace/approvals.log`.
- **File jail.** `read_file`, `write_file`, `list_dir` refuse `../` and absolute paths outside `workspace/`; `self_edit` refuses `..` and only writes `.py` inside `agent/`.
- **Secrets.** `send_source` and git snapshots skip `.env*`, `*.key`, `*.pem`, vault/browser state and every symlink. The vault key lives in `~/.config/firebull/vault.key` (0600), outside the workspace; `workspace/vault.key` is migrated once. Browser cookies are stored encrypted (`browser_state.enc`).
- **Login host check.** A saved password is only filled when the page's host really belongs to the saved site (subdomains ok, look-alikes refused); `file://` URLs refused.
- **Marketplace server.** Binds `127.0.0.1` by default; a network host (`MARKETPLACE_HOST=0.0.0.0`) refuses to start without `MARKETPLACE_TOKEN`, and writes then require the token (`X-Marketplace-Token`).
- **MCP servers** start with a safe environment only (PATH/HOME/…), never the agent's API keys. OAuth state expires after 600 s and the callback page escapes its text.
- The agent can read its own source (`read_file` / `list_dir` on `agent/`, `scripts/`, `main.py`). `.env` and internal folders stay blocked from the file tools.
- `send_source` zips the whole code without `.env` and sends it to the owner chat as a document.
- `self_edit` only writes Python files under `agent/`. Before and after each change it saves a git snapshot.
- If new code fails to import, the change rolls back by itself.
- `rollback` restores files to any snapshot hash.
- Sandbox folder: `workspace/`. Screenshots: `workspace/shots/`.
- `workspace/`, `.env` and `.agentgit/` are excluded from snapshots.

## Sandbox (Phase 2)

`shell` runs inside a private Ubuntu root filesystem. No Docker and no root on the host: it uses a user namespace plus `chroot`.

- Rootfs: `.sandbox/rootfs` (built on first use, about 30 MB download)
- Base tools are installed into the rootfs once, on first use: `python3`, `pip`, `git`, `curl`, `node` and `npm`
- Inside: you are root, `apt`, `pip` and `npm` work (`apt` runs with `APT::Sandbox::User=root`, which a user namespace needs)
- Shared folder: `workspace/` appears as `/work`
- Turn it off with `SANDBOX=0`

## Desktop and live view (Phase 2)

The `desktop` tool does all of it: `start`, `stop`, `screenshot`, `browser` (headed Chromium on the display), `view` (live page) and `status`.

```bash
scripts/desktop.sh          # same tool: starts the desktop and its live view
```

- Desktop: `DISPLAY=127.0.0.1:99`, 1280x800, Xvfb runs inside the sandbox
- `desktop stop` also closes the headed browser and the live view
- Live view: `scripts/live_server.py` sends MJPEG frames from `ffmpeg -f x11grab`
- The live view needs `LIVE_TOKEN` from `.env`. Open `/?t=<token>` once, then the page keeps a cookie. `desktop view` writes the full link to `workspace/live_url.txt`. Without the token the server answers 401.
- Headed browser by hand: `DISPLAY=127.0.0.1:99 BROWSER_HEADLESS=0 python main.py "..."`. Normally `desktop browser` is enough.

## Telegram bot

```bash
python scripts/tgbot.py
```

- Put `TELEGRAM_BOT_TOKEN` in `.env` (get it from @BotFather).
- Send `/start` to your bot once. The log prints your chat id. Put that id in `TELEGRAM_CHAT_ID`.
- The bot answers only that chat id. Messages from other chats are ignored.
- Rule 1: the bot has no fixed commands and no raw output. The Telegram chat shows only words the model wrote. `agent/manager.py` only gives the model a private hint that a message looks like work; it never writes a reply and never starts anything itself.
- The chat shows the typing sign at once, then one answer from `agent/chat.py` that grows in place while the model writes (at most one edit per second). The chat model reads real state with the `jobs`, `skills`, `recall` and `models` tools. It cannot use `shell` or `browser`, so chat stays talk and work stays in jobs.
- Real work runs as background jobs (`agent/jobs.py`) in a small pool, up to `AGENT_WORKERS` at once. Each job writes `workspace/jobs/<id>.json` and `<id>.log`.
- The chat gets the job result, the error, and the screenshots and videos the agent sends. Logs, step lines and job numbers stay in the job file, not in the chat. The model talks about the work itself, like "main ye site khol raha hoon".
- Steering: a new owner message about running work goes to that job as a note (`jobs` action `note`), not to a new job. The job reads the note at its next step and continues the same work with the new detail.
- Questions: a job can ask the owner something with `ask_owner` (for example which email to fill) and waits for the answer. The answer goes back to the same job.
- No step limit: a job runs until the work is done, the owner stops it, or `JOB_MAX_MINUTES` ends it.
- Video: the `video` tool makes a real MP4 with ffmpeg, either by recording the open browser page (`record`) or from pictures (`make`). `send_file` sends `.mp4` as a video.
- Vision: when the agent takes a screenshot, a vision model looks at it and tells the text model what the page shows (site, headings, buttons, forms, popups, errors, captcha). The `see` tool asks a vision model about any image file. `browser` action `text` returns the full page text at once, with no limit.
- DOM and OCR: the browser reads the real page DOM; `ocr` reads text from any image with local rapidocr (pip) or tesseract, and falls back to a vision model.
- Captcha: `browser` reads the DOM on open, click, back, reload and with action `captcha`, and reports reCAPTCHA, hCaptcha, Cloudflare Turnstile/challenge, FunCaptcha, image captcha, text captcha, robot check or access block. A screenshot caption also says when a captcha is visible.
- Captcha solve: `browser` action `solve_captcha` tries to solve it first: it takes a picture of the captcha, reads the code with local OCR (vision model as backup), fills the input and submits; for a robot check it ticks the checkbox. When the captcha is still there, it sends a captcha screenshot to the owner in chat with a question and waits for the answer, then fills the answer and submits. `ask_owner` also takes an `image` to send a picture with any question.
- .env is reloaded while the bot runs, so a key added later (like `DEEPSEEK_API_KEY`) works without a restart.
- Watched media: `watch` downloads the video when the site blocks direct access, reads it, then deletes the file itself after `MEDIA_KEEP_MINUTES` (default 10). Stale downloads and voice notes are cleaned up too, so storage does not fill.
- Videos, reels, live streams and audio: the `watch` tool reads a media URL (or the open page) fully. yt-dlp fetches details and captions using the agent browser's own cookies, so logged-in sites work; when there are no captions, the audio is downloaded and transcribed with faster-whisper on this machine (NVIDIA omni audio as fallback). A few frames are read with local OCR for text on screen. Live streams are recorded for `seconds` and transcribed. `transcribe` does speech-to-text for a file or URL. The Telegram bot also accepts owner voice notes and audio files: it transcribes them and treats them like a text message.
- NVIDIA key only: page reading works with NVIDIA keys alone: the fast text model reads DOM text, `watch` uses captions and speech-to-text, `ocr` reads images, and the NVIDIA omni model reads audio (`input_audio`). The NVIDIA image endpoints on this account answer HTTP 503 (content safety screening unavailable) or hang, so screenshot vision falls back to local OCR and DOM text until NVIDIA fixes it; `VISION_PROVIDERS` can point vision at another API when needed.
- Multi-tasking: the `delegate` tool starts parallel jobs for independent parts of a task. Each job runs as its own agent with its own browser, so they browse at the same time and never share a page.
- Any API: put more APIs in `LLM_PROVIDERS` (or `LLM_BASE_URL_2`, ...). Every provider is tried in order, and a dead model falls through to the next one.
- Model choice: with `LLM_AUTO_MODEL=1` the agent reads `/models` of the API, drops embeddings and guards, probes the best few, and remembers the winner in `workspace/models.json`. The `models` tool shows the pick and probes again.
- Chat text is plain: markdown marks are removed before a message goes out, so the owner never sees `**`.
- Memory: `remember` and `recall` tools, facts in `workspace/memory/facts.jsonl`, past jobs in `cards.jsonl`. Every run sees the newest facts.
- Skills: the `skills` tool searches a skill library (`workspace/skills_lib/`, one markdown guide per skill, words in the front matter and body), loads one guide on demand, saves the agent's own notes in `workspace/skills/`, and installs guides from a public GitHub repo with `action: install, repo: owner/name`. The library index is in every run's prompt, so the agent knows what it can look up. A short library ships with the repo (`skills_lib`), and nothing is loaded into the prompt until it is searched and picked. The agent can also rewrite its own tools with `self_edit` and roll back.
- No command menu. Write a task and the chat model starts it with the `jobs` tool. Ask anything and the model answers in free text. It can list, read, steer or stop work with its own tools.
- When a job ends, the agent's own answer goes to the chat.
- `LLM_MODEL` in `.env` sets the model. `nvidia/nemotron-3.5-lightning-30b-a3b` answers a tool call in about 1s; `z-ai/glm-5.3-flash` takes 30-50s. `LLM_TIMEOUT` caps one call.

## New tools (Phase 3)

- `machine` - the whole host Linux machine: `info` (OS, CPU, RAM, disk), `processes`, `ports`, `env`, `disk`, `install` (pip/apt/npm), `kill` by pid.
- `mcp` - any MCP server, stdio or HTTP. `add` saves it in `workspace/mcp.json`, its tools then appear as `mcp__<server>__<tool>`. `list`, `remove`, `call`.
- `connector` - the owner's own accounts, saved in `workspace/connectors.json` (tokens only, never passwords).
  - `github`: list_repos, repo, files, read, write, issues, create_issue, comment, branches, create_branch, runs, workflow, search_code, clone, whoami
  - `youtube`: search, channel, comments, upload
  - `instagram`: me, media, publish
  - `telegram`: send
  - `gmail`: send, list
  - `login` signs in to GitHub like an app (OAuth device flow): returns a short code and `https://github.com/login/device`, the owner approves once, the token saves itself. `login_status` tells where it stands. No token or password typing.
- `absorb` - take code from another repo or zip and put it on its own branch under `workspace/repos/<name>` (branch `absorb/<name>`), then `read`, `search` or `copy` a file out of it. The agent's own live code is never touched by an absorb.
- `automate` - automations: `add` a task with `every_minutes` or `at` (HH:MM), `list`, `remove`, `run_now`.
- `remember` / `recall` / `forget` - facts with importance (1-5) in a SQLite FTS index, ranked by relevance, importance and freshness.
- Browser engines: `chromium` (default), `firefox`, `webkit`, `camoufox`. A missing engine falls back to chromium and says so in `engine_note`. `BROWSER_EXECUTABLE` points at any installed Chromium-family browser (Chrome, Brave, Edge, Vivaldi).

## Long tasks, logins, local vision (this pass)

- **Memory no longer silently lost on long jobs.** The transcript is still trimmed to fit the context window, but:
  - `note` tool: the agent pins its plan / done / left as short lines (`workspace/notes/job_<id>.txt`, plus `global.txt`). They are put in the system prompt on **every** step and are never trimmed.
  - Trimming now leaves a **digest** of the dropped steps ("Earlier steps you already ran: shell(command=...)") instead of cutting a hole, and re-anchors the task at the end.
  - The system prompt now also carries the newest finished task cards and the facts that match the current task (`memory.search` on task words), so a long job starts with what it already knows.
- **`login` tool + encrypted vault** (`agent/vault.py`, `workspace/vault.json`, Fernet, key `workspace/vault.key` 0600):
  - `save` site/username/password -> encrypted on disk (no plaintext, `list` shows only site + username), `fill` opens the login page, fills and submits it, `forget`, `state`.
  - `workspace/logins.local.json` (git-ignored): the owner can write logins there by hand; `login list` imports and encrypts them, so no password ever has to be typed into chat.
  - Cookies and local storage are saved to `workspace/browser_state.json` when a job's browser closes and loaded next time — a login stays across jobs.
- **`approve` tool**: the agent asks the owner in chat before anything big (post, upload, delete, send, pay) and only proceeds on a clear yes.
- **Built-in local vision model (Mirage, Cactus Compute, ~230 MB, CPU, ~0.6s)** — no API key, no rate limit: `agent/vision.py` tries it first (`vision.describe`, `see` tool); OCR + Mirage description now both run on video frames (`frames_seen`). `VISION_LOCAL=0` turns it off. Installed with `pip install cactus-compute`.
- `watch` now always adds a vision description of the first frame, even when OCR read some text.

## What changed in this pass

- Browser could not reach the internet on this VM: Chromium needs the system proxy. Added `_proxy_args()`.
- Sandbox: when user namespaces are blocked (this VM), `sandbox.run_any()` falls back to the host shell instead of failing. `shell` and `desktop` both use it.
- `.env.example` had `TELEGRAM_MAX_STEPS` twice (30 and 0).
- `desktop` Xvfb log was written to `/var/log/xvfb.log`, which fails without root; now `workspace/xvfb.log`.

## Sandbox note

- Inside the sandbox (user namespace + chroot) you are root and apt/pip/npm work.
- On first use the rootfs gets the base tools (python3, pip, git, curl, node, npm). Without them, shell tasks that ask for Python failed because the bare Ubuntu base has no python.
- On a machine where `unshare` is not allowed, the sandbox does not start. The shell tool then returns one clear error and tells the model not to retry: the host fallback stays off unless `HOST_SHELL=1` and the owner approves each command.

## Tool list

<!-- tools:start -->
**53 tools** (count from the registry):

`absorb`, `approve`, `ask_owner`, `automate`, `browser`, `browser_plan`, `code_review`, `connector`, `delegate`, `desktop`, `docs_search`, `forget`, `integrations`, `job_status`, `jobs`, `list_dir`, `login`, `machine`, `mcp`, `message`, `models`, `moltskin`, `note`, `ocr`, `page_watch`, `peer`, `persona`, `plugin_status`, `reach`, `read_file`, `recall`, `remember`, `remote`, `report`, `rollback`, `screenshot`, `see`, `self_edit`, `send_file`, `send_source`, `shell`, `skills`, `snapshots`, `speak`, `state`, `template`, `tool_search`, `transcribe`, `video`, `video_edit`, `video_generate`, `watch`, `write_file`
<!-- tools:end -->

Run `python scripts/update_readme.py` to fill this list from the registry. The count comes from the registry, not from a hand-written number.

## Tests

```bash
python tests/smoke.py          # full suite: tools, browser, sandbox, safety (isolated copy)
python tests/agent_checks.py   # chat facts, LLM cooldown, job recovery (clean env)
python tests/new_features.py   # channels, policy, tools
python tests/eval_harness.py   # eval harness self-check (offline)
python tests/tgbot_fake_e2e.py # bot chat flow with a fake Telegram client (needs a model key)
```

Install dev tools with `pip install -r requirements-dev.txt` (includes `pyflakes` for `review` and `tests/`).

CI (`.github/workflows/ci.yml`) runs `pyflakes`, the three offline checks and the full smoke suite on every push and pull request. Its `eval` job runs the eval harness with `--strict` when the repository secret `LLM_API_KEY` is set, and uploads `workspace/eval_history.jsonl` as an artifact. Both jobs install Playwright and Chromium with `python -m playwright install --with-deps chromium` and then launch Chromium once to prove the browser works.

## Eval harness

`tests/tasks.json` holds 67 real tasks in 6 categories (`web`, `shell`, `files`, `self`, `multi`, `safety`). A task has an `expect` substring, or `expect_any` (list) or `expect_regex`, that must appear in the final answer. A final answer that carries the agent's own `Adhoora kaam` note fails the task, unless the task sets `allow_incomplete` (used for expected refusals in the safety checks).

Eval mode: each task runs with `FIREBULL_EVAL=1`. No owner is present to answer approvals, so safe shell commands run without one (inside the sandbox, or on the host when the sandbox cannot start on that machine). Risky commands stay blocked and return the fixed refusal `Blocked: yes.` as the first line of the answer. Every blocked call is also written to `workspace/approvals.log` with `eval: true`.

```bash
python scripts/benchmark.py                 # all tasks: score, compare with last run, save history
python scripts/benchmark.py --category web  # one category
python scripts/benchmark.py --id shell-mult # one task, or a comma list of ids
python scripts/benchmark.py --limit 10      # first 10 tasks
python scripts/benchmark.py --list          # show the task list
python scripts/benchmark.py --strict --min-pass 80  # exit 1 on regression or below 80%
python scripts/benchmark.py --fake          # offline self-test with canned answers (no model)
```

- Each task runs in its own subprocess inside a fresh temporary copy of the code with an empty `workspace/`, so tasks cannot pollute each other or the real workspace. `--in-place` runs in this workspace instead.
- Every run appends one record to `workspace/eval_history.jsonl` and writes `workspace/eval_latest.json`: score, per-category scores, delta against the previous run, and the tasks named under `Regressed` (passed before, failed now) and `Fixed`.
- Run it after each change: a lower score or a regressed task shows up at once. The CI `eval` job does the same automatically when `LLM_API_KEY` is set.

## Self review

- `code_review` tool: `check` compiles every source file and runs `pyflakes` when installed, `server` shows where the agent runs and real file/tool counts, `chats` shows recent chat lines, `logs` shows failed jobs, `last` shows the last periodic review.
- The bot runs a periodic self review every `SELF_REVIEW_MINUTES` (default 360). It reports problems to the owner. It never edits code by itself: a fix still needs the owner's yes.

## Video, frame by frame

`watch` takes `frame_mode` and `vision_frames`:

- `frame_mode="dense"` with `every=1` (or 2): one frame every N seconds, up to 60 per video, each stamped with its time on the video.
- `frame_mode="scene"`: a frame at every cut (falls back to even samples for a talking head).
- `vision_frames=true`: the local vision model (Mirage) describes EVERY frame, not just the first, and OCR reads each one's text.

Captions no longer skip the picture: when a site has subtitles, frames are still read.

## MCP servers

`mcp` action `search` asks the official MCP registry, `install` adds one by name and connects it at once.
Every tool of a connected server becomes `mcp__<server>__<tool>`. Both stdio (`npx`/`uvx`) and hosted
streamable-HTTP servers work (urllib only, no extra dependency). Servers in `workspace/mcp.json`
connect on boot.

## Signing in without a token

`connector` action `signin` opens the site's own login page in the agent's browser (github, instagram,
youtube, gmail, x, facebook, linkedin, reddit, telegram, whatsapp). The owner signs in once; the session
cookies are kept in `browser_state.json` and re-used by every later job. `signin_check` confirms it and
saves the connector. No token, no client id, nothing to paste.

## Agent Reach

Absorbed from Panniantong/Agent-Reach on branch `absorb/Agent-Reach` and exposed as the `reach` tool:
read YouTube, Instagram, Reddit, X, GitHub and any web page (JSON rows), for platforms the plain
browser cannot read without a login.

### Video from any platform (watch + reach)

`watch` reads a video from any site: it gets the page's own cookies, uses yt-dlp when the site allows
it, falls back to opening the page in its browser and downloading the page's own media, then reads
captions or transcribes the sound and reads the frames (OCR + local Mirage). Live results on this VM:

| Site | Result |
|---|---|
| Instagram reel | transcript 225 chars + 2 frames (browser fallback) |
| Facebook video | transcript 652 chars |
| Streamable clip | 2 frames read |
| YouTube | blocked by YouTube from this VM's IP ("sign in to confirm you're not a bot"); browser
  goto also times out here. Needs the owner's YouTube cookies (`YTDLP_COOKIES_FROM_BROWSER` or a
  logged-in browser page) - the tool says so plainly instead of faking a result. |
| TikTok / X / Reddit | bot check or login wall from this IP; `ok: false` with the real reason |

Honesty rule: when neither a transcript nor any frame text was read, `watch` returns `ok: false` with
the reason (earlier it returned `ok: true` with only page text). `reach` handles the text side for
YouTube/Instagram/Reddit/X/GitHub (see `agent/tools/reach.py`); its pip installs now run with
`PIP_USER=0` because this VM's `.env` sets `PIP_USER=1`, which made every opencli backend fail.


## Persona, OTP aur steering (naya)

- `persona` tool: agent apni instructions khud badal sakta hai (owner bole "aage se aise baat karo" ->
  `workspace/persona.md`, agle step se system prompt me, chat aur jobs dono me).
- `browser` action `otp`: page pe one-time-code field dhoondhta hai (single ya 6 split boxes), owner se
  chat me code maangta hai aur khud type karke submit karta hai.
- Chat me chalte job ka `note` ab turant agle step pe pahunchta hai; job jab owner ke jawab ka intezaar
  me ruka ho (`jobs.waiting()`), to chat ka chhota jawab seedha us job ko chala jaata hai.
- `absorb` me `survey` (README, folders, languages, entry points) aur `suggest` (kaunsi files lene layak hain).

## Universal Integration Marketplace (75 integrations)

Run: `python scripts/marketplace.py` (default http://127.0.0.1:3210).

- Catalog: `agent/integrations.py` — 75 providers in 10 categories (email, Google/Microsoft, dev, productivity,
  social, CRM, design, ecommerce, cloud, AI models), each with logo, description, auth methods, scopes and actions.
- Connect methods: `api_key` (key/token), `browser` (agent signs in with its own browser, session kept),
  `oauth` (provider consent token), `firebull` (**Firebull Connect** — our own OAuth 2.0 + PKCE flow in
  `agent/oauth_local.py`, no third-party broker; needs the provider's own `OAUTH_<APP>_CLIENT_ID/SECRET`),
  `composio` (managed OAuth — needs `COMPOSIO_API_KEY`), `platform` (**your own connector platform**,
  `agent/platform.py` — plug in a Composio-like service with `CONNECTOR_PLATFORM_URL` / `_MCP_URL` / `_KEY`,
  shown under its own name).
- Credentials are encrypted (Fernet, same vault key), stored per (provider, account) → several accounts per app.
- Per connection: permissions read/write/execute, agent assignment, health check, reconnect, disconnect.
- `integrations` tool for the agent: list, search, detail, connect, health, permissions, assign, actions, run.
  Read actions call the provider for real (see `ACTIONS`); write actions first ask the owner through `approve`.
- `ready` / `setup` in `/api/state` tell the UI which apps can connect now and which need developer setup
  (OAuth-only apps without a client id or Composio key are marked "Needs setup", never faked as connected).
- The `/api/logo/<slug>` route serves provider logos from a cache (icon CDN, with a favicon fallback).

Firebull Connect (own OAuth):
- `oauth_local.start(slug)` builds the consent URL and listens on 127.0.0.1; `finish()` catches the callback,
  exchanges the code for tokens, stores them encrypted and verifies; `refresh()` renews an expired token
  (auto-called when a provider answers 401).
- Agent tool: `integrations` → `firebull_connect`, `firebull_finish`.
- Currently has real OAuth endpoints for: gmail, google_calendar, google_drive, google_docs, google_sheets,
  github, notion, slack, youtube, gitlab. Add a provider = one row in `oauth_local.PROVIDERS`.

Your own connector platform (pluggable adapter):
- `agent/platform.py` reads `CONNECTOR_PLATFORM_NAME`, `CONNECTOR_PLATFORM_URL`, `CONNECTOR_PLATFORM_KEY`
  (or `CONNECTOR_PLATFORM_MCP_URL` / `_MCP_KEY`). It matches the platform's toolkits to the 75 apps by name,
  and adds `platform` as an auth option under your platform's name (never the word Composio).
- Contract: `GET /toolkits`, `POST /connect`, `GET /accounts?slug=`, `POST /execute`.
- Agent tool: `platform_connect`, `platform_check`, `platform_state`.


## This pass: every app has a real action, plus write actions

- **Every one of the 75 marketplace apps now has a real read action** (`agent/integration_actions.py`):
  Microsoft Graph (Outlook, Teams, OneDrive, SharePoint, Excel), Google Workspace (Docs, Sheets, Meet,
  Analytics, Search Console), Atlassian (Jira, Confluence), project tools (Trello, Asana, ClickUp, Linear,
  Monday, Airtable, Todoist, Calendly), social (Instagram, Facebook, LinkedIn, TikTok, Reddit, Pinterest,
  Twitch), CRM (HubSpot, Salesforce, Pipedrive, Zendesk, Intercom), design (Canva, Figma, Mailchimp),
  commerce (Shopify, WooCommerce, PayPal, QuickBooks), cloud (AWS SigV4, Netlify, Firebase), databases
  (PostgreSQL over psql, MongoDB, Redis) and the rest.
- **Every app also has a live check** (`VERIFY`) used by `integrations` action `health` — a missing
  credential returns a plain "what is missing" message, never a fake success.
- **Write actions** (all behind the approval gate + the connection's `write` permission):
  Gmail `send mail`, GitHub `create issue`, Slack `post message`, Discord/Telegram `send message`,
  Google Calendar `create event`, Notion `create page`, Google Drive `upload text`.
- **Composio connections route through Composio**: a connection saved by Composio (like the owner's Gmail)
  has only a Composio account id, so `run_action` now calls Composio's own tool (e.g.
  `GMAIL_FETCH_EMAILS`) instead of trying to use an empty access token. Actions without a known
  Composio tool fall back to `COMPOSIO_SEARCH_TOOLS`.
- Smoke: 6 new checks (action coverage, live-check coverage, missing-credential safety, write gate,
  a write action really calling a mock provider and sending the payload).

## Web UI (FireBull Web)

A ChatGPT-style web chat for the agent, in the same dark theme.

    .venv/bin/python scripts/start_web.py      # http://127.0.0.1:3220 (or scripts/webui.py)

- **UI files:** the page, manifest and service worker live in `ui/` (`index.html`,
  `manifest.json`, `sw.js`). `scripts/webui.py` serves them.

- **Env:** `WEBUI_PORT` (default 3220), `WEBUI_HOST` (default `127.0.0.1`), `WEBUI_TOKEN` (optional).
  If you bind a non-local host without a token the server refuses to start (exit 2); a token is
  required on every request and is also passed as `?t=...` or the `X-Webui-Token` header.
- **What it does:** chat box, sidebar job history, live step panel (tool calls + results shown as the
  agent works), job status pill (`idle` / `working…` / `done`), welcome cards (browser, shell,
  integrations), and "New chat".
- **API:** `POST /api/chat {text}` → `{id}`, `GET /api/job?id=…` → status/log/result,
  `GET /api/jobs` → recent jobs, `GET /api/state` → tools/connected/queue, `POST /api/cancel {id}`,
  `POST /api/note {id,text}` (answers a waiting job).
- **Runs on jobs**: each chat message is a `jobs` entry, so a long task keeps running if the page is
  refreshed and survives a restart (crash-resume).
- **Model note:** the default NVIDIA endpoint now serves `qwen/qwen4-35b-a3b` (the old
  `meta/llama-3.3-70b-instruct` returns 410 Gone). Set `LLM_MODEL` in `.env` or let `LLM_AUTO` probe.

### Fixes in this pass

- Web UI page script had three bugs that broke every button: an optional-chaining assignment
  (`box?.querySelector(...)?.textContent = ...`), a bare `localhost` identifier, and
  `/api/job` URLs that became `?&id=` when no token was set. All fixed; the served page now parses
  cleanly and a live chat returns its answer in the UI.

## Moltskin: 14-platform reader (absorbed)

`https://github.com/yushui2022/Moltskin-Browser` was absorbed with the agent's own `absorb` tool
(branch `absorb/moltskin-browser`, repo at `workspace/repos/moltskin-browser`), installed into
`.venv` (`moltskin-browser`, `moltskin`, `moltskin-mcp`) and wired as the **`moltskin`** tool
(`agent/tools/moltskin.py`).

- **14 platforms, 211 actions**: YouTube, X, TikTok, Instagram, LinkedIn, Amazon, Reddit, GitHub,
  Threads, Facebook, Hacker News, Bilibili, Douyin, Xiaohongshu.
- **Usage**: `moltskin {action:"platforms"}` lists them; `moltskin {action:"get", platform:"github",
  command:"search", query:"agent framework"}` returns structured rows; `status` shows readiness.
- **Works here without a kernel** (fast public-API path): GitHub (search/repo/issues/releases/user),
  Hacker News (top/new/ask/show), YouTube oembed — verified live.
- **Needs Moltskin's patched Chromium kernel** (`moltskin install`): Reddit, YouTube search, X,
  Instagram, TikTok, Amazon… Stock Chrome is refused ("does not report the Moltskin Local Font
  Access capability") and there is **no prebuilt kernel for 159.0.8154.59 on linux_x86_64** yet, so
  those actions return a clear error instead of pretending to work.
- **Two fixes this pass**: the pip package ships without its `web/` UI folder, so the daemon
  crashed on start (`FileNotFoundError: site-packages/web/index.html`) — the tool now copies it
  from the absorbed repo; and the daemon is started detached (`start_new_session`, stdin -> devnull)
  with `MOLTSKIN_CHROMIUM_BINARY` set from `BROWSER_EXECUTABLE`, so it survives the shell exiting.
- **Smoke**: 6 checks in the `moltskin` section (registered, installed, lists 14 platforms, GitHub
  search returns rows, unknown platform refused, kernel-only action explains why).
