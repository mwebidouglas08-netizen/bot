create table if not exists public.strategies (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  name text not null check (length(name) between 1 and 128),
  strategy_type text not null,
  configuration jsonb not null default '{}'::jsonb,
  is_active boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, name)
);

create table if not exists public.simulation_sessions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  strategy_id uuid references public.strategies(id) on delete set null,
  initial_balance numeric(18,2) not null check (initial_balance >= 0),
  final_balance numeric(18,2),
  total_bets integer not null default 0 check (total_bets >= 0),
  total_wins integer not null default 0 check (total_wins >= 0 and total_wins <= total_bets),
  total_losses integer not null default 0 check (total_losses >= 0 and total_losses <= total_bets),
  net_result numeric(18,2),
  maximum_drawdown numeric(18,2) not null default 0 check (maximum_drawdown >= 0),
  status text not null default 'pending' check (status in ('pending','running','completed','failed','stopped')),
  started_at timestamptz not null default now(),
  completed_at timestamptz,
  metadata jsonb not null default '{}'::jsonb
);

create table if not exists public.simulation_bets (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references public.simulation_sessions(id) on delete cascade,
  round_id uuid references public.rounds(id) on delete set null,
  simulated_stake numeric(18,2) not null check (simulated_stake > 0),
  cashout_multiplier numeric(12,4) not null check (cashout_multiplier >= 1),
  simulated_result numeric(18,2) not null,
  outcome text not null check (outcome in ('win','loss','void')),
  created_at timestamptz not null default now()
);

create table if not exists public.risk_settings (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null unique references auth.users(id) on delete cascade,
  max_stake numeric(18,2) not null default 10 check (max_stake > 0),
  max_session_exposure numeric(18,2) not null default 100 check (max_session_exposure > 0),
  max_session_loss numeric(18,2) not null default 25 check (max_session_loss >= 0),
  max_daily_loss numeric(18,2) not null default 50 check (max_daily_loss >= 0),
  max_consecutive_losses integer not null default 5 check (max_consecutive_losses > 0),
  max_rounds integer not null default 100 check (max_rounds > 0),
  max_session_duration interval not null default interval '60 minutes' check (max_session_duration > interval '0 seconds'),
  emergency_stop boolean not null default false,
  updated_at timestamptz not null default now()
);

create table if not exists public.audit_logs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete set null,
  action text not null,
  resource_type text,
  resource_id text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
