-- 테마 레이더 — 관심종목 수정(테마 삭제/추가·대장주·해외 탭 국내 종목 추가) 웹·폰 동기화용 테이블
-- Supabase 대시보드 > SQL Editor 에 통째로 붙여 넣고 Run.
-- 대시보드는 id='default' 한 줄에 {removed, added, leader, usAdded, usRemoved} 전체를 통째로 저장한다.
-- anon(publishable) 키로 읽기·추가·수정만 허용(삭제 불가). 이 키는 웹페이지에 그대로 들어가는 공개용 키다.

create table if not exists public.watch_state (
  id          text primary key,
  data        jsonb not null default '{}'::jsonb,
  updated_at  timestamptz not null default now()
);

alter table public.watch_state enable row level security;

grant select, insert, update on public.watch_state to anon;

drop policy if exists "watch_state anon select" on public.watch_state;
drop policy if exists "watch_state anon insert" on public.watch_state;
drop policy if exists "watch_state anon update" on public.watch_state;

create policy "watch_state anon select" on public.watch_state for select to anon using (true);
create policy "watch_state anon insert" on public.watch_state for insert to anon with check (true);
create policy "watch_state anon update" on public.watch_state for update to anon using (true) with check (true);

-- 첫 줄(빈 값). 대시보드가 처음 저장할 때 만들어도 되지만, 미리 넣어 두면 keepalive 조회가 바로 성공한다.
insert into public.watch_state (id, data) values ('default', '{}'::jsonb)
on conflict (id) do nothing;
