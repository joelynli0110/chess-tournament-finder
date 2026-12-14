# Hosting it yourself (optional)

You do not need anything in this folder to use the tool on your own computer. It is for
anyone who wants to run the web page on a server for others.

One server runs everything with Docker Compose: the web app, Caddy (automatic HTTPS) and a
daily data job started by a systemd timer.

## Before you start

A public site has legal duties that a local copy does not. In Germany, for example, you need
an imprint and a privacy policy. The imprint page appears only once `data/imprint.json` is
filled in from `imprint.example.json`. If people ask you to remove their data, list their FIDE
IDs in `data/excluded_fide_ids.txt` and run `uv run python -m chess_tournament_finder.retention`.

Keep the default rate limits. A server collecting every day for many visitors is exactly the
kind of load the polite defaults are there to limit.

## Steps

1. A Linux server with Docker and the Compose plugin, ports 80 and 443 open, and a domain
   whose A/AAAA records point at it. The timer runs the job as a user named `deploy` from
   `/srv/chess-tournament-finder`; change `chess-daily.service` if yours differ.
2. Get the code and set the domain:

   ```bash
   sudo mkdir -p /srv/chess-tournament-finder && sudo chown deploy:deploy /srv/chess-tournament-finder
   git clone https://github.com/joelynli0110/chess-tournament-finder.git /srv/chess-tournament-finder
   cd /srv/chess-tournament-finder
   cp deploy/env.example .env      # set SITE_DOMAIN
   ```

3. Start the web app and Caddy:

   ```bash
   docker compose build
   docker compose up -d
   docker compose logs -f caddy    # wait for "certificate obtained"
   ```

4. Run the daily job once by hand, then install the timer:

   ```bash
   chmod +x deploy/daily.sh
   deploy/daily.sh && tail -n 20 data/logs/daily.log
   sudo cp deploy/chess-daily.service deploy/chess-daily.timer /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now chess-daily.timer
   ```

   Run the daily job on one machine only, or pages are fetched twice.

5. To update: `git pull && docker compose up -d --build`.

## Backups

Everything in `data/` can be collected again, except `data/imprint.json`,
`data/excluded_fide_ids.txt` (needed to honour removal requests) and `.env`.

## Status

This setup has not been run in production yet. Expect to adjust small things on the first
deployment, and please report what you had to change.
