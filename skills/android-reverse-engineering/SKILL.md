# Android Reverse Engineering — skill

Workflow para desarmar una app de Android con `atlas`, sin descompilador
en el primer pase. Solo para análisis autorizado: apps propias, con permiso
explícito, CTF o defensa. Nunca se analizan apps ajenas sin permiso, y nunca
se extraen credenciales, tokens ni claves de un APK para compartirlos.

## Cuándo usarla

- "Desarma esta APK" / "¿Qué hace esta app?" / "¿Qué permisos pide?"
- Antes de limpiar una TV Android: saber qué apps sobran y cuáles no.
- Para documentar qué APIs usa una app propia sin tener su código fuente.

## Workflow

### Phase 0 — Fingerprint primero

Antes de gastar tiempo en un análisis profundo, la huella:

```bash
atlas apk fingerprint app.apk
```

Devuelve JSON con:

- `flutter` / `react_native` — framework detectado por librerías y assets
  (`libflutter.so`, `flutter_assets`, `index.android.bundle`).
- `kotlin` — presencia de módulos Kotlin o cadenas `kotlin/`.
- `obfuscated` + `obfuscation_markers` — descriptores de clase de una sola
  letra (estilo R8/ProGuard, p. ej. `La/a/a;`). Si está ofuscado, los nombres
  de clase no son fiables y hay que trabajar con patrones, no con nombres.

### Phase 1 — Manifiesto: permisos y componentes

```bash
atlas apk apis app.apk
```

Lee `AndroidManifest.xml` con el parser binario AXML propio (stdlib):

- `package` del manifiesto.
- `permissions`: cada `uses-permission` con su `android:name`.
- `components`: `activity`, `service`, `receiver`, `provider`,
  `activity-alias`, con su `android:name` y `android:exported`.

Respaldos, en orden: manifiesto en XML de texto → `aapt dump xmltree`
(si `aapt` está instalado). Si no hay manifiesto, el análisis sigue y lo
reporta como vacío, sin romperse.

La salida es JSON en stdout y un informe Markdown
(`<apk>.atlas-report.md` en el directorio actual).

### Phase 2 — URLs y endpoints

Del mismo comando: regex sobre las cadenas imprimibles de `classes*.dex`:

- URLs `http(s)://...` completas.
- Endpoints tipo `/api/login`, `/v2/perfil` (rutas con más de un segmento).

Es un pase básico, sin descompilador: sirve para mapear a qué servidores
habla la app y qué rutas expone.

### Phase 3 — Escalar (fuera de `atlas`)

Si la huella dice que hace falta ver código:

- `jadx` (CLI, externo, no incluido): descompila DEX a Java.
- `apktool` (externo): decodifica recursos del APK.
- Ghidra (externo): análisis de librerías nativas `.so`.

`atlas` reporta en `tools` si `aapt` o `jadx` están instalados.

## Reglas

1. Fingerprint antes que análisis profundo.
2. Nunca inventar endpoints ni permisos: solo lo que el APK contiene.
3. Nunca pegar en el chat secretos encontrados en un APK.
4. Un componente `exported=true` es superficie de ataque: anótalo en el
   informe, no lo explotes sin permiso.
5. Si el APK está ofuscado, decirlo explícitamente en el reporte.

## Inspiración

El workflow (fingerprint → manifiesto → APIs → escalar) adapta los conceptos
de `SimoneAvogadro/android-reverse-engineering-skill` (Apache 2.0). Todo el
código de `atlas` es original; nada fue copiado de ese repositorio.
