# Plane database schema (Community Edition)

Generated from the Django models in `apps/api/plane/db/models/` and `apps/api/plane/license/models/` of this checkout (branch `preview`).

**You do not create these tables by hand.** The `migrator` container runs `python manage.py migrate` on every start and builds/updates all of them. This file is a reference so you know what lives in PostgreSQL.

**Plane's own tables: 96.** On top of that Django and its add-ons create ~15 framework tables (listed at the end).

## Conventions

- Primary key on (almost) every table: `id uuid`.
- Tables marked **[audit]** also have: `created_at timestamptz`, `updated_at timestamptz`, `created_by_id uuid → users`, `updated_by_id uuid → users`, `deleted_at timestamptz NULL` (soft delete — rows are hidden, not removed).
- `FK → table` means a foreign key column named `<field>_id` (uuid).
- _Project-scoped_ tables carry both `project_id → projects` and `workspace_id → workspaces`.
- Roles (`role` columns in `workspace_members`, `project_members`, invites): `20 = Admin`, `15 = Member`, `5 = Guest`.
- State groups (`states.group`): `backlog`, `unstarted`, `started`, `completed`, `cancelled`, `triage`.

## Table index

| #   | Table                           | Area                               | Model                      |
| --- | ------------------------------- | ---------------------------------- | -------------------------- |
| 1   | `users`                         | Users, auth & sessions             | User                       |
| 2   | `profiles`                      | Users, auth & sessions             | Profile                    |
| 3   | `accounts`                      | Users, auth & sessions             | Account                    |
| 4   | `sessions`                      | Users, auth & sessions             | Session                    |
| 5   | `devices`                       | Users, auth & sessions             | Device                     |
| 6   | `device_sessions`               | Users, auth & sessions             | DeviceSession              |
| 7   | `social_login_connections`      | Users, auth & sessions             | SocialLoginConnection      |
| 8   | `api_tokens`                    | Users, auth & sessions             | APIToken                   |
| 9   | `api_activity_logs`             | Users, auth & sessions             | APIActivityLog             |
| 10  | `instances`                     | Instance (God mode / admin)        | Instance                   |
| 11  | `instance_admins`               | Instance (God mode / admin)        | InstanceAdmin              |
| 12  | `instance_configurations`       | Instance (God mode / admin)        | InstanceConfiguration      |
| 13  | `changelogs`                    | Instance (God mode / admin)        | ChangeLog                  |
| 14  | `workspaces`                    | Workspaces & members               | Workspace                  |
| 15  | `workspace_members`             | Workspaces & members               | WorkspaceMember            |
| 16  | `workspace_member_invites`      | Workspaces & members               | WorkspaceMemberInvite      |
| 17  | `teams`                         | Workspaces & members               | Team                       |
| 18  | `workspace_themes`              | Workspaces & members               | WorkspaceTheme             |
| 19  | `workspace_user_properties`     | Workspaces & members               | WorkspaceUserProperties    |
| 20  | `workspace_user_links`          | Workspaces & members               | WorkspaceUserLink          |
| 21  | `workspace_home_preferences`    | Workspaces & members               | WorkspaceHomePreference    |
| 22  | `workspace_user_preferences`    | Workspaces & members               | WorkspaceUserPreference    |
| 23  | `user_favorites`                | Workspaces & members               | UserFavorite               |
| 24  | `user_recent_visits`            | Workspaces & members               | UserRecentVisit            |
| 25  | `stickies`                      | Workspaces & members               | Sticky                     |
| 26  | `analytic_views`                | Workspaces & members               | AnalyticView               |
| 27  | `projects`                      | Projects & members                 | Project                    |
| 28  | `project_member_invites`        | Projects & members                 | ProjectMemberInvite        |
| 29  | `project_members`               | Projects & members                 | ProjectMember              |
| 30  | `project_identifiers`           | Projects & members                 | ProjectIdentifier          |
| 31  | `project_deploy_boards`         | Projects & members                 | ProjectDeployBoard         |
| 32  | `project_public_members`        | Projects & members                 | ProjectPublicMember        |
| 33  | `project_user_properties`       | Projects & members                 | ProjectUserProperty        |
| 34  | `deploy_boards`                 | Projects & members                 | DeployBoard                |
| 35  | `issues`                        | Work items (issues)                | Issue                      |
| 36  | `issue_blockers`                | Work items (issues)                | IssueBlocker               |
| 37  | `issue_relations`               | Work items (issues)                | IssueRelation              |
| 38  | `issue_mentions`                | Work items (issues)                | IssueMention               |
| 39  | `issue_assignees`               | Work items (issues)                | IssueAssignee              |
| 40  | `issue_links`                   | Work items (issues)                | IssueLink                  |
| 41  | `issue_attachments`             | Work items (issues)                | IssueAttachment            |
| 42  | `issue_activities`              | Work items (issues)                | IssueActivity              |
| 43  | `issue_comments`                | Work items (issues)                | IssueComment               |
| 44  | `issue_labels`                  | Work items (issues)                | IssueLabel                 |
| 45  | `issue_sequences`               | Work items (issues)                | IssueSequence              |
| 46  | `issue_subscribers`             | Work items (issues)                | IssueSubscriber            |
| 47  | `issue_reactions`               | Work items (issues)                | IssueReaction              |
| 48  | `comment_reactions`             | Work items (issues)                | CommentReaction            |
| 49  | `issue_votes`                   | Work items (issues)                | IssueVote                  |
| 50  | `issue_versions`                | Work items (issues)                | IssueVersion               |
| 51  | `issue_description_versions`    | Work items (issues)                | IssueDescriptionVersion    |
| 52  | `issue_types`                   | Work items (issues)                | IssueType                  |
| 53  | `project_issue_types`           | Work items (issues)                | ProjectIssueType           |
| 54  | `draft_issues`                  | Work items (issues)                | DraftIssue                 |
| 55  | `draft_issue_assignees`         | Work items (issues)                | DraftIssueAssignee         |
| 56  | `draft_issue_labels`            | Work items (issues)                | DraftIssueLabel            |
| 57  | `draft_issue_modules`           | Work items (issues)                | DraftIssueModule           |
| 58  | `draft_issue_cycles`            | Work items (issues)                | DraftIssueCycle            |
| 59  | `descriptions`                  | Work items (issues)                | Description                |
| 60  | `description_versions`          | Work items (issues)                | DescriptionVersion         |
| 61  | `states`                        | Work items (issues)                | State                      |
| 62  | `labels`                        | Work items (issues)                | Label                      |
| 63  | `estimates`                     | Work items (issues)                | Estimate                   |
| 64  | `estimate_points`               | Work items (issues)                | EstimatePoint              |
| 65  | `cycles`                        | Cycles & modules                   | Cycle                      |
| 66  | `cycle_issues`                  | Cycles & modules                   | CycleIssue                 |
| 67  | `cycle_user_properties`         | Cycles & modules                   | CycleUserProperties        |
| 68  | `modules`                       | Cycles & modules                   | Module                     |
| 69  | `module_members`                | Cycles & modules                   | ModuleMember               |
| 70  | `module_issues`                 | Cycles & modules                   | ModuleIssue                |
| 71  | `module_links`                  | Cycles & modules                   | ModuleLink                 |
| 72  | `module_user_properties`        | Cycles & modules                   | ModuleUserProperties       |
| 73  | `intakes`                       | Intake                             | Intake                     |
| 74  | `intake_issues`                 | Intake                             | IntakeIssue                |
| 75  | `pages`                         | Pages (docs/wiki)                  | Page                       |
| 76  | `page_logs`                     | Pages (docs/wiki)                  | PageLog                    |
| 77  | `page_labels`                   | Pages (docs/wiki)                  | PageLabel                  |
| 78  | `project_pages`                 | Pages (docs/wiki)                  | ProjectPage                |
| 79  | `page_versions`                 | Pages (docs/wiki)                  | PageVersion                |
| 80  | `issue_views`                   | Views                              | IssueView                  |
| 81  | `notifications`                 | Notifications                      | Notification               |
| 82  | `user_notification_preferences` | Notifications                      | UserNotificationPreference |
| 83  | `email_notification_logs`       | Notifications                      | EmailNotificationLog       |
| 84  | `file_assets`                   | Files / assets                     | FileAsset                  |
| 85  | `webhooks`                      | Webhooks                           | Webhook                    |
| 86  | `webhook_logs`                  | Webhooks                           | WebhookLog                 |
| 87  | `project_webhooks`              | Webhooks                           | ProjectWebhook             |
| 88  | `importers`                     | Import / export                    | Importer                   |
| 89  | `exporters`                     | Import / export                    | ExporterHistory            |
| 90  | `integrations`                  | Integrations (legacy GitHub/Slack) | Integration                |
| 91  | `workspace_integrations`        | Integrations (legacy GitHub/Slack) | WorkspaceIntegration       |
| 92  | `github_repositories`           | Integrations (legacy GitHub/Slack) | GithubRepository           |
| 93  | `github_repository_syncs`       | Integrations (legacy GitHub/Slack) | GithubRepositorySync       |
| 94  | `github_issue_syncs`            | Integrations (legacy GitHub/Slack) | GithubIssueSync            |
| 95  | `github_comment_syncs`          | Integrations (legacy GitHub/Slack) | GithubCommentSync          |
| 96  | `slack_project_syncs`           | Integrations (legacy GitHub/Slack) | SlackProjectSync           |

## Users, auth & sessions

### `users`

Model `User` — `apps/api/plane/db/models/user.py`

| Column                       | Type          | Null | Notes              |
| ---------------------------- | ------------- | ---- | ------------------ |
| `id`                         | uuid          | no   | primary key        |
| `username`                   | varchar       | no   | unique             |
| `mobile_number`              | varchar       | yes  |                    |
| `email`                      | varchar       | yes  | unique             |
| `display_name`               | varchar       | no   |                    |
| `first_name`                 | varchar       | no   |                    |
| `last_name`                  | varchar       | no   |                    |
| `avatar`                     | text          | no   |                    |
| `avatar_asset_id`            | uuid          | yes  | FK → `file_assets` |
| `cover_image`                | varchar (url) | yes  |                    |
| `cover_image_asset_id`       | uuid          | yes  | FK → `file_assets` |
| `date_joined`                | timestamptz   | no   |                    |
| `created_at`                 | timestamptz   | no   |                    |
| `updated_at`                 | timestamptz   | no   |                    |
| `last_location`              | varchar       | no   |                    |
| `created_location`           | varchar       | no   |                    |
| `is_superuser`               | boolean       | no   |                    |
| `is_managed`                 | boolean       | no   |                    |
| `is_password_expired`        | boolean       | no   |                    |
| `is_active`                  | boolean       | no   |                    |
| `is_staff`                   | boolean       | no   |                    |
| `is_email_verified`          | boolean       | no   |                    |
| `is_password_autoset`        | boolean       | no   |                    |
| `is_password_reset_required` | boolean       | no   |                    |
| `token`                      | varchar       | no   |                    |
| `last_active`                | timestamptz   | yes  |                    |
| `last_login_time`            | timestamptz   | yes  |                    |
| `last_logout_time`           | timestamptz   | yes  |                    |
| `last_login_ip`              | varchar       | no   |                    |
| `last_logout_ip`             | varchar       | no   |                    |
| `last_login_medium`          | varchar       | no   |                    |
| `last_login_uagent`          | text          | no   |                    |
| `token_updated_at`           | timestamptz   | yes  |                    |
| `is_bot`                     | boolean       | no   |                    |
| `bot_type`                   | varchar       | yes  |                    |
| `user_timezone`              | varchar       | no   |                    |
| `is_email_valid`             | boolean       | no   |                    |
| `masked_at`                  | timestamptz   | yes  |                    |

### `profiles`

Model `Profile` — `apps/api/plane/db/models/user.py`

| Column                         | Type           | Null | Notes            |
| ------------------------------ | -------------- | ---- | ---------------- |
| `created_at`                   | timestamptz    | no   |                  |
| `updated_at`                   | timestamptz    | no   |                  |
| `id`                           | uuid           | no   | primary key      |
| `user_id`                      | uuid           | no   | 1:1 FK → `users` |
| `theme`                        | jsonb          | no   |                  |
| `is_app_rail_docked`           | boolean        | no   |                  |
| `is_tour_completed`            | boolean        | no   |                  |
| `onboarding_step`              | jsonb          | no   |                  |
| `use_case`                     | text           | yes  |                  |
| `role`                         | varchar        | yes  |                  |
| `is_onboarded`                 | boolean        | no   |                  |
| `last_workspace_id`            | uuid           | yes  |                  |
| `billing_address_country`      | varchar        | no   |                  |
| `billing_address`              | jsonb          | yes  |                  |
| `has_billing_address`          | boolean        | no   |                  |
| `company_name`                 | varchar        | no   |                  |
| `notification_view_mode`       | varchar        | no   |                  |
| `is_smooth_cursor_enabled`     | boolean        | no   |                  |
| `is_mobile_onboarded`          | boolean        | no   |                  |
| `mobile_onboarding_step`       | jsonb          | no   |                  |
| `mobile_timezone_auto_set`     | boolean        | no   |                  |
| `language`                     | varchar        | no   |                  |
| `start_of_the_week`            | smallint (>=0) | no   |                  |
| `goals`                        | jsonb          | no   |                  |
| `background_color`             | varchar        | no   |                  |
| `is_navigation_tour_completed` | boolean        | no   |                  |
| `has_marketing_email_consent`  | boolean        | no   |                  |
| `is_subscribed_to_changelog`   | boolean        | no   |                  |
| `product_tour`                 | jsonb          | no   |                  |

### `accounts`

Model `Account` — `apps/api/plane/db/models/user.py`

| Column                     | Type        | Null | Notes        |
| -------------------------- | ----------- | ---- | ------------ |
| `created_at`               | timestamptz | no   |              |
| `updated_at`               | timestamptz | no   |              |
| `id`                       | uuid        | no   | primary key  |
| `user_id`                  | uuid        | no   | FK → `users` |
| `provider_account_id`      | varchar     | no   |              |
| `provider`                 | varchar     | no   |              |
| `access_token`             | text        | no   |              |
| `access_token_expired_at`  | timestamptz | yes  |              |
| `refresh_token`            | text        | yes  |              |
| `refresh_token_expired_at` | timestamptz | yes  |              |
| `last_connected_at`        | timestamptz | no   |              |
| `id_token`                 | text        | no   |              |
| `metadata`                 | jsonb       | no   |              |

### `sessions`

Model `Session` — `apps/api/plane/db/models/session.py`

| Column        | Type    | Null | Notes |
| ------------- | ------- | ---- | ----- |
| `device_info` | jsonb   | yes  |       |
| `session_key` | varchar | no   |       |
| `user_id`     | varchar | yes  |       |

### `devices` [audit]

Model `Device` — `apps/api/plane/db/models/device.py`

| Column        | Type    | Null | Notes        |
| ------------- | ------- | ---- | ------------ |
| `id`          | uuid    | no   | primary key  |
| `user_id`     | uuid    | no   | FK → `users` |
| `device_id`   | varchar | yes  |              |
| `device_type` | varchar | no   |              |
| `push_token`  | varchar | yes  |              |
| `is_active`   | boolean | no   |              |

### `device_sessions` [audit]

Model `DeviceSession` — `apps/api/plane/db/models/device.py`

| Column       | Type        | Null | Notes           |
| ------------ | ----------- | ---- | --------------- |
| `id`         | uuid        | no   | primary key     |
| `device_id`  | uuid        | no   | FK → `devices`  |
| `session_id` | uuid        | no   | FK → `sessions` |
| `is_active`  | boolean     | no   |                 |
| `user_agent` | varchar     | yes  |                 |
| `ip_address` | inet        | yes  |                 |
| `start_time` | timestamptz | no   |                 |
| `end_time`   | timestamptz | yes  |                 |

### `social_login_connections` [audit]

Model `SocialLoginConnection` — `apps/api/plane/db/models/social_connection.py`

| Column             | Type        | Null | Notes        |
| ------------------ | ----------- | ---- | ------------ |
| `id`               | uuid        | no   | primary key  |
| `medium`           | varchar     | no   |              |
| `last_login_at`    | timestamptz | yes  |              |
| `last_received_at` | timestamptz | yes  |              |
| `user_id`          | uuid        | no   | FK → `users` |
| `token_data`       | jsonb       | yes  |              |
| `extra_data`       | jsonb       | yes  |              |

### `api_tokens` [audit]

Model `APIToken` — `apps/api/plane/db/models/api.py`

| Column         | Type           | Null | Notes             |
| -------------- | -------------- | ---- | ----------------- |
| `id`           | uuid           | no   | primary key       |
| `label`        | varchar        | no   |                   |
| `description`  | text           | no   |                   |
| `is_active`    | boolean        | no   |                   |
| `last_used`    | timestamptz    | yes  |                   |
| `token`        | varchar        | no   | unique            |
| `user_id`      | uuid           | no   | FK → `users`      |
| `user_type`    | smallint (>=0) | no   |                   |
| `workspace_id` | uuid           | yes  | FK → `workspaces` |
| `expired_at`   | timestamptz    | yes  |                   |

### `api_activity_logs` [audit]

Model `APIActivityLog` — `apps/api/plane/db/models/api.py`

| Column             | Type          | Null | Notes       |
| ------------------ | ------------- | ---- | ----------- |
| `id`               | uuid          | no   | primary key |
| `token_identifier` | varchar       | no   |             |
| `path`             | varchar       | no   |             |
| `method`           | varchar       | no   |             |
| `query_params`     | text          | yes  |             |
| `headers`          | text          | yes  |             |
| `body`             | text          | yes  |             |
| `response_code`    | integer (>=0) | no   |             |
| `response_body`    | text          | yes  |             |
| `ip_address`       | inet          | yes  |             |
| `user_agent`       | varchar       | yes  |             |

## Instance (God mode / admin)

### `instances` [audit]

Model `Instance` — `apps/api/plane/license/models/instance.py`

| Column                          | Type        | Null | Notes       |
| ------------------------------- | ----------- | ---- | ----------- |
| `id`                            | uuid        | no   | primary key |
| `instance_name`                 | varchar     | no   |             |
| `whitelist_emails`              | text        | yes  |             |
| `instance_id`                   | varchar     | no   | unique      |
| `current_version`               | varchar     | no   |             |
| `latest_version`                | varchar     | yes  |             |
| `edition`                       | varchar     | no   |             |
| `domain`                        | text        | no   |             |
| `last_checked_at`               | timestamptz | no   |             |
| `namespace`                     | varchar     | yes  |             |
| `is_telemetry_enabled`          | boolean     | no   |             |
| `is_support_required`           | boolean     | no   |             |
| `is_setup_done`                 | boolean     | no   |             |
| `is_signup_screen_visited`      | boolean     | no   |             |
| `is_verified`                   | boolean     | no   |             |
| `is_test`                       | boolean     | no   |             |
| `is_current_version_deprecated` | boolean     | no   |             |

### `instance_admins` [audit]

Model `InstanceAdmin` — `apps/api/plane/license/models/instance.py`

| Column        | Type          | Null | Notes            |
| ------------- | ------------- | ---- | ---------------- |
| `id`          | uuid          | no   | primary key      |
| `user_id`     | uuid          | yes  | FK → `users`     |
| `instance_id` | uuid          | no   | FK → `instances` |
| `role`        | integer (>=0) | no   |                  |
| `is_verified` | boolean       | no   |                  |

### `instance_configurations` [audit]

Model `InstanceConfiguration` — `apps/api/plane/license/models/instance.py`

| Column         | Type    | Null | Notes       |
| -------------- | ------- | ---- | ----------- |
| `id`           | uuid    | no   | primary key |
| `key`          | varchar | no   | unique      |
| `value`        | text    | yes  |             |
| `category`     | text    | no   |             |
| `is_encrypted` | boolean | no   |             |

### `changelogs` [audit]

Model `ChangeLog` — `apps/api/plane/license/models/instance.py`

| Column                 | Type        | Null | Notes       |
| ---------------------- | ----------- | ---- | ----------- |
| `id`                   | uuid        | no   | primary key |
| `title`                | varchar     | no   |             |
| `description`          | text        | no   |             |
| `version`              | varchar     | no   |             |
| `tags`                 | jsonb       | no   |             |
| `release_date`         | timestamptz | yes  |             |
| `is_release_candidate` | boolean     | no   |             |

## Workspaces & members

### `workspaces` [audit]

Model `Workspace` — `apps/api/plane/db/models/workspace.py`

| Column              | Type           | Null | Notes              |
| ------------------- | -------------- | ---- | ------------------ |
| `id`                | uuid           | no   | primary key        |
| `name`              | varchar        | no   |                    |
| `logo`              | text           | yes  |                    |
| `logo_asset_id`     | uuid           | yes  | FK → `file_assets` |
| `owner_id`          | uuid           | no   | FK → `users`       |
| `slug`              | varchar (slug) | no   | unique             |
| `organization_size` | varchar        | yes  |                    |
| `timezone`          | varchar        | no   |                    |
| `background_color`  | varchar        | no   |                    |

### `workspace_members` [audit]

Model `WorkspaceMember` — `apps/api/plane/db/models/workspace.py`

| Column                      | Type           | Null | Notes             |
| --------------------------- | -------------- | ---- | ----------------- |
| `id`                        | uuid           | no   | primary key       |
| `workspace_id`              | uuid           | no   | FK → `workspaces` |
| `member_id`                 | uuid           | no   | FK → `users`      |
| `role`                      | smallint (>=0) | no   |                   |
| `company_role`              | text           | yes  |                   |
| `view_props`                | jsonb          | no   |                   |
| `default_props`             | jsonb          | no   |                   |
| `issue_props`               | jsonb          | no   |                   |
| `is_active`                 | boolean        | no   |                   |
| `getting_started_checklist` | jsonb          | no   |                   |
| `tips`                      | jsonb          | no   |                   |
| `explored_features`         | jsonb          | no   |                   |

### `workspace_member_invites` [audit]

Model `WorkspaceMemberInvite` — `apps/api/plane/db/models/workspace.py`

| Column         | Type           | Null | Notes             |
| -------------- | -------------- | ---- | ----------------- |
| `id`           | uuid           | no   | primary key       |
| `workspace_id` | uuid           | no   | FK → `workspaces` |
| `email`        | varchar        | no   |                   |
| `accepted`     | boolean        | no   |                   |
| `token`        | varchar        | no   |                   |
| `message`      | text           | yes  |                   |
| `responded_at` | timestamptz    | yes  |                   |
| `role`         | smallint (>=0) | no   |                   |

### `teams` [audit]

Model `Team` — `apps/api/plane/db/models/workspace.py`

| Column         | Type    | Null | Notes             |
| -------------- | ------- | ---- | ----------------- |
| `id`           | uuid    | no   | primary key       |
| `name`         | varchar | no   |                   |
| `description`  | text    | no   |                   |
| `workspace_id` | uuid    | no   | FK → `workspaces` |
| `logo_props`   | jsonb   | no   |                   |

### `workspace_themes` [audit]

Model `WorkspaceTheme` — `apps/api/plane/db/models/workspace.py`

| Column         | Type    | Null | Notes             |
| -------------- | ------- | ---- | ----------------- |
| `id`           | uuid    | no   | primary key       |
| `workspace_id` | uuid    | no   | FK → `workspaces` |
| `name`         | varchar | no   |                   |
| `actor_id`     | uuid    | no   | FK → `users`      |
| `colors`       | jsonb   | no   |                   |

### `workspace_user_properties` [audit]

Model `WorkspaceUserProperties` — `apps/api/plane/db/models/workspace.py`

| Column                          | Type    | Null | Notes             |
| ------------------------------- | ------- | ---- | ----------------- |
| `id`                            | uuid    | no   | primary key       |
| `workspace_id`                  | uuid    | no   | FK → `workspaces` |
| `user_id`                       | uuid    | no   | FK → `users`      |
| `filters`                       | jsonb   | no   |                   |
| `display_filters`               | jsonb   | no   |                   |
| `display_properties`            | jsonb   | no   |                   |
| `rich_filters`                  | jsonb   | no   |                   |
| `navigation_project_limit`      | integer | no   |                   |
| `navigation_control_preference` | varchar | no   |                   |

### `workspace_user_links` [audit]

Model `WorkspaceUserLink` — `apps/api/plane/db/models/workspace.py`

| Column         | Type    | Null | Notes             |
| -------------- | ------- | ---- | ----------------- |
| `id`           | uuid    | no   | primary key       |
| `workspace_id` | uuid    | no   | FK → `workspaces` |
| `project_id`   | uuid    | yes  | FK → `projects`   |
| `title`        | varchar | yes  |                   |
| `url`          | text    | no   |                   |
| `metadata`     | jsonb   | no   |                   |
| `owner_id`     | uuid    | no   | FK → `users`      |

### `workspace_home_preferences` [audit]

Model `WorkspaceHomePreference` — `apps/api/plane/db/models/workspace.py`

| Column         | Type             | Null | Notes             |
| -------------- | ---------------- | ---- | ----------------- |
| `id`           | uuid             | no   | primary key       |
| `workspace_id` | uuid             | no   | FK → `workspaces` |
| `user_id`      | uuid             | no   | FK → `users`      |
| `key`          | varchar          | no   |                   |
| `is_enabled`   | boolean          | no   |                   |
| `config`       | jsonb            | no   |                   |
| `sort_order`   | double precision | no   |                   |

### `workspace_user_preferences` [audit]

Model `WorkspaceUserPreference` — `apps/api/plane/db/models/workspace.py`

| Column         | Type             | Null | Notes             |
| -------------- | ---------------- | ---- | ----------------- |
| `id`           | uuid             | no   | primary key       |
| `workspace_id` | uuid             | no   | FK → `workspaces` |
| `user_id`      | uuid             | no   | FK → `users`      |
| `key`          | varchar          | no   |                   |
| `is_pinned`    | boolean          | no   |                   |
| `sort_order`   | double precision | no   |                   |

### `user_favorites` [audit]

Model `UserFavorite` — `apps/api/plane/db/models/favorite.py`

| Column              | Type             | Null | Notes                 |
| ------------------- | ---------------- | ---- | --------------------- |
| `id`                | uuid             | no   | primary key           |
| `workspace_id`      | uuid             | no   | FK → `workspaces`     |
| `project_id`        | uuid             | yes  | FK → `projects`       |
| `user_id`           | uuid             | no   | FK → `users`          |
| `entity_type`       | varchar          | no   |                       |
| `entity_identifier` | uuid             | yes  |                       |
| `name`              | varchar          | yes  |                       |
| `is_folder`         | boolean          | no   |                       |
| `sequence`          | double precision | no   |                       |
| `parent_id`         | uuid             | yes  | FK → `user_favorites` |

### `user_recent_visits` [audit]

Model `UserRecentVisit` — `apps/api/plane/db/models/recent_visit.py`

| Column              | Type        | Null | Notes             |
| ------------------- | ----------- | ---- | ----------------- |
| `id`                | uuid        | no   | primary key       |
| `workspace_id`      | uuid        | no   | FK → `workspaces` |
| `project_id`        | uuid        | yes  | FK → `projects`   |
| `entity_identifier` | uuid        | yes  |                   |
| `entity_name`       | varchar     | no   |                   |
| `user_id`           | uuid        | no   | FK → `users`      |
| `visited_at`        | timestamptz | no   |                   |

### `stickies` [audit]

Model `Sticky` — `apps/api/plane/db/models/sticky.py`

| Column                 | Type             | Null | Notes             |
| ---------------------- | ---------------- | ---- | ----------------- |
| `id`                   | uuid             | no   | primary key       |
| `name`                 | text             | yes  |                   |
| `description`          | jsonb            | no   |                   |
| `description_html`     | text             | no   |                   |
| `description_stripped` | text             | yes  |                   |
| `description_binary`   | bytea            | yes  |                   |
| `logo_props`           | jsonb            | no   |                   |
| `color`                | varchar          | yes  |                   |
| `background_color`     | varchar          | yes  |                   |
| `workspace_id`         | uuid             | no   | FK → `workspaces` |
| `owner_id`             | uuid             | no   | FK → `users`      |
| `sort_order`           | double precision | no   |                   |

### `analytic_views` [audit]

Model `AnalyticView` — `apps/api/plane/db/models/analytic.py`

| Column         | Type    | Null | Notes             |
| -------------- | ------- | ---- | ----------------- |
| `id`           | uuid    | no   | primary key       |
| `workspace_id` | uuid    | no   | FK → `workspaces` |
| `name`         | varchar | no   |                   |
| `description`  | text    | no   |                   |
| `query`        | jsonb   | no   |                   |
| `query_dict`   | jsonb   | no   |                   |

## Projects & members

### `projects` [audit]

Model `Project` — `apps/api/plane/db/models/project.py`

| Column                     | Type           | Null | Notes              |
| -------------------------- | -------------- | ---- | ------------------ |
| `id`                       | uuid           | no   | primary key        |
| `name`                     | varchar        | no   |                    |
| `description`              | text           | no   |                    |
| `description_text`         | jsonb          | yes  |                    |
| `description_html`         | jsonb          | yes  |                    |
| `network`                  | smallint (>=0) | no   |                    |
| `workspace_id`             | uuid           | no   | FK → `WorkSpace`   |
| `identifier`               | varchar        | no   |                    |
| `default_assignee_id`      | uuid           | yes  | FK → `users`       |
| `project_lead_id`          | uuid           | yes  | FK → `users`       |
| `emoji`                    | varchar        | yes  |                    |
| `icon_prop`                | jsonb          | yes  |                    |
| `module_view`              | boolean        | no   |                    |
| `cycle_view`               | boolean        | no   |                    |
| `issue_views_view`         | boolean        | no   |                    |
| `page_view`                | boolean        | no   |                    |
| `intake_view`              | boolean        | no   |                    |
| `is_time_tracking_enabled` | boolean        | no   |                    |
| `is_issue_type_enabled`    | boolean        | no   |                    |
| `guest_view_all_features`  | boolean        | no   |                    |
| `cover_image`              | text           | yes  |                    |
| `cover_image_asset_id`     | uuid           | yes  | FK → `file_assets` |
| `estimate_id`              | uuid           | yes  | FK → `estimates`   |
| `archive_in`               | integer        | no   |                    |
| `close_in`                 | integer        | no   |                    |
| `logo_props`               | jsonb          | no   |                    |
| `default_state_id`         | uuid           | yes  | FK → `states`      |
| `archived_at`              | timestamptz    | yes  |                    |
| `timezone`                 | varchar        | no   |                    |
| `external_source`          | varchar        | yes  |                    |
| `external_id`              | varchar        | yes  |                    |

### `project_member_invites` [audit]

Model `ProjectMemberInvite` — `apps/api/plane/db/models/project.py`

| Column         | Type           | Null | Notes             |
| -------------- | -------------- | ---- | ----------------- |
| `id`           | uuid           | no   | primary key       |
| `project_id`   | uuid           | no   | FK → `projects`   |
| `workspace_id` | uuid           | no   | FK → `workspaces` |
| `email`        | varchar        | no   |                   |
| `accepted`     | boolean        | no   |                   |
| `token`        | varchar        | no   |                   |
| `message`      | text           | yes  |                   |
| `responded_at` | timestamptz    | yes  |                   |
| `role`         | smallint (>=0) | no   |                   |

### `project_members` [audit]

Model `ProjectMember` — `apps/api/plane/db/models/project.py`

| Column          | Type             | Null | Notes             |
| --------------- | ---------------- | ---- | ----------------- |
| `id`            | uuid             | no   | primary key       |
| `project_id`    | uuid             | no   | FK → `projects`   |
| `workspace_id`  | uuid             | no   | FK → `workspaces` |
| `member_id`     | uuid             | yes  | FK → `users`      |
| `comment`       | text             | yes  |                   |
| `role`          | smallint (>=0)   | no   |                   |
| `view_props`    | jsonb            | no   |                   |
| `default_props` | jsonb            | no   |                   |
| `preferences`   | jsonb            | no   |                   |
| `sort_order`    | double precision | no   |                   |
| `is_active`     | boolean          | no   |                   |

### `project_identifiers` [audit]

Model `ProjectIdentifier` — `apps/api/plane/db/models/project.py`

| Column         | Type    | Null | Notes               |
| -------------- | ------- | ---- | ------------------- |
| `workspace_id` | uuid    | yes  | FK → `workspaces`   |
| `project_id`   | uuid    | no   | 1:1 FK → `projects` |
| `name`         | varchar | no   |                     |

### `project_deploy_boards` [audit]

Model `ProjectDeployBoard` — `apps/api/plane/db/models/project.py`

| Column         | Type    | Null | Notes             |
| -------------- | ------- | ---- | ----------------- |
| `id`           | uuid    | no   | primary key       |
| `project_id`   | uuid    | no   | FK → `projects`   |
| `workspace_id` | uuid    | no   | FK → `workspaces` |
| `anchor`       | varchar | no   | unique            |
| `comments`     | boolean | no   |                   |
| `reactions`    | boolean | no   |                   |
| `intake_id`    | uuid    | yes  | FK → `intakes`    |
| `votes`        | boolean | no   |                   |
| `views`        | jsonb   | no   |                   |

### `project_public_members` [audit]

Model `ProjectPublicMember` — `apps/api/plane/db/models/project.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `project_id`   | uuid | no   | FK → `projects`   |
| `workspace_id` | uuid | no   | FK → `workspaces` |
| `member_id`    | uuid | no   | FK → `users`      |

### `project_user_properties` [audit]

Model `ProjectUserProperty` — `apps/api/plane/db/models/project.py`

| Column               | Type             | Null | Notes             |
| -------------------- | ---------------- | ---- | ----------------- |
| `id`                 | uuid             | no   | primary key       |
| `project_id`         | uuid             | no   | FK → `projects`   |
| `workspace_id`       | uuid             | no   | FK → `workspaces` |
| `user_id`            | uuid             | no   | FK → `users`      |
| `filters`            | jsonb            | no   |                   |
| `display_filters`    | jsonb            | no   |                   |
| `display_properties` | jsonb            | no   |                   |
| `rich_filters`       | jsonb            | no   |                   |
| `preferences`        | jsonb            | no   |                   |
| `sort_order`         | double precision | no   |                   |

### `deploy_boards` [audit]

Model `DeployBoard` — `apps/api/plane/db/models/deploy_board.py`

| Column                 | Type    | Null | Notes             |
| ---------------------- | ------- | ---- | ----------------- |
| `id`                   | uuid    | no   | primary key       |
| `workspace_id`         | uuid    | no   | FK → `workspaces` |
| `project_id`           | uuid    | yes  | FK → `projects`   |
| `entity_identifier`    | uuid    | yes  |                   |
| `entity_name`          | varchar | yes  |                   |
| `anchor`               | varchar | no   | unique            |
| `is_comments_enabled`  | boolean | no   |                   |
| `is_reactions_enabled` | boolean | no   |                   |
| `intake_id`            | uuid    | yes  | FK → `intakes`    |
| `is_votes_enabled`     | boolean | no   |                   |
| `view_props`           | jsonb   | no   |                   |
| `is_activity_enabled`  | boolean | no   |                   |
| `is_disabled`          | boolean | no   |                   |

## Work items (issues)

### `issues` [audit]

Model `Issue` — `apps/api/plane/db/models/issue.py`

| Column                 | Type                    | Null | Notes                                  |
| ---------------------- | ----------------------- | ---- | -------------------------------------- |
| `id`                   | uuid                    | no   | primary key                            |
| `project_id`           | uuid                    | no   | FK → `projects`                        |
| `workspace_id`         | uuid                    | no   | FK → `workspaces`                      |
| `parent_id`            | uuid                    | yes  | FK → `issues`                          |
| `state_id`             | uuid                    | yes  | FK → `states`                          |
| `point`                | integer                 | yes  |                                        |
| `estimate_point_id`    | uuid                    | yes  | FK → `estimate_points`                 |
| `name`                 | varchar                 | no   |                                        |
| `description_json`     | jsonb                   | no   |                                        |
| `description_html`     | text                    | no   |                                        |
| `description_stripped` | text                    | yes  |                                        |
| `description_binary`   | bytea                   | yes  |                                        |
| `priority`             | varchar                 | no   |                                        |
| `start_date`           | date                    | yes  |                                        |
| `target_date`          | date                    | yes  |                                        |
| _assignees_            | many-to-many → `users`  | —    | via `issue_assignees` (no column here) |
| `sequence_id`          | integer                 | no   |                                        |
| _labels_               | many-to-many → `labels` | —    | via `issue_labels` (no column here)    |
| `sort_order`           | double precision        | no   |                                        |
| `completed_at`         | timestamptz             | yes  |                                        |
| `archived_at`          | date                    | yes  |                                        |
| `is_draft`             | boolean                 | no   |                                        |
| `external_source`      | varchar                 | yes  |                                        |
| `external_id`          | varchar                 | yes  |                                        |
| `type_id`              | uuid                    | yes  | FK → `issue_types`                     |

### `issue_blockers` [audit]

Model `IssueBlocker` — `apps/api/plane/db/models/issue.py`

| Column          | Type | Null | Notes             |
| --------------- | ---- | ---- | ----------------- |
| `id`            | uuid | no   | primary key       |
| `project_id`    | uuid | no   | FK → `projects`   |
| `workspace_id`  | uuid | no   | FK → `workspaces` |
| `block_id`      | uuid | no   | FK → `issues`     |
| `blocked_by_id` | uuid | no   | FK → `issues`     |

### `issue_relations` [audit]

Model `IssueRelation` — `apps/api/plane/db/models/issue.py`

| Column             | Type    | Null | Notes             |
| ------------------ | ------- | ---- | ----------------- |
| `id`               | uuid    | no   | primary key       |
| `project_id`       | uuid    | no   | FK → `projects`   |
| `workspace_id`     | uuid    | no   | FK → `workspaces` |
| `issue_id`         | uuid    | no   | FK → `issues`     |
| `related_issue_id` | uuid    | no   | FK → `issues`     |
| `relation_type`    | varchar | no   |                   |

### `issue_mentions` [audit]

Model `IssueMention` — `apps/api/plane/db/models/issue.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `project_id`   | uuid | no   | FK → `projects`   |
| `workspace_id` | uuid | no   | FK → `workspaces` |
| `issue_id`     | uuid | no   | FK → `issues`     |
| `mention_id`   | uuid | no   | FK → `users`      |

### `issue_assignees` [audit]

Model `IssueAssignee` — `apps/api/plane/db/models/issue.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `project_id`   | uuid | no   | FK → `projects`   |
| `workspace_id` | uuid | no   | FK → `workspaces` |
| `issue_id`     | uuid | no   | FK → `issues`     |
| `assignee_id`  | uuid | no   | FK → `users`      |

### `issue_links` [audit]

Model `IssueLink` — `apps/api/plane/db/models/issue.py`

| Column         | Type    | Null | Notes             |
| -------------- | ------- | ---- | ----------------- |
| `id`           | uuid    | no   | primary key       |
| `project_id`   | uuid    | no   | FK → `projects`   |
| `workspace_id` | uuid    | no   | FK → `workspaces` |
| `title`        | varchar | yes  |                   |
| `url`          | text    | no   |                   |
| `issue_id`     | uuid    | no   | FK → `issues`     |
| `metadata`     | jsonb   | no   |                   |

### `issue_attachments` [audit]

Model `IssueAttachment` — `apps/api/plane/db/models/issue.py`

| Column            | Type                | Null | Notes             |
| ----------------- | ------------------- | ---- | ----------------- |
| `id`              | uuid                | no   | primary key       |
| `project_id`      | uuid                | no   | FK → `projects`   |
| `workspace_id`    | uuid                | no   | FK → `workspaces` |
| `attributes`      | jsonb               | no   |                   |
| `asset`           | varchar (file path) | no   |                   |
| `issue_id`        | uuid                | no   | FK → `issues`     |
| `external_source` | varchar             | yes  |                   |
| `external_id`     | varchar             | yes  |                   |

### `issue_activities` [audit]

Model `IssueActivity` — `apps/api/plane/db/models/issue.py`

| Column             | Type             | Null | Notes                 |
| ------------------ | ---------------- | ---- | --------------------- |
| `id`               | uuid             | no   | primary key           |
| `project_id`       | uuid             | no   | FK → `projects`       |
| `workspace_id`     | uuid             | no   | FK → `workspaces`     |
| `issue_id`         | uuid             | yes  | FK → `issues`         |
| `verb`             | varchar          | no   |                       |
| `field`            | varchar          | yes  |                       |
| `old_value`        | text             | yes  |                       |
| `new_value`        | text             | yes  |                       |
| `comment`          | text             | no   |                       |
| `attachments`      | ArrayField       | no   |                       |
| `issue_comment_id` | uuid             | yes  | FK → `issue_comments` |
| `actor_id`         | uuid             | yes  | FK → `users`          |
| `old_identifier`   | uuid             | yes  |                       |
| `new_identifier`   | uuid             | yes  |                       |
| `epoch`            | double precision | yes  |                       |

### `issue_comments` [audit]

Model `IssueComment` — `apps/api/plane/db/models/issue.py`

| Column             | Type        | Null | Notes                   |
| ------------------ | ----------- | ---- | ----------------------- |
| `id`               | uuid        | no   | primary key             |
| `project_id`       | uuid        | no   | FK → `projects`         |
| `workspace_id`     | uuid        | no   | FK → `workspaces`       |
| `comment_stripped` | text        | no   |                         |
| `comment_json`     | jsonb       | no   |                         |
| `comment_html`     | text        | no   |                         |
| `description_id`   | uuid        | yes  | 1:1 FK → `descriptions` |
| `attachments`      | ArrayField  | no   |                         |
| `issue_id`         | uuid        | no   | FK → `issues`           |
| `actor_id`         | uuid        | yes  | FK → `users`            |
| `access`           | varchar     | no   |                         |
| `external_source`  | varchar     | yes  |                         |
| `external_id`      | varchar     | yes  |                         |
| `edited_at`        | timestamptz | yes  |                         |
| `parent_id`        | uuid        | yes  | FK → `issue_comments`   |

### `issue_labels` [audit]

Model `IssueLabel` — `apps/api/plane/db/models/issue.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `project_id`   | uuid | no   | FK → `projects`   |
| `workspace_id` | uuid | no   | FK → `workspaces` |
| `issue_id`     | uuid | no   | FK → `issues`     |
| `label_id`     | uuid | no   | FK → `labels`     |

### `issue_sequences` [audit]

Model `IssueSequence` — `apps/api/plane/db/models/issue.py`

| Column         | Type                    | Null | Notes             |
| -------------- | ----------------------- | ---- | ----------------- |
| `id`           | uuid                    | no   | primary key       |
| `project_id`   | uuid                    | no   | FK → `projects`   |
| `workspace_id` | uuid                    | no   | FK → `workspaces` |
| `issue_id`     | uuid                    | yes  | FK → `issues`     |
| `sequence`     | PositiveBigIntegerField | no   |                   |
| `deleted`      | boolean                 | no   |                   |

### `issue_subscribers` [audit]

Model `IssueSubscriber` — `apps/api/plane/db/models/issue.py`

| Column          | Type | Null | Notes             |
| --------------- | ---- | ---- | ----------------- |
| `id`            | uuid | no   | primary key       |
| `project_id`    | uuid | no   | FK → `projects`   |
| `workspace_id`  | uuid | no   | FK → `workspaces` |
| `issue_id`      | uuid | no   | FK → `issues`     |
| `subscriber_id` | uuid | no   | FK → `users`      |

### `issue_reactions` [audit]

Model `IssueReaction` — `apps/api/plane/db/models/issue.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `project_id`   | uuid | no   | FK → `projects`   |
| `workspace_id` | uuid | no   | FK → `workspaces` |
| `actor_id`     | uuid | no   | FK → `users`      |
| `issue_id`     | uuid | no   | FK → `issues`     |
| `reaction`     | text | no   |                   |

### `comment_reactions` [audit]

Model `CommentReaction` — `apps/api/plane/db/models/issue.py`

| Column         | Type | Null | Notes                 |
| -------------- | ---- | ---- | --------------------- |
| `id`           | uuid | no   | primary key           |
| `project_id`   | uuid | no   | FK → `projects`       |
| `workspace_id` | uuid | no   | FK → `workspaces`     |
| `actor_id`     | uuid | no   | FK → `users`          |
| `comment_id`   | uuid | no   | FK → `issue_comments` |
| `reaction`     | text | no   |                       |

### `issue_votes` [audit]

Model `IssueVote` — `apps/api/plane/db/models/issue.py`

| Column         | Type    | Null | Notes             |
| -------------- | ------- | ---- | ----------------- |
| `id`           | uuid    | no   | primary key       |
| `project_id`   | uuid    | no   | FK → `projects`   |
| `workspace_id` | uuid    | no   | FK → `workspaces` |
| `issue_id`     | uuid    | no   | FK → `issues`     |
| `actor_id`     | uuid    | no   | FK → `users`      |
| `vote`         | integer | no   |                   |

### `issue_versions` [audit]

Model `IssueVersion` — `apps/api/plane/db/models/issue.py`

| Column            | Type             | Null | Notes                   |
| ----------------- | ---------------- | ---- | ----------------------- |
| `id`              | uuid             | no   | primary key             |
| `project_id`      | uuid             | no   | FK → `projects`         |
| `workspace_id`    | uuid             | no   | FK → `workspaces`       |
| `parent`          | uuid             | yes  |                         |
| `state`           | uuid             | yes  |                         |
| `estimate_point`  | uuid             | yes  |                         |
| `name`            | varchar          | no   |                         |
| `priority`        | varchar          | no   |                         |
| `start_date`      | date             | yes  |                         |
| `target_date`     | date             | yes  |                         |
| `assignees`       | ArrayField       | no   |                         |
| `sequence_id`     | integer          | no   |                         |
| `labels`          | ArrayField       | no   |                         |
| `sort_order`      | double precision | no   |                         |
| `completed_at`    | timestamptz      | yes  |                         |
| `archived_at`     | date             | yes  |                         |
| `is_draft`        | boolean          | no   |                         |
| `external_source` | varchar          | yes  |                         |
| `external_id`     | varchar          | yes  |                         |
| `type`            | uuid             | yes  |                         |
| `cycle`           | uuid             | yes  |                         |
| `modules`         | ArrayField       | no   |                         |
| `properties`      | jsonb            | no   |                         |
| `meta`            | jsonb            | no   |                         |
| `last_saved_at`   | timestamptz      | no   |                         |
| `issue_id`        | uuid             | no   | FK → `issues`           |
| `activity_id`     | uuid             | yes  | FK → `issue_activities` |
| `owned_by_id`     | uuid             | no   | FK → `users`            |

### `issue_description_versions` [audit]

Model `IssueDescriptionVersion` — `apps/api/plane/db/models/issue.py`

| Column                 | Type        | Null | Notes             |
| ---------------------- | ----------- | ---- | ----------------- |
| `id`                   | uuid        | no   | primary key       |
| `project_id`           | uuid        | no   | FK → `projects`   |
| `workspace_id`         | uuid        | no   | FK → `workspaces` |
| `issue_id`             | uuid        | no   | FK → `issues`     |
| `description_binary`   | bytea       | yes  |                   |
| `description_html`     | text        | no   |                   |
| `description_stripped` | text        | yes  |                   |
| `description_json`     | jsonb       | no   |                   |
| `last_saved_at`        | timestamptz | no   |                   |
| `owned_by_id`          | uuid        | no   | FK → `users`      |

### `issue_types` [audit]

Model `IssueType` — `apps/api/plane/db/models/issue_type.py`

| Column            | Type             | Null | Notes             |
| ----------------- | ---------------- | ---- | ----------------- |
| `id`              | uuid             | no   | primary key       |
| `workspace_id`    | uuid             | no   | FK → `workspaces` |
| `name`            | varchar          | no   |                   |
| `description`     | text             | no   |                   |
| `logo_props`      | jsonb            | no   |                   |
| `is_epic`         | boolean          | no   |                   |
| `is_default`      | boolean          | no   |                   |
| `is_active`       | boolean          | no   |                   |
| `level`           | double precision | no   |                   |
| `external_source` | varchar          | yes  |                   |
| `external_id`     | varchar          | yes  |                   |

### `project_issue_types` [audit]

Model `ProjectIssueType` — `apps/api/plane/db/models/issue_type.py`

| Column          | Type          | Null | Notes              |
| --------------- | ------------- | ---- | ------------------ |
| `id`            | uuid          | no   | primary key        |
| `project_id`    | uuid          | no   | FK → `projects`    |
| `workspace_id`  | uuid          | no   | FK → `workspaces`  |
| `issue_type_id` | uuid          | no   | FK → `issue_types` |
| `level`         | integer (>=0) | no   |                    |
| `is_default`    | boolean       | no   |                    |

### `draft_issues` [audit]

Model `DraftIssue` — `apps/api/plane/db/models/draft.py`

| Column                 | Type                    | Null | Notes                                        |
| ---------------------- | ----------------------- | ---- | -------------------------------------------- |
| `id`                   | uuid                    | no   | primary key                                  |
| `workspace_id`         | uuid                    | no   | FK → `workspaces`                            |
| `project_id`           | uuid                    | yes  | FK → `projects`                              |
| `parent_id`            | uuid                    | yes  | FK → `issues`                                |
| `state_id`             | uuid                    | yes  | FK → `states`                                |
| `estimate_point_id`    | uuid                    | yes  | FK → `estimate_points`                       |
| `name`                 | varchar                 | yes  |                                              |
| `description_json`     | jsonb                   | no   |                                              |
| `description_html`     | text                    | no   |                                              |
| `description_stripped` | text                    | yes  |                                              |
| `description_binary`   | bytea                   | yes  |                                              |
| `priority`             | varchar                 | no   |                                              |
| `start_date`           | date                    | yes  |                                              |
| `target_date`          | date                    | yes  |                                              |
| _assignees_            | many-to-many → `users`  | —    | via `draft_issue_assignees` (no column here) |
| _labels_               | many-to-many → `labels` | —    | via `draft_issue_labels` (no column here)    |
| `sort_order`           | double precision        | no   |                                              |
| `completed_at`         | timestamptz             | yes  |                                              |
| `external_source`      | varchar                 | yes  |                                              |
| `external_id`          | varchar                 | yes  |                                              |
| `type_id`              | uuid                    | yes  | FK → `issue_types`                           |

### `draft_issue_assignees` [audit]

Model `DraftIssueAssignee` — `apps/api/plane/db/models/draft.py`

| Column           | Type | Null | Notes               |
| ---------------- | ---- | ---- | ------------------- |
| `id`             | uuid | no   | primary key         |
| `workspace_id`   | uuid | no   | FK → `workspaces`   |
| `project_id`     | uuid | yes  | FK → `projects`     |
| `draft_issue_id` | uuid | no   | FK → `draft_issues` |
| `assignee_id`    | uuid | no   | FK → `users`        |

### `draft_issue_labels` [audit]

Model `DraftIssueLabel` — `apps/api/plane/db/models/draft.py`

| Column           | Type | Null | Notes               |
| ---------------- | ---- | ---- | ------------------- |
| `id`             | uuid | no   | primary key         |
| `workspace_id`   | uuid | no   | FK → `workspaces`   |
| `project_id`     | uuid | yes  | FK → `projects`     |
| `draft_issue_id` | uuid | no   | FK → `draft_issues` |
| `label_id`       | uuid | no   | FK → `labels`       |

### `draft_issue_modules` [audit]

Model `DraftIssueModule` — `apps/api/plane/db/models/draft.py`

| Column           | Type | Null | Notes               |
| ---------------- | ---- | ---- | ------------------- |
| `id`             | uuid | no   | primary key         |
| `workspace_id`   | uuid | no   | FK → `workspaces`   |
| `project_id`     | uuid | yes  | FK → `projects`     |
| `module_id`      | uuid | no   | FK → `modules`      |
| `draft_issue_id` | uuid | no   | FK → `draft_issues` |

### `draft_issue_cycles` [audit]

Model `DraftIssueCycle` — `apps/api/plane/db/models/draft.py`

| Column           | Type | Null | Notes               |
| ---------------- | ---- | ---- | ------------------- |
| `id`             | uuid | no   | primary key         |
| `workspace_id`   | uuid | no   | FK → `workspaces`   |
| `project_id`     | uuid | yes  | FK → `projects`     |
| `draft_issue_id` | uuid | no   | FK → `draft_issues` |
| `cycle_id`       | uuid | no   | FK → `cycles`       |

### `descriptions` [audit]

Model `Description` — `apps/api/plane/db/models/description.py`

| Column                 | Type  | Null | Notes             |
| ---------------------- | ----- | ---- | ----------------- |
| `id`                   | uuid  | no   | primary key       |
| `workspace_id`         | uuid  | no   | FK → `workspaces` |
| `project_id`           | uuid  | yes  | FK → `projects`   |
| `description_json`     | jsonb | no   |                   |
| `description_html`     | text  | no   |                   |
| `description_binary`   | bytea | yes  |                   |
| `description_stripped` | text  | yes  |                   |

### `description_versions` [audit]

Model `DescriptionVersion` — `apps/api/plane/db/models/description.py`

| Column                 | Type  | Null | Notes               |
| ---------------------- | ----- | ---- | ------------------- |
| `id`                   | uuid  | no   | primary key         |
| `workspace_id`         | uuid  | no   | FK → `workspaces`   |
| `project_id`           | uuid  | yes  | FK → `projects`     |
| `description_id`       | uuid  | no   | FK → `descriptions` |
| `description_json`     | jsonb | no   |                     |
| `description_html`     | text  | no   |                     |
| `description_binary`   | bytea | yes  |                     |
| `description_stripped` | text  | yes  |                     |

### `states` [audit]

Model `State` — `apps/api/plane/db/models/state.py`

| Column            | Type             | Null | Notes             |
| ----------------- | ---------------- | ---- | ----------------- |
| `id`              | uuid             | no   | primary key       |
| `project_id`      | uuid             | no   | FK → `projects`   |
| `workspace_id`    | uuid             | no   | FK → `workspaces` |
| `name`            | varchar          | no   |                   |
| `description`     | text             | no   |                   |
| `color`           | varchar          | no   |                   |
| `slug`            | varchar (slug)   | no   |                   |
| `sequence`        | double precision | no   |                   |
| `group`           | varchar          | no   |                   |
| `is_triage`       | boolean          | no   |                   |
| `default`         | boolean          | no   |                   |
| `external_source` | varchar          | yes  |                   |
| `external_id`     | varchar          | yes  |                   |

### `labels` [audit]

Model `Label` — `apps/api/plane/db/models/label.py`

| Column            | Type             | Null | Notes             |
| ----------------- | ---------------- | ---- | ----------------- |
| `id`              | uuid             | no   | primary key       |
| `workspace_id`    | uuid             | no   | FK → `workspaces` |
| `project_id`      | uuid             | yes  | FK → `projects`   |
| `parent_id`       | uuid             | yes  | FK → `labels`     |
| `name`            | varchar          | no   |                   |
| `description`     | text             | no   |                   |
| `color`           | varchar          | no   |                   |
| `sort_order`      | double precision | no   |                   |
| `external_source` | varchar          | yes  |                   |
| `external_id`     | varchar          | yes  |                   |

### `estimates` [audit]

Model `Estimate` — `apps/api/plane/db/models/estimate.py`

| Column         | Type    | Null | Notes             |
| -------------- | ------- | ---- | ----------------- |
| `id`           | uuid    | no   | primary key       |
| `project_id`   | uuid    | no   | FK → `projects`   |
| `workspace_id` | uuid    | no   | FK → `workspaces` |
| `name`         | varchar | no   |                   |
| `description`  | text    | no   |                   |
| `type`         | varchar | no   |                   |
| `last_used`    | boolean | no   |                   |

### `estimate_points` [audit]

Model `EstimatePoint` — `apps/api/plane/db/models/estimate.py`

| Column         | Type    | Null | Notes             |
| -------------- | ------- | ---- | ----------------- |
| `id`           | uuid    | no   | primary key       |
| `project_id`   | uuid    | no   | FK → `projects`   |
| `workspace_id` | uuid    | no   | FK → `workspaces` |
| `estimate_id`  | uuid    | no   | FK → `estimates`  |
| `key`          | integer | no   |                   |
| `description`  | text    | no   |                   |
| `value`        | varchar | no   |                   |

## Cycles & modules

### `cycles` [audit]

Model `Cycle` — `apps/api/plane/db/models/cycle.py`

| Column              | Type             | Null | Notes             |
| ------------------- | ---------------- | ---- | ----------------- |
| `id`                | uuid             | no   | primary key       |
| `project_id`        | uuid             | no   | FK → `projects`   |
| `workspace_id`      | uuid             | no   | FK → `workspaces` |
| `name`              | varchar          | no   |                   |
| `description`       | text             | no   |                   |
| `start_date`        | timestamptz      | yes  |                   |
| `end_date`          | timestamptz      | yes  |                   |
| `owned_by_id`       | uuid             | no   | FK → `users`      |
| `view_props`        | jsonb            | no   |                   |
| `sort_order`        | double precision | no   |                   |
| `external_source`   | varchar          | yes  |                   |
| `external_id`       | varchar          | yes  |                   |
| `progress_snapshot` | jsonb            | no   |                   |
| `archived_at`       | timestamptz      | yes  |                   |
| `logo_props`        | jsonb            | no   |                   |
| `timezone`          | varchar          | no   |                   |
| `version`           | integer          | no   |                   |

### `cycle_issues` [audit]

Model `CycleIssue` — `apps/api/plane/db/models/cycle.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `project_id`   | uuid | no   | FK → `projects`   |
| `workspace_id` | uuid | no   | FK → `workspaces` |
| `issue_id`     | uuid | no   | FK → `issues`     |
| `cycle_id`     | uuid | no   | FK → `cycles`     |

### `cycle_user_properties` [audit]

Model `CycleUserProperties` — `apps/api/plane/db/models/cycle.py`

| Column               | Type  | Null | Notes             |
| -------------------- | ----- | ---- | ----------------- |
| `id`                 | uuid  | no   | primary key       |
| `project_id`         | uuid  | no   | FK → `projects`   |
| `workspace_id`       | uuid  | no   | FK → `workspaces` |
| `cycle_id`           | uuid  | no   | FK → `cycles`     |
| `user_id`            | uuid  | no   | FK → `users`      |
| `filters`            | jsonb | no   |                   |
| `display_filters`    | jsonb | no   |                   |
| `display_properties` | jsonb | no   |                   |
| `rich_filters`       | jsonb | no   |                   |

### `modules` [audit]

Model `Module` — `apps/api/plane/db/models/module.py`

| Column             | Type                   | Null | Notes                                 |
| ------------------ | ---------------------- | ---- | ------------------------------------- |
| `id`               | uuid                   | no   | primary key                           |
| `project_id`       | uuid                   | no   | FK → `projects`                       |
| `workspace_id`     | uuid                   | no   | FK → `workspaces`                     |
| `name`             | varchar                | no   |                                       |
| `description`      | text                   | no   |                                       |
| `description_text` | jsonb                  | yes  |                                       |
| `description_html` | jsonb                  | yes  |                                       |
| `start_date`       | date                   | yes  |                                       |
| `target_date`      | date                   | yes  |                                       |
| `status`           | varchar                | no   |                                       |
| `lead_id`          | uuid                   | yes  | FK → `users`                          |
| _members_          | many-to-many → `users` | —    | via `module_members` (no column here) |
| `view_props`       | jsonb                  | no   |                                       |
| `sort_order`       | double precision       | no   |                                       |
| `external_source`  | varchar                | yes  |                                       |
| `external_id`      | varchar                | yes  |                                       |
| `archived_at`      | timestamptz            | yes  |                                       |
| `logo_props`       | jsonb                  | no   |                                       |

### `module_members` [audit]

Model `ModuleMember` — `apps/api/plane/db/models/module.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `project_id`   | uuid | no   | FK → `projects`   |
| `workspace_id` | uuid | no   | FK → `workspaces` |
| `module_id`    | uuid | no   | FK → `modules`    |
| `member_id`    | uuid | no   | FK → `users`      |

### `module_issues` [audit]

Model `ModuleIssue` — `apps/api/plane/db/models/module.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `project_id`   | uuid | no   | FK → `projects`   |
| `workspace_id` | uuid | no   | FK → `workspaces` |
| `module_id`    | uuid | no   | FK → `modules`    |
| `issue_id`     | uuid | no   | FK → `issues`     |

### `module_links` [audit]

Model `ModuleLink` — `apps/api/plane/db/models/module.py`

| Column         | Type          | Null | Notes             |
| -------------- | ------------- | ---- | ----------------- |
| `id`           | uuid          | no   | primary key       |
| `project_id`   | uuid          | no   | FK → `projects`   |
| `workspace_id` | uuid          | no   | FK → `workspaces` |
| `title`        | varchar       | yes  |                   |
| `url`          | varchar (url) | no   |                   |
| `module_id`    | uuid          | no   | FK → `modules`    |
| `metadata`     | jsonb         | no   |                   |

### `module_user_properties` [audit]

Model `ModuleUserProperties` — `apps/api/plane/db/models/module.py`

| Column               | Type  | Null | Notes             |
| -------------------- | ----- | ---- | ----------------- |
| `id`                 | uuid  | no   | primary key       |
| `project_id`         | uuid  | no   | FK → `projects`   |
| `workspace_id`       | uuid  | no   | FK → `workspaces` |
| `module_id`          | uuid  | no   | FK → `modules`    |
| `user_id`            | uuid  | no   | FK → `users`      |
| `filters`            | jsonb | no   |                   |
| `display_filters`    | jsonb | no   |                   |
| `display_properties` | jsonb | no   |                   |
| `rich_filters`       | jsonb | no   |                   |

## Intake

### `intakes` [audit]

Model `Intake` — `apps/api/plane/db/models/intake.py`

| Column         | Type    | Null | Notes             |
| -------------- | ------- | ---- | ----------------- |
| `id`           | uuid    | no   | primary key       |
| `project_id`   | uuid    | no   | FK → `projects`   |
| `workspace_id` | uuid    | no   | FK → `workspaces` |
| `name`         | varchar | no   |                   |
| `description`  | text    | no   |                   |
| `is_default`   | boolean | no   |                   |
| `view_props`   | jsonb   | no   |                   |
| `logo_props`   | jsonb   | no   |                   |

### `intake_issues` [audit]

Model `IntakeIssue` — `apps/api/plane/db/models/intake.py`

| Column            | Type        | Null | Notes             |
| ----------------- | ----------- | ---- | ----------------- |
| `id`              | uuid        | no   | primary key       |
| `project_id`      | uuid        | no   | FK → `projects`   |
| `workspace_id`    | uuid        | no   | FK → `workspaces` |
| `intake_id`       | uuid        | no   | FK → `intakes`    |
| `issue_id`        | uuid        | no   | FK → `issues`     |
| `status`          | integer     | no   |                   |
| `snoozed_till`    | timestamptz | yes  |                   |
| `duplicate_to_id` | uuid        | yes  | FK → `issues`     |
| `source`          | varchar     | yes  |                   |
| `source_email`    | text        | yes  |                   |
| `external_source` | varchar     | yes  |                   |
| `external_id`     | varchar     | yes  |                   |
| `extra`           | jsonb       | no   |                   |

## Pages (docs/wiki)

### `pages` [audit]

Model `Page` — `apps/api/plane/db/models/page.py`

| Column                 | Type                      | Null | Notes                                |
| ---------------------- | ------------------------- | ---- | ------------------------------------ |
| `id`                   | uuid                      | no   | primary key                          |
| `workspace_id`         | uuid                      | no   | FK → `workspaces`                    |
| `name`                 | text                      | no   |                                      |
| `description_json`     | jsonb                     | no   |                                      |
| `description_binary`   | bytea                     | yes  |                                      |
| `description_html`     | text                      | no   |                                      |
| `description_stripped` | text                      | yes  |                                      |
| `owned_by_id`          | uuid                      | no   | FK → `users`                         |
| `access`               | smallint (>=0)            | no   |                                      |
| `color`                | varchar                   | no   |                                      |
| _labels_               | many-to-many → `labels`   | —    | via `page_labels` (no column here)   |
| `parent_id`            | uuid                      | yes  | FK → `pages`                         |
| `archived_at`          | date                      | yes  |                                      |
| `is_locked`            | boolean                   | no   |                                      |
| `view_props`           | jsonb                     | no   |                                      |
| `logo_props`           | jsonb                     | no   |                                      |
| `is_global`            | boolean                   | no   |                                      |
| _projects_             | many-to-many → `projects` | —    | via `project_pages` (no column here) |
| `moved_to_page`        | uuid                      | yes  |                                      |
| `moved_to_project`     | uuid                      | yes  |                                      |
| `sort_order`           | double precision          | no   |                                      |
| `external_id`          | varchar                   | yes  |                                      |
| `external_source`      | varchar                   | yes  |                                      |

### `page_logs` [audit]

Model `PageLog` — `apps/api/plane/db/models/page.py`

| Column              | Type    | Null | Notes             |
| ------------------- | ------- | ---- | ----------------- |
| `id`                | uuid    | no   | primary key       |
| `transaction`       | uuid    | no   |                   |
| `page_id`           | uuid    | no   | FK → `pages`      |
| `entity_identifier` | uuid    | yes  |                   |
| `entity_name`       | varchar | no   |                   |
| `entity_type`       | varchar | yes  |                   |
| `workspace_id`      | uuid    | no   | FK → `workspaces` |

### `page_labels` [audit]

Model `PageLabel` — `apps/api/plane/db/models/page.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `label_id`     | uuid | no   | FK → `labels`     |
| `page_id`      | uuid | no   | FK → `pages`      |
| `workspace_id` | uuid | no   | FK → `workspaces` |

### `project_pages` [audit]

Model `ProjectPage` — `apps/api/plane/db/models/page.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `project_id`   | uuid | no   | FK → `projects`   |
| `page_id`      | uuid | no   | FK → `pages`      |
| `workspace_id` | uuid | no   | FK → `workspaces` |

### `page_versions` [audit]

Model `PageVersion` — `apps/api/plane/db/models/page.py`

| Column                 | Type        | Null | Notes             |
| ---------------------- | ----------- | ---- | ----------------- |
| `id`                   | uuid        | no   | primary key       |
| `workspace_id`         | uuid        | no   | FK → `workspaces` |
| `page_id`              | uuid        | no   | FK → `pages`      |
| `last_saved_at`        | timestamptz | no   |                   |
| `owned_by_id`          | uuid        | no   | FK → `users`      |
| `description_binary`   | bytea       | yes  |                   |
| `description_html`     | text        | no   |                   |
| `description_stripped` | text        | yes  |                   |
| `description_json`     | jsonb       | no   |                   |
| `sub_pages_data`       | jsonb       | no   |                   |

## Views

### `issue_views` [audit]

Model `IssueView` — `apps/api/plane/db/models/view.py`

| Column               | Type             | Null | Notes             |
| -------------------- | ---------------- | ---- | ----------------- |
| `id`                 | uuid             | no   | primary key       |
| `workspace_id`       | uuid             | no   | FK → `workspaces` |
| `project_id`         | uuid             | yes  | FK → `projects`   |
| `name`               | varchar          | no   |                   |
| `description`        | text             | no   |                   |
| `query`              | jsonb            | no   |                   |
| `filters`            | jsonb            | no   |                   |
| `display_filters`    | jsonb            | no   |                   |
| `display_properties` | jsonb            | no   |                   |
| `rich_filters`       | jsonb            | no   |                   |
| `access`             | smallint (>=0)   | no   |                   |
| `sort_order`         | double precision | no   |                   |
| `logo_props`         | jsonb            | no   |                   |
| `owned_by_id`        | uuid             | no   | FK → `users`      |
| `is_locked`          | boolean          | no   |                   |
| `archived_at`        | timestamptz      | yes  |                   |

## Notifications

### `notifications` [audit]

Model `Notification` — `apps/api/plane/db/models/notification.py`

| Column              | Type        | Null | Notes             |
| ------------------- | ----------- | ---- | ----------------- |
| `id`                | uuid        | no   | primary key       |
| `workspace_id`      | uuid        | no   | FK → `workspaces` |
| `project_id`        | uuid        | yes  | FK → `projects`   |
| `data`              | jsonb       | yes  |                   |
| `entity_identifier` | uuid        | yes  |                   |
| `entity_name`       | varchar     | no   |                   |
| `title`             | text        | no   |                   |
| `message`           | jsonb       | yes  |                   |
| `message_html`      | text        | no   |                   |
| `message_stripped`  | text        | yes  |                   |
| `sender`            | varchar     | no   |                   |
| `triggered_by_id`   | uuid        | yes  | FK → `users`      |
| `receiver_id`       | uuid        | no   | FK → `users`      |
| `read_at`           | timestamptz | yes  |                   |
| `snoozed_till`      | timestamptz | yes  |                   |
| `archived_at`       | timestamptz | yes  |                   |

### `user_notification_preferences` [audit]

Model `UserNotificationPreference` — `apps/api/plane/db/models/notification.py`

| Column            | Type    | Null | Notes             |
| ----------------- | ------- | ---- | ----------------- |
| `id`              | uuid    | no   | primary key       |
| `user_id`         | uuid    | no   | FK → `users`      |
| `workspace_id`    | uuid    | yes  | FK → `workspaces` |
| `project_id`      | uuid    | yes  | FK → `projects`   |
| `property_change` | boolean | no   |                   |
| `state_change`    | boolean | no   |                   |
| `comment`         | boolean | no   |                   |
| `mention`         | boolean | no   |                   |
| `issue_completed` | boolean | no   |                   |

### `email_notification_logs` [audit]

Model `EmailNotificationLog` — `apps/api/plane/db/models/notification.py`

| Column              | Type        | Null | Notes        |
| ------------------- | ----------- | ---- | ------------ |
| `id`                | uuid        | no   | primary key  |
| `receiver_id`       | uuid        | no   | FK → `users` |
| `triggered_by_id`   | uuid        | no   | FK → `users` |
| `entity_identifier` | uuid        | yes  |              |
| `entity_name`       | varchar     | no   |              |
| `data`              | jsonb       | yes  |              |
| `processed_at`      | timestamptz | yes  |              |
| `sent_at`           | timestamptz | yes  |              |
| `entity`            | varchar     | no   |              |
| `old_value`         | varchar     | yes  |              |
| `new_value`         | varchar     | yes  |              |

## Files / assets

### `file_assets` [audit]

Model `FileAsset` — `apps/api/plane/db/models/asset.py`

| Column              | Type                | Null | Notes                 |
| ------------------- | ------------------- | ---- | --------------------- |
| `id`                | uuid                | no   | primary key           |
| `attributes`        | jsonb               | no   |                       |
| `asset`             | varchar (file path) | no   |                       |
| `user_id`           | uuid                | yes  | FK → `users`          |
| `workspace_id`      | uuid                | yes  | FK → `workspaces`     |
| `draft_issue_id`    | uuid                | yes  | FK → `draft_issues`   |
| `project_id`        | uuid                | yes  | FK → `projects`       |
| `issue_id`          | uuid                | yes  | FK → `issues`         |
| `comment_id`        | uuid                | yes  | FK → `issue_comments` |
| `page_id`           | uuid                | yes  | FK → `pages`          |
| `entity_type`       | varchar             | yes  |                       |
| `entity_identifier` | varchar             | yes  |                       |
| `is_deleted`        | boolean             | no   |                       |
| `is_archived`       | boolean             | no   |                       |
| `external_id`       | varchar             | yes  |                       |
| `external_source`   | varchar             | yes  |                       |
| `size`              | double precision    | no   |                       |
| `is_uploaded`       | boolean             | no   |                       |
| `storage_metadata`  | jsonb               | yes  |                       |

## Webhooks

### `webhooks` [audit]

Model `Webhook` — `apps/api/plane/db/models/webhook.py`

| Column          | Type          | Null | Notes             |
| --------------- | ------------- | ---- | ----------------- |
| `id`            | uuid          | no   | primary key       |
| `workspace_id`  | uuid          | no   | FK → `workspaces` |
| `url`           | varchar (url) | no   |                   |
| `is_active`     | boolean       | no   |                   |
| `secret_key`    | varchar       | no   |                   |
| `project`       | boolean       | no   |                   |
| `issue`         | boolean       | no   |                   |
| `module`        | boolean       | no   |                   |
| `cycle`         | boolean       | no   |                   |
| `issue_comment` | boolean       | no   |                   |
| `is_internal`   | boolean       | no   |                   |
| `version`       | varchar       | no   |                   |

### `webhook_logs` [audit]

Model `WebhookLog` — `apps/api/plane/db/models/webhook.py`

| Column             | Type           | Null | Notes             |
| ------------------ | -------------- | ---- | ----------------- |
| `id`               | uuid           | no   | primary key       |
| `workspace_id`     | uuid           | no   | FK → `workspaces` |
| `webhook`          | uuid           | no   |                   |
| `event_type`       | varchar        | yes  |                   |
| `request_method`   | varchar        | yes  |                   |
| `request_headers`  | text           | yes  |                   |
| `request_body`     | text           | yes  |                   |
| `response_status`  | text           | yes  |                   |
| `response_headers` | text           | yes  |                   |
| `response_body`    | text           | yes  |                   |
| `retry_count`      | smallint (>=0) | no   |                   |

### `project_webhooks` [audit]

Model `ProjectWebhook` — `apps/api/plane/db/models/webhook.py`

| Column         | Type | Null | Notes             |
| -------------- | ---- | ---- | ----------------- |
| `id`           | uuid | no   | primary key       |
| `project_id`   | uuid | no   | FK → `projects`   |
| `workspace_id` | uuid | no   | FK → `workspaces` |
| `webhook_id`   | uuid | no   | FK → `webhooks`   |

## Import / export

### `importers` [audit]

Model `Importer` — `apps/api/plane/db/models/importer.py`

| Column            | Type    | Null | Notes             |
| ----------------- | ------- | ---- | ----------------- |
| `id`              | uuid    | no   | primary key       |
| `project_id`      | uuid    | no   | FK → `projects`   |
| `workspace_id`    | uuid    | no   | FK → `workspaces` |
| `service`         | varchar | no   |                   |
| `status`          | varchar | no   |                   |
| `initiated_by_id` | uuid    | no   | FK → `users`      |
| `metadata`        | jsonb   | no   |                   |
| `config`          | jsonb   | no   |                   |
| `data`            | jsonb   | no   |                   |
| `token_id`        | uuid    | no   | FK → `api_tokens` |
| `imported_data`   | jsonb   | yes  |                   |

### `exporters` [audit]

Model `ExporterHistory` — `apps/api/plane/db/models/exporter.py`

| Column            | Type          | Null | Notes            |
| ----------------- | ------------- | ---- | ---------------- |
| `id`              | uuid          | no   | primary key      |
| `name`            | varchar       | yes  |                  |
| `type`            | varchar       | no   |                  |
| `workspace_id`    | uuid          | no   | FK → `WorkSpace` |
| `project`         | ArrayField    | yes  |                  |
| `provider`        | varchar       | no   |                  |
| `status`          | varchar       | no   |                  |
| `reason`          | text          | no   |                  |
| `key`             | text          | no   |                  |
| `url`             | varchar (url) | yes  |                  |
| `token`           | varchar       | no   | unique           |
| `initiated_by_id` | uuid          | no   | FK → `users`     |
| `filters`         | jsonb         | yes  |                  |
| `rich_filters`    | jsonb         | yes  |                  |

## Integrations (legacy GitHub/Slack)

### `integrations` [audit]

Model `Integration` — `apps/api/plane/db/models/integration/base.py`

| Column           | Type          | Null | Notes       |
| ---------------- | ------------- | ---- | ----------- |
| `id`             | uuid          | no   | primary key |
| `title`          | varchar       | no   |             |
| `provider`       | varchar       | no   | unique      |
| `network`        | integer (>=0) | no   |             |
| `description`    | jsonb         | no   |             |
| `author`         | varchar       | no   |             |
| `webhook_url`    | text          | no   |             |
| `webhook_secret` | text          | no   |             |
| `redirect_url`   | text          | no   |             |
| `metadata`       | jsonb         | no   |             |
| `verified`       | boolean       | no   |             |
| `avatar_url`     | text          | yes  |             |

### `workspace_integrations` [audit]

Model `WorkspaceIntegration` — `apps/api/plane/db/models/integration/base.py`

| Column           | Type  | Null | Notes               |
| ---------------- | ----- | ---- | ------------------- |
| `id`             | uuid  | no   | primary key         |
| `workspace_id`   | uuid  | no   | FK → `workspaces`   |
| `actor_id`       | uuid  | no   | FK → `users`        |
| `integration_id` | uuid  | no   | FK → `integrations` |
| `api_token_id`   | uuid  | no   | FK → `api_tokens`   |
| `metadata`       | jsonb | no   |                     |
| `config`         | jsonb | no   |                     |

### `github_repositories` [audit]

Model `GithubRepository` — `apps/api/plane/db/models/integration/github.py`

| Column          | Type          | Null | Notes             |
| --------------- | ------------- | ---- | ----------------- |
| `id`            | uuid          | no   | primary key       |
| `project_id`    | uuid          | no   | FK → `projects`   |
| `workspace_id`  | uuid          | no   | FK → `workspaces` |
| `name`          | varchar       | no   |                   |
| `url`           | varchar (url) | yes  |                   |
| `config`        | jsonb         | no   |                   |
| `repository_id` | bigint        | no   |                   |
| `owner`         | varchar       | no   |                   |

### `github_repository_syncs` [audit]

Model `GithubRepositorySync` — `apps/api/plane/db/models/integration/github.py`

| Column                     | Type  | Null | Notes                          |
| -------------------------- | ----- | ---- | ------------------------------ |
| `id`                       | uuid  | no   | primary key                    |
| `project_id`               | uuid  | no   | FK → `projects`                |
| `workspace_id`             | uuid  | no   | FK → `workspaces`              |
| `repository_id`            | uuid  | no   | 1:1 FK → `github_repositories` |
| `credentials`              | jsonb | no   |                                |
| `actor_id`                 | uuid  | no   | FK → `users`                   |
| `workspace_integration_id` | uuid  | no   | FK → `workspace_integrations`  |
| `label_id`                 | uuid  | yes  | FK → `labels`                  |

### `github_issue_syncs` [audit]

Model `GithubIssueSync` — `apps/api/plane/db/models/integration/github.py`

| Column               | Type          | Null | Notes                          |
| -------------------- | ------------- | ---- | ------------------------------ |
| `id`                 | uuid          | no   | primary key                    |
| `project_id`         | uuid          | no   | FK → `projects`                |
| `workspace_id`       | uuid          | no   | FK → `workspaces`              |
| `repo_issue_id`      | bigint        | no   |                                |
| `github_issue_id`    | bigint        | no   |                                |
| `issue_url`          | varchar (url) | no   |                                |
| `issue_id`           | uuid          | no   | FK → `issues`                  |
| `repository_sync_id` | uuid          | no   | FK → `github_repository_syncs` |

### `github_comment_syncs` [audit]

Model `GithubCommentSync` — `apps/api/plane/db/models/integration/github.py`

| Column            | Type   | Null | Notes                     |
| ----------------- | ------ | ---- | ------------------------- |
| `id`              | uuid   | no   | primary key               |
| `project_id`      | uuid   | no   | FK → `projects`           |
| `workspace_id`    | uuid   | no   | FK → `workspaces`         |
| `repo_comment_id` | bigint | no   |                           |
| `comment_id`      | uuid   | no   | FK → `issue_comments`     |
| `issue_sync_id`   | uuid   | no   | FK → `github_issue_syncs` |

### `slack_project_syncs` [audit]

Model `SlackProjectSync` — `apps/api/plane/db/models/integration/slack.py`

| Column                     | Type          | Null | Notes                         |
| -------------------------- | ------------- | ---- | ----------------------------- |
| `id`                       | uuid          | no   | primary key                   |
| `project_id`               | uuid          | no   | FK → `projects`               |
| `workspace_id`             | uuid          | no   | FK → `workspaces`             |
| `access_token`             | varchar       | no   |                               |
| `scopes`                   | text          | no   |                               |
| `bot_user_id`              | varchar       | no   |                               |
| `webhook_url`              | varchar (url) | no   |                               |
| `data`                     | jsonb         | no   |                               |
| `team_id`                  | varchar       | no   |                               |
| `team_name`                | varchar       | no   |                               |
| `workspace_integration_id` | uuid          | no   | FK → `workspace_integrations` |

## Framework tables (created automatically)

| Table(s)                                                                                                                                          | From                               | Purpose                                                       |
| ------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------- | ------------------------------------------------------------- |
| `django_migrations`                                                                                                                               | Django                             | Which migrations have run                                     |
| `django_content_type`, `auth_permission`, `auth_group`, `auth_group_permissions`                                                                  | django.contrib.auth / contenttypes | Django permission framework                                   |
| `users_groups`, `users_user_permissions`                                                                                                          | `PermissionsMixin` on `users`      | Join tables for Django groups/permissions                     |
| `django_session`                                                                                                                                  | django.contrib.sessions            | Installed app table (Plane's own sessions live in `sessions`) |
| `django_celery_beat_periodictask`, `..._crontabschedule`, `..._intervalschedule`, `..._solarschedule`, `..._clockedschedule`, `..._periodictasks` | django_celery_beat                 | Schedules for the `beat-worker`                               |
