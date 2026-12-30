# Database

PostgreSQL. The tables are described in `backend/app/models.py`, and `backend/alembic/versions` builds them step by step. `python scripts/check_migrations.py` proves that both agree.

```mermaid
erDiagram
  users ||--|| profiles : has
  users ||--o{ user_sessions : "signed in on"
  users ||--o{ guardian_consents : "approved by"
  users ||--o| subscriptions : has
  users ||--o{ meal_logs : eats
  users ||--o{ meal_plan_items : plans
  users ||--o{ workout_sessions : trains
  users ||--o{ water_logs : drinks
  users ||--o{ activity_logs : plays
  users ||--o{ enrolments : joins
  users ||--o{ conversations : asks
  users ||--o{ uploads : owns
  users ||--o{ weekly_reviews : receives
  recipes ||--o{ recipe_ingredients : contains
  foods ||--o{ recipe_ingredients : "gives values to"
  recipes ||--o{ meal_plan_items : "cooked in"
  workout_sessions ||--o{ workout_items : contains
  exercises ||--o{ workout_items : "used in"
  users ||--o{ exercise_marks : "saves and views"
  users ||--o{ exercise_done : completes
  challenges ||--o{ enrolments : "joined as"
  enrolments ||--o{ challenge_checkins : "ticked by"
  vision_boards ||--o{ vision_cards : holds
  uploads ||--o{ vision_cards : "shown on"
  weekly_reviews ||--o{ suggestions : proposes
  conversations ||--o{ messages : holds
```

| Area | Tables |
|---|---|
| Account | `users`, `user_sessions`, `email_tokens` (reset links), `guardian_consents` |
| Member | `profiles`, `daily_checkins` (mood, sleep, energy), `cycle_entries` (private journal, encrypted) |
| Food library | `foods` (values per 100 g from USDA), `recipes`, `recipe_ingredients` |
| Food, per member | `recipe_marks` (favourites), `meal_plan_items`, `shopping_items`, `meal_logs`, `meal_reminders`, `reminder_events` |
| Movement | `exercises`, `exercise_marks` (favourites, last viewed), `exercise_done` (completed in the library, once a day each), `workout_sessions`, `workout_items`, `activity_logs`, `step_logs`, `water_logs`, `form_checks`, `device_connections` |
| Motivation | `challenges`, `enrolments`, `challenge_checkins`, `badges`, `vision_boards`, `vision_cards`, `weekly_reviews`, `suggestions` |
| AI | `conversations`, `messages`, `ai_usage` (daily counts), `video_guides`, `translations` (saved so each text is translated once) |
| Files | `uploads`, `upload_blobs` (only when pictures are kept in the database), `upload_usage` |
| Plans and messages | `subscriptions`, `notifications`, `push_subscriptions` |
| Safety net | `idempotency_keys` (a change sent twice is saved once), `rate_hits` |

Deleting an account deletes every row and file that belongs to it. Meal logs copy the nutrition values at the moment of saving, so a later correction to a recipe never rewrites someone's history.

## Changing the tables

1. Edit `backend/app/models.py`.
2. Run `python scripts/dev.py run alembic revision --autogenerate -m "what changed"` and read the new file.
3. Run `python scripts/check_migrations.py`, then `python scripts/dev.py setup`.

## The recipe and exercise library

The library lives in text files under `backend/app/seed`. `python scripts/dev.py run app.seed.loader` (part of `dev.py setup`) loads new and changed entries and can be repeated safely. New text needs translations: `python scripts/i18n.py missing hi words.txt` lists what is missing, and `add` puts the translated file in.
