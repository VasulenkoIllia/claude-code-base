---
name: database-migrations
description: "Safe, reversible database migration patterns: forward-only production changes, expand-contract zero-downtime renames, concurrent indexes, batched backfills, and per-tool workflows for PostgreSQL, Prisma, and Drizzle. Use when writing a schema or data migration, adding a column or index to a large table, planning a rollback, or preparing a zero-downtime deploy."
metadata:
  origin: ECC
---
Project rules (AGENTS.md, CLAUDE.md), the base rules in ~/.claude/rules and the existing repo contract win over this skill. Apply it to new and changed code only.

# Database Migration Patterns

Safe, reversible database schema changes for production systems.

## When to Activate

- Creating or altering database tables
- Adding/removing columns or indexes
- Running data backfills or transforms (batched scripts, not migrations)
- Planning zero-downtime schema changes
- Setting up migration tooling for a new project

## Core Principles

1. **Every schema change is a migration** — never alter production databases manually
2. **Migrations are forward-only in production** — rollbacks use new forward migrations
3. **A backfill is not a migration** — the migration holds the DDL; the data backfill is a separate batched script in the repo, run outside the migration: safe to rerun, `--dry-run` with counts, prints the target DB name (no URL) before writing and exits if it is the wrong one
4. **Test migrations against production-sized data** — a migration that works on 100 rows may lock on 10M
5. **Migrations are immutable once deployed** — never edit a migration that has run in production

## Migration Safety Checklist

Before applying any migration:

- [ ] Lock modes and expected hold times reviewed; no table rewrite or full scan under ACCESS EXCLUSIVE on a large or hot table; use concurrent operations where supported
- [ ] On populated tables, new columns are nullable or have defaults compatible with their constraints; NOT NULL on a large or hot table via `CHECK (col IS NOT NULL) NOT VALID` → `VALIDATE CONSTRAINT` → `SET NOT NULL` (see below)
- [ ] `lock_timeout` set for DDL on a large or hot table
- [ ] Before a DROP or SET NOT NULL that depends on a backfill: the backfill is done and verified and a backup is taken. SET NOT NULL: 0 rows where the column IS NULL. Dropping a renamed column: the last `new IS DISTINCT FROM old` count taken while both columns were still written was 0 (it is not 0 once new-only writes start)
- [ ] Indexes created concurrently (not inline with CREATE TABLE for existing tables)
- [ ] Tested against a copy of production data
- [ ] Rollback plan documented

## PostgreSQL Patterns

### Adding a Column Safely

```sql
-- Nullable column: no table rewrite, but takes ACCESS EXCLUSIVE lock
ALTER TABLE users ADD COLUMN avatar_url TEXT;

-- PostgreSQL 11+: a non-volatile default avoids a table rewrite
-- Still takes ACCESS EXCLUSIVE lock and may wait for other transactions
ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT true;

-- BAD on a populated table: existing rows would have NULL in the new column
ALTER TABLE users ADD COLUMN role TEXT NOT NULL;
-- Fails with not_null_violation (SQLSTATE 23502); does not backfill existing rows
```

Avoiding a table rewrite does not mean avoiding locks. These `ADD COLUMN`
operations take an `ACCESS EXCLUSIVE` lock, held until the transaction ends.
Keep the transaction short and use an appropriate `lock_timeout` to bound lock
acquisition waits. A volatile default such as `clock_timestamp()` requires a
table rewrite; the PostgreSQL 11+ fast path applies to non-volatile defaults.
Adding a `NOT NULL` column without a default can succeed on an empty table, so a
green run on an empty dev or CI database proves nothing about production.

### Setting NOT NULL on a Large Table

After the backfill is verified. Each step is its own migration (own transaction):

```sql
-- Migration A: instant, no scan
SET lock_timeout = '5s';
ALTER TABLE users ADD CONSTRAINT users_role_not_null CHECK (role IS NOT NULL) NOT VALID;

-- Migration B: scans the table without blocking reads or writes
SET lock_timeout = '5s';
ALTER TABLE users VALIDATE CONSTRAINT users_role_not_null;

-- Migration C: PG12+ uses the validated CHECK, so SET NOT NULL does not scan;
-- then the helper CHECK is dropped
SET lock_timeout = '5s';
ALTER TABLE users ALTER COLUMN role SET NOT NULL;
ALTER TABLE users DROP CONSTRAINT users_role_not_null;
```

### Adding an Index Without Downtime

```sql
-- BAD: Blocks writes on large tables
CREATE INDEX idx_users_email ON users (email);

-- GOOD: Non-blocking, allows concurrent writes
CREATE INDEX CONCURRENTLY idx_users_email ON users (email);

-- Note: CONCURRENTLY cannot run inside a transaction block
-- Most migration tools need special handling for this
```

### Renaming a Column (Zero-Downtime)

Never rename a column directly in production (`RENAME COLUMN` breaks the running
app version). For a pure rename (both columns represent the same value), use
expand-contract and keep `username` authoritative until the read cutover. The
steps are separate releases, not one script: never put them into one migration
file or run the block as a whole.

```sql
-- Step 1: Expand (migration 001)
SET lock_timeout = '5s';
ALTER TABLE users ADD COLUMN display_name TEXT;

-- Step 2: Deploy app v2: read username, write BOTH columns atomically.
-- Cover every INSERT/UPDATE path, including jobs, imports, and admin tools.
-- Drain old-only writers and their in-flight transactions before backfilling.

-- Step 3: Backfill existing rows with a separate batched script (principle 3),
-- not a migration. Walk key ranges past the last id (an empty range does not
-- mean done); the IS NULL loop under "Large Data Migrations" does not repair
-- stale non-NULL values. Each batch is its own transaction with a short
-- lock_timeout and copies the row's current value in the same UPDATE; save
-- progress only after COMMIT, retry a failed batch. The range below assumes an
-- integer key: start below the smallest id; uuid/cuid keys: page in key order.
UPDATE users SET display_name = username
WHERE id > 0 AND id <= 10000 -- example range; advance the bounds over every id
  AND display_name IS DISTINCT FROM username;

-- Step 4: Validate AFTER all ranges complete, while dual writes continue.
-- Require zero mismatches before switching reads.
SELECT count(*) AS mismatched_rows FROM users
WHERE display_name IS DISTINCT FROM username;

-- Step 5: Build the indexes the new reads need on display_name with CREATE
-- [UNIQUE] INDEX CONCURRENTLY (one statement per migration file, outside a
-- transaction). A unique constraint has no CONCURRENTLY form: build the unique
-- index first, then ADD CONSTRAINT ... UNIQUE USING INDEX. Check the index is
-- valid, then deploy app v3: read display_name, still write BOTH columns. Keep
-- dual writes throughout the rollback window.

-- Step 6: End of the rollback window. Re-run the step 4 count while v3 still
-- writes both columns: it must be 0. If not, stop, find the writer that skips a
-- column and reconcile those rows; do not rerun the step 3 UPDATE (after the
-- read cutover either column may be newer). Then stop backfill/reconciliation
-- workers, transfer the remaining constraints/dependencies to the new column,
-- make old-column constraints compatible with new-only INSERTs/UPDATEs, drain
-- non-app readers of username and their in-flight transactions, deploy app v4
-- using ONLY display_name and drain remaining old-column users.
-- Prisma and Drizzle read every column their schema declares, and removing the
-- field makes the next generated migration DROP the column. For v4 hide
-- username from the client without dropping it: Prisma: mark the field
-- `@ignore`; Drizzle: remove the property and move the generated DROP COLUMN
-- out of that release into a `drizzle-kit generate --custom` migration for step 7.

-- Step 7: Contract. Create the DROP migration (002) only now, in its own later
-- release: a deploy applies every pending migration at once. Needs: dependencies
-- checked, the step 6 count was 0, a backup is taken.
SET lock_timeout = '5s';
ALTER TABLE users DROP COLUMN username;
```

`IS DISTINCT FROM` repairs stale non-NULL values and handles NULL pairs without
repeatedly updating them. Do not fetch `username` into application memory and
later write that stale snapshot. Deploying dual writes does not repair earlier
drift by itself: drain old-only writers before the backfill and validate parity
before the read cutover. Once new-only writes start, never run the step 3 UPDATE
again: it overwrites newer values with stale or NULL ones, and the count is no
longer expected to be 0; do not roll back to old readers without a
reconciliation plan.

### Removing a Column Safely

```sql
-- Step 1: Remove all application references to the column
-- Step 2: Deploy application without the column reference
-- Step 3: Drop column in next migration
ALTER TABLE orders DROP COLUMN legacy_status;
```

### Large Data Migrations

```sql
-- BAD: Updates all rows in one transaction (locks table)
UPDATE users SET normalized_email = LOWER(email);

-- GOOD: Batch update with progress, run as a separate script, not inside a migration:
-- COMMIT inside DO fails in a transaction block, and migration tools wrap each migration in one
DO $$
DECLARE
  batch_size INT := 10000;
  rows_updated INT;
BEGIN
  LOOP
    UPDATE users
    SET normalized_email = LOWER(email)
    WHERE id IN (
      SELECT id FROM users
      WHERE normalized_email IS NULL
        AND email IS NOT NULL -- processed rows must drop out, or the loop never ends
      LIMIT batch_size
      FOR UPDATE SKIP LOCKED
    );
    GET DIAGNOSTICS rows_updated = ROW_COUNT;
    RAISE NOTICE 'Updated % rows', rows_updated;
    EXIT WHEN rows_updated = 0;
    COMMIT;
  END LOOP;
END $$;
```

## Prisma (TypeScript/Node.js)

### Workflow

```bash
# Create migration from schema changes
npx prisma migrate dev --name add_user_avatar

# Apply pending migrations in production
npx prisma migrate deploy

# Reset database (dev only)
npx prisma migrate reset

# Generate client after schema changes
npx prisma generate
```

### Schema Example

```prisma
model User {
  id        String   @id @default(cuid())
  email     String   @unique
  name      String?
  avatarUrl String?  @map("avatar_url")
  createdAt DateTime @default(now()) @map("created_at")
  updatedAt DateTime @updatedAt @map("updated_at")
  orders    Order[]

  @@map("users")
  @@index([email])
}
```

### Custom SQL Migration

For operations Prisma cannot express (concurrent indexes):

```bash
# Create empty migration, then edit the SQL manually
npx prisma migrate dev --create-only --name add_email_index
```

```sql
-- migrations/20240115_add_email_index/migration.sql
-- Prisma cannot generate CONCURRENTLY, so we write it manually
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_email ON users (email);
```

## Drizzle (TypeScript/Node.js)

### Workflow

```bash
# Generate migration from schema changes
npx drizzle-kit generate

# Apply migrations
npx drizzle-kit migrate

# Push schema directly (dev only, no migration file)
npx drizzle-kit push
```

### Schema Example

```typescript
import { pgTable, text, timestamp, uuid, boolean } from "drizzle-orm/pg-core";

export const users = pgTable("users", {
  id: uuid("id").primaryKey().defaultRandom(),
  email: text("email").notNull().unique(),
  name: text("name"),
  isActive: boolean("is_active").notNull().default(true),
  createdAt: timestamp("created_at").notNull().defaultNow(),
  updatedAt: timestamp("updated_at").notNull().defaultNow(),
});
```

## Zero-Downtime Migration Strategy

For critical production changes, follow the expand-contract pattern:

```
Phase 1: EXPAND
  - Add new column/table (nullable or with default)
  - Deploy: app reads OLD, writes BOTH atomically
  - Drain old-only writers and in-flight transactions
  - Backfill in committed batches (separate batched script, not a migration), then verify parity

Phase 2: MIGRATE
  - Indexes the new reads need exist on NEW; deploy: app reads from NEW, writes to BOTH
  - Monitor parity and retain dual writes throughout the rollback window

Phase 3: CONTRACT
  - End rollback window: parity count still 0 while both are written; stop backfill, migrate constraints/dependencies to NEW and relax those on OLD so new-only writes succeed
  - Drain non-app old-column readers and their in-flight transactions
  - Deploy: app only uses NEW; drain remaining old-column users
  - Before the drop: the last parity count taken under dual writes was 0, backup taken
  - Drop old column/table in a separate migration and a later release
```

### Timeline Example

Days are illustrative: each line waits for the previous one to be verified.

```
Day 1: Migration adds new_status column (nullable)
Day 1: Deploy app v2 — reads status, writes both columns atomically
Day 2: Drain old-only writers; run the batched backfill script (not a migration); require zero mismatches
Day 3: Indexes the new reads need exist on new_status; deploy app v3 — reads new_status, still writes both columns
Day 7: End rollback window; parity count still 0; stop backfill; migrate constraints/dependencies, relax those on status for new-only writes
Day 7: Drain non-app old-column readers and their in-flight transactions
Day 7: Deploy app v4 — only uses new_status; drain remaining old-column users
Later: A backup is taken; separate migration drops status after all contract gates pass
```

## Anti-Patterns

| Anti-Pattern | Why It Fails | Better Approach |
|-------------|-------------|-----------------|
| Manual SQL in production | No audit trail, unrepeatable | Migration files for schema; a data backfill is a repo script as in principle 3 |
| Editing deployed migrations | Causes drift between environments | Create new migration instead |
| Adding NOT NULL column without default to populated table | Fails because existing rows would contain NULL | Add nullable, deploy code that always writes it, backfill by batched script, then `CHECK (col IS NOT NULL) NOT VALID` → `VALIDATE CONSTRAINT` → `SET NOT NULL` |
| Inline index on large table | Blocks writes during build | CREATE INDEX CONCURRENTLY |
| Backfill inside a migration | Hard to rollback, long transactions, locks | Separate batched script outside the migration |
| Dropping column before removing code | Application errors on missing column | Remove code first, drop column next deploy |
