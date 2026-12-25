"""Exporta phantom_parade_ssr.db a data.json, que es lo que lee la página web.

Cada vez que cambies la base (nuevas variantes, correcciones...) ejecuta:

    python exportar_web.py                      (usa phantom_parade_ssr.db junto al script)
    python exportar_web.py ruta/a/la_base.db    (otra base)

y sube/publica de nuevo data.json junto a index.html. La página no se toca.

Formato de cada golpe (lista, en este orden):
  [veces, fisico_l8, fisico_l9, fisico_l10, ritual_l8, ritual_l9, ritual_l10,
   prob_crit, bonus_crit, prob_bf, bonus_bf, crit_asegurado, bf_asegurado]
"""
import json
import os
import sqlite3
import sys
from datetime import date
from pathlib import Path

RUTA_DB = Path(__file__).with_name("phantom_parade_ssr.db")
SALIDA = Path(__file__).with_name("data.json")

# Chuleta de buffs y debuffs (solo de consulta en la página). Una línea por personaje.
CHULETA = """\
Rabbit Megumi: 50%x3, 100%x1
Yaga SR: buff 45.8%x4, debuff 44.4%
Yaga SSR Ko: debuff 30.2%/46.7%x3, 51.6%x1+30.2% dmg inf
Gakuganji: 37.6%x4
Shoko Ko: buff 62.17%x3, debuff 15.04%x3, 45.12%x1 dmg inf
Teen Nanami: 50%x4, 90%x1, 50%x1+ debuff 20%x1
Momo Ei: 68.72%x2 dmg inf
Gojo domain: 300% debuff 4 turns
Gojo 0.2: 150% debuff 3 turns + 60% buff 4 turns
Degumi: 99.3%x3 debuff, 60%x2 debuff
Megumi summer: 50%x3, 50%x1
Toge Shibuya: debuff 40%x2
Toge SSR Ei: 27.07%x4, 40%x1 2 turns
Uraume: debuff 120% max
Kusakabe Ko: 150% max 3 turns
Mahito Red: debuff 50%x4, 60%x1 4 turns
Nimble Yuji: debuff 45.12% 3 turns
Geto SP: 50-65%x3 debuff
Yuji&Megumi (Ko): tag 1 debuff 40%, Nue 45% yellow tech 3 turns, ulti 30% yellow 4 turns, Max Elephant 20% yellow 6 turns
"""


# Nombres que se muestran en la web en lugar de los de la base: (personaje, clasificación en la base).
RENOMBRES = {
    ('yuji-itadori-1-6', 'Ultimate (máx.)'): {'n': 'Black Flash (250 CE: máximo 2100%)', 'ne': 'Black Flash (250 CE: max 2100%)'},
    ('nobara-kugisaki-1-5', 'Ultimate (20 clavos: 1520%)'): {'s': 'Ultimate (20 clavos)'},
    ('satoru-gojo-1-5', 'Ultimate (buff)'): {'s': 'Ultimate (MAX)', 'n': 'Hollow Purple (8 stacks, 210% buff)'},
}

def columnas(con, tabla):
    return {r[1] for r in con.execute(f"PRAGMA table_info({tabla})")}


def exportar(ruta_db: Path, salida: Path) -> None:
    con = sqlite3.connect(ruta_db)
    cols = columnas(con, "skills")
    auto = {"auto_infligido", "auto_buff_fisico", "auto_buff_ritual"} <= cols
    variante = "variante_de" in cols
    extra = ", auto_infligido, auto_buff_fisico, auto_buff_ritual" if auto else ", NULL, NULL, NULL"
    extra += ", variante_de" if variante else ", NULL"
    orden = "COALESCE(variante_de, skill_id), skill_id" if variante else "skill_id"

    personajes = con.execute(
        "SELECT character_id, character_name, version_name, rarity FROM characters "
        "ORDER BY character_name, version_name").fetchall()
    ids = {p[0] for p in personajes}

    habilidades = []
    for fila in con.execute(
        f"""SELECT skill_id, character_id, skill_name, skill_slot, skill_damage_type, cost, notas {extra}
            FROM skills WHERE skill_slot <> 'Cooperative' ORDER BY character_id, {orden}"""
    ):
        sid, cid, nombre, slot, tipo, coste, nota, a_inf, a_fis, a_rit, var = fila
        if cid not in ids:
            continue
        golpes = [list(g) for g in con.execute(
            """SELECT hit_count, phys_l8, phys_l9, phys_l10, ritual_l8, ritual_l9, ritual_l10,
                      crit_rate, crit_dmg_bonus, special_crit_rate, special_crit_dmg_bonus,
                      crit_guaranteed, bf_guaranteed
               FROM skill_hits WHERE skill_id = ? ORDER BY hit_order""", (sid,))]
        if not golpes:
            continue
        hab = {"id": sid, "c": cid, "n": nombre, "s": slot, "t": tipo, "h": golpes}
        if coste:
            hab["k"] = coste
        if nota:
            hab["note"] = nota
        if var:
            hab["v"] = var
        if a_inf or a_fis or a_rit:
            hab["auto"] = [a_inf or 0, a_fis or 0, a_rit or 0]
        habilidades.append(hab)

    # Atributo de cada personaje (Gen, Ko, Ya, Ei) para los colores de la web. Los nuevos se añaden en atributos.json.
    ruta_atr = os.path.join(os.path.dirname(os.path.abspath(__file__)), "atributos.json")
    atributos = {}
    if os.path.exists(ruta_atr):
        with open(ruta_atr, encoding="utf-8") as fa:
            atributos = json.load(fa)

    for hab in habilidades:
        hab.update(RENOMBRES.get((hab["c"], hab["s"]), {}))

    datos = {
        "generated": date.today().isoformat(),
        "characters": [{"id": i, "n": n, "v": v, "r": r, "a": atributos.get(i, "")} for i, n, v, r in personajes],
        "skills": habilidades,
        "cheatsheet": [l.strip() for l in CHULETA.splitlines() if l.strip()],
    }
    # Un elemento por línea: fácil de revisar y de comparar entre versiones.
    with open(salida, "w", encoding="utf-8") as f:
        f.write("{\n")
        f.write(f'"generated": {json.dumps(datos["generated"])},\n')
        f.write('"characters": [\n' + ",\n".join(json.dumps(p, ensure_ascii=False, separators=(",", ":"))
                                                 for p in datos["characters"]) + "\n],\n")
        f.write('"skills": [\n' + ",\n".join(json.dumps(h, ensure_ascii=False, separators=(",", ":"))
                                             for h in habilidades) + "\n],\n")
        f.write(f'"cheatsheet": {json.dumps(datos["cheatsheet"], ensure_ascii=False, indent=1)}\n')
        f.write("}\n")
    print(f"{salida.name}: {len(personajes)} personajes, {len(habilidades)} habilidades, "
          f"{sum(len(h['h']) for h in habilidades)} filas de golpes ({salida.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    origen = Path(sys.argv[1]) if len(sys.argv) > 1 else RUTA_DB
    if not origen.exists():
        sys.exit(f"No encuentro la base de datos: {origen}")
    exportar(origen, SALIDA)
