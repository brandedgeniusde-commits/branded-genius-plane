-- Copyright (c) 2023-present Plane Software, Inc. and contributors
-- SPDX-License-Identifier: AGPL-3.0-only
-- See the LICENSE file for details.
--
-- Keep Supabase's Data API (anon / authenticated keys) out of Plane's schema.
-- Plane enforces permissions in Django and never uses the Data API.
--
-- Touches only the `plane` schema: tables in `public` (and their grants and policies) are
-- left exactly as they are. No row-level security is enabled here, because the application
-- role (plane_app) is not the owner of Plane's tables and deny-all RLS would lock it out.
-- Without USAGE on the schema, anon and authenticated cannot reach any object in it.
--
-- Safe to run repeatedly. `python manage.py supabase_lockdown` (run as the migration role,
-- with DB_SCHEMA=plane) does the same and also revokes default privileges for new objects.

revoke all on schema plane from anon, authenticated;
revoke all on all tables    in schema plane from anon, authenticated;
revoke all on all sequences in schema plane from anon, authenticated;
revoke all on all functions in schema plane from anon, authenticated;
