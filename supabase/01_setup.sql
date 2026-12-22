-- =====================================================================
-- Wrapped 2026 · estructura en Supabase
-- Pegar completo en: Supabase > SQL Editor > New query > Run
-- Usa un schema propio ("wrapped"), así no se mezcla con las tablas
-- que ya existen en este proyecto.
-- =====================================================================

create extension if not exists pgcrypto with schema extensions;
create schema if not exists wrapped;

-- El schema "wrapped" NO queda expuesto en la API: nadie puede leer sus tablas
-- desde el navegador. Solo se accede por las 3 funciones públicas de abajo.
revoke all on schema wrapped from public, anon, authenticated;

create table if not exists wrapped.config (k text primary key, v text not null);
insert into wrapped.config (k, v) values ('salt', encode(extensions.gen_random_bytes(16), 'hex'))
on conflict (k) do nothing;

create table if not exists wrapped.recap (
  id_hash    text primary key,               -- cédula cifrada (nunca se guarda la cédula)
  token      uuid not null default gen_random_uuid() unique,
  empresa    text,
  data       jsonb not null,
  updated_at timestamptz not null default now()
);

create table if not exists wrapped.respuestas (
  token        uuid not null,
  consecutivo  boolean not null,               -- ¿ha permanecido de forma consecutiva?
  anio_primer_ingreso int,
  origen       text,
  created_at   timestamptz not null default now()
);

create table if not exists wrapped.eventos (
  token      uuid,
  evento     text not null,                    -- login, historia, fin, camiseta, ...
  meta       jsonb,
  created_at timestamptz not null default now()
);

create table if not exists wrapped.intentos (
  ip         text not null,
  ok         boolean not null,
  created_at timestamptz not null default now()
);
create index if not exists intentos_ip_fecha on wrapped.intentos (ip, created_at);
create index if not exists eventos_token on wrapped.eventos (token);

alter table wrapped.config     enable row level security;
alter table wrapped.recap      enable row level security;
alter table wrapped.respuestas enable row level security;
alter table wrapped.eventos    enable row level security;
alter table wrapped.intentos   enable row level security;

-- Normaliza y cifra la cédula: solo dígitos, completa a 10 con ceros a la izquierda
create or replace function wrapped.hash_ci(p text)
returns text language sql stable set search_path = '' as $$
  select encode(extensions.digest(
           lpad(regexp_replace(coalesce(p, ''), '\D', '', 'g'), 10, '0')
           || (select v from wrapped.config where k = 'salt'), 'sha256'), 'hex');
$$;

-- Carga / actualiza una persona (lo usa el script de Python). Mantiene el token si ya existía.
create or replace function wrapped.load_person(p_cedula text, p_data jsonb)
returns void language sql security definer set search_path = '' as $$
  insert into wrapped.recap (id_hash, empresa, data)
  values (wrapped.hash_ci(p_cedula), p_data->>'empresa', p_data)
  on conflict (id_hash) do update set data = excluded.data, empresa = excluded.empresa, updated_at = now();
$$;
revoke all on function wrapped.load_person(text, jsonb) from public, anon, authenticated;

-- ---------------------------------------------------------------------
-- Funciones públicas (las llama la página web con la anon key)
-- ---------------------------------------------------------------------

-- 1) Ingreso con cédula. Bloquea una IP tras 30 intentos fallidos en 15 minutos
--    (30 y no menos: en una tienda muchas personas comparten la misma red).
create or replace function public.wrapped_get_recap(p_cedula text)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
  v_ip text := coalesce(nullif(split_part(coalesce(current_setting('request.headers', true)::json->>'x-forwarded-for', ''), ',', 1), ''), 'sin-ip');
  v_fallos int;
  v_token uuid;
  v_data jsonb;
begin
  select count(*) into v_fallos from wrapped.intentos
   where ip = v_ip and not ok and created_at > now() - interval '15 minutes';
  if v_fallos >= 30 then
    return jsonb_build_object('error', 'bloqueado');
  end if;

  select token, data into v_token, v_data from wrapped.recap where id_hash = wrapped.hash_ci(p_cedula);
  if v_token is null then
    insert into wrapped.intentos (ip, ok) values (v_ip, false);
    return jsonb_build_object('error', 'no_encontrado');
  end if;

  insert into wrapped.intentos (ip, ok) values (v_ip, true);
  insert into wrapped.eventos (token, evento) values (v_token, 'login');
  return jsonb_build_object('token', v_token, 'data', v_data);
end $$;

-- 2) Registro de uso (qué historias vio, si llegó al final, si guardó la camiseta)
create or replace function public.wrapped_log(p_token uuid, p_evento text, p_meta jsonb default null)
returns void language plpgsql security definer set search_path = '' as $$
begin
  if p_evento not in ('historia','fin','camiseta','musica','reinicio') then return; end if;
  if not exists (select 1 from wrapped.recap where token = p_token) then return; end if;
  insert into wrapped.eventos (token, evento, meta) values (p_token, p_evento, p_meta);
end $$;

-- 3) Respuesta a la pregunta de permanencia
create or replace function public.wrapped_respuesta(p_token uuid, p_consecutivo boolean, p_anio int default null, p_origen text default null)
returns void language plpgsql security definer set search_path = '' as $$
begin
  if not exists (select 1 from wrapped.recap where token = p_token) then return; end if;
  if p_anio is not null and (p_anio < 1960 or p_anio > 2026) then p_anio := null; end if;
  insert into wrapped.respuestas (token, consecutivo, anio_primer_ingreso, origen)
  values (p_token, p_consecutivo, p_anio, left(p_origen, 60));
end $$;

revoke all on function public.wrapped_get_recap(text) from public;
revoke all on function public.wrapped_log(uuid, text, jsonb) from public;
revoke all on function public.wrapped_respuesta(uuid, boolean, int, text) from public;
grant execute on function public.wrapped_get_recap(text) to anon, authenticated;
grant execute on function public.wrapped_log(uuid, text, jsonb) to anon, authenticated;
grant execute on function public.wrapped_respuesta(uuid, boolean, int, text) to anon, authenticated;
