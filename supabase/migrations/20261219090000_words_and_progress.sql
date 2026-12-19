-- Vocabulary words (read-only for students) and each person's own study progress.
-- Safe to run again: nothing is dropped, existing rows are kept.

create table if not exists public.words (
  id                bigint generated always as identity primary key,
  word              text not null unique,          -- one row per word, never duplicated
  part_of_speech    text not null,
  meaning_ko        text not null,
  example_en        text not null,
  example_ko        text not null,
  category          text not null,
  sort_order        smallint not null,
  -- edge-tts audio files shipped with the site
  audio_word        text not null,                 -- e.g. audio/agenda.mp3
  audio_example     text not null,                 -- e.g. audio/agenda_ex.mp3
  -- default Unsplash photo (hotlinked URL as returned by the API) and its credit
  photo_status      text not null default 'none'   -- ok: photo below; otherwise the page shows its icon
                    check (photo_status in ('ok', 'empty', 'none')),
  photo_id          text,
  photo_url         text,
  photo_thumb_url   text,
  photo_alt         text,
  photo_color       text,
  photographer_name text,
  photographer_url  text,
  created_at        timestamptz not null default now()
);

comment on table public.words is 'Business English words. Everyone can read; only the project owner (service role / SQL editor) can change.';

create table if not exists public.word_progress (
  user_id    uuid not null default auth.uid() references auth.users (id) on delete cascade,
  word_id    bigint not null references public.words (id) on delete cascade,
  known      boolean not null default true,
  updated_at timestamptz not null default now(),
  primary key (user_id, word_id)
);

comment on table public.word_progress is 'Which words each signed-in person has learned. Each person sees and changes only their own rows.';

create index if not exists word_progress_word_id_idx on public.word_progress (word_id);

-- Row Level Security
alter table public.words enable row level security;
alter table public.word_progress enable row level security;

-- words: anyone (signed in or not) can read; no insert/update/delete policy, so nobody but the owner can change them
drop policy if exists "words are readable by everyone" on public.words;
create policy "words are readable by everyone"
  on public.words for select
  to anon, authenticated
  using (true);

revoke insert, update, delete, truncate on public.words from anon, authenticated;
grant select on public.words to anon, authenticated;

-- word_progress: signed-in people only, and only their own rows
drop policy if exists "read own progress" on public.word_progress;
create policy "read own progress"
  on public.word_progress for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "add own progress" on public.word_progress;
create policy "add own progress"
  on public.word_progress for insert
  to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "change own progress" on public.word_progress;
create policy "change own progress"
  on public.word_progress for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "remove own progress" on public.word_progress;
create policy "remove own progress"
  on public.word_progress for delete
  to authenticated
  using ((select auth.uid()) = user_id);

revoke all on public.word_progress from anon;
revoke truncate on public.word_progress from authenticated;
grant select, insert, update, delete on public.word_progress to authenticated;

-- keep updated_at current
create or replace function public.touch_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists word_progress_touch on public.word_progress;
create trigger word_progress_touch
  before update on public.word_progress
  for each row execute function public.touch_updated_at();
