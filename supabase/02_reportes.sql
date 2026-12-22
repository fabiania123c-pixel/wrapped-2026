-- Reportes para People Analytics (correr en el SQL Editor; solo tú los ves)

-- ¿Cuántas personas entraron y cuántas llegaron al final?
select r.empresa,
       count(distinct r.token)                                         as colaboradores_con_recap,
       count(distinct e.token) filter (where e.evento = 'login')       as entraron,
       count(distinct e.token) filter (where e.evento = 'fin')         as llegaron_al_final,
       count(distinct e.token) filter (where e.evento = 'camiseta')    as guardaron_camiseta
from wrapped.recap r left join wrapped.eventos e on e.token = r.token
group by r.empresa;

-- Reingresos y traslados reportados por los colaboradores
select r.empresa, r.data->>'nombre' as nombre, x.consecutivo, x.anio_primer_ingreso, x.origen, x.created_at
from wrapped.respuestas x join wrapped.recap r on r.token = x.token
where x.consecutivo = false
order by x.created_at desc;

-- Aperturas por día
select date(created_at) as dia, count(*) from wrapped.eventos where evento = 'login' group by 1 order by 1;
