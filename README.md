# Seven 707 Desktop AI

Mascota de escritorio para Windows 10/11. Usa PySide6 y las ocho hojas PNG que venían en el ZIP adjunto. El saludo del clic izquierdo sirve para probar la burbuja. La mascota y sus animaciones funcionan localmente. El chat y el audio usan OpenAI cuando los activas.

## Iniciar en Windows

Instala Python 3.12 de 64 bits. Abre PowerShell en la carpeta extraída y ejecuta:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m seven
```

## Usar las animaciones incluidas

Seven aparece animado al iniciar. El reposo alterna brevemente los ojos y la cabeza. Selecciona una reacción en **clic derecho → Expresión**. En ese menú también están **Descanso** y **Movimiento de habla**, una vista previa de los movimientos de boca. Puedes desactivar las animaciones en **Configuración**.

Cada hoja original se conserva en `assets/originals/`. Los 48 fotogramas preparados están en `assets/animations/`. Para regenerarlos con las mismas asignaciones y el mismo anclaje de torso, ejecuta `python tools/prepare_animations.py` con Pillow instalado.

## Importar expresiones alternativas

Si quieres usar una imagen estática alternativa, elige **Cargar imágenes…** desde el menú y asígnala a su fila. Una imagen importada tiene prioridad sobre la secuencia incluida para esa expresión. Para volver a la secuencia, elimina su PNG de la carpeta local `processed/` y elige **Recargar imágenes y alineación**.

| Imagen | Estado | Expresión |
| --- | --- | --- |
| 1 | SURPRISED | Sorprendido |
| 2 | LOVE | Cariñoso |
| 3 | NERVOUS | Nervioso |
| 4 | POUTING | Pensativo |
| 5 | IDLE | Tranquilo |
| 6 | HAPPY | Feliz |

El importador admite PNG, JPEG, WebP y BMP. Si la imagen ya tiene transparencia, se conserva. Para un fondo liso marca **Quitar fondo uniforme conectado a las esquinas**. El filtro elimina píxeles del color exacto de la esquina superior izquierda conectados a una esquina. Para fondos con degradados, artefactos JPEG o partes del dibujo del mismo color que tocan esa región, prepara un PNG transparente en un editor y cárgalo con la casilla desmarcada.

En **Configuración → Abrir carpeta de sprites** encontrarás:

- `originals/` contiene una copia idéntica de cada archivo importado, incluso tras sustituirlo.
- `processed/` contiene un PNG por expresión.
- `expressions.json` controla la alineación. Edita el archivo y selecciona **Recargar imágenes y alineación**. Si hay un error de configuración, la aplicación conserva la vista anterior.

Ejemplo de ajuste para una expresión:

```json
{
  "HAPPY": {
    "scale": 0.94,
    "anchor": [0.52, 0.99],
    "offset": [3, -5]
  }
}
```

El motor recorta el margen alfa únicamente para calcular la presentación y ajusta el dibujo proporcionalmente a un lienzo lógico de 512 × 512. La caja visible tiene un lado mayor de 420 unidades antes de aplicar `scale`. `anchor` indica la fracción horizontal y vertical de la caja visible que se alinea con el punto común (256, 480). Ajusta el ancla a un punto anatómico comparable si los encuadres cambian. `offset` desplaza el resultado en unidades del lienzo, positivas hacia la derecha y abajo. La transición mezcla ambos dibujos sobre el mismo lienzo. Estos ajustes se aplican a las imágenes estáticas importadas. Las secuencias incluidas usan la alineación del script de preparación.

## Uso y comprobación en Windows

1. Cambia entre las seis expresiones desde el menú del clic derecho. Comprueba que la silueta conserva sus proporciones y ajusta los puntos de referencia si hace falta. Después de 30 segundos vuelve a IDLE.
2. Arrastra la mascota a otro monitor y, si es posible, entre monitores con distinta escala. Cierra con **Salir** y abre de nuevo para comprobar que recupera la posición.
3. Pulsa el personaje cerca de un borde. Comprueba que el saludo cabe en la pantalla y prueba **Copiar**, **Ampliar** y **Cerrar**.
4. Cambia tamaño, duración de burbuja, animaciones y **Siempre visible** desde **Configuración**. Comprueba el apilamiento con otra aplicación.
5. Selecciona **Ocultar mascota** y recupérala con el icono **707** de la bandeja. Si Windows lo agrupa, abre la flecha de iconos ocultos. Finalmente selecciona **Salir** y comprueba que desaparece el icono y termina el proceso de Python.

## Pruebas y archivos locales

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:QT_QPA_PLATFORM
```

Qt guarda los sprites, `desktop.ini` y el registro rotativo `seven.log` en el directorio local de datos de la aplicación, habitualmente `%LOCALAPPDATA%\Seven 707 Desktop AI`. La carpeta de sprites se puede abrir desde la configuración.

`sprites.py` se ocupa de la importación y la alineación. `pet.py` contiene el estado visual y las transiciones, `bubble.py` presenta los mensajes y `__main__.py` coordina las ventanas y la configuración. LISTENING y THINKING reutilizan poses existentes. SPEAKING permite ver la secuencia artística de boca sin audio. Con la voz activada, esa secuencia acompaña la reproducción sin sincronización por fonemas.

El proyecto se probó con Qt en Linux sin escritorio gráfico mediante la plataforma offscreen. La bandeja nativa, la transparencia del compositor, el arrastre entre pantallas con DPI mixto y la alineación de los dibujos concretos requieren la comprobación local descrita arriba.

## Iniciar el asistente completo

En Windows, extrae la carpeta, instala **Python 3.12 de 64 bits** y abre **iniciar-seven.bat**. El primer inicio necesita Internet para instalar las dependencias. Para generar un ejecutable portable en Windows, ejecuta **compilar-windows.bat** y conserva toda la carpeta `dist\Seven707`. El ZIP trae el proyecto y ambos scripts.

1. En el menú contextual abre **Asistente…**, introduce una clave API de OpenAI y guarda. También puedes proporcionar `OPENAI_API_KEY` como variable de entorno. El acceso a la API depende de tu cuenta y sus créditos. El campo de clave de la interfaz se conserva solo en memoria durante esa ejecución.
2. Pulsa **Escribir a Seven…**. El texto y la expresión aparecen en la burbuja. Usa **Cancelar consulta o voz** para abortar la espera o detener el audio. Una solicitud que ya llegó al proveedor puede seguir sujeta a sus reglas de uso y facturación.
3. Para activar por voz, marca **Escuchar «Oye, Seven» continuamente de forma local** en **Asistente…** y guarda. Di **«Oye, Seven»**, espera **«Te escucho»** y haz tu pregunta. Seven envía la pregunta cuando detecta una pausa. El indicador de la bandeja confirma cuándo está activa la escucha. La activación y el audio previo se procesan localmente con el modelo de español de Vosk incluido. Solo se envía a OpenAI el audio capturado después de la activación. Seven pausa el micrófono mientras consulta o habla y vuelve a escuchar al terminar. Desmarca la opción o apaga el micrófono para detenerla. El botón **Push-to-Talk…** queda disponible como alternativa.
4. Activa **Respuesta hablada** para usar la voz sintética seleccionada. Seven muestra el texto simultáneamente. La aplicación usa una secuencia de boca aproximada durante la reproducción. Volumen, velocidad, voz, idioma del micrófono y dispositivos se eligen en **Asistente…**.
5. En **Historial y fuentes** puedes ver y borrar mensajes. El contexto de sesión se puede desactivar. SQLite solo conserva mensajes entre sesiones si activas **Guardar historial en SQLite**. Desactivar esa opción detiene guardados nuevos. Usa **Borrar historial…** para eliminar los anteriores.
6. Para Ragnarok, elige **Importar documentos de Ragnarok…**. El índice se construye localmente. Habilita **Permitir enviar extractos de documentos** para que las consultas relevantes puedan incluir fragmentos en la solicitud a OpenAI. Puedes borrar el índice desde el menú. Seven no realiza modificaciones en el servidor.
7. Para League of Legends, actualiza la versión publicada con **Consultar versión de League of Legends**. Es la versión de Data Dragon y se indica la fecha de consulta. Para ver un resumen de la última partida o datos básicos de una partida activa, introduce una clave de Riot en **Asistente…** o proporciona `RIOT_API_KEY`. Esas consultas dependen de los permisos y la vigencia de la clave. Las recomendaciones de composición, runas y builds proceden del modelo y ninguna tasa de victoria se verifica con esta integración.

### Alcance y comprobaciones pendientes

- La frase de activación se reconoce con el modelo español Vosk pequeño 0.42 (Apache 2.0). El reconocimiento de la pregunta admite español e inglés mediante OpenAI. El detector se comprobó con muestras sintéticas. La sensibilidad con voces reales, ruido y distintos micrófonos requiere una prueba local.
- La animación de habla es visual. Una sincronización por fonemas requiere recursos gráficos y marcas temporales adecuados.
- Se verificaron la red asíncrona y la cancelación con un servidor HTTP de prueba, la búsqueda y el historial con SQLite, y el acceso al catálogo público de Riot. Las llamadas autenticadas y el audio físico requieren claves y dispositivos en el equipo de ejecución.
- El ZIP es ejecutable desde Python en Windows. El archivo EXE se genera en Windows con el script de compilación.
