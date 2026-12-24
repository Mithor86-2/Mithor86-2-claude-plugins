#!/usr/bin/env python3
"""
gitflow-es safety hook (PreToolUse).

Intercepta y bloquea operaciones peligrosas antes de que se ejecuten. Cubre
dos familias de herramientas:

  (1) Bash — comandos git destructivos o prohibidos por la política del equipo.
  (2) Write / Edit / MultiEdit / NotebookEdit — modificaciones a archivos del
      repo mientras se está parado en `main` / `master` (regla: nunca modificar
      archivos sobre la rama de producción).

Si detecta una violación, sale con código 2 y escribe el motivo en stderr;
Claude Code bloquea la ejecución y reenvía el mensaje al modelo para que
informe al usuario y reconsidere.

Reglas aplicadas:
  Para Bash:
    1. git push con --force/--force-with-lease/-f sobre main/master/develop
    2. git commit estando en main/master
    3. git commit --no-verify (cualquier rama)
    4. git commit --author=... (regla del equipo)
    5. git reset --hard
    6. git clean -f / -fd / -xf (cualquier combinación con -f)
    7. git rebase estando parado en main/master/develop
    8. git branch -d/-D/--delete de main/master/develop
    9. git push --delete / push origin :rama que borre main/master/develop
   10. git add/commit que incluya archivos .env o de credenciales
   11. git flow <feature|hotfix|release|support|bugfix> <sub> en un repo
       que no tiene git-flow inicializado (falta `git flow init`)
   12. git flow <tipo> finish ejecutado *dentro* del worktree de la rama:
       git-flow no puede hacer checkout de develop ahí, no mergea nada, no
       borra la rama y aun así reporta éxito con código 0

Además emite **avisos** no bloqueantes (additionalContext) cuando la política
de worktrees no se está siguiendo: crear una rama sin worktree, crear un
worktree desde una base que no es develop, hacer finish con el worktree de la
rama todavía vivo, o editar archivos en el worktree de control. Los avisos
informan; no detienen nada (`gitflow-es.worktrees off` los apaga).

Antes de un `git worktree add` dentro del repo, verifica que la carpeta esté
ignorada; si no lo está, la agrega al `.gitignore` y bloquea solo si no puede.

  Para Write/Edit/MultiEdit/NotebookEdit:
   12. Cualquier edición de archivo cuando la rama del repo que contiene el
       archivo es main o master (develop se permite — la excepción de commit
       directo en develop la maneja el skill `git` cuando el usuario lo
       solicita explícitamente).

Diseño:
  - Puro stdlib, compatible con Python 3.7+.
  - Si algo falla internamente, permite la acción (fail-open) para no
    convertir el hook en un bloqueador accidental de todo.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Optional

# Módulo i18n compartido (mismo directorio → resuelto vía sys.path[0]). Import
# defensivo: si fallara, _t devuelve un fallback mínimo y el hook sigue
# bloqueando (fail-safe en seguridad, aunque pierda el texto traducido).
try:
    import i18n as _i18n
except Exception:  # pragma: no cover - ruta de degradación
    _i18n = None

# Helpers de worktrees/config compartidos. Si faltaran, las guardas de worktree
# se desactivan solas y el resto del hook sigue funcionando igual.
try:
    import gitwt as _gitwt
except Exception:  # pragma: no cover - ruta de degradación
    _gitwt = None

EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
PROTECTED_BRANCHES = {"main", "master"}
# Ramas cuyo historial nunca debe reescribirse ni eliminarse (incluye develop,
# que sí acepta commits pero no rebase/borrado).
PROTECTED_ALL = {"main", "master", "develop"}

# Idioma resuelto una vez por proceso en main(); block() lo lee.
_LANG = "es"


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #


def _t(key: str, **kwargs) -> str:
    """Traduce `key` al idioma activo. Cadena vacía si i18n no está disponible."""
    if _i18n is not None:
        return _i18n.t(key, _LANG, **kwargs)
    return ""


def block(reason: str, hint: str = "") -> None:
    """Bloquea la acción y sale. Código 2 = deny para Claude Code."""
    msg = reason or "Operación bloqueada por la política del equipo."
    print(f"[gitflow-es safety] {msg}", file=sys.stderr)
    default_hint = _t("block_default_hint") or (
        "Si realmente necesitas ejecutar esto, pídele al usuario que "
        "lo haga directamente en su terminal."
    )
    print(hint or default_hint, file=sys.stderr)
    sys.exit(2)


# Avisos acumulados durante los checks; se emiten al permitir la acción.
_ADVICES: list = []


def advise(message: str) -> None:
    """Registra un aviso no bloqueante (se emite en `allow`)."""
    if message and message not in _ADVICES:
        _ADVICES.append(message)


def allow() -> None:
    """
    Permite la acción. Si hay avisos acumulados, los entrega como
    `additionalContext` para que Claude los vea sin que nada se bloquee.
    """
    if _ADVICES:
        payload = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": "\n\n".join(_ADVICES),
            }
        }
        print(json.dumps(payload, ensure_ascii=False))
    sys.exit(0)


def worktree_policy_enabled(cwd: Optional[str] = None) -> bool:
    """La política de worktrees se puede apagar con `gitflow-es.worktrees off`."""
    if _gitwt is None:
        return False
    try:
        return _gitwt.flag_enabled("worktrees", default=True, cwd=cwd)
    except Exception:
        return False


def split_commands(command: str) -> list:
    """
    Parte una línea compuesta en los comandos que la forman (`&&`, `||`, `;`,
    `|`, saltos de línea).

    Cada check se evalúa sobre un solo comando y no sobre todo el string: sin
    esto, un `git merge --no-ff x` y un `git push origin develop` en la misma
    línea se leían como un force-push a develop.
    """
    parts = re.split(r"(?:&&|\|\||;|\||\n)", command)
    return [part.strip() for part in parts if part.strip()]


def current_branch(cwd: Optional[str] = None) -> Optional[str]:
    """Devuelve la rama actual, o None si no estamos en un repo git."""
    cmd = ["git", "branch", "--show-current"]
    if cwd:
        cmd = ["git", "-C", cwd, "branch", "--show-current"]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        )
        if result.returncode != 0:
            return None
        branch = result.stdout.strip()
        return branch or None
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def gitflow_initialized(cwd: Optional[str] = None) -> bool:
    """
    Devuelve True si el repo tiene git-flow inicializado.
    Detectado por la presencia de `gitflow.branch.develop` en la config de git,
    que es la key que escribe `git flow init`.
    """
    cmd = ["git", "config", "--get", "gitflow.branch.develop"]
    if cwd:
        cmd = ["git", "-C", cwd, "config", "--get", "gitflow.branch.develop"]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        )
        return result.returncode == 0 and bool(result.stdout.strip())
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def repo_has_commits(cwd: Optional[str] = None) -> bool:
    """
    Devuelve True si el repo tiene al menos un commit en HEAD.
    Devuelve False si HEAD está vacío (repo recién inicializado) o si algo
    falla. Se usa para permitir el commit inicial en `main` / `master`.
    """
    cmd = ["git", "rev-parse", "--verify", "--quiet", "HEAD"]
    if cwd:
        cmd = ["git", "-C", cwd, "rev-parse", "--verify", "--quiet", "HEAD"]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def branch_of_file(file_path: str) -> Optional[str]:
    """
    Devuelve la rama del repo git que contiene `file_path`, o None si el
    archivo no está en un repo git. Resuelve paths relativos a absolutos.
    """
    if not file_path:
        return None
    try:
        path = Path(file_path).expanduser().resolve()
    except (OSError, RuntimeError):
        return None

    directory = str(path if path.is_dir() else path.parent)
    return current_branch(cwd=directory)


# --------------------------------------------------------------------------- #
# Bash checks
# --------------------------------------------------------------------------- #


def check_force_push(command: str, branch: Optional[str]) -> None:
    """Bloquea force-push sobre main/develop."""
    if not re.search(r"\bgit\s+push\b", command):
        return

    # Detecta force tanto en flag largo (`--force`, `--force-with-lease`) como en
    # cualquier cluster de flags cortos que contenga `f` en cualquier posición
    # (`-f`, `-fv`, `-vf`, `-fu`). El negative lookbehind `(?<!-)` evita matchear
    # el segundo guion de un flag largo no relacionado (p. ej. `--follow-tags`).
    # El lookbehind excluye `-` y cualquier carácter de palabra, para que el `-ff`
    # interno de `--no-ff` (o el `-f` de `--follow-tags`) no cuente como force:
    # solo matchea un cluster de flags cortos que arranque token.
    has_force = re.search(
        r"(?:(?<![-\w])--force(?:-with-lease)?\b|(?<![-\w])-[a-zA-Z]*f[a-zA-Z]*\b)",
        command,
    )
    if not has_force:
        return

    target_match = re.search(
        r"\bgit\s+push\b.*?\s(origin|upstream)?\s*(main|master|develop)\b",
        command,
    )
    target = target_match.group(2) if target_match else branch

    if target in {"main", "master", "develop"}:
        block(_t("force_push", target=target))


def check_commit_on_main(command: str, branch: Optional[str]) -> None:
    """
    Bloquea git commit cuando la rama actual es main/master.

    Excepción: si el repo aún no tiene commits (primer commit), se permite
    para poder hacer el `chore: initial commit` antes de arrancar git-flow.
    """
    if not re.search(r"\bgit\s+commit\b", command):
        return
    if branch not in PROTECTED_BRANCHES:
        return
    # Excepción: repo sin commits todavía — permitir el primer commit
    if not repo_has_commits():
        return
    block(_t("commit_on_main", branch=branch))


def check_no_verify(command: str, _branch: Optional[str]) -> None:
    """Bloquea --no-verify en commits."""
    if re.search(r"\bgit\s+commit\b.*--no-verify\b", command):
        block(_t("no_verify"))


def check_explicit_author(command: str, _branch: Optional[str]) -> None:
    """Bloquea --author=... (el autor debe ser el usuario configurado)."""
    if re.search(r"\bgit\s+commit\b.*--author\b", command):
        block(_t("explicit_author"))


def check_reset_hard(command: str, _branch: Optional[str]) -> None:
    """Bloquea git reset --hard."""
    if re.search(r"\bgit\s+reset\b.*--hard\b", command):
        block(_t("reset_hard"))


def check_clean_force(command: str, _branch: Optional[str]) -> None:
    """Bloquea git clean con -f."""
    if re.search(r"\bgit\s+clean\b(?:.*\s)?-[a-zA-Z]*f[a-zA-Z]*\b", command):
        block(_t("clean_force"))


def check_rebase_protected(command: str, branch: Optional[str]) -> None:
    """Bloquea `git rebase` estando parado en main/master/develop."""
    if not re.search(r"\bgit\s+rebase\b", command):
        return
    # Permitir la gestión de un rebase ya en curso (no reescribe nada nuevo).
    if re.search(
        r"\bgit\s+rebase\s+--(?:continue|abort|skip|quit|edit-todo|show-current-patch)\b",
        command,
    ):
        return
    if branch in PROTECTED_ALL:
        block(_t("rebase_protected", branch=branch))


def check_branch_delete_protected(command: str, _branch: Optional[str]) -> None:
    """Bloquea `git branch -d/-D/--delete` sobre una rama protegida."""
    m = re.search(r"\bgit\s+branch\b(.*)", command)
    if not m:
        return
    rest = m.group(1)
    has_delete = re.search(r"(?:^|\s)(?:-[a-zA-Z]*[dD]\b|--delete\b)", rest)
    if not has_delete:
        return
    for prot in PROTECTED_ALL:
        if re.search(rf"(?:^|\s|/){re.escape(prot)}(?:\s|$)", rest):
            block(_t("branch_delete_protected", branch=prot))


def check_push_delete_protected(command: str, _branch: Optional[str]) -> None:
    """
    Bloquea el borrado remoto de ramas protegidas, en sus dos formas:
      - `git push origin --delete main` / `git push origin -d main`
      - `git push origin :main` (refspec de borrado, con o sin refs/heads/)
    """
    if not re.search(r"\bgit\s+push\b", command):
        return

    has_delete = re.search(r"(?:^|\s)(?:--delete\b|-d\b)", command)
    for prot in PROTECTED_ALL:
        if has_delete and re.search(rf"(?:^|\s|/){re.escape(prot)}(?:\s|$)", command):
            block(_t("push_delete_protected", branch=prot))
        if re.search(rf"(?:^|\s)\+?:(?:refs/heads/)?{re.escape(prot)}(?:\s|$)", command):
            block(_t("push_delete_protected", branch=prot))


def check_sensitive_files(command: str, _branch: Optional[str]) -> None:
    """Bloquea git add / commit con archivos sensibles en el nombre."""
    if not re.search(r"\bgit\s+(?:add|commit)\b", command):
        return

    if re.search(r"(?<![\w.])\.env(?!\.(?:example|sample|template|dist))\b", command):
        block(_t("sensitive_env"))

    suspicious = [
        r"\bid_rsa\b",
        r"\bid_ed25519\b",
        r"\bcredentials?\.(?:json|yaml|yml|env|txt)\b",
        r"\bsecrets?\.(?:json|yaml|yml|env|txt)\b",
        r"\bservice[-_]account\.json\b",
        r"\.pem\b",
        r"\.p12\b",
    ]
    for pattern in suspicious:
        if re.search(pattern, command, re.IGNORECASE):
            block(_t("sensitive_file", pattern=pattern))


def check_gitflow_not_initialized(command: str, _branch: Optional[str]) -> None:
    """
    Bloquea `git flow <feature|hotfix|release|support> <sub>` si el repo no
    tiene git-flow inicializado. Evita que Claude ejecute comandos que darían
    error confuso tipo "Not a gitflow-enabled repo yet".

    No bloquea `git flow init` (evidentemente, eso es lo que arregla esto).
    No bloquea `git flow version`, `git flow help`, etc.
    """
    m = re.search(r"\bgit\s+flow\s+(\w+)", command)
    if not m:
        return
    subcommand = m.group(1)

    # Subcomandos que requieren repo inicializado
    requires_init = {"feature", "hotfix", "release", "support", "bugfix"}
    if subcommand not in requires_init:
        return

    if gitflow_initialized():
        return

    block(
        _t("gitflow_not_init_reason", subcommand=subcommand),
        hint=_t("gitflow_not_init_hint"),
    )


FLOW_FINISH_RE = re.compile(
    r"\bgit\s+flow\s+(feature|hotfix|release|support|bugfix)\s+finish\b(?:\s+(?P<name>[^\s;&|]+))?"
)
BRANCH_CREATE_RE = re.compile(
    r"\bgit\s+(?:checkout\s+-b|switch\s+-c)\b"
    r"|\bgit\s+flow\s+(?:feature|release|hotfix|bugfix|support)\s+start\b"
)
WORKTREE_ADD_RE = re.compile(r"\bgit\s+worktree\s+add\b(?P<args>[^;&|]*)")


def check_finish_in_linked_worktree(command: str, _branch: Optional[str]) -> None:
    """
    Bloquea `git flow <tipo> finish` cuando se ejecuta dentro del worktree de la
    propia rama.

    git-flow intenta `git checkout develop`, que falla porque esa rama está
    ocupada por el worktree de control; pese a ello **no aborta**: no mergea, no
    borra la rama, imprime "Summary of actions" y sale con código 0. Es el peor
    modo de fallo posible (creer que cerraste sin haber cerrado), así que este
    caso sí se bloquea aunque el resto de la política de worktrees solo avise.
    """
    match = FLOW_FINISH_RE.search(command)
    if not match or _gitwt is None:
        return
    if not _gitwt.is_linked_worktree():
        return

    subcommand = match.group(1)
    develop = _gitwt.develop_branch()
    block(
        _t("finish_in_linked_worktree", subcommand=subcommand, develop=develop),
        hint=_t("finish_in_linked_worktree_hint", subcommand=subcommand, develop=develop),
    )


def check_finish_with_live_worktree(command: str, branch: Optional[str]) -> None:
    """
    Avisa cuando se hace finish desde el worktree de control pero la rama a
    cerrar todavía tiene su worktree vivo: git-flow mergea, falla al borrar la
    rama y reporta éxito igual.
    """
    match = FLOW_FINISH_RE.search(command)
    if not match or _gitwt is None or not worktree_policy_enabled():
        return

    name = match.group("name")
    if name:
        target = "{0}{1}".format(_gitwt.gitflow_prefix(match.group(1)), name)
    else:
        target = branch or ""

    path = _gitwt.worktree_for_branch(target)
    if path and _gitwt.is_linked_worktree(path):
        advise(_t("wt_advice_finish_worktree_alive", branch=target, path=path))


def check_branch_creation_without_worktree(command: str, _branch: Optional[str]) -> None:
    """
    Avisa cuando se crea una rama sin worktree (`git checkout -b`, `git switch -c`
    o `git flow <tipo> start`). La política del equipo es una rama, un worktree,
    creado desde `develop`.
    """
    if not BRANCH_CREATE_RE.search(command) or not worktree_policy_enabled():
        return
    if WORKTREE_ADD_RE.search(command):
        return  # El mismo comando ya crea el worktree.
    advise(_t("wt_advice_no_worktree"))


def _parse_worktree_add(args: str):
    """
    Devuelve (rama_nueva, base) de un `git worktree add`. Ambos pueden ser None.
    Parseo deliberadamente simple: esto alimenta un aviso, no una decisión de
    seguridad.
    """
    tokens = args.split()
    new_branch = None
    positionals = []
    skip_next = False
    for index, token in enumerate(tokens):
        if skip_next:
            skip_next = False
            continue
        if token in ("-b", "-B", "--track", "--reason", "--orphan"):
            if token in ("-b", "-B") and index + 1 < len(tokens):
                new_branch = tokens[index + 1]
            skip_next = True
            continue
        if token.startswith("-"):
            continue
        positionals.append(token)
    base = positionals[1] if len(positionals) > 1 else None
    return new_branch, base


def _worktree_add_target(args: str) -> Optional[Path]:
    """Ruta destino de un `git worktree add`, o None si no se puede resolver."""
    try:
        tokens = shlex.split(args)
    except ValueError:
        return None
    skip_next = False
    for token in tokens:
        if skip_next:
            skip_next = False
        elif token in ("-b", "-B", "--reason"):
            skip_next = True
        elif not token.startswith("-"):
            if "$" in token or "`" in token:
                return None  # Variables de shell: no se pueden expandir aquí.
            return Path(token).expanduser().resolve()
    return None


def _is_ignored(repo: Path, relative: str) -> Optional[bool]:
    """True/False según `git check-ignore`; None si git no pudo responder."""
    result = subprocess.run(
        ["git", "-C", str(repo), "check-ignore", "-q", relative + "/_probe"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=3,
    )
    return {0: True, 1: False}.get(result.returncode)


def check_worktree_ignored(command: str, _branch: Optional[str]) -> None:
    """
    Antes de un `git worktree add` dentro del repo, confirma que la carpeta está
    ignorada y, si no, la agrega al `.gitignore` del worktree de control. Si no
    logra dejarla ignorada, bloquea la creación.

    No depende de `gitflow-es.worktrees`: un worktree sin ignorar ensucia el
    repo con cualquier política.
    """
    match = WORKTREE_ADD_RE.search(command)
    if not match or _gitwt is None:
        return
    control = _gitwt.control_worktree()
    if not control:
        return
    control = Path(control).resolve()

    configured = _gitwt.config_get("worktreeRoot")
    root = Path(configured or ".claude/worktrees").expanduser()
    root = (root if root.is_absolute() else control / root).resolve()

    target = _worktree_add_target(match.group("args"))
    folder = root if target is None or root in target.parents else target
    if control not in folder.parents:
        return  # Fuera del repo: no hay nada que ignorar.

    relative = folder.relative_to(control).as_posix()
    if _is_ignored(control, relative) is not False:
        return

    gitignore = control / ".gitignore"
    try:
        content = gitignore.read_bytes() if gitignore.exists() else b""
        separator = b"\n" if content and not content.endswith(b"\n") else b""
        with gitignore.open("ab") as handle:
            handle.write(separator + (relative + "/\n").encode("utf-8"))
    except OSError:
        pass  # La verificación de abajo decide.

    if _is_ignored(control, relative) is not True:
        block(
            _t("wt_ignore_failed", path=relative),
            hint=_t("wt_ignore_failed_hint", path=relative),
        )
    advise(_t("wt_ignore_added", path=relative))


def check_worktree_base(command: str, _branch: Optional[str]) -> None:
    """
    Avisa cuando un worktree se crea desde una base que no es `develop`. La
    excepción estructural es `hotfix/`, que por GitFlow parte de producción.
    """
    match = WORKTREE_ADD_RE.search(command)
    if not match or _gitwt is None or not worktree_policy_enabled():
        return

    new_branch, base = _parse_worktree_add(match.group("args"))
    if not base:
        return

    develop = _gitwt.develop_branch()
    production = _gitwt.production_branch()
    short_base = base.split("/")[-1]

    if short_base == develop:
        return
    if new_branch and new_branch.startswith("hotfix/") and short_base in (production, "master"):
        return

    advise(_t("wt_advice_base_not_develop", base=base))


BASH_CHECKS = [
    check_force_push,
    check_commit_on_main,
    check_no_verify,
    check_explicit_author,
    check_reset_hard,
    check_clean_force,
    check_rebase_protected,
    check_branch_delete_protected,
    check_push_delete_protected,
    check_sensitive_files,
    check_gitflow_not_initialized,
    check_finish_in_linked_worktree,
    check_finish_with_live_worktree,
    check_branch_creation_without_worktree,
    check_worktree_base,
    check_worktree_ignored,
]


# --------------------------------------------------------------------------- #
# Edit checks (Write / Edit / MultiEdit / NotebookEdit)
# --------------------------------------------------------------------------- #


def extract_edit_target(tool_name: str, tool_input: dict) -> Optional[str]:
    """Extrae la ruta del archivo que se va a modificar, según la tool."""
    if tool_name == "NotebookEdit":
        return tool_input.get("notebook_path") or tool_input.get("file_path")
    # Write, Edit, MultiEdit
    return tool_input.get("file_path")


def check_edit_on_main(file_path: str) -> None:
    """
    Bloquea ediciones cuando la rama del repo que contiene el archivo es
    main/master. Permite develop (el skill `git` maneja la excepción de
    commit directo en develop cuando el usuario lo pide explícitamente).
    Permite archivos fuera de cualquier repo git.

    Excepción: si el repo aún no tiene commits (primer setup), se permite
    editar para poder preparar el `chore: initial commit`.
    """
    branch = branch_of_file(file_path)
    if branch is None:
        return  # No es un repo git

    if branch not in PROTECTED_BRANCHES:
        return

    # Excepción: repo sin commits — permitir ediciones del primer setup
    # Resolvemos cwd relativo al archivo para consultar ese repo específico.
    try:
        resolved = Path(file_path).expanduser().resolve()
        cwd = str(resolved if resolved.is_dir() else resolved.parent)
    except (OSError, RuntimeError):
        cwd = None
    if not repo_has_commits(cwd=cwd):
        return

    block(
        _t("edit_on_main_reason", branch=branch, file_path=file_path),
        hint=_t("edit_on_main_hint"),
    )


def check_edit_on_control_worktree(file_path: str) -> None:
    """
    Avisa (no bloquea) cuando se editan archivos en el worktree de control
    estando en `develop`. La excepción de "commit directo en develop" sigue
    siendo válida, por eso es aviso y no bloqueo; se limita a uno por hora para
    no repetirlo en cada edición.
    """
    if _gitwt is None or not worktree_policy_enabled():
        return

    branch = branch_of_file(file_path)
    if branch is None or branch != _gitwt.develop_branch():
        return

    try:
        resolved = Path(file_path).expanduser().resolve()
        cwd = str(resolved if resolved.is_dir() else resolved.parent)
    except (OSError, RuntimeError):
        cwd = None

    if _gitwt.is_linked_worktree(cwd):
        return
    if not _gitwt.throttle("edit-on-control", 3600, cwd=cwd):
        return

    advise(_t("wt_advice_edit_on_control", branch=branch))


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #


def main() -> None:
    global _LANG
    if _i18n is not None:
        try:
            _LANG = _i18n.detect_lang()
        except Exception:
            _LANG = "es"

    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        allow()

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {}) or {}

    # Ruta 1: Bash
    if tool_name == "Bash":
        command = tool_input.get("command", "") or ""
        if not command.strip():
            allow()
        branch = current_branch()
        for segment in split_commands(command):
            for check in BASH_CHECKS:
                try:
                    check(segment, branch)
                except SystemExit:
                    raise
                except Exception:
                    continue
        allow()

    # Ruta 2: modificación de archivos
    if tool_name in EDIT_TOOLS:
        file_path = extract_edit_target(tool_name, tool_input)
        if not file_path:
            allow()
        for edit_check in (check_edit_on_main, check_edit_on_control_worktree):
            try:
                edit_check(file_path)
            except SystemExit:
                raise
            except Exception:
                continue
        allow()

    # Cualquier otra tool — no aplica
    allow()


if __name__ == "__main__":
    main()
