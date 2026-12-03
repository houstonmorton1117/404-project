# Showtime — Deployment Guide

How Showtime runs on AWS, how to deploy a new version, and how to roll one back.
Maintained by Obi Achebe. Last verified 12/3/2026.

---

## 1. What the live site is made of

| Piece | Value |
|---|---|
| Live URL | http://showtime-env.eba-rypumbyk.us-east-2.elasticbeanstalk.com |
| Region | us-east-2 (Ohio) — everything lives here |
| Elastic Beanstalk application | `showtime` |
| Elastic Beanstalk environment | `showtime-env` |
| Platform | 64bit Amazon Linux 2023 v4.13.11 running Python 3.11 |
| Environment type | Single instance, no load balancer |
| Database | Amazon RDS `showtime-db`, PostgreSQL 16.15, db.t4g.micro, Single-AZ |
| Database endpoint | showtime-db.cb4kicmuykx7.us-east-2.rds.amazonaws.com:5432 |
| Image storage | Amazon S3 bucket `showtime-marketplace` |

The environment is **single-instance on purpose**: it keeps the project inside the AWS
Free Tier. The trade-off is that there is no load balancer, so there is no HTTPS — see
Known limitations at the end.

---

## 2. Files in the repository that control the deployment

**`Procfile`** — tells Elastic Beanstalk how to start the app.

```
web: gunicorn --pythonpath backend app:app
```

`--pythonpath backend` is required. The app imports modules as `from db import ...` and
`from controllers... import ...`, which only resolve when `backend/` is on the Python path.

**`.platform/nginx/conf.d/upload_size.conf`** — raises nginx's upload limit.

```
client_max_body_size 25M;
```

Elastic Beanstalk's nginx defaults to 1MB and rejects listing photos with a 413 before the
request ever reaches Flask. This must stay in sync with `MAX_CONTENT_LENGTH` in `app.py`.

**`requirements.txt`** — installed automatically on every deploy. If a new package is added
and not listed here, the deploy succeeds and the site then fails to start.

---

## 3. Environment variables

These are set on the environment, never committed. Nothing in `.env` is uploaded; `.env` is
gitignored and only used on developer machines.

| Variable | What it does |
|---|---|
| `DB_HOST` | RDS endpoint |
| `DB_NAME` | Database name |
| `DB_USER` | Database user |
| `DB_PASSWORD` | Database password |
| `DB_PORT` | 5432 |
| `DB_SSLMODE` | Encrypts the database connection |
| `SECRET_KEY` | Signs Flask session cookies. Changing it logs everyone out |
| `MAIL_SERVER` | smtp.gmail.com — SMTP host for signup verification codes |
| `MAIL_PORT` | 587 |
| `MAIL_USERNAME` | Gmail address the codes are sent from |
| `MAIL_APP_PASSWORD` | Google App Password, **not** the account password |
| `STRIPE_SECRET_KEY` | Server-side Stripe key. Stays on the server |
| `STRIPE_PUBLISHABLE_KEY` | Sent to the browser for the Stripe card field |
| `STRIPE_WEBHOOK_SECRET` | Verifies that webhook calls really come from Stripe |
| `AWS_S3_BUCKET` | Bucket that holds listing images |
| `AWS_REGION` | us-east-2 |
| `PYTHONPATH` | Backs up the `--pythonpath` setting in the Procfile |

**Do not set `LOCAL_EMAIL_FALLBACK` on the live site.** It prints verification codes to the
server log instead of emailing them, which is for local development only.

### Reading and changing them

```bash
eb printenv
```

```bash
eb setenv KEY1=value1 KEY2=value2
```

Set everything you need in **one** `eb setenv` command. Each one restarts the environment,
which takes about two minutes and briefly takes the site down.

---

## 4. Stripe webhook

Stripe calls the app when a payment succeeds, fails or is refunded.

1. Stripe dashboard → **Developers → Webhooks → Add endpoint**
2. URL: `http://showtime-env.eba-rypumbyk.us-east-2.elasticbeanstalk.com/webhooks/stripe`
3. Subscribe it to the payment events the app handles
4. Copy the `whsec_...` signing secret and set it as `STRIPE_WEBHOOK_SECRET`

Without that secret the endpoint rejects every call, so payment status updates and refund
confirmations never arrive. Checkout itself still works.

---

## 5. S3 bucket

Bucket `showtime-marketplace` holds listing photos, store logos and return photos. The app
reads the bucket name from `AWS_S3_BUCKET`. The instance reaches it through its IAM instance
profile, so no access keys are stored on the server.

---

## 6. Database access

RDS `showtime-db` is publicly reachable but guarded by a security group that only allows
port 5432 from approved addresses.

To connect from a new location (pgAdmin, psql, running the tests locally):

1. Get your public IP from https://checkip.amazonaws.com
2. EC2 console → **Security Groups** → `sg-00cffd0ab87ef83b7` → **Inbound rules** → **Edit**
3. Add a rule: Type **PostgreSQL**, Port **5432**, Source your IP
4. Save

Campus addresses are already covered by the `137.198.0.0/16` rule. A home or coffee-shop IP
changes, so this has to be redone when it does. A connection that hangs with no error is
almost always this.

---

## 7. Deploying a new version

```bash
cd ~/Documents/showtime-deploy
git checkout main
git pull origin main
eb deploy
eb status
```

Wait for `Health: Green`, then check the site answers:

```bash
curl -i http://showtime-env.eba-rypumbyk.us-east-2.elasticbeanstalk.com/health
```

It should return `{"status": "ok"}` with a 200.

`eb deploy` uploads the files **committed to the current branch**, not your uncommitted
working tree. Commit first, or you will deploy the previous code and wonder why nothing
changed.

The default environment is stored **per git branch** in `.elasticbeanstalk/config.yml`. On a
branch that has never deployed, `eb deploy` fails with *"This branch does not have a default
environment."* Fix it with:

```bash
eb use showtime-env
```

### After deploying

- Confirm `/health` returns 200
- Sign up with a Hampton email and confirm the verification code arrives
- Check a listing image loads, which proves S3 is reachable
- Tell the team the deploy is done — the live site is the only place their merged work is visible

---

## 8. Rolling back

Every deploy is saved as an application version, so rolling back is choosing an older one.

**Console:** Elastic Beanstalk → application `showtime` → **Application versions** → tick the
previous version → **Actions → Deploy** → choose `showtime-env`.

**Command line:**

```bash
eb appversion
eb deploy --version <version-label>
```

Version labels look like `app-6317-261201_012639523369`, where the middle part is the commit
and the end is the date and time.

A rollback only reverses **code**. It does not undo an environment variable change or a
database migration. `init_db.py` runs on every start and only adds tables and columns, so a
rollback will not drop anyone's data, but a column added by a newer version stays behind.

---

## 9. Backups and restore

See the backup and restore steps in the README, owned by Saffie Cherif. In short:

- **Database:** RDS automated backups, restored with **Restore to point in time**, which
  creates a *new* instance. Point the environment at it by updating `DB_HOST`.
- **Images:** S3 bucket versioning, so an overwritten or deleted object can be recovered.

---

## 10. Known limitations

**No HTTPS.** The environment is single-instance with no load balancer, so it only answers on
`http://`. Traffic is unencrypted, and `SESSION_COOKIE_SECURE` **cannot** be turned on — a
secure cookie is never sent over HTTP, so switching it on would stop everyone logging in.
Fixing it properly means adding a load balancer and an ACM certificate, which moves the
environment out of the Free Tier.

**Signup is rate limited to 3 per hour per IP address.** Everyone on campus shares one
outbound address, so the fourth person to create an account in any hour is blocked. This has
bitten live demos. Raise the limit or key it on something other than raw IP before a demo.

**Single instance, Single-AZ.** No redundancy. If the instance or the availability zone fails,
the site is down until it is rebuilt.

**Restarts drop rate-limit state.** Limits are stored in memory, so every deploy clears them.

---

## 11. Quick reference

```bash
eb status                   # health and current version
eb printenv                 # environment variables
eb setenv KEY=value         # set variables (restarts the environment)
eb deploy                   # deploy the current branch
eb deploy --version LABEL   # roll back to an older version
eb appversion               # list saved versions
eb logs --all               # full logs
eb open                     # open the site in a browser
```
