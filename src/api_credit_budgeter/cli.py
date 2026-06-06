from __future__ import annotations

import asyncio
import sys
import time
from datetime import datetime
from pathlib import Path

import click

from . import __version__
from .alerter import maybe_alert
from .config import Config, default_config_path, load_config
from .runner import fetch_all, project_provider, store_results
from .store import Store


def _load(config_path: str | None) -> Config:
    try:
        return load_config(config_path)
    except FileNotFoundError as e:
        click.echo(f"error: {e}", err=True)
        click.echo(
            "hint: copy config.example.toml to "
            f"{default_config_path()} and edit it.",
            err=True,
        )
        sys.exit(2)


@click.group()
@click.version_option(__version__)
@click.option("--config", "config_path", type=click.Path(), default=None,
              help="Path to config.toml (default: platform config dir)")
@click.pass_context
def main(ctx: click.Context, config_path: str | None) -> None:
    """Track and project monthly usage across paid AI/API providers."""
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config_path


@main.command()
@click.pass_context
def snapshot(ctx: click.Context) -> None:
    """Poll all configured providers and store one snapshot each."""
    cfg = _load(ctx.obj["config_path"])
    results = asyncio.run(fetch_all(cfg))
    with Store(cfg.db_path) as store:
        records = store_results(store, results)
        for r in results:
            if r.error:
                click.echo(f"[{r.provider}] ERROR: {r.error}", err=True)
            else:
                snap = r.snapshot
                inserted = dict(records).get(r.provider, False)
                tag = "stored" if inserted else "dup-skipped"
                click.echo(
                    f"[{r.provider}] used={snap.used:,.0f}/{snap.limit:,.0f} "
                    f"({snap.pct():.1f}%) {snap.units} — {tag}"
                )


@main.command()
@click.argument("provider", required=False)
@click.pass_context
def status(ctx: click.Context, provider: str | None) -> None:
    """Show current usage and projection (one provider or all)."""
    cfg = _load(ctx.obj["config_path"])
    with Store(cfg.db_path) as store:
        providers = [provider] if provider else [p.name for p in cfg.providers if p.enabled]
        for name in providers:
            pc = cfg.provider(name)
            if pc is None:
                click.echo(f"[{name}] not configured", err=True)
                continue
            proj = project_provider(store, pc)
            if proj is None:
                click.echo(f"[{name}] no snapshots yet — run `budgeter snapshot`")
                continue
            pct_proj = (proj.projected_total / proj.limit * 100.0) if proj.limit else 0.0
            days = (
                f"{proj.days_until_cap:.1f}" if proj.days_until_cap is not None else "n/a"
            )
            click.echo(f"[{name}]")
            click.echo(f"  current:   {proj.current_used:,.0f} / {proj.limit:,.0f} "
                       f"({proj.pct_burned:.1f}%)")
            click.echo(f"  daily:     {proj.daily_rate:,.0f}/day")
            click.echo(f"  projected: {proj.projected_total:,.0f} ({pct_proj:.1f}%) "
                       f"by {proj.period_end.date().isoformat()}")
            click.echo(f"  days→cap:  {days}")
            click.echo(f"  pace:      {proj.pace_vs_budget:+,.0f} vs even-spend")


@main.command()
@click.option("--once", is_flag=True, help="Run a single iteration and exit")
@click.pass_context
def watch(ctx: click.Context, once: bool) -> None:
    """Poll on a loop, store snapshots, and Telegram-alert when thresholds hit."""
    cfg = _load(ctx.obj["config_path"])
    interval = cfg.poll_interval_seconds
    while True:
        results = asyncio.run(fetch_all(cfg))
        with Store(cfg.db_path) as store:
            store_results(store, results)
            for r in results:
                if r.error:
                    click.echo(f"[{r.provider}] ERROR: {r.error}", err=True)
                    continue
                pc = cfg.provider(r.provider)
                if pc is None:
                    continue
                proj = project_provider(store, pc)
                if proj is None:
                    continue
                alert = maybe_alert(cfg, store, proj, pc)
                if alert:
                    click.echo(f"[ALERT {r.provider}]\n{alert}")
                else:
                    click.echo(
                        f"[{r.provider}] {proj.pct_burned:.1f}% used, "
                        f"projected {proj.projected_total:,.0f}/{proj.limit:,.0f}"
                    )
        if once:
            return
        click.echo(f"... sleeping {interval}s")
        time.sleep(interval)


@main.command()
@click.argument("provider")
@click.option("--limit", default=30, show_default=True, help="How many rows")
@click.pass_context
def history(ctx: click.Context, provider: str, limit: int) -> None:
    """Show last N snapshots for a provider."""
    cfg = _load(ctx.obj["config_path"])
    with Store(cfg.db_path) as store:
        rows = store.history(provider, limit=limit)
        if not rows:
            click.echo(f"no snapshots for {provider}")
            return
        for row in rows:
            ts = datetime.fromisoformat(row["captured_at"]).strftime("%Y-%m-%d %H:%M")
            click.echo(
                f"{ts}  used={row['used']:>14,.0f} / {row['limit']:>14,.0f} "
                f"({(100.0*row['used']/row['limit']) if row['limit'] else 0:5.1f}%) "
                f"{row['units']}"
            )


if __name__ == "__main__":
    main()
