# The real-data gate: proof and sign-off

Phase 3 ([measurement plan](planning/phase-3-measurement-plan.md), "Ava's real-data gate")
sets seven lines. Until the operator signs every one on the deployed commit, only made-up
data goes through Yosan. This page says what proves each line, whether CI proves it on
every push or a person has to check it, and where the sign-off goes.

"CI" means `make check` in the `check` job of `.github/workflows/ci.yml`. That job sets
`AVA_REQUIRE_DB=1`, so the database tests run there and can't be skipped.

## The lines

| # | The line | Proven by | How | Status |
|---|---|---|---|---|
| 1 | No owner sees another's entries or photos, through any tool | Postgres row security: `tests/ava/database/test_row_security.py` (every content table has it, no login bypasses it). The tools: the red-team pass, `tests/ava/ask/test_mcp_red_team.py` (an owner named in the arguments, a token signed with another key, garbled and expired tokens, a business against a personal token, search patterns and injections, another owner's photo ids, a tool that isn't offered), and `tests/ava/ask/test_mcp_server.py`. The routes: `tests/ava/entries/test_attach_safety.py`, `tests/web/test_web_routes.py: test_nobody_reads_a_business_they_are_not_in` | CI | Proven |
| 2 | Photos never reach a model, the pipeline or the operator | Stored encrypted under the owner's key: `tests/ava/entries/test_attach.py` (`test_an_attached_photo_is_stored_encrypted_and_recorded`, `test_the_pipeline_login_cannot_read_files`, `test_a_stored_file_is_readable_by_its_owner_account_only`). The model gets a photo's id, never the image, and the admin console never lists or opens one: `tests/ava/entries/test_photo_privacy.py` | CI | Proven |
| 3 | Deletion completes within 14 days, and a restore doesn't bring it back | `tests/ava/deletion/test_deletion.py` (the 3-day grace period), `tests/ava/deletion/test_end_to_end_deletion.py` (gone from Yosan, the pipeline and the lake), `tests/ava/deletion/test_deletion_list.py: test_a_restored_person_is_deleted_again`. Budget: 3 days' grace + 1 for the lake + 7 for backups fits in 14 | CI, plus the restore drill below | Proven |
| 4 | Backups are encrypted and kept 7 days; a restore is tested and timed | `tests/ops/test_backup_folder.py` (both halves encrypted, nights older than six days removed), `tests/ops/test_backup_pull.py`. The drill: `ops/backup/restore_drill.sh` ([backups](backups.md)), passed and timed on 2026-12-28 | CI, plus the timed drill below | Proven |
| 5 | Only the web app (HTTPS) and SSH, for the backup pull, are reachable from outside; the bot only calls out to Telegram | [deploy.md](deploy.md), "What is reachable". The web app is published only on the Docker bridge address, which isn't public, so the shared Caddy can reach it; WAHA only on loopback (3010); the other Yosan containers publish nothing. The firewall denies incoming by default and allows in only 22/tcp, 80/tcp, 443/tcp and 443/udp (the shared Caddy's HTTP/3), plus one host port from Docker's private network only | A port probe from the server and from outside | Proven |
| 6 | The consent notice says what is stored, who sees what (the outside model provider included) and how to delete it; each person's consent is recorded | The text: `src/ava/agreement/texts/v9.{id,en,ja}.md` (D35, D49, D121), also public at `/terms`. Each acceptance is a row in `agreement_acceptances` (user, version, channel, time): `tests/ava/agreement/test_agreement.py`, `tests/bot/test_bot_agreement.py`, `tests/web/test_web_agreement.py`. Someone starting on WhatsApp also accepts WhatsApp's clauses, a `feature_choices` row (feature "whatsapp", notice version, channel, time; `src/ava/whatsapp/terms.py: accept_whatsapp_terms`, D90): `tests/whatsapp/test_whatsapp_terms.py` | CI records it; the operator signs the text | Signed |
| 7 | The gate's checks are re-run on the deployed commit | Every push to `main` runs CI and publishes images tagged `:main` and the commit; the server runs those images (`tests/ops/test_deploy_layout.py: test_the_server_runs_the_images_ci_publishes_and_backups_check_the_same_one`) | The operator links the green run | Linked |

## What the operator does to sign it off

1. **The timed drill (lines 3 and 4).** On the Mac, from the repo:

   ```bash
   time ops/backup/restore_drill.sh ~/YosanBackups ~/.ava-backup-key.txt
   ```

   It restores the newest backup into a throwaway Postgres, re-applies the deletion list,
   checks nobody on it is back, and removes everything it decrypted. Write down whether it
   passed and how long it took.
2. **The port probe (line 5).** The server session checks what listens, the firewall
   rules, and an outside view where it can. The result goes below; the server's address
   never goes in this repo.
3. **The consent text (line 6).** Read v9 in Indonesian, English and Japanese, and sign
   below.
4. **The deployed commit (line 7).** Note the commit the server runs (the server
   session's deploy report gives it) and link its green CI run.

## Sign-off

| | |
|---|---|
| Deployed commit | `50100201` (Yosan 1.0 with its fixes and agreement v9, deployed 2026-12-27) |
| Its CI run | [run 52115528902](https://github.com/NabilRobert/ava-finance-agent/actions/runs/52115528902) (green) |
| Restore drill (lines 3, 4) | passed, in 13 seconds, on 2026-12-28, with the backup of 2026-12-26 18:15 UTC. The deletion list was empty, so nobody had to be deleted again: `tests/ava/deletion/test_deletion_list.py` proves that part |
| Port probe (line 5) | ports open: 22, 80, 443 (tcp) and 443 (udp); firewall default deny in; checked from the server and from outside, on 2026-12-26 |
| Read v9 (line 6) | read and accepted by the operator, on 2026-12-28 |
| Signed | by the operator, on 2026-12-28 |
