# Documentación por Feature

> **EN:** Assistant prose in the generated doc follows the configured language
> (`GITFLOW_LANG` or `git config gitflow-es.language`, default `es`). The template
> headers below (`## Descripción`, etc.) are **fixed-format and must NOT be
> translated** even when the language is `en` — downstream team tooling depends on
> them.

El documento de la rama es **opcional**. En `/git finish`, Claude pregunta si se
quiere y solo lo genera si el usuario acepta, antes del merge. Se guarda en
`docs/commits/`.

```
docs/
└── commits/
    └── <YYYY-MM-DD>-<nombre-de-la-feature>.md
```

---

## Contenido obligatorio

```markdown
# [nombre-feature] — YYYY-MM-DD

## Descripción
Resumen de los cambios realizados.

## Cambios de lógica de negocio
- Lista de cambios en reglas de negocio, flujos o comportamientos.

## Archivos modificados
- `ruta/al/archivo.ts` — descripción del cambio

## Paquetes instalados / actualizados
| Paquete | Versión | Motivo |
|---------|---------|--------|

## Pruebas ejecutadas

### Unitarias
| Archivo de test | Tests | Pasaron | Fallaron |
|----------------|-------|---------|---------|

#### `<nombre-del-archivo>.test.ts`
| # | Descripción del test | Parámetros de entrada | Resultado esperado | ✅/❌ |
|---|---------------------|----------------------|-------------------|------|
| 1 | descripción corta   | `param: valor`       | `retorna X`       | ✅   |

### Pruebas manuales / de integración
| # | Escenario | Pasos / Datos de entrada | Resultado esperado | Resultado obtenido | ✅/❌ |
|---|-----------|--------------------------|-------------------|-------------------|------|

## Resultado
✅ Rama cerrada exitosamente / ⚠️ Pendiente de revisión
```

---

## Cuándo se crea

Solo cuando el usuario responde que sí, en cualquier tipo de rama. Conviene
recomendarlo si hay cambios de lógica de negocio o pruebas manuales; si no, el
`git log` y el CHANGELOG bastan.

El archivo se revisa con el usuario y se commitea en la rama **antes** del finish.
