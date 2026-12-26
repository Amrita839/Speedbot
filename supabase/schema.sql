-- SpeedBot call log. Paste this into Supabase → SQL Editor → New query → Run.
create table if not exists public.calls (
  id          bigint generated always as identity primary key,
  created_at  timestamptz not null default now(),
  source      text,
  room        text,
  order_id    text,
  outcome     text,
  reason      text,
  lang        text,
  quality     int,
  data        jsonb not null
);
create index if not exists calls_created_at_idx on public.calls (created_at desc);
create index if not exists calls_room_idx on public.calls (room);

-- Lock the table down: only the server (service-role key) can read or write.
alter table public.calls enable row level security;
