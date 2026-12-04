# Atlas Memory — skill

Memoria en grafo para que el agente entienda un proyecto sin leerlo todo
y ahorre tokens. El grafo guarda conceptos y decisiones, no código.

## El loop: understand → work → update

1. **Understand** — al empezar una sesión o una tarea, consultar el grafo
   ANTES de leer archivos:
   ```bash
   atlas concept list
   atlas concept search <tema>
   ```
   Si el concepto existe y responde la pregunta, no se leen los archivos.
2. **Work** — hacer la tarea con el mínimo contexto necesario: leer solo los
   archivos que se van a tocar.
3. **Update** — al terminar, registrar lo construido:
   ```bash
   atlas concept add --name <Nombre> --kind <tipo> --summary "<una línea>"
   atlas concept link --from <A> --to <B> --type <relación>
   ```

## Mapa mental

```bash
atlas map export --out atlas-map.md
```

Exporta el grafo como lista anidada de enlaces `[[Concepto]]`, compatible
con Obsidian (los plugins de mapa mental la renderizan como mapa). Sirve para
navegar el proyecto sin abrir cada archivo: se lee el mapa, se elige el
concepto, y solo entonces se abre el archivo que corresponde.

## Tipos

Conceptos (`kind`): `feature`, `module`, `pattern`, `decision`, `config`,
`component`.

Relaciones (`type`): `connects_to`, `depends_on`, `implements`, `calls`,
`configured_by`.

## Reglas de ahorro de tokens

1. **Consultar el grafo antes de leer archivos.** Siempre.
2. **Conceptos cortos.** El resumen es una línea; si necesita un párrafo,
   va en el archivo, no en el grafo.
3. **El grafo guarda conceptos y decisiones, no código.** Nunca pegar código
   en un resumen.
4. **Actualizar después de cada tarea.** Un grafo desactualizado miente y
   hace perder más tokens que no tener grafo.
5. **Buscar antes de crear.** `atlas concept search` antes de
   `atlas concept add`: un concepto duplicado con otro nombre es deuda.
6. **Raíces primero.** Al orientarse en un proyecto nuevo, empezar por
   `atlas concept list` y el mapa mental, no por `find` de archivos.
7. **No re-leer lo ya resumido.** Si el concepto dice dónde está la lógica
   y cómo funciona, no se reabre el archivo para "confirmar" sin motivo.

## Base de datos

Por defecto `.atlas/atlas.db` (SQLite) en el directorio del proyecto.
Se crea con `atlas init` o automáticamente al primer uso. No contiene
secretos: nunca guardar tokens, claves ni credenciales como conceptos.

## Inspiración

El loop understand → work → update y el grafo de conceptos adaptan los
conceptos de `0xK3vin/MegaMemory` (MIT) y la idea de mapa mental para
navegación de `artem3010/mind-map-context`. Todo el código de `atlas` es
original; nada fue copiado de esos repositorios.
