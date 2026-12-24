# Mithor86-2-claude-plugins

![versión](https://img.shields.io/badge/versi%C3%B3n-0.11.0-blue)
![licencia](https://img.shields.io/badge/licencia-MIT-green)
![idioma](https://img.shields.io/badge/idioma-ES%20%2F%20EN-orange)

Marketplace personal de plugins de Claude Code. Por ahora contiene uno:

**`gitflow-es`** — plugin de **Git Flow para Claude Code** con idioma configurable (Español / English). Gestiona ramas, commits, releases y hotfixes siguiendo el modelo GitFlow, reforzado con hooks de seguridad, worktrees opcionales en `.claude/worktrees/`, registro de tiempos por rama y subagentes que generan documentación, mensajes de commit y changelogs a partir del histórico git real.

El [ROADMAP](./ROADMAP.md) lista las features candidatas para próximas versiones, con diseño técnico y casos borde de cada una. El [CHANGELOG](./CHANGELOG.md) registra lo que entró en cada versión.

## Características

- **Skill `git`** — ciclo de vida completo de ramas: `start`, `finish`, `release`, `hotfix`, `status` y operaciones básicas (add, push, pull, log, diff, stash, branch, checkout, merge, tag, undo, sync).
- **Skill `commit`** — genera y aplica commits siguiendo Conventional Commits, analizando el diff staged real.
- **Skill `branch-name-suggester`** — propone 2-3 nombres de rama en kebab-case con el prefijo GitFlow correcto.
- **Skill `worktrees`** — crea, lista y limpia worktrees, y reparte tareas independientes en paralelo desde `develop`.
- **Skill `tiempos`** — registro de tiempos por rama: separa trabajo, pruebas, espera de aprobación, espera del usuario e inactividad, valida los tiempos muertos con evidencia real y guarda una descripción corta de lo hecho.
- **3 subagentes** (contexto aislado): `feature-doc-writer` (doc opcional de la rama), `commit-message-writer` (mensaje de commit desde el diff) y `release-notes-writer` (CHANGELOG agrupado por tipo Conventional).
- **Hooks mecánicos**: `PreToolUse` (bloquea operaciones git peligrosas y avisa cuando no se sigue la política de worktrees y asegura que la carpeta del worktree esté en `.gitignore`), `PostToolUse` (pide el idioma tras `git flow init`), `SessionStart` (estado GitFlow y configuración pendiente) y el registro de tiempos enganchado a `SessionStart`, `UserPromptSubmit`, `Stop`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `Notification` y `SessionEnd`.
- **Idioma ES/EN configurable** — todo el texto generado (prosa, mensajes de commit, nombres de rama) sale en el idioma elegido.
- **Rules empotradas** — política de ramas y formato de docs como fuente única de verdad.

> Este plugin **no aporta ni requiere connectors MCP**: opera solo con `git` y, opcionalmente, el binario `git flow`.

## Requisitos previos

- **Claude Code** con soporte de plugins/marketplace.
- **Python 3** en el `PATH` — necesario para los hooks. Viene por defecto en macOS y en distros Linux modernas. Los hooks usan solo la stdlib (sin dependencias).
  - En **Windows** instálalo desde [python.org](https://www.python.org/downloads/) o `winget install Python.Python.3`. Importante: los hooks invocan `python3`; instalar Python desde **Microsoft Store** crea ese alias. Si solo tienes `python`/`py`, revisa [Solución de problemas](#solución-de-problemas).
- **`git flow` (git-flow-avh)** — **solo si vas a usar el ciclo nativo de GitFlow**: `start`/`finish` de feature/hotfix/release y `git flow init`. El resto del plugin funciona con `git` estándar.

  ```bash
  # macOS
  brew install git-flow-avh

  # Ubuntu / Debian
  sudo apt install git-flow
  ```

  ```powershell
  # Windows (Chocolatey)
  choco install gitflow-avh

  # Windows (Scoop)
  scoop install gitflow
  ```

  En Windows usa **Git Bash** (incluido en [Git para Windows](https://git-scm.com/download/win)) como shell. Guía oficial de git-flow-avh: <https://github.com/petervanderdoes/gitflow-avh/wiki/Installation>.
- **Node.js**: no se requiere.
- **Credenciales / connectors**: ninguno.

## Instalación

### 1. Agregar el marketplace e instalar

Desde Claude Code, una sola vez por máquina:

```text
/plugin marketplace add https://github.com/Mithor86-2/Mithor86-2-claude-plugins
/plugin install gitflow-es@Mithor86-2
```

Instala los 5 skills, los 3 subagentes, los hooks de seguridad, contexto y registro de tiempos, y las rules empotradas.

Otras formas de agregar el marketplace:

- **Atajo de GitHub:** `/plugin marketplace add Mithor86-2/Mithor86-2-claude-plugins`
- **Ruta local** (para desarrollo): `/plugin marketplace add /ruta/absoluta/a/Mithor86-2-claude-plugins`

> Si el repo es privado, igual funciona siempre que tengas acceso y `git clone` (SSH o HTTPS) ande en tu terminal: Claude Code reutiliza las credenciales de git del sistema.

### 2. Recargar y verificar

```text
/reload-plugins
/plugin
```

Deberías ver `gitflow-es` habilitado y un resumen tipo `5 skills · 3 agents · 8 hooks`. Si los hooks aparecen en `0`, corre `/doctor`.

### 3. Probar

Abre Claude Code en un repo git cualquiera. Al iniciar deberías ver un bloque `## Estado GitFlow del repo` con la rama actual. Si el repo no está inicializado con `git flow init`, el bloque lo avisa y ofrece `/git init`.

### Actualizar

Si el plugin está instalado con alcance **usuario**, lo actualizas una sola vez en tu equipo y aplica a todos tus proyectos. Cada compañero hace lo mismo en el suyo.

```bash
claude plugin marketplace update Mithor86-2
claude plugin update gitflow-es@Mithor86-2
claude plugin list
```

Después reinicia las sesiones de Claude Code que tengas abiertas. En `claude plugin list`, revisa que diga `Scope: user` y la versión nueva. Si aparece `Scope: project` en algún proyecto, esa instalación se actualiza desde su carpeta:

```bash
claude plugin update gitflow-es@Mithor86-2 --scope project
```

Si hay cambios incompatibles o no se recargan:

```text
/plugin uninstall gitflow-es@Mithor86-2
/plugin install gitflow-es@Mithor86-2
/reload-plugins
```

### Desinstalar

```text
/plugin uninstall gitflow-es@Mithor86-2
/plugin marketplace remove Mithor86-2
```

## Configuración

El asistente **`/git init`** recorre toda la configuración en un solo paso: git-flow, idioma, raíz de worktrees, registro de tiempos y scopes de commit.

El **idioma de salida** (ES/EN) se resuelve con esta prioridad:

| Orden | Fuente | Ejemplo |
| --- | --- | --- |
| 1 | Variable de entorno `GITFLOW_LANG` | `export GITFLOW_LANG=en` |
| 2 | `git config gitflow-es.language` | `git config gitflow-es.language en` |
| 3 | Default | `es` |

```bash
# Solo la sesión actual
export GITFLOW_LANG=en

# Persistente para este repo
git config gitflow-es.language en

# Persistente para todos los repos del usuario
git config --global gitflow-es.language en
```

### Todas las claves de configuración

Se configuran con `git config <clave> <valor>` (agregá `--global` para aplicarlas a todos tus repos).

| Clave | Default | Qué controla |
| --- | --- | --- |
| `gitflow-es.language` | `es` | Idioma de todo el texto generado |
| `gitflow-es.scopes` | — | Scopes válidos para Conventional Commits |
| `gitflow-es.worktreeRoot` | `<control>/.claude/worktrees` | Dónde se crean los worktrees |
| `gitflow-es.timeTracking` | `on` | Registro de tiempos por rama |
| `gitflow-es.timeNotes` | `on` | Descripción del trabajo (prompts + asuntos de commit) |
| `gitflow-es.evidence` | `on` | Validación de tiempos muertos con `mtime` y commits |
| `gitflow-es.idleThresholdMin` | `15` | Minutos a partir de los cuales un hueco cuenta como inactividad |
| `gitflow-es.testPattern` | — | Regex extra para reconocer comandos de pruebas |

Al abrir una sesión, el hook de contexto muestra qué falta por configurar y ofrece `/git init`; si ya está todo, no dice nada.

Valores de idioma válidos: `es` y `en`; cualquier otro cae a español. Si abres un repo con git-flow ya inicializado y el idioma sin configurar, el plugin te lo pedirá antes de la primera acción de git.

## Uso

Claude detecta el contexto automáticamente: puedes usar los subcomandos literalmente o solo describir lo que quieres.

### Crear una rama (`git` + `branch-name-suggester`)

```text
quiero arrancar una feature para el login con Google
```

Propone 2-3 nombres (`feature/login-con-google`, …), confirma contigo el nombre y el modo (con o sin worktree) y crea la rama desde `develop` actualizado.

### Hacer un commit (`commit` + `commit-message-writer`)

```text
haz commit de los cambios
```

Stagea (si hace falta), el subagente lee `git diff --staged`, propone un mensaje Conventional y pide confirmación antes de `git commit`. Salida esperada:

```text
feat(auth): agregar validación de email en login
```

### Cerrar una rama (`git` + `feature-doc-writer`)

```text
cierra la rama actual
```

Te pregunta si quieres el documento de la rama (opcional). Si aceptas, genera `docs/commits/<YYYY-MM-DD>-<feature>.md` desde el `git log`/`git diff`, lo revisa contigo, cierra en el orden correcto y **verifica** las postcondiciones del merge.

### Preparar un release (`git` + `release-notes-writer`)

```text
/git release 0.11.0
```

Crea `release/0.11.0` y el subagente escribe el bloque del CHANGELOG agrupado por tipo Conventional (Added/Fixed/Changed/…) leyendo los commits desde el último tag.

### Ver el estado GitFlow

```text
/git status
```

Muestra rama actual, tipo GitFlow, base, destino del merge y archivos pendientes.

### Hotfix urgente

```text
necesito un hotfix para el crash al pagar
```

Parte desde `main`, crea `hotfix/<descripcion>` y avisa que el cierre va a `main` **y** a `develop`.

### Consultar tiempos

```text
/tiempos              → reporte de la rama actual
/tiempos todas        → comparativa, con tiempo de calendario para el trabajo en paralelo
/tiempos exportar     → guarda el reporte fuera del repo
```

## Worktrees

Antes de crear una rama, el plugin pregunta cómo trabajar. Con tareas en paralelo, cada una va en **su propio worktree**; con una sola, podés elegir worktree o trabajar en el repo principal. En modo worktree, el repo principal queda como **worktree de control** (en `develop`), donde se cierran las ramas.

```text
mi-repo/                         ← worktree de control (develop)
└── .claude/worktrees/           ← ignorada por git
    ├── feature-login-con-google/
    ├── fix-timeout-api/
    └── chore-actualizar-deps/
```

`/git start` hace todo el ciclo: pregunta el modo, actualiza la base y crea la rama (con su worktree, si lo elegiste). `/git finish` lo cierra en el orden correcto y **verifica** que haya cerrado de verdad.

Antes de cada `git worktree add` dentro del repo, el hook comprueba que la carpeta esté ignorada. Si no lo está, la agrega a `.gitignore`, y bloquea la creación si no puede. Haz commit de ese cambio antes de cerrar la rama.

### Por qué el cierre tiene un orden obligatorio

`git-flow-avh` reporta éxito aunque no haya cerrado nada:

| Escenario | Efecto real | Lo que reporta |
| --- | --- | --- |
| `finish` dentro del worktree de la rama | No mergea ni borra la rama | "Summary of actions… merged… removed", exit 0 |
| `finish` con el worktree de la rama vivo | Mergea, no borra la rama | Lo mismo, exit 0 |
| `worktree remove` y luego `finish` desde el control | Correcto | Correcto |

Por eso el hook **bloquea** el primer caso, **avisa** en el segundo y `/git finish` comprueba las postcondiciones (`git branch --list` vacío y commits realmente en `develop`) en vez de confiar en el código de salida.

### Reglas y excepciones

- **Base:** `develop` para todo, salvo `hotfix/`, que parte de `main` por GitFlow.
- **Creación:** con worktree, `git worktree add -b`; sin worktree, `git flow <tipo> start`, o `git switch -c` para `fix`, `refactor` y `chore`. `git checkout -b` queda fuera.
- **Confirmación y modo:** nada se crea sin preguntar. Sin agentes en paralelo podés elegir trabajar sin worktree.
- **`git stash` entre worktrees:** el working tree es de cada uno, pero `refs/stash` es global al repo — guardá y restaurá siempre en el mismo worktree.
- Los avisos se apagan con `git config gitflow-es.worktrees off`; la comprobación de `.gitignore` sigue activa.

### Trabajo en paralelo

Varias tareas independientes = varios worktrees desde `develop`, todos a la vez. El skill `worktrees` reparte el lote, actualiza la base una sola vez y cierra las ramas **de a una** (los merges nunca van en paralelo).

## Registro de tiempos

Cada rama lleva su propio registro: cuánto duró, en qué se fue el tiempo y qué se hizo. Lo alimentan los hooks, sin que haya que iniciar ni parar nada a mano.

```text
## ⏱ Registro de tiempos — `feature/login-con-google`

**Descripción:** migrar el login a OAuth
**Inicio:** 2026-09-15 09:04 · **Fin:** 2026-09-15 13:38 · **Total (reloj):** 4h 34m

| Rubro | Tiempo | % |
|---|---|---|
| Trabajo | 2h 12m | 48% |
| Trabajo fuera de sesión | 22m | 8% |
| Pruebas | 38m | 14% |
| Espera de aprobación | 14m | 5% |
| Espera del usuario | 51m | 19% |
| Inactividad | 31m | 11% |

**Efectivo (trabajo + pruebas):** 2h 50m · **Espera total:** 1h 36m
**Tiempos muertos:** 1h 22m confirmados (sin evidencia de actividad) · 22m
reclasificados como trabajo fuera de sesión (evidencia: 4 archivo(s), 2 commit(s))

### Actividad
| Inicio | Duración | Descripción | Commits |
|---|---|---|---|
| 09:04 | 32m | armar el módulo de log y las rutas | feat(tiempos): agregar timelog |
| 09:52 | 18m | tests del agregador | test(tiempos): cubrir aditividad |
```

### Qué mide

Los seis rubros **parten** el reloj: siempre suman el total.

| Rubro | De dónde sale |
| --- | --- |
| Trabajo | Ventanas `prompt → stop`, sin el tiempo de pruebas |
| Trabajo fuera de sesión | Huecos con evidencia real de actividad |
| Pruebas | Comandos de test, pareados por `tool_use_id` (cierran también si el test falla) |
| Espera de aprobación | Desde que se pide un permiso hasta que se responde: lo decide la persona, no Claude |
| Espera del usuario | Desde que Claude termina hasta el siguiente mensaje, hasta el umbral |
| Inactividad | Lo que pasa del umbral (15 min por default) |

### Tiempos muertos validados, no asumidos

Un hueco no se declara tiempo muerto sin contrastarlo: se cruzan los `mtime` de los archivos que git reporta modificados (respeta `.gitignore`, así que `node_modules` y los artefactos quedan fuera) y los timestamps de los commits. Si hay actividad dentro del hueco, esa parte pasa a **trabajo fuera de sesión** — es lo que evita contar como inactividad el rato que estuviste editando en tu editor.

Si 20 o más archivos comparten `mtime` en una ventana de 2 segundos, es un `checkout` o un build reescribiendo el árbol y se descarta: es el falso positivo más probable del método.

Los timestamps de los commits se **congelan** en el log al cerrar la rama, antes del merge: después, `git log <base>..<rama>` queda vacío y una rama cerrada no podría justificar sus huecos.

### Descripción del trabajo

Sale de fuentes mecánicas, nunca inventada: la descripción que diste en `/git start`, la primera línea de cada prompt (truncada a 160 caracteres) y el asunto de cada commit. Se corrige con `/tiempos describir "<texto>"`.

### Dónde vive

El registro es **local**: `<git-common-dir>/gitflow-es/tiempos/<rama>.jsonl`, o sea dentro de `.git/`. No aparece en `git status`, no se commitea y sobrevive a que se remueva el worktree.

### Privacidad

Con `gitflow-es.timeNotes=on` (default) se guarda la primera línea de cada prompt y el asunto de cada commit, en disco local. `commits` deja solo los asuntos de commit y `off` solo duraciones. Todo el registro se apaga con `git config gitflow-es.timeTracking off`.

## Skills incluidos

| Skill | Qué hace | Cuándo se activa (triggers) |
| --- | --- | --- |
| `git` | Ciclo de vida de ramas y commits GitFlow (start/finish/release/hotfix/status) + operaciones básicas. | Menciones de ramas, PRs, merges, releases, hotfixes, push, pull, stash, tags… aunque no se diga "gitflow". |
| `commit` | Genera y aplica un commit Conventional analizando el diff staged. | "haz commit", "guarda los cambios", "registra esto", o cuando `git` delega el mensaje. |
| `branch-name-suggester` | Propone 2-3 nombres de rama en kebab-case con prefijo GitFlow. | Al ir a crear una rama cuando el nombre no está definido, o desde `/git start`. |
| `worktrees` | Gestiona worktrees creados desde `develop` y reparte tareas independientes en paralelo. | Menciones de worktrees, "varias tareas a la vez", paralelizar, o un trabajo descomponible en partes independientes. |
| `tiempos` | Reporta cuánto tardó cada rama y en qué se fue el tiempo. | Preguntas de cuánto tardó algo, reportes de tiempos, tiempos muertos; y desde `/git start` y `/git finish`. |

Subagentes (se invocan automáticamente desde los skills, no por el usuario): **`feature-doc-writer`** (en `/git finish`), **`commit-message-writer`** (por `/commit`), **`release-notes-writer`** (en `/git release`).

## Estructura del repo

```text
Mithor86-2-claude-plugins/
├── .claude-plugin/
│   └── marketplace.json                ← catálogo del marketplace
├── plugins/
│   └── gitflow-es/                     ← el plugin en sí
│       ├── .claude-plugin/plugin.json  ← manifiesto (nombre, versión, metadata)
│       ├── rules/                      ← fuente única de verdad de skills y subagentes
│       │   ├── git-flow.md             ← política de ramas, nomenclatura, Conventional Commits
│       │   └── feature-docs.md         ← formato del doc que se genera al cerrar una rama
│       ├── skills/
│       │   ├── git/SKILL.md            ← operaciones git y ciclo de vida de ramas
│       │   ├── commit/SKILL.md         ← Conventional Commits
│       │   ├── branch-name-suggester/SKILL.md
│       │   ├── worktrees/SKILL.md      ← worktrees y reparto en paralelo
│       │   └── tiempos/SKILL.md        ← consulta del registro de tiempos
│       ├── agents/
│       │   ├── feature-doc-writer.md   ← doc de la rama (en /git finish)
│       │   ├── commit-message-writer.md
│       │   └── release-notes-writer.md ← CHANGELOG (en /git release)
│       ├── hooks/
│       │   ├── hooks.json              ← registra los hooks en Claude Code
│       │   ├── i18n.py                 ← mensajes ES/EN (módulo compartido)
│       │   ├── gitwt.py                ← worktrees, config cacheada y rutas de git
│       │   ├── safety-check.py         ← PreToolUse: bloquea git peligroso
│       │   ├── post-gitflow-init.py    ← PostToolUse: pide el idioma tras git flow init
│       │   ├── session-context.py      ← SessionStart: estado GitFlow
│       │   ├── timelog.py              ← modelo del registro de tiempos
│       │   ├── time-tracker.py         ← hook multi-evento que lo alimenta
│       │   └── time-report.py          ← CLI del reporte (markdown o JSON)
│       └── tests/                      ← suite pytest de hooks y módulos
├── docs/
│   ├── planes/                         ← planes de implementación por requerimiento
│   └── commits/                        ← doc opcional de cada rama
├── CHANGELOG.md
├── ROADMAP.md                          ← catálogo de features candidatas
├── SECURITY.md                         ← política de seguridad
├── LICENSE
└── README.md
```

## Solución de problemas

- **Tras instalar veo `0 hooks` (o los hooks no corren).** Verifica que `python3` está en el `PATH` y corre `/doctor` para ver el error. Luego `/reload-plugins`.
- **Windows: los hooks no corren / `python3` no se reconoce.** Los hooks invocan `python3`, pero el instalador de python.org crea `python` y `py`, no `python3`. Instala Python desde **Microsoft Store** (crea el alias `python3`) o añade un alias `python3` en el `PATH`. Usa **Git Bash** como shell.
- **`git flow: command not found`.** No tienes git-flow-avh instalado. Instálalo (ver [Requisitos](#requisitos-previos)) o usa ramas `fix/`, `refactor/` o `chore/`, que funcionan con `git` estándar.
- **Los textos no salen en inglés.** Configura `GITFLOW_LANG=en` o `git config gitflow-es.language en`. Cualquier valor distinto de `es`/`en` cae a español.
- **El hook bloquea mi commit en `main`.** Es intencional: el flujo exige trabajar en ramas. Crea una rama con `/git start`. (Excepción: el primer commit de un repo vacío sí se permite.)
- **Un subagente avisa que no hay nada que generar.** Asegúrate de estar en la rama correcta y de que hay commits en el rango (p. ej. `release-notes-writer` necesita commits desde el último tag).
- **No quiero que me pida el idioma cada vez.** Configúralo una vez con `git config gitflow-es.language <es|en>` (o `--global`).

## Contribución y licencia

- **Reportar bugs / proponer cambios:** abre un issue o un Pull Request. Sigue Conventional Commits (el propio plugin te ayuda a redactarlos).
- **Seguridad:** las vulnerabilidades van por el canal privado de GitHub — ver [SECURITY.md](./SECURITY.md).
- **Tests:** los hooks tienen cobertura con `pytest`. Córrelos con `python3 -m pytest plugins/gitflow-es/tests -q` (ver [tests/README.md](./plugins/gitflow-es/tests/README.md)).
- **Licencia:** MIT — ver [LICENSE](./LICENSE).
