# Secure Vote 🗳️

Sistema de votación electrónica construido con Python (FastAPI) y SQLAlchemy. Permite gestionar procesos electorales, desde el registro de candidatos hasta el conteo final de votos.

## Características

-   **Gestión de Elecciones**: Creación de elecciones con diferentes configuraciones.
-   **Múltiples Métodos de Conteo**: Implementación modular para soportar:
    -   Mayoría Simple
    -   Representación Proporcional (D'Hondt)
    -   Segunda Vuelta
    -   Voto Preferencial
-   **Panel de Administración**: Dashboard para ver el estado de las elecciones y resultados en tiempo real.
-   **Seguridad**: Validación de votantes y registro de auditoría.

## Instalación y Uso

1.  **Clonar el repositorio:**

    ```bash
    git clone https://github.com/Emzoide/secure-vote.git
    cd secure-vote
    ```

2.  **Instalar dependencias:**

    ```bash
    pip install -r requirements.txt
    ```

3.  **Inicializar la Base de Datos:**
    
    Este paso crea las tablas necesarias en el orden correcto.

    ```bash
    python init_db_manual.py
    ```

4.  **Levantar el servidor:**

    ```bash
    python run_server.py
    ```

    El servidor correrá en `http://localhost:8000`.

## Acceso

-   **Frontend**: `http://localhost:8000/frontend` (Dashboard principal)
-   **Documentación API**: `http://localhost:8000/docs`

## Arquitectura

El sistema está diseñado para ser flexible en cuanto a las reglas de negocio. Por ejemplo, el módulo de **Estrategias de Conteo** (`app/strategies/counting.py`) permite cambiar la lógica de cómo se calculan los ganadores sin tocar el resto del código. Si necesitas agregar una nueva forma de contar votos, solo creas una nueva clase que siga la interfaz base.

## Tests

Para verificar que todo funcione, especialmente las estrategias de conteo y votación:

```bash
pytest
```
