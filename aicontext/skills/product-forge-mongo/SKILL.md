---
name: product-forge-mongo
description: Cómo conectar a las bases MongoDB de Pacman (PRO y PREINT) con las URI del fichero local ~/.secrets/connections.txt y `mongosh`, para el squad Product Forge. Incluye formato del fichero, cómo se deduce la base de datos de cada URI (authSource), particularidades (ZA, versiones de SCRAM), recetas de lectura y reglas de seguridad. Úsala siempre que haya que leer datos de Mongo. Manda sobre `mongo-pacman` y `mongo-cli` en lo que respecta a conexiones.
---

# Product Forge: conexión a Mongo (PRO y PREINT)

Referencia técnica para leer MongoDB. **Lo que diga esta skill sobre conexiones prevalece sobre `mongo-pacman` y `mongo-cli`.** `mongo-pacman` sigue siendo la referencia de qué contiene cada colección; esta skill dice cómo llegar a ella.

## Fichero de conexiones

`~/.secrets/connections.txt` (fuera del repo). Cada conexión son dos líneas: un comentario `// <título>` y la URI `mongodb://...` con las credenciales incrustadas.

- **Nunca imprimas, copies ni registres la URI completa** (lleva usuario y contraseña). Al mostrarla, oculta las credenciales, p. ej. `sed -E 's#(://)[^@/ ]*@#\1***@#g'`.
- Título: `<Servicio> <ENTORNO> <TENANT> [N|D]`.
  - Servicios: `Products`, `Tags`, `Menu`, `Compositions`, `Grids`, `Commons` (y `Tags d`).
  - Entorno: `PRO` o `PREINT`. En PREINT no hay sufijo `N`/`D`.
  - Tenant: `BK`, `LF`, `MD`, `OY`, `PB`, `ST`, `ZA`, `ZH`.
  - Sufijo `N`/`D`: en PRO, Tags y Menu tienen dos entradas por tenant (`N` y `D`); el resto solo `N`. No se ha documentado qué significan; no lo supongas.
- Para localizar una conexión, busca por título exacto (p. ej. `Products PRO ST N`).

## Base de datos de cada conexión

La URI **no trae base de datos en la ruta** (`/?retryWrites=...`). La base de datos es el valor de **`authSource`** de la propia URI. Extráelo de ahí en lugar de construirlo por convención.

| Servicio | PRO (tenant ≠ ZA) | PRO ZA | PREINT |
|---|---|---|---|
| Products | `micpcprods<t>` | `micpcprods` (sin sufijo) | `micpcprods<t>_preint` |
| Tags | `micpctags<t>` | `micpctagsza` | `micpctags<t>_preint` |
| Menu | `micpcmenu<t>` | `micpcmenuza` | `micpcmenu<t>_preint` |
| Compositions | `micpccomp<t>` | `micpccompza` | `micpccomp<t>_preint` |
| Grids | `mecpbegd<t>` | `mecpbegd` (sin sufijo) | `mecpcgrids<t>_preint` |
| Commons | `micpccommons<t>` | `micpccommons` (sin sufijo) | `micpccommons<t>_preint` |

`<t>` en minúsculas (`bk`, `pb`...). **Particularidad de ZA en Products, Grids y Commons: la base no lleva sufijo de tenant.** Con `micpcprodsza` el usuario recibe `not authorized`.

Particularidades de la URI:
- Cada tenant/cluster tiene su `replicaSet` (p. ej. BK `axeccmngb01`, PB `axeccmngd01`, ZA `axinzmng01`, PREINT `axpre1cmngb01`).
- ZA usa `authMechanism=SCRAM-SHA-1`; el resto `SCRAM-SHA-256`.

## Cómo leer

Usa `mongosh` con la URI y `getSiblingDB(<authSource>)`. Es solo lectura. (El CLI de `mongo-cli` no conecta con estas URI porque no traen base de datos.)

```bash
python3 - <<'PY'
import re, subprocess
txt = open('/Users/anegtun/.secrets/connections.txt').read()
title = '<Servicio> <ENTORNO> <TENANT> [N|D]'   # p. ej. el título exacto de la conexión
uri = re.search(r'// ' + re.escape(title) + r'\n(mongodb://\S+)', txt).group(1)
db = re.search(r'authSource=([^&]+)', uri).group(1)
js = f"printjson(db.getSiblingDB('{db}').<coleccion>.find(<filtro>).limit(<n>).toArray())"
out = subprocess.run(['mongosh', uri, '--quiet', '--eval', js], capture_output=True, text=True, timeout=90)
print(out.stdout if out.stdout else re.sub(r'mongodb://\S+', '', out.stderr)[:300])
PY
```

- Al volcar errores, quita siempre la URI del texto.
- No llames al script `types.py` ni a ningún nombre de la librería estándar (rompe los imports de Python).

## Reglas de seguridad

- **Solo lectura** (`find`, `aggregate`, `count`, `distinct`). No hagas `insert`, `update`, `delete`, `createIndex` ni `drop` en PRO. Cualquier escritura, incluso en PREINT, exige confirmación explícita.
- En PRO, consultas acotadas (filtro y `limit`), sin recorrer colecciones grandes.
- En PREINT el usuario puede tener rol RW sin `createIndexes`.
