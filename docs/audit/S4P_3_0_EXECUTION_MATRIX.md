# S4P 3.0 SIGNATURE — matriz de ejecución verificable

Esta matriz registra estado funcional, no porcentaje ni equivalencia con SAP. `LIVE` solo se usa después de migración, despliegue y recorrido productivo autenticado.

| ID | Requisito | Estado | Implementación verificable | Prueba / gate pendiente |
| --- | --- | --- | --- | --- |
| REC-01 | PostgreSQL productivo, respaldo y restauración aislada | 🟠 Bloqueado externo | Workflow protegido PR #18 | Identidad DB, backup, restore y preflight autorizados |
| FIN-01 | Ledger, tesorería, pagos y reversiones | 🟣 En certificación | Motor contable y PR #16 integrados | PostgreSQL real y recorrido productivo |
| FIN-02 | Multimoneda y diferencia cambiaria | 🟡 Parcial | Monedas, tasas y precisión decimal existentes | Recorrido extremo a extremo y conciliación |
| CON-01 | Consolidado maestro por banco/proyecto/destino | 🟣 En certificación | Dashboard y saldos autoritativos existentes | Datos productivos y visual autenticada |
| CON-02 | Logotipos bancarios oficiales | 🟠 Evidencia pendiente | No se sustituyeron marcas por logos inventados | Incorporar activos oficiales autorizados |
| TR-01 | Fondos restringidos y disponibilidad | 🔵 GitHub | Restricciones y bloqueo de salidas por disponibilidad | PostgreSQL real / LIVE |
| TR-02 | Fondos de terceros | 🔵 GitHub | Propietario obligatorio, separación y total por moneda (`db98c42`) | Migración `a82d4e6f9b31`, PostgreSQL / LIVE |
| CM-01 | Obligaciones y vencimientos | 🔵 GitHub | AP, contratos y obligaciones manuales sin doble conteo | PostgreSQL / LIVE |
| CM-02 | Proyecciones 7/15/30/60/90 días, 13 semanas, 12 meses | 🔵 GitHub | Horizontes exactos y alerta de liquidez (`b8b51cc`) | Prueba backend PostgreSQL / LIVE |
| AGEN-01 | Agenda privada persistente | 🟣 En certificación | PR #17 y vínculos operativos (`867cfd7`) | Migración, sincronización y móvil productivo |
| ROOT-01 | Rol ROOT OWNER y RBAC | 🟣 En certificación | PR #19 | CI y fusión controlada |
| ROOT-02 | Configuración modular por compañía | 🔵 GitHub | Persistencia, auditoría, UI y ocultamiento integral (`be996b9`) | Migración `c81f9a2d4e30`, PostgreSQL / LIVE |
| ROOT-03 | PIN maestro y reautenticación | 🔵 GitHub | Argon2, bloqueo, auditoría y expiración por sesión (`53ad6d4`) | Migración `c04f6a8b1d53`, PostgreSQL / LIVE |
| ROOT-04 | MFA y passkeys | 🟡 Parcial | Sesiones y revocación existentes | Ceremonia WebAuthn, segundo factor y recuperación certificadas |
| AA-01 | Expedientes inmobiliarios | 🔵 GitHub | Backend, UI editable, permisos, auditoría y campos jurídicos (`cb7ce74`) | Migraciones `d91f4a6b2e10`/`b93e5f7a0c42`, PostgreSQL / LIVE |
| AA-02 | Historial financiero inmobiliario | 🔵 GitHub | Conciliación por proyecto autoritativo (`4d087de`) | Recorrido con datos reales |
| PM-01 | Vehículos y mantenimiento | 🔵 GitHub | Expediente enlazado a Equipment, combustible y mantenimiento (`21345b6`) | Migración `e60b1d3f7a20`, PostgreSQL / LIVE |
| CTR-01 | Contratistas, cuotas y liquidaciones | 🟣 En certificación | Libro contractual, asignaciones y reversiones | Conciliación histórica autorizada |
| CTR-02 | Verjas y portones | 🟡 Parcial | Proyecto/beneficiario/comprobante reutilizables | Expediente visual y conciliación Arles sin duplicar |
| PDF-01 | Comprobante aprobado exacto | 🟠 Evidencia pendiente | PDF vectorial, QR y trazabilidad existentes | Comparación visual con PDF original autorizado |
| AI-01 | S4P Intelligence lectura | 🔵 GitHub | Resumen autorizado sin mutaciones (`9f9a8e7`) | CI, autorización y LIVE |
| UX-01 | SIGNATURE integral | 🟡 Parcial | Workspaces, inspector, navegación contextual y móvil | Comparación autenticada de todas las rutas |
| PWA-01 | PWA iPhone/iPad/WebKit | 🟡 Parcial | Build PWA y controles online existentes | Playwright WebKit y offline financiero |
| SEC-01 | Aislamiento, auditoría e idempotencia | 🟣 En certificación | Controles backend y pruebas existentes | PostgreSQL, CodeQL y E2E finales |
| REL-01 | Integración `main` y Render LIVE | 🟠 Gate pendiente | Rama `work/s4p-real-estate`, PR #20 | CI, migración protegida, merge y despliegue |

## Evidencia del checkpoint

- TypeScript: aprobado.
- ESLint: aprobado.
- Frontend: 88 archivos / 303 pruebas aprobadas.
- Compilación Python: aprobada para los módulos modificados.
- Backend PostgreSQL real: se delega al CI protegido; el entorno local no contiene SQLAlchemy/PostgreSQL.
- No se ejecutaron migraciones ni datos ficticios contra producción.
