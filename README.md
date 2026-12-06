# S4P — Enterprise Platform

Plataforma empresarial para proyectos, finanzas, tesorería, compras, inventarios, operaciones y analítica.

**Stack:** React + TypeScript + Vite; FastAPI + Python; PostgreSQL + Alembic.

**Identidad corporativa:** S4P. Logotipos e isotipos SVG en [brand/S4P](brand/S4P/README.md), usados por el frontend.

**Integridad:** el cambio de marca no debe modificar las operaciones financieras, las credenciales, el esquema de datos ni la lógica de autorización. Probar CI y el despliegue antes de anunciar producción.

## Abrir S4P en tu computadora

Con Python 3 y Docker con Compose v2 en ejecución, abre una terminal en este repositorio y ejecuta:

```sh
python3 scripts/s4p_local.py
```

El primer arranque solicita una clave secundaria de operaciones, un correo y una contraseña de administrador. Abre **http://127.0.0.1:8000** en la misma computadora. Desde Configuración crea tu compañía y configura moneda, cuentas contables y tesorería. Los arranques siguientes conservan usuarios, operaciones y adjuntos.

La instalación usa PostgreSQL 17 y un almacén privado de documentos en dos volúmenes de Docker. La base arranca vacía de operaciones. Los datos del servidor anterior requieren una restauración verificada. Conserva los dos volúmenes y la carpeta privada `.s4p-local`. Para detener el sistema ejecuta `python3 scripts/s4p_local.py stop`; para consultar su estado, `python3 scripts/s4p_local.py status`.
