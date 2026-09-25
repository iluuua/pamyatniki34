Objective: complete pamyatniki34.ru first-month intake, analytics, search, cards and unlaunched Direct test by 2026-10-14.
Project: projects/pamyatniki34, branch site/initial; global AGENTS only; validator .codex/test-command.
Verified: HTTPS/redirects/404, mobile 390px no overflow, live form save 200, 3 synthetic leads removed from production DB, no real leads existed.
Verified: Metrika goal lead_submit after POST; GA4 Realtime shows generate_lead=1 key event; consent withdrawal reload sends no analytics requests; Webvisor record-all-fields off.
Verified: GSC domain property linked to GA4 and home indexed; Yandex Webmaster sitemap recrawl requested, Yandex home in search since 19 Sep.
Verified: Direct Pro search-only draft 714798673, 2 groups/2 ads, Volgograd, period cap 10000 RUB net, unlaunched, balance 0; old mixed draft deleted with approval.
Root cause: static site had no lead intake or tags; GA4 initial gtag wrapper queued Array instead of Arguments and suppressed collection.
Files: index.html, app/site.js, app/globals.css, privacy.html, consent.html, server/lead_service.py, deploy/*, package.json, vite.config.ts, scripts/generate-sitemap.mjs, tests/test_lead_service.py, README.md, docs/*, this file.
Backup: /root/backups/pamyatniki34/pre-work-20260925T154524Z.tar.gz; current release /var/www/pamyatniki34/releases/20260925-ga4-fix.
Blockers: Nadya's privacy email, notification recipient/channel, MAX owner/terms, Yandex Business/2GIS card access; no ad launch approval.
Next: obtain privacy email and confirmed notification recipient/channel; obtain card access; recheck Yandex DNS/sitemap and GSC crawl after processing; update Direct dates before separately authorized launch.
