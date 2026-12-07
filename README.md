# Auditoría y Corrección de un Dashboard Financiero — Examen Unidad III

Proyecto de auditoría y corrección de reglas financieras con `Decimal`, aislamiento multi-empresa, idempotencia transaccional en memoria y control de estado asíncrono en el navegador sobre **FastAPI + Strawberry GraphQL + Vanilla JS**.

---

## Diagnóstico Inicial (TODO EXAMEN 0)

Antes de modificar el código, se ejecutó `pytest` sobre el proyecto base confirmando el estado inicial esperado: **4 pruebas aprobadas, 8 fallidas y 3 omitidas**.

| # | Síntoma reproducido | Hipótesis inicial | Evidencia utilizada |
| :- | :--- | :--- | :--- |
| 1 | Una sesión de Empresa A logra consultar cuentas de Empresa B (`account-b-private`) y cuentas cerradas (`account-a-closed`). | `get_account_for_session` (`app/services.py`) solo comprueba `account is None`, omitiendo validar pertenencia a `session.company_id` y `account.is_active`. | Fallas iniciales en `test_foreign_account_is_not_visible` y `test_inactive_account_is_not_available`; lectura de `app/services.py:20-36`. |
| 2 | Los saldos iniciales y finales son erróneos y faltan días en la serie diaria (`Ahorro` devuelve 0 días; `Caja` devuelve 1 día; `Banco` suma `9999.00` de un movimiento inactivo). | `build_financial_series` (`app/services.py`) no acumula movimientos activos previos a `from_date`, no filtra `transaction.is_active` e itera sobre `sorted(by_day)` en lugar del calendario completo `[from_date, to_date]`. | Fallas en las 4 pruebas de `TODO EXAMEN 2` en `tests/test_visible.py` y análisis de `app/services.py:53-97`. |
| 3 | Enviar dos veces `createTransaction` con la misma `idempotencyKey` inserta dos movimientos (`tx-100`, `tx-101`), y reutilizar la llave con otro importe también crea otra fila. | `Store.create_transaction` (`app/store.py`) recibe `idempotency_key` pero no verifica llaves previas dentro de la sección crítica `with self._lock:`. | Fallas en `test_repeating_the_same_key_returns_the_same_transaction` y `test_reusing_a_key_with_different_data_is_rejected`; lectura de `app/store.py:148-178`. |
| 4 | En el dashboard, una consulta lenta (`1.2 s`) que termina después de una consulta rápida (`Sin retraso`) sobrescribe la gráfica y la tabla con el período antiguo. | `loadSeries()` (`dashboard/app.js`) no cancela peticiones previas ni valida si la respuesta recibida corresponde a la última solicitud emitida por el usuario. | Reproducción del flujo lento vs. rápido en el navegador e inspección de `dashboard/app.js:121-147`. |

**Orden de trabajo seguido:**
1. **TODO 1** (`app/services.py`): Aislamiento multi-empresa y rechazo de cuentas inactivas en `get_account_for_session`.
2. **TODO 2** (`app/services.py`): Cálculo exacto de `openingBalance`, exclusión de inactivos y generación exhaustiva de días con `Decimal` en `build_financial_series`.
3. **TODO 3** (`app/store.py`): Idempotencia atómica bajo `RLock` y validación de conflictos con `ValidationError`.
4. **TODO 4** (`dashboard/app.js`): Cancelación y control de secuencia con `AbortController` + contador monotónico, verificado en navegador.
5. **TODO 5** (`tests/test_student.py`): Implementación de tres pruebas propias cubriendo condiciones adicionales.
6. **TODO 6** (`README.md`): Documentación completa de ejecución, decisiones, resultados y arquitectura.

---

## 1. Ejecución

### Requisitos previos
- **Python:** `3.10` o superior (verificado con **Python 3.15.0**).
- **Git:** instalado en el sistema.
- **Variables de ambiente / servicios externos:** **Ninguna.** El proyecto utiliza un almacén determinista en memoria (`app/store.py`) para no depender de bases de datos externas ni contenedores.

### Instalación paso a paso

1. **Clonar el repositorio y entrar a la raíz del proyecto:**
   ```bash
   git clone https://github.com/Colcolat/examen-u3-dashboard-financiero.git
   cd examen-u3-dashboard-financiero
   ```

2. **Crear y activar el ambiente virtual:**
   - En **macOS / Linux**:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```
   - En **Windows (PowerShell / CMD)**:
     ```powershell
     python -m venv .venv
     .venv\Scripts\activate
     ```

3. **Instalar las dependencias:**
   ```bash
   python -m pip install -r requirements.txt
   ```

### Iniciar la aplicación

```bash
uvicorn app.main:app --reload
```

- **Dashboard web:** abrir `http://127.0.0.1:8000` en el navegador.
- **Explorador GraphiQL:** disponible en `http://127.0.0.1:8000/graphql` (puedes consultar ejemplos en `operaciones.graphql` agregando el encabezado `{"Authorization": "Bearer admin-empresa-a"}`).

### Sesiones de demostración disponibles

> Nota: Los siguientes valores son identificadores locales de sesión de prueba predefinidos en `app/store.py` (no son secretos ni credenciales reales).

| Identificador de sesión (`Bearer`) | Usuario | Empresa | Permisos otorgados |
| :--- | :--- | :--- | :--- |
| `admin-empresa-a` | Ana Administradora | `company-a` | `accounts.read`, `transactions.read`, `transactions.write` |
| `consulta-empresa-a` | Carlos Consulta | `company-a` | `accounts.read`, `transactions.read` |
| `admin-empresa-b` | Beatriz Administradora | `company-b` | `accounts.read`, `transactions.read`, `transactions.write` |
| `sin-lectura-empresa-a` | Samuel Sin Permiso | `company-a` | *(ninguno)* |

### Ejecutar todas las pruebas

```bash
pytest -v
```

**Resultado esperado al finalizar el examen:**
```text
15 passed, 1 warning in 0.06s
```
*(Sin pruebas fallidas ni omitidas.)*

### Solución a problemas comunes
- **Puerto 8000 ocupado:** inicia el servidor indicando otro puerto, por ejemplo `uvicorn app.main:app --reload --port 8001`, y abre `http://127.0.0.1:8001`.
- **Aviso `StarletteDeprecationWarning`:** proviene de la integración interna entre `fastapi.testclient` y `httpx`; tal como indican las instrucciones del examen, no constituye una falla.
- **Persistencia temporal en el dashboard:** al usar el botón *Ejecutar doble envío*, el movimiento queda en la memoria del proceso `uvicorn` activo. Para restaurar los datos semilla iniciales en el navegador, detén (`Ctrl+C`) y vuelve a iniciar `uvicorn` (`pytest` reinicia el almacén automáticamente antes de cada prueba mediante `store.reset()`).

---

## 2. Diagnóstico y Decisiones por TODO

### TODO EXAMEN 1 — Aislamiento entre empresas (`app/services.py`)
- **Síntoma y causa encontrada:** Cualquier sesión con `accounts.read` podía consultar o registrar movimientos sobre cuentas de otra empresa o cuentas inactivas porque `get_account_for_session` únicamente validaba `if account is None`.
- **Solución seleccionada:** En `get_account_for_session`, tras verificar `require_permission(session, "accounts.read")`, se rechaza la operación con `ValidationError("Cuenta no disponible")` cuando `account is None`, `account.company_id != session.company_id` o `not account.is_active`. Como tanto `build_financial_series` como `create_transaction` delegan la obtención de la cuenta en esta función, la regla protege de manera uniforme consultas y mutaciones sin filtrar nombre, saldo, empresa ni identificador.
- **Alternativa descartada y motivo:** Se descartó lanzar mensajes diferenciados como `"La cuenta pertenece a otra empresa"` o `"La cuenta está inactiva"` (o usar `PermissionError` para cuentas ajenas), porque permitiría enumeración de identificadores y filtraría metadatos confidenciales entre inquilinos (*cross-tenant information disclosure*).
- **Evidencia que confirma la corrección:** Pruebas aprobadas `test_foreign_account_is_not_visible`, `test_inactive_account_is_not_available`, `test_company_owner_can_read_its_account` y la prueba propia `test_cross_company_mutation_and_unprivileged_session_are_rejected`.

### TODO EXAMEN 2 — Serie financiera correcta (`app/services.py`)
- **Síntoma y causa encontrada:** El saldo inicial ignoraba transacciones previas a `from_date`, los movimientos con `is_active=False` alteraban los totales (como `tx-inactive` por `9999.00`), y los días sin transacciones desaparecían porque el ciclo iteraba sobre `sorted(by_day)`.
- **Solución seleccionada:**
  1. Ignorar cualquier movimiento con `not transaction.is_active`.
  2. Para movimientos activos con `transaction_date < from_date`, ajustar `opening_balance` sumando `INCOME` y restando `EXPENSE` en `Decimal`.
  3. Agrupar movimientos activos dentro del rango inclusivo `from_date <= transaction_date <= to_date` (excluyendo posteriores a `to_date`).
  4. Recorrer día por día desde `from_date` hasta `to_date` usando `timedelta(days=1)`, asignando `Decimal("0.00")` a ingresos y egresos cuando no hubo actividad, calculando `net = income - expense` y acumulando `balance += net` de modo que el último punto siempre coincida con `closing_balance`.
- **Alternativa descartada y motivo:** Se descartó convertir importes a `float` o rellenar días faltantes en el frontend (`dashboard/app.js`), ya que `float` introduce errores de redondeo binario en aritmética monetaria y la API GraphQL debe entregar series íntegras por contrato a cualquier consumidor.
- **Evidencia que confirma la corrección:** Pruebas aprobadas `test_series_preserves_financial_invariants`, `test_partial_period_uses_prior_active_transactions`, `test_cash_account_can_close_negative`, `test_savings_account_returns_zero_days` y `test_single_day_series_accumulates_same_day_movements_and_excludes_future_dates`.

### TODO EXAMEN 3 — Idempotencia (`app/store.py`)
- **Síntoma y causa encontrada:** `Store.create_transaction` insertaba incondicionalmente un nuevo registro `Transaction` sin inspeccionar si `idempotency_key` ya había sido utilizada.
- **Solución seleccionada (alcance único por empresa):** Dentro del mismo bloque `with self._lock:`, se normaliza `idempotency_key.strip()` y se verifica si ya existe una transacción con esa llave **dentro de la misma empresa** (`company_id` obtenido a partir de la cuenta).
  - Si existe y coinciden `(account_id, transaction_date, transaction_type, amount)` (comparando `amount` como `Decimal`, por lo que `Decimal("40") == Decimal("40.00")`), se devuelve una copia (`replace(existing)`) con el mismo identificador sin crear otra fila.
  - Si existe en la empresa pero cualquiera de esos cuatro datos difiere, se lanza `ValidationError("La llave de idempotencia ya fue utilizada con otros datos")` importada desde `app.errors`.
  - **Por qué se eligió llave única por empresa:** En una arquitectura multi-inquilino (*multi-tenant*), aislar el espacio de llaves por `company_id` evita colisiones accidentales entre clientes distintos y previene un canal lateral donde la Empresa A pueda deducir si la Empresa B ya utilizó una llave predecible (p. ej. `"cierre-nov-01"`), manteniendo detección estricta de conflictos incluso si la misma empresa intenta reutilizar la llave en otra de sus propias cuentas (`account-a-bank` vs. `account-a-cash`).
- **Alternativa descartada y motivo:**
  1. Se descartó lanzar `ValueError`, porque `graphql_error` en `app/schema.py` enmascara cualquier excepción ajena a `app.errors` con `"No fue posible completar la operación"`, ocultando la causa `"otros datos"`.
  2. Se descartó comprobar la llave en `app/services.py` fuera de `self._lock`, porque abriría una condición de carrera *check-then-act* (TOCTOU) ante peticiones concurrentes con la misma llave.
- **Evidencia que confirma la corrección:** Pruebas aprobadas `test_repeating_the_same_key_returns_the_same_transaction`, `test_reusing_a_key_with_different_data_is_rejected`, `test_idempotency_normalizes_decimal_and_allows_equal_movements_with_distinct_keys` y verificación del botón **Ejecutar doble envío** en el navegador.

### TODO EXAMEN 4 — Respuestas fuera de orden (`dashboard/app.js`)
- **Síntoma y causa encontrada:** Al lanzar una consulta lenta (`1200 ms`) seguida inmediatamente de una rápida (`0 ms`), ambas promesas corrían en paralelo; la rápida pintaba primero y, al resolverse la lenta ~1.2 s después, sobrescribía el DOM con datos obsoletos.
- **Solución seleccionada (`AbortController` + contador de secuencia):** Se implementó una defensa en dos capas tanto en `loadSeries()` como al cambiar de sesión en `loadAccounts()`:
  1. **Qué ocurre con la petición anterior:** Antes de iniciar una nueva consulta, se invoca `activeSeriesController.abort()` sobre el `AbortController` de la petición previa en vuelo, pasando `controller.signal` a `fetch("/graphql", { ..., signal })`. El navegador cancela de inmediato la petición HTTP anterior (`net::ERR_ABORTED`), lo que rechaza su promesa con `DOMException` (`AbortError`).
  2. **Manejo seguro de la cancelación y secuencia:** Se incrementa un contador monotónico `latestSeriesRequestId`. En el `catch`, si `controller.signal.aborted`, `error.name === "AbortError"` o `requestId !== latestSeriesRequestId`, la función retorna silenciosamente **sin marcar error ni llamar a `clearDashboard()`**. Además, antes de invocar `renderSeries()`, se verifica `requestId === latestSeriesRequestId` por si una respuesta hubiese terminado de descargar justo en la frontera de microtareas. Se conservó intacto el parámetro `delayMs`.
- **Alternativa descartada y motivo:** Se descartó deshabilitar el botón *Actualizar* mientras hay una consulta pendiente, porque degrada la experiencia de usuario al bloquear correcciones rápidas de filtros o cambios de cuenta/sesión durante peticiones lentas. También se descartó usar solo `AbortController` sin ignorar `AbortError` en `catch`, ya que el `catch` original borraba la gráfica recién pintada por la petición nueva.
- **Evidencia que confirma la corrección:** Comprobación en navegador (`http://127.0.0.1:8000`) con la sesión de Ana: consulta del `2026-11-01` al `2026-11-07` con retraso de `1.2 segundos` seguida de inmediato por consulta del `2026-11-04` al `2026-11-07` `Sin retraso`. La primera petición se observó abortada (`ERR_ABORTED`) y tras 2 segundos el dashboard permaneció estable en `2026-11-04 — 2026-11-07` con saldo inicial `$1,400.00` y saldo final `$1,450.00`.

### TODO EXAMEN 5 — Pruebas propias (`tests/test_student.py`)
- **Síntoma y causa encontrada:** `tests/test_student.py` contenía 3 pruebas marcadas con `@pytest.mark.skip` y `NotImplementedError`.
- **Solución seleccionada:** Se reemplazaron por tres pruebas ejecutables que verifican invariantes adicionales no cubiertas en `tests/test_visible.py`:
  1. `test_single_day_series_accumulates_same_day_movements_and_excludes_future_dates`: serie de un solo día (`fromDate == toDate`), suma exacta en `Decimal` de múltiples egresos del mismo día (`100.00 + 75.50 = 175.50`), exclusión de movimientos futuros/inactivos y rechazo de rangos invertidos (`fromDate > toDate`).
  2. `test_cross_company_mutation_and_unprivileged_session_are_rejected`: bloqueo de mutaciones (`createTransaction`) hacia cuentas de otra empresa (`account-b-private`) o inactivas (`account-a-closed`) verificando ausencia de fugas y que `store.transactions` no cambie, además de validar `sin-lectura-empresa-a` (`Permiso insuficiente`) y tokens inválidos (`No autorizado`).
  3. `test_idempotency_normalizes_decimal_and_allows_equal_movements_with_distinct_keys`: equivalencia idempotente entre representaciones textuales distintas del mismo importe/tipo (`"40"` / `"income"` vs. `"40.00"` / `"INCOME"`), creación legítima de movimientos idénticos con llaves diferentes y rechazo con `"otros datos"` al reutilizar una llave cambiando únicamente `accountId`.
- **Alternativa descartada y motivo:** Se descartó duplicar los casos de `tests/test_visible.py` con otros literales porque no aportarían cobertura sobre fronteras adicionales (mutaciones cruzadas, normalización decimal o períodos de un día).
- **Evidencia que confirma la corrección:** Ejecución limpia de `pytest -v` con `15 passed` (0 fallidas, 0 omitidas).

---

## 3. Resultados

### Resumen de `pytest`
- **Estado inicial (proyecto sin modificar):** `4 passed, 8 failed, 3 skipped`
- **Estado final (proyecto corregido + pruebas propias):** `15 passed, 0 failed, 0 skipped`

### Serie financiera de `Banco` (`2026-11-01` al `2026-11-07`)
- **Saldo inicial (`openingBalance`):** `1200.00` MXN (saldo base `1000.00` + ingreso activo previo del `2026-10-31` por `200.00`).
- **Saldo final (`closingBalance`):** `1450.00` MXN (`1200.00 + 300.00 - 100.00 + 50.00`).

| Fecha | Ingresos | Egresos | Net | Saldo acumulado |
| :--- | ---: | ---: | ---: | ---: |
| `2026-11-01` | `300.00` | `0.00` | `300.00` | `1500.00` |
| `2026-11-02` | `0.00` | `100.00` | `-100.00` | `1400.00` |
| `2026-11-03` | `0.00` | `0.00` | `0.00` | `1400.00` |
| `2026-11-04` | `50.00` | `0.00` | `50.00` | `1450.00` |
| `2026-11-05` | `0.00` | `0.00` | `0.00` | `1450.00` |
| `2026-11-06` | `0.00` | `0.00` | `0.00` | `1450.00` |
| `2026-11-07` | `0.00` | `0.00` | `0.00` | `1450.00` |

### Explicación de un día sin movimientos
Un día sin movimientos activos —como `2026-11-05` (o `2026-11-03`, cuyo único registro en el almacén está marcado `is_active=False` y por tanto se excluye)— **no se omite de la serie**: se genera explícitamente su punto calendario con `totalIncome = "0.00"`, `totalExpense = "0.00"` y `net = "0.00"`. Al sumar `net` (`0.00`) al saldo acumulado previo, el `balance` del día permanece exactamente igual al cierre del día anterior (`1400.00` el día `2026-11-03`; `1450.00` del `2026-11-05` al `2026-11-07`), garantizando continuidad temporal en gráficas y reportes contables.

### Identificadores obtenidos al repetir una llave
Al ejecutar la operación de prueba enviada dos veces con la misma `idempotencyKey` (tanto en `pytest` como mediante el botón **Ejecutar doble envío** del dashboard):
- **Primer envío (`firstId`):** `"tx-100"`
- **Segundo envío (`secondId`):** `"tx-100"` (`sameId: true`)
- Solo existe **1** registro con esa llave en `store.transactions`.

---

## 4. Decisión Arquitectónica

> **Escenario:** *La empresa quiere avisar al navegador cuando una cuenta entre en números rojos, aunque el cálculo se realice en segundo plano. ¿Usarías polling, SSE, WebSocket, una cola, publicación/suscripción o una combinación?*

### Selección: Combinación (**Cola de trabajo durable + Publicación/Suscripción interna + Server-Sent Events (SSE) hacia el navegador**)

Ningún mecanismo aislado resuelve simultáneamente el procesamiento asíncrono confiable en backend y la notificación en tiempo real al navegador, porque pertenecen a capas con garantías distintas.

### 1. Flujo propuesto desde el movimiento hasta el navegador

```text
[Cliente / API]
   │ 1. createTransaction (persiste movimiento + registro Outbox en la misma transacción)
   ▼
[Cola de Trabajo Durable] (ej. RabbitMQ / SQS / Redis Streams con Consumer Groups)
   │ 2. Worker financiero consume tarea y recalcula saldo en segundo plano (Decimal)
   ▼
[Motor de Reglas / Saldo]
   │ 3. Detecta cruce de umbral (saldo >= 0 ──► saldo < 0): persiste alerta en BD
   │    y publica evento AccountEnteredOverdraft(eventId, companyId, accountId, balance)
   ▼
[Bus Pub/Sub Interno] (ej. Redis Pub/Sub / NATS / SNS-SQS fan-out)
   │ 4. Fan-out a todas las réplicas del servidor API web
   ▼
[Gateway FastAPI — Endpoint SSE /events/alerts]
   │ 5. Filtra sesiones activas autenticadas de ese companyId con permiso accounts.read
   ▼
[Navegador (EventSource)]
   └─► Recibe evento SSE, deduplica por eventId y muestra alerta de cuenta en números rojos
```

### 2. Diferencia entre comunicación interna y transporte al navegador
- **Comunicación interna (Cola de trabajo + Pub/Sub):** Opera entre servicios de backend confiables dentro de la red privada. La **cola** reparte carga (*competing consumers*), absorbe picos (*backpressure*), garantiza durabilidad en disco y reintenta tareas si un worker falla antes de confirmar (`ACK`). El **Pub/Sub interno** distribuye el evento de alerta a todas las instancias del servidor web para que cualquiera que sostenga la conexión abierta del usuario pueda notificarle.
- **Transporte al navegador (SSE sobre HTTP):** Conecta el borde del servidor con clientes externos no confiables y conexiones inestables. Se elige **SSE** por encima de **WebSocket** y **polling** porque:
  - La notificación de alerta es estrictamente **unidireccional** (servidor -> navegador); WebSocket añadiría complejidad bidireccional innecesaria (manejo manual de reconexión, *heartbeats* propios y balanceadores L7 especiales).
  - Frente a *polling* periódico, SSE evita consultas repetitivas vacías que desperdician CPU/red y entrega la alerta con latencia sub-segundo sobre HTTP estándar, soportando reconexión automática nativa con el encabezado `Last-Event-ID`.

### 3. ¿Qué ocurre si el consumidor está desconectado?
Se atiende en ambos niveles de la arquitectura:
- **Si el worker de segundo plano está caído o desconectado:** El mensaje permanece seguro en la **cola durable** (sin `ACK`). En cuanto el worker se recupera —o escala otra instancia—, procesa los movimientos pendientes en orden sin pérdida de cálculos. Si un mensaje falla repetidamente, pasa a una *Dead-Letter Queue (DLQ)* para auditoría.
- **Si el navegador del usuario está desconectado (cerró la pestaña o perdió red):** Ni SSE ni WebSocket retienen historial por sí solos. Por ello, antes de emitir por Pub/Sub, el worker **persiste la alerta** en una tabla `account_alerts` con un identificador monotónico (`event_id`) y estado `unread`. Cuando el navegador vuelve a conectarse:
  - Si es una reconexión automática de `EventSource`, envía `Last-Event-ID` y el endpoint SSE consulta en `account_alerts` todas las alertas de su `company_id` posteriores a ese ID para reenviarlas de inmediato.
  - Si abre el dashboard desde cero, una consulta inicial carga las alertas activas no leídas y luego abre el stream SSE para cambios futuros.

### 4. ¿Cómo evitarías repetir el efecto de un evento duplicado?
Dado que las colas durables operan con entrega **al menos una vez (*at-least-once*)**, un reintento de red puede entregar dos veces el mismo mensaje. Para garantizar **efectos exactamente una vez** (*idempotent consumer*):
1. **Transición de estado y llave determinista en backend:** Generar una llave de deduplicación determinista para el evento de sobregiro, por ejemplo `overdraft:{account_id}:{trigger_transaction_id}`, con una restricción `UNIQUE` en la tabla `account_alerts` (o tabla `processed_events`). Si un worker reprocesa la misma transacción, el `INSERT ... ON CONFLICT DO NOTHING` evita duplicar la alerta y evita volver a emitirla si la cuenta ya estaba marcada en números rojos.
2. **Versión / marca de secuencia por cuenta:** Incluir `account_version` o `as_of_transaction_id` en el cálculo para que un recálculo atrasado nunca sobrescriba un saldo más reciente.
3. **Deduplicación en el navegador:** Cada mensaje SSE incluye `id: <event_id>`. El cliente mantiene un `Set` de `event_id` ya mostrados (o actualiza un mapa indexado por `accountId` con el estado actual de sobregiro), de modo que recibir el mismo `event_id` tras una reconexión sea una operación idempotente en la interfaz.

---

## 5. Uso Responsable de IA

- **Tareas en las que se utilizó IA:**
  - Análisis rápido de la estructura base del proyecto y trazabilidad entre `tests/test_visible.py`, `app/services.py`, `app/store.py`, `app/schema.py` y `dashboard/app.js`.
  - Redacción asistida de las correcciones de aislamiento, serie diaria con `Decimal`, idempotencia protegida por `RLock`, manejo de concurrencia con `AbortController` en frontend y estructuración de pruebas adicionales en `tests/test_student.py`.
- **Respuestas o detalles de código que se verificaron y cuidaron explícitamente (correcciones clave):**
  - **Excepciones de dominio en GraphQL (`app/store.py`):** Se verificó en `app/schema.py` (`graphql_error`) que usar `ValueError` estándar de Python haría que Strawberry devolviera `"No fue posible completar la operación"`, rompiendo la validación de causa; por ello se aseguró importar y lanzar `ValidationError` desde `app.errors` incluyendo explícitamente la frase `"otros datos"`.
  - **Manejo de `AbortError` en el dashboard (`dashboard/app.js`):** Al introducir `AbortController` para cancelar consultas lentas previas, `fetch` lanza un `AbortError` que entra al bloque `catch`. El `catch` original ejecutaba `setStatus(error.message, true)` y `clearDashboard()`, lo cual habría borrado en pantalla el resultado válido recién pintado por la segunda petición rápida. Se corrigió filtrando explícitamente `controller.signal.aborted`, `error.name === "AbortError"` y `requestId !== latestSeriesRequestId` antes de tocar el DOM.
- **Cómo se comprobó que la solución respetaba todas las invariantes:**
  - Ejecución automatizada de `pytest -v` verificando las 12 pruebas originales intactas más las 3 pruebas propias (`15 passed`, 0 fallas, 0 omitidas), incluyendo cuentas sin movimientos, cierres negativos, períodos de un día, normalización `Decimal` (`"40"` vs `"40.00"`), tokens inválidos/sin permisos y bloqueo de mutaciones cruzadas entre empresas.
  - Verificación interactiva en navegador real sobre `http://127.0.0.1:8000` reproduciendo la carrera entre una petición con retraso de `1.2 s` y otra inmediata `Sin retraso`, además de comprobar el botón **Ejecutar doble envío** (`sameId: true`).
