# Move Neon from Ohio (us-east-2) to Frankfurt (eu-central-1)

Render `karim-khaled-backend-2` is already in Frankfurt.
The live DATABASE_URL host contains `c-5.us-east-2.aws.neon.tech`.
Every SQL round-trip therefore crosses the Atlantic (~150–220 ms). Pages with
many queries then take 30–60 seconds.

## Steps

1. In Neon Console → New Project → region **AWS Europe (Frankfurt)** / `aws-eu-central-1`.
2. Copy the **direct** (non-pooler) connection string of the new project.
3. Copy the **direct** connection string of the old project.
4. From a machine with `pg_dump` / `pg_restore`:

```bash
pg_dump -Fc -v -d "$OLD_DIRECT_URL" -f neon_ohio.dump
pg_restore -v --no-owner --no-acl -d "$NEW_DIRECT_URL" neon_ohio.dump
```

5. Copy the new **pooled** connection string (`-pooler` host, `sslmode=require`).
6. Set it as `DATABASE_URL` on Render for `karim-khaled-backend-2`, then redeploy.
7. Smoke-test login, schedule, daily tasks, admin accounts.
8. Delete the Ohio project only after the smoke test passes.
