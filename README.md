# api-credit-budgeter

Track and project monthly usage across paid AI/API providers — daemon + CLI + Telegram alerts.

## Why this exists

You signed up for ElevenLabs, Anthropic, and OpenAI. You burned through your
ElevenLabs character quota on day 19, your Sonnet calls started erroring at
9pm on a Friday, and you only noticed when the billing email arrived three
days later.

The dashboards each provider ships are fine for a snapshot but useless as a
budget. You don't want a snapshot — you want a daemon that polls all of them
on a schedule, persists daily usage, projects whether you're on pace to blow
the cap before the period resets, and pings you on Telegram before it
happens.

That's this.

## Install

Requires Python 3.10+.

```bash
git clone https://github.com/AliBassam/api-credit-budgeter.git
cd api-credit-budgeter
pip install -e .
```

## Configure

Copy the example config:

```bash
# Linux/macOS
mkdir -p ~/.config/api-credit-budgeter
cp config.example.toml ~/.config/api-credit-budgeter/config.toml

# Windows (PowerShell)
$dst = "$env:APPDATA\api-credit-budgeter"
New-Item -ItemType Directory -Force $dst | Out-Null
Copy-Item config.example.toml "$dst\config.toml"
```

Edit it to declare which providers you want polled, the env var that holds
each provider's key, your monthly cap, and the % threshold that triggers an
alert.

Then export your keys:

```bash
export ELEVENLABS_API_KEY=...
export ANTHROPIC_ADMIN_KEY=...           # Admin API key, not sk-ant-
export OPENAI_ADMIN_KEY=...              # Admin key with api.usage.read
export TELEGRAM_BOT_TOKEN=...
export TELEGRAM_CHAT_ID=...
```

## Usage

```bash
# One poll across all providers, store snapshots
budgeter snapshot

# Current usage + projection (all providers, or one by name)
budgeter status
budgeter status anthropic

# Loop forever: poll → store → project → Telegram-alert on threshold
budgeter watch

# Last 30 daily snapshots for one provider
budgeter history elevenlabs
```

Example `status` output:

```
[anthropic]
  current:   8,440,000 / 20,000,000 (42.2%)
  daily:     680,000/day
  projected: 20,400,000 (102.0%) by 2026-06-30
  days→cap:  17.0
  pace:      +210,000 vs even-spend
```

## Supported providers

| Provider     | Endpoint                                         | Auth                                     | Notes |
|--------------|--------------------------------------------------|------------------------------------------|-------|
| `elevenlabs` | `/v1/user/subscription`                          | `xi-api-key: <user key>`                 | Standard API key from the dashboard works. Returns characters used/limit + reset timestamp. |
| `anthropic`  | `/v1/organizations/usage_report/messages`        | `x-api-key: <admin key>` + `anthropic-version` | Requires an **org-level Admin API key**, not a normal `sk-ant-` key. If you can't get one, set `mode = "manual"` and feed values from your billing dashboard. |
| `openai`     | `/v1/organization/usage/completions`             | `Bearer <admin key>` with `api.usage.read` scope | Same story — needs an Admin key. `mode = "manual"` works as a fallback. |

## How the projection works

Given the snapshots taken so far in the current period, we fit a linear
regression on (days-into-period, used). The slope gives the daily burn rate;
extrapolating to the period end gives `projected_total`. We compare that
against the cap and against an even-spend baseline (`limit / period_days * days_elapsed`)
to flag whether you're running hot or cold.

If `projected_total > limit`, you'll overshoot — and we tell you how many
days at the current rate before you hit the cap.

## Telegram alerts

`budgeter watch` triggers two alert kinds:

- `threshold` — when `pct_burned ≥ alert_threshold_pct` (default 80%)
- `overshoot` — when `projected_total > limit` even though you're not at the
  threshold yet

Each alert kind is rate-limited per provider — the default is one alert per
12h, configurable via `alert_cooldown_hours`.

## Tests

```bash
pip install -e .[dev]
pytest
```

## License

MIT.
