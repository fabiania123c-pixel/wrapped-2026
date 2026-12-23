"""
Wrapped 2026 · Superdeporte + Fibran
Lee la base consolidada y la base de compras, calcula el recap de cada persona
(comparando solo dentro de su propia empresa) y lo carga en Supabase.

Uso:
  python build_recap.py --base "Wrapped 2026 - Ecuador consolidado.xlsx" --compras "Spotify_recap.xlsx"
  python build_recap.py ... --load            # además carga a Supabase (necesita DATABASE_URL)
  python build_recap.py ... --sql             # genera archivos SQL para pegar en el editor de Supabase
"""
import argparse, json, os, re, unicodedata, datetime as dt
import pandas as pd

EMPRESAS = {"SUPERDEPORTE S.A.": "Superdeporte", "FIBRAN": "Fibran",
            "MUNDO DEPORTIVO MEDEPORT": "Medeport", "EQUINOX ECUADOR S.A.": "Equinox"}
CORTE = pd.Timestamp("2026-12-31")
NO_FISICAS = {"CD E-COMMERCE", "BODEGA MOVIL", "OUTLET MOVIL", "TIENDA MOVIL SUPERDEPORTE", "STAND MOVIL"}
ONLINE = {"CD E-COMMERCE"}
MESES = ["enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"]
K = "CI/DNI/RUT COLABORADOR"

def fix_text(s):
    s = str(s)
    try:
        if "Ã" in s or "Â" in s:
            s = s.encode("latin-1").decode("utf-8")
    except Exception:
        pass
    return " ".join(s.split())

def titulo(s):
    s = fix_text(s).lower()
    return " ".join(w if w in ("de","del","la","las","los","y") else w[:1].upper() + w[1:] for w in s.split())

def marca_bonita(m):
    m = fix_text(m).upper()
    m = re.sub(r"^TIENDA ", "", m); m = re.sub(r" OWNED$", "", m)
    especiales = {"TAF": "TAF", "WEB SUPERDEPORTE": "Web Superdeporte"}
    return especiales.get(m, titulo(m))

def corto(nombre):
    t = fix_text(nombre).split()
    if len(t) >= 4: return titulo(f"{t[0]} {t[-2]}")
    if len(t) == 3: return titulo(f"{t[0]} {t[1]}")
    return titulo(" ".join(t))

def iniciales(n):
    return "".join(w[0] for w in n.split()[:2]).upper()

def fecha_txt(d):
    return f"{d.day} de {MESES[d.month-1]} de {d.year}"

def top_pct(serie, valor):
    """% de personas con valor >= al de la persona (1 = la mejor)."""
    if len(serie) == 0: return 100
    return max(1, round((serie >= valor).mean() * 100))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--compras", required=True)
    ap.add_argument("--out", default="salida")
    ap.add_argument("--load", action="store_true")
    ap.add_argument("--sql", action="store_true")
    ap.add_argument("--empresas", default="", help="ej: Medeport,Equinox (vacío = todas)")
    ap.add_argument("--excluir", default="", help="recap_data.json ya cargado: sus cédulas no se procesan")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    b = pd.read_excel(a.base, sheet_name="Datos", dtype={K: str})
    b[K] = b[K].astype(str).str.replace(r"\D", "", regex=True).str.zfill(10)
    sel = {k for k, v in EMPRESAS.items() if not a.empresas or v in a.empresas.split(",")}
    b = b[b["EMPRESA"].isin(sel)].copy()
    if a.excluir:
        ya = {r["cedula"] for r in json.load(open(a.excluir, encoding="utf-8"))}
        print("Excluidas por ya estar cargadas en otra empresa:", int(b[K].isin(ya).sum()))
        b = b[~b[K].isin(ya)].copy()
    dup = b[K].duplicated(keep=False)
    b = b.drop_duplicates(K, keep="first")
    b["ing"] = pd.to_datetime(b["FECHA DE INGRESO A LA EMPRESA"], errors="coerce")
    b["nac"] = pd.to_datetime(b["FECHA DE NACIMIENTO"], errors="coerce")
    b["horas"] = pd.to_numeric(b["# HORAS FORMACIÓN 2026"], errors="coerce").fillna(0)
    b["gc"] = pd.to_numeric(b["# GAME CHANGERS 2026 (PUNTOS RECIBIDOS)"], errors="coerce").fillna(0).astype(int)

    c = pd.read_excel(a.compras, sheet_name=0)
    c.columns = [x.strip() for x in c.columns]
    c["ID"] = c["ID"].astype(str).str.replace(r"\D", "", regex=True).str.zfill(10)
    c["concepto"] = c["concepto"].map(fix_text); c["desccentro"] = c["desccentro"].map(fix_text)
    c["tipo"] = c["tipo_documento"].astype(str).str.upper()
    fa = c[c["tipo"] == "FACTURA"]
    dev = c[c["tipo"].str.contains("NOTA")].groupby("ID")["numero_facturas"].sum()

    personas, qa = [], []
    for emp, g in b.groupby("EMPRESA"):
        nombre_emp = EMPRESAS[emp]
        ids = set(g[K])
        f = fa[fa["ID"].isin(ids)]
        tot = f.groupby("ID")["numero_facturas"].sum()
        porm = f.groupby(["ID", "concepto"])["numero_facturas"].sum()
        fis = f[~f["desccentro"].isin(NO_FISICAS)]
        port = fis.groupby(["ID", "desccentro"])["numero_facturas"].sum()
        nmarcas = f.groupby("ID")["concepto"].nunique()
        ntiendas = fis.groupby("ID")["desccentro"].nunique()
        topshare = porm.groupby("ID").max() / tot
        def arq_de(i):
            if ntiendas.get(i, 0) >= 10: return "nomada"
            if nmarcas.get(i, 0) >= 5: return "explorador"
            if topshare.get(i, 0) >= .8: return "fiel"
            return "equilibrio"
        arqs = pd.Series({i: arq_de(i) for i in tot.index})
        compradores_marca = f.groupby("concepto")["ID"].nunique()
        online_ids = set(f[f["desccentro"].isin(ONLINE)]["ID"])
        md = g["nac"].dt.strftime("%m-%d")
        col = {
            "empresa": nombre_emp, "personas": int(len(g)),
            "horas": int(round(g["horas"].sum())), "compras": int(tot.sum()),
            "compradores": int(len(tot)), "gc": int(g["gc"].sum()),
            "tienda_equipo": titulo(fis.groupby("desccentro")["numero_facturas"].sum().idxmax()) if len(fis) else None,
        }
        med_h = float(g["horas"].median())
        gc_pos = g.loc[g["gc"] > 0, "gc"]

        for _, r in g.iterrows():
            i = r[K]
            d = {"v": 1, "empresa": nombre_emp, "nombre": titulo(r["NOMBRES Y APELLIDOS"]).split()[0],
                 "camiseta": fix_text(r["NOMBRE PARA CAMISETA"] if pd.notna(r["NOMBRE PARA CAMISETA"]) else r["NOMBRES Y APELLIDOS"].split()[0]).upper()[:10],
                 "colectivo": col}
            stories = []
            if pd.notna(r["ing"]):
                d["ingreso"] = {"fecha": r["ing"].strftime("%Y-%m-%d"), "texto": fecha_txt(r["ing"]),
                                "mes_anio": f"{MESES[r['ing'].month-1]} de {r['ing'].year}", "anio": int(r["ing"].year),
                                "dias": int((CORTE - r["ing"]).days)}
            if r["horas"] > 0:
                h = float(r["horas"])
                d["formacion"] = {"horas": int(round(h)), "maratones": max(1, round(h / 4.6)), "mediana": int(round(med_h)),
                                  "top": top_pct(g["horas"], h)}
                stories.append("formacion")
            if r["gc"] > 0:
                d["gc"] = {"n": int(r["gc"]), "top": top_pct(g["gc"], r["gc"]), "reconocidos": int(len(gc_pos)), "equipo": int(len(g))}
                stories.append("gc")
            if i in tot.index:
                n = int(tot[i])
                marcas = porm[i].sort_values(ascending=False)
                lista = [[marca_bonita(m), int(v)] for m, v in marcas.head(5).items()]
                cmp = {"n": n, "mas_que": round((tot < n).mean() * 100), "cada_dias": max(1, round(365 / n)),
                       "marcas": lista, "n_marcas": int(len(marcas)), "devoluciones": int(dev.get(i, 0)),
                       "online": int(f[(f["ID"] == i) & f["desccentro"].isin(ONLINE)]["numero_facturas"].sum()),
                       "pct_online_equipo": round(len(online_ids) / max(1, len(tot)) * 100)}
                # top fan: la marca (>=3 compras) donde queda mejor posicionado, si está en el top 25%
                best = None
                for m, v in marcas.items():
                    if v < 3: continue
                    serie = porm.xs(m, level="concepto")
                    if len(serie) < 10: continue
                    p = top_pct(serie, v)
                    if best is None or p < best[1]: best = (m, p, len(serie))
                if best and best[1] <= 25:
                    cmp["topfan"] = {"marca": marca_bonita(best[0]), "top": best[1], "fans": int(best[2])}
                rara = min(marcas.index, key=lambda m: compradores_marca.get(m, 9999))
                if compradores_marca.get(rara, 9999) <= 25 and not (best and best[0] == rara):
                    cmp["rareza"] = {"marca": marca_bonita(rara), "personas": int(compradores_marca[rara])}
                if i in port.index.get_level_values(0):
                    ts = port[i].sort_values(ascending=False)
                    tf = ts.index[0]
                    serie_t = port.xs(tf, level="desccentro")
                    cmp["tienda"] = {"nombre": titulo(tf), "n": int(ts.iloc[0]), "n_tiendas": int(len(ts)),
                                     "top": top_pct(serie_t, ts.iloc[0]), "compradores": int(len(serie_t)),
                                     "otras": [titulo(x) for x in ts.index[1:5]]}
                tipo = arqs[i]
                cmp["arquetipo"] = {"tipo": tipo, "pct": max(1, round((arqs == tipo).mean() * 100)),
                                    "marca_top": marca_bonita(marcas.index[0]), "n_top": int(marcas.iloc[0]),
                                    "n_tiendas": int(ntiendas.get(i, 0))}
                d["compras"] = cmp
                stories += ["compras", "marca"] + (["topfan"] if "topfan" in cmp else []) + (["tienda"] if "tienda" in cmp else []) + ["estilo", "arquetipo"]
            if pd.notna(r["nac"]):
                tw = g[(md == r["nac"].strftime("%m-%d")) & (g[K] != i)]
                if len(tw):
                    nombres = [corto(x) for x in tw["NOMBRES Y APELLIDOS"]]
                    d["cumple"] = {"fecha": f"{r['nac'].day} de {MESES[r['nac'].month-1]}", "gemelos": nombres[:3], "n": int(len(nombres)),
                                   "ini_yo": iniciales(corto(r["NOMBRES Y APELLIDOS"])), "ini": [iniciales(x) for x in nombres[:3]]}
                    stories.append("cumple")
            d["camiseta_num"] = str(d.get("ingreso", {}).get("anio", 2026))[-2:]
            d["rayas"] = min(9, max(1, d.get("compras", {}).get("n_marcas", 3)))
            personas.append((i, d))
            obs = []
            if dup.get(r.name, False): obs.append("cédula repetida en otra empresa")
            if d.get("compras", {}).get("n", 0) >= 100: obs.append("más de 100 compras")
            if pd.isna(r["ing"]): obs.append("sin fecha de ingreso")
            qa.append({"cedula": i, "empresa": nombre_emp, "nombre": titulo(r["NOMBRES Y APELLIDOS"]),
                       "historias": ", ".join(stories), "n_historias": len(stories), "observaciones": "; ".join(obs)})

    with open(os.path.join(a.out, "recap_data.json"), "w", encoding="utf-8") as fh:
        json.dump([{"cedula": i, "data": d} for i, d in personas], fh, ensure_ascii=False)
    pd.DataFrame(qa).to_excel(os.path.join(a.out, "control_calidad.xlsx"), index=False)
    print(f"Personas procesadas: {len(personas)}  ->  {a.out}/recap_data.json y control_calidad.xlsx")

    if a.sql:
        lote = 100
        for k in range(0, len(personas), lote):
            with open(os.path.join(a.out, f"carga_{k//lote+1:02d}.sql"), "w", encoding="utf-8") as fh:
                for i, d in personas[k:k+lote]:
                    js = json.dumps(d, ensure_ascii=False).replace("'", "''")
                    fh.write(f"select wrapped.load_person('{i}', '{js}'::jsonb);\n")
        print("Archivos SQL generados en", a.out)

    if a.load:
        import psycopg
        url = os.environ.get("DATABASE_URL")
        if not url: raise SystemExit("Falta la variable DATABASE_URL (Supabase > Project Settings > Database > Connection string)")
        with psycopg.connect(url) as con, con.cursor() as cur:
            for i, d in personas:
                cur.execute("select wrapped.load_person(%s, %s::jsonb)", (i, json.dumps(d, ensure_ascii=False)))
            con.commit()
        print("Cargado en Supabase:", len(personas))

if __name__ == "__main__":
    main()