# Deploying on the VPS

The app runs as one Docker container (`recovery-app`, host network, port 8000) with the named volume
`recovery_data` mounted at `/app/data` (SQLite file `/app/data/recovery.db`).

## One-time: the env file

Create `/root/recovery.env` (owner-only) with one `NAME=value` per line, no quotes, no `export`:

```
chmod 600 /root/recovery.env
```

Variables: `JWT_SECRET`, `SYNC_TOKEN`, `SHOP_NAME`, `SHOP_PHONE`, and optionally `DEFAULT_CREDIT_DAYS` (30).
`SEED_ADMIN_USERNAME`, `SEED_ADMIN_PASSWORD`, `SEED_USERNAME`, `SEED_PASSWORD` only matter on an empty database
(they name the first accounts). `DATABASE_URL` is set by deploy.sh to `sqlite:////app/data/recovery.db`
(the file inside the volume) whatever the env file says.
Never commit this file or paste its values anywhere. Use another path with `ENV_FILE=/path deploy/deploy.sh`.

## Deploy

```
cd /root/recovery-tracker-deploy
git pull
deploy/deploy.sh --dry-run     # prints the steps, changes nothing
deploy/deploy.sh
```

What it does: backs up the database to `/root/backups/recovery_pre-deploy_<UTC time>.db` (aborts if the copy is
empty), builds `recovery-tracker:<git sha>`, stops the old container and keeps it as `recovery-app-prev`, starts the
new one with `--restart unless-stopped`, waits up to 90 s for `/api/health` to return 200, checks that the new
container is running without restarts and sees at least as many customers as the backup, then removes the old
container. If any check fails it prints the last 50 log lines, removes it and starts the old one again
(exit code 1).

Overrides (environment): `CONTAINER`, `IMAGE`, `VOLUME`, `PORT`, `ENV_FILE`, `BACKUP_DIR`, `WAIT_SECS`.

## Roll back by hand

Older images stay on the host as `recovery-tracker:<sha>` (tag the image that was running before the
first scripted deploy yourself, e.g. `docker tag <image id> recovery-tracker:pre-script`):

```
docker images recovery-tracker
docker rm -f recovery-app
docker run -d --name recovery-app --restart unless-stopped --network host \
  -v recovery_data:/app/data --env-file /root/recovery.env \
  -e DATABASE_URL=sqlite:////app/data/recovery.db recovery-tracker:<old-sha>
```

If the data itself is damaged, stop the container and restore a backup over the volume's `recovery.db`
(`gunzip -c` first for `recovery_<ts>.db.gz`).

## Backups

- Before every deploy: `/root/backups/recovery_pre-deploy_<UTC time>.db`.
- Nightly cron (separate, unchanged): `/root/backups/recovery_<ts>.db.gz`.

`docker ps` shows `(healthy)` once the image's HEALTHCHECK passes.
