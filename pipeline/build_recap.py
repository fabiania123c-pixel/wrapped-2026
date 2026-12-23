"""
Tu Temporada 2026 · regional
Toma los recaps de Ecuador (ya calculados con build_recap.py) y suma Perú, Chile y Bolivia,
cada uno con el formato que mandó su país. Luego agrega a TODOS los datos regionales:
  - pais
  - equipo:  cuántos compañeros (misma empresa y país) llegaron antes / después de ti
  - region:  gemelos de cumpleaños por país (solo conteos, sin nombres) y tamaño de cada país

Uso:
  python build_region.py --ec salida/recap_data.json salida3/recap_data.json \
      --ec-base "Wrapped 2026 - Ecuador consolidado.xlsx" \
      --peru "Wrapped_2026_-_Perú.xlsx" --chile "Wrapped_2026_Chile_v4.xlsx" --bolivia "Wrapped_2026_-_Bolivia.xlsx" \
      --out salida_region --sql
"""
import argparse, json, os, re, sys
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_recap import titulo, corto, iniciales, fecha_txt, top_pct, fix_text, MESES, CORTE  # noqa

PAISES = ["Ecuador", "Perú", "Chile", "Bolivia"]


def num(s):
    return pd.to_numeric(s, errors="coerce")


def ced(x):
    return re.sub(r"\D", "", str(x)).lstrip("0") or "0"


def base_persona(pais, empresa, nombre_completo, camiseta, ing, nac):
    nombre_camiseta = fix_text(camiseta if pd.notna(camiseta) and str(camiseta).strip() else nombre_completo.split()[0])
    d = {"v": 1, "pais": pais, "empresa": empresa,
         "nombre": titulo(nombre_camiseta).split()[0],
         "camiseta": nombre_camiseta.upper()[:10]}
    if pd.notna(ing):
        d["ingreso"] = {"fecha": ing.strftime("%Y-%m-%d"), "texto": fecha_txt(ing),
                        "mes_anio": f"{MESES[ing.month-1]} de {ing.year}", "anio": int(ing.year),
                        "dias": int((CORTE - ing).days)}
    d["camiseta_num"] = str(d.get("ingreso", {}).get("anio", 2026))[-2:]
    return d


def formacion(d, horas, serie):
    """Solo si suma algo que valga la pena mostrar (3 h o más)."""
    if pd.notna(horas) and horas >= 3:
        d["formacion"] = {"horas": int(round(horas)), "maratones": max(1, round(horas / 4.6)),
                          "mediana": int(round(float(serie[serie > 0].median()))), "top": top_pct(serie, horas)}


def cumple(d, nac, grupo, nombres, idx):
    if pd.isna(nac):
        return
    md = nac.strftime("%m-%d")
    tw = [nombres[k] for k in grupo.index if k != idx and pd.notna(grupo.loc[k, "nac"]) and grupo.loc[k, "nac"].strftime("%m-%d") == md]
    if tw:
        cort = [corto(x) for x in tw]
        d["cumple"] = {"fecha": f"{nac.day} de {MESES[nac.month-1]}", "gemelos": cort[:3], "n": len(cort),
                       "ini_yo": iniciales(corto(nombres[idx])), "ini": [iniciales(x) for x in cort[:3]]}


def compras_desde_marcas(i, marcas, online, local, tot_serie, porm, compradores_marca, online_ids, explorador_min):
    """marcas: dict marca -> compras de esta persona. Devuelve el bloque compras con el mismo formato de Ecuador."""
    marcas = {m: int(v) for m, v in marcas.items() if v and v > 0}
    n = int(tot_serie[i])
    ms = sorted(marcas.items(), key=lambda x: -x[1])
    cmp = {"n": n, "mas_que": round((tot_serie < n).mean() * 100), "cada_dias": max(1, round(365 / n)),
           "marcas": [[m, v] for m, v in ms[:5]], "n_marcas": len(ms), "devoluciones": None,
           "online": int(online), "local": int(local),
           "pct_online_equipo": round(len(online_ids) / max(1, len(tot_serie)) * 100)}
    best = None
    for m, v in ms:
        if v < 3: continue
        serie = porm[m][porm[m] > 0]
        if len(serie) < 10: continue
        p = top_pct(serie, v)
        if best is None or p < best[1]: best = (m, p, len(serie))
    if best and best[1] <= 25:
        cmp["topfan"] = {"marca": best[0], "top": best[1], "fans": int(best[2])}
    if ms:
        rara = min((m for m, _ in ms), key=lambda m: compradores_marca.get(m, 9999))
        tope = max(3, round(len(tot_serie) * .10))   # empresas chicas: "rara" de verdad
        if compradores_marca.get(rara, 9999) <= tope and not (best and best[0] == rara):
            cmp["rareza"] = {"marca": rara, "personas": int(compradores_marca[rara])}
        share = ms[0][1] / max(1, sum(v for _, v in ms))
        tipo = "explorador" if len(ms) >= explorador_min else "fiel" if share >= .8 else "equilibrio"
        cmp["arquetipo"] = {"tipo": tipo, "marca_top": ms[0][0], "n_top": ms[0][1], "n_tiendas": None}
    return cmp


def arquetipo_pct(personas):
    tipos = [d["compras"]["arquetipo"]["tipo"] for d in personas if d.get("compras", {}).get("arquetipo")]
    for d in personas:
        a = d.get("compras", {}).get("arquetipo")
        if a: a["pct"] = max(1, round(tipos.count(a["tipo"]) / len(tipos) * 100))


# ------------------------------------------------------------------ Perú
def peru(path):
    x = pd.read_excel(path, sheet_name=0)
    x = x[x["CI/DNI/RUT COLABORADOR"].notna()].copy()
    c = x.columns
    x["id"] = x["CI/DNI/RUT COLABORADOR"].map(ced)
    x["ing"] = pd.to_datetime(x[c[5]], errors="coerce"); x["nac"] = pd.to_datetime(x["FECHA DE NACIMIENTO"], errors="coerce")
    col = {"nk_on": c[8], "mt_on": c[9], "mt": c[10], "nk": c[11], "taf": c[12], "ua": c[13]}
    for k, v in col.items(): x[k] = num(x[v]).fillna(0).astype(int)
    x["Marathon"] = x["mt"] + x["mt_on"]; x["Nike"] = x["nk"] + x["nk_on"]; x["TAF"] = x["taf"]; x["Under Armour"] = x["ua"]
    x["online"] = x["nk_on"] + x["mt_on"]; x["local"] = x["mt"] + x["nk"] + x["taf"] + x["ua"]; x["tot"] = x["online"] + x["local"]
    out = []
    for emp_raw, emp in [("SUPERDEPORTE PLUS PERU", "Superdeporte Perú"), ("Equinox International SAC", "Equinox Perú")]:
        g = x[x["EMPRESA"].str.strip() == emp_raw].copy()
        nombres = {k: titulo(v) for k, v in g["NOMBRES Y APELLIDOS"].items()}
        comp = g[g["tot"] > 0]
        tot = comp.set_index("id")["tot"]
        porm = comp.set_index("id")[["Marathon", "Nike", "TAF", "Under Armour"]]
        compradores_marca = {m: int((porm[m] > 0).sum()) for m in porm.columns}
        online_ids = set(comp[comp["online"] > 0]["id"])
        ps = []
        for k, r in g.iterrows():
            d = base_persona("Perú", emp, r["NOMBRES Y APELLIDOS"], r["NOMBRE PARA CAMISETA"], r["ing"], r["nac"])
            cumple(d, r["nac"], g, nombres, k)
            if r["tot"] > 0:
                d["compras"] = compras_desde_marcas(r["id"], {m: r[m] for m in porm.columns}, r["online"], r["local"],
                                                    tot, porm, compradores_marca, online_ids, explorador_min=4)
            d["rayas"] = min(9, max(1, d.get("compras", {}).get("n_marcas", 3)))
            ps.append((r["id"], d, r))
        arquetipo_pct([d for _, d, _ in ps])
        colectivo = {"empresa": emp, "personas": len(g), "horas": 0, "compras": int(tot.sum()),
                     "compradores": int(len(tot)), "gc": 0}
        for _, d, _ in ps: d["colectivo"] = colectivo
        out += ps
    return out


# ------------------------------------------------------------------ Bolivia
def bolivia(path):
    x = pd.read_excel(path, sheet_name="Datos")
    x = x[x["CI/DNI/RUT COLABORADOR"].notna()].copy()
    x["id"] = x["CI/DNI/RUT COLABORADOR"].map(ced)
    x["ing"] = pd.to_datetime(x["FECHA DE INGRESO A LA EMPRESA"], errors="coerce"); x["nac"] = pd.to_datetime(x["FECHA DE NACIMIENTO"], errors="coerce")
    x["horas"] = num(x["# HORAS FORMACIÓN 2026"]).fillna(0)
    x["online"] = num(x["# COMPRAS ONLINE"]).fillna(0).astype(int)
    x["fis"] = num(x["# COMPRAS EN TIENDA FAVORITA"]).fillna(0).astype(int)
    marcas = []
    for _, r in x.iterrows():
        m = {}
        for k in (1, 2, 3):
            nm, v = r.get(f"MARCA #{k}"), num(pd.Series([r.get(f"# COMPRAS MARCA #{k}")]))[0]
            if pd.notna(nm) and str(nm).strip() and pd.notna(v) and v > 0:
                nm = titulo(str(nm).strip()); m[nm] = m.get(nm, 0) + int(v)
        marcas.append(m)
    x["marcas"] = marcas
    # el total no viene: tomamos el mayor entre (suma de marcas) y (tienda + online)
    x["tot"] = [max(sum(m.values()), f + o) for m, f, o in zip(x["marcas"], x["fis"], x["online"])]
    x["local"] = x["tot"] - x["online"]
    emp = "Superdeporte Bolivia"
    nombres = {k: titulo(v) for k, v in x["NOMBRES Y APELLIDOS"].items()}
    comp = x[x["tot"] > 0]
    tot = comp.set_index("id")["tot"]
    todas = sorted({m for ms in comp["marcas"] for m in ms})
    porm = pd.DataFrame([{m: ms.get(m, 0) for m in todas} for ms in comp["marcas"]], index=comp["id"])
    compradores_marca = {m: int((porm[m] > 0).sum()) for m in todas}
    online_ids = set(comp[comp["online"] > 0]["id"])
    ps = []
    for k, r in x.iterrows():
        d = base_persona("Bolivia", emp, r["NOMBRES Y APELLIDOS"], r["NOMBRE PARA CAMISETA"], r["ing"], r["nac"])
        formacion(d, r["horas"], x["horas"])
        cumple(d, r["nac"], x, nombres, k)
        if r["tot"] > 0:
            d["compras"] = compras_desde_marcas(r["id"], r["marcas"], r["online"], r["local"], tot, porm, compradores_marca, online_ids, explorador_min=3)
        d["rayas"] = min(9, max(1, d.get("compras", {}).get("n_marcas", 3)))
        ps.append((r["id"], d, r))
    arquetipo_pct([d for _, d, _ in ps])
    colectivo = {"empresa": emp, "personas": len(x), "horas": int(round(x["horas"].sum())), "compras": int(tot.sum()),
                 "compradores": int(len(tot)), "gc": 0}
    for _, d, _ in ps: d["colectivo"] = colectivo
    return ps


# ------------------------------------------------------------------ Chile
def chile(path):
    x = pd.read_excel(path, sheet_name="Datos")
    x = x[x["CI/DNI/RUT COLABORADOR"].notna()].copy()
    # RUT sin dígito verificador (la K no se puede escribir en el teclado numérico del celular)
    x["id"] = x["CI/DNI/RUT COLABORADOR"].astype(str).str.upper().str.replace(r"[^0-9K]", "", regex=True).str[:-1].map(ced)
    x["ing"] = pd.to_datetime(x["FECHA DE INGRESO A LA EMPRESA"], errors="coerce"); x["nac"] = pd.to_datetime(x["FECHA DE NACIMIENTO"], errors="coerce")
    h = num(x["# HORAS FORMACIÓN 2026"]).fillna(0)
    x["horas"] = h.where(h < 1000, h / 1e7)          # 83333333 -> 8,33 (se perdió la coma decimal)
    x["prod"] = x["OBSERVACIONES"].astype(str).str.extract(r"(\d+)")[0].astype(float).fillna(0).astype(int)
    emp = "Equinox Chile"
    nombres = {k: titulo(v) for k, v in x["NOMBRES Y APELLIDOS"].items()}
    ps = []
    serie = x["prod"][x["prod"] > 0]
    for k, r in x.iterrows():
        d = base_persona("Chile", emp, r["NOMBRES Y APELLIDOS"], r["NOMBRE PARA CAMISETA"], r["ing"], r["nac"])
        formacion(d, r["horas"], x["horas"])
        cumple(d, r["nac"], x, nombres, k)
        if r["prod"] > 0:
            d["online_solo"] = {"canal": "nike.cl", "productos": int(r["prod"]), "mas_que": round((serie < r["prod"]).mean() * 100),
                                "jugadores": int(r["prod"] // 4)}
        d["rayas"] = 3
        ps.append((r["id"], d, r))
    colectivo = {"empresa": emp, "personas": len(x), "horas": int(round(x["horas"].sum())), "compras": 0,
                 "compradores": 0, "gc": 0, "productos": int(x["prod"].sum())}
    for _, d, _ in ps: d["colectivo"] = colectivo
    return ps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ec", nargs="+", required=True)
    ap.add_argument("--ec-base", required=True)
    ap.add_argument("--peru", required=True); ap.add_argument("--chile", required=True); ap.add_argument("--bolivia", required=True)
    ap.add_argument("--out", default="salida_region"); ap.add_argument("--sql", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    # Ecuador: recaps ya calculados + fecha de nacimiento desde la base
    eb = pd.read_excel(a.ec_base, sheet_name="Datos", dtype={"CI/DNI/RUT COLABORADOR": str})
    eb["id"] = eb["CI/DNI/RUT COLABORADOR"].map(ced)
    nac_ec = dict(zip(eb["id"], pd.to_datetime(eb["FECHA DE NACIMIENTO"], errors="coerce")))
    nom_ec = dict(zip(eb["id"], eb["NOMBRES Y APELLIDOS"]))
    todos = []   # (cedula, data, nac, ing)
    for f in a.ec:
        for r in json.load(open(f, encoding="utf-8")):
            d = r["data"]; d["pais"] = "Ecuador"
            ing = pd.to_datetime(d.get("ingreso", {}).get("fecha"), errors="coerce")
            todos.append((r["cedula"], d, nac_ec.get(ced(r["cedula"])), ing, nom_ec.get(ced(r["cedula"]), d["nombre"])))
    for fn, path in [(peru, a.peru), (bolivia, a.bolivia), (chile, a.chile)]:
        for i, d, r in fn(path):
            todos.append((i, d, r["nac"], r["ing"], r["NOMBRES Y APELLIDOS"]))

    # cédulas repetidas entre países (se compara igual que en Supabase: solo dígitos, 10 con ceros)
    vistos = {}
    for i, d, *_ in todos:
        k = re.sub(r"\D", "", str(i)).zfill(10)
        if k in vistos: print("ATENCIÓN cédula repetida:", d["pais"], d["empresa"], "y", vistos[k])
        vistos[k] = f'{d["pais"]} {d["empresa"]}'

    tam = {p: sum(1 for _, d, *_ in todos if d["pais"] == p) for p in PAISES}
    df = pd.DataFrame([{"k": n, "pais": d["pais"], "emp": d["empresa"], "md": nac.strftime("%m-%d") if pd.notna(nac) else None, "ing": ing,
                        "nom": corto(str(nom))} for n, (_, d, nac, ing, nom) in enumerate(todos)])
    for n, (i, d, nac, ing, _nom) in enumerate(todos):
        reg = {"tam": tam}
        if pd.notna(nac):
            mismo = df[(df["md"] == nac.strftime("%m-%d")) & (df["k"] != n)]
            reg["gemelos"] = {p: int((mismo["pais"] == p).sum()) for p in PAISES if (mismo["pais"] == p).any()}
            reg["fecha"] = f"{nac.day} de {MESES[nac.month-1]}"
            otros = mismo[~((mismo["pais"] == d["pais"]) & (mismo["emp"] == d["empresa"]))]   # los de tu empresa ya salen con avatar
            reg["nombres"] = [[r2["nom"], r2["pais"]] for _, r2 in otros.sort_values(["pais", "nom"]).head(8).iterrows()]
        d["region"] = reg
        if pd.notna(ing):
            eq = df[(df["pais"] == d["pais"]) & (df["emp"] == d["empresa"]) & (df["k"] != n) & df["ing"].notna()]
            d["equipo"] = {"antes": int((eq["ing"] < ing).sum()), "despues": int((eq["ing"] > ing).sum()), "total": int(len(eq) + 1)}

    personas = [(i, d) for i, d, *_ in todos]
    with open(os.path.join(a.out, "recap_data.json"), "w", encoding="utf-8") as fh:
        json.dump([{"cedula": i, "data": d} for i, d in personas], fh, ensure_ascii=False)
    print("Personas:", tam, "total", sum(tam.values()))
    if a.sql:
        lote = 150
        for k in range(0, len(personas), lote):
            with open(os.path.join(a.out, f"carga_{k//lote+1:02d}.sql"), "w", encoding="utf-8") as fh:
                for i, d in personas[k:k+lote]:
                    js = json.dumps(d, ensure_ascii=False).replace("'", "''")
                    fh.write(f"select wrapped.load_person('{i}', '{js}'::jsonb);\n")
        print("SQL en", a.out)


if __name__ == "__main__":
    main()