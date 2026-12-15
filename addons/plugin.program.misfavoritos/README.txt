MIS FAVORITOS 0.1.1

Compatibilidad objetivo: Kodi 19 Matrix o posterior, en Windows, Android/Android TV y Linux/Raspberry Pi (incluido Batocera cuando su versión de Kodi sea compatible).

INSTALACIÓN
1. Copia el ZIP a un lugar accesible desde Kodi.
2. En Kodi: Ajustes > Add-ons > Instalar desde un archivo ZIP.
3. Abre el addon desde Programas.
4. Crea una carpeta y añade favoritos desde el menú contextual de un elemento cuando el addon de origen exponga una ruta.

CAMBIOS 0.1.1
- Corrige la definición del menú contextual mediante scripts Python de Kodi.
- Corrige la definición del ajuste de carpeta de descargas para el formato moderno de Kodi.
- Finaliza los listados del plugin también en acciones de diálogo/ajustes para evitar directorios incompletos.
- La descarga se ejecuta en el hilo de interfaz de Kodi y escribe primero un archivo temporal.
- Conserva la biblioteca existente en addon_data; actualizar el ZIP no borra los favoritos.

LIMITACIONES
- La integración contextual depende de que Kodi y el addon de origen proporcionen información del elemento. No todos los addons exponen una URL reproducible.
- Reproducción de enlaces plugin:// depende del addon original y de que siga instalado y disponible.
- Descarga únicamente archivos HTTP/HTTPS directos autorizados. No extrae páginas web, no resuelve enlaces internos de otros addons, no descarga torrents y no evita DRM, autenticación, restricciones de acceso ni protecciones del servidor.
- La ruta de descarga debe ser una carpeta escribible por Kodi en el dispositivo.

ESTADO DE PRUEBA
Se han validado estructura XML, compilación sintáctica Python y contenido del ZIP. No se ha ejecutado dentro de Kodi real en Windows, Android o Raspberry Pi; esa prueba queda pendiente en el dispositivo del usuario.
