MIS FAVORITOS 0.1.0 - Kodi 19+
================================

Instalación:
1. En Kodi: Ajustes > Add-ons > Instalar desde archivo ZIP.
2. Selecciona plugin.program.misfavoritos-0.1.0.zip.
3. Abre Add-ons > Add-on de programas > Mis Favoritos.

Funciones iniciales:
- Crear carpetas personales.
- Guardar enlaces y datos de título, thumbnail y fanart.
- Editar título, descripción, thumbnail y fanart.
- Eliminar favoritos.
- Acción contextual "Agregar a Mis Favoritos" y descarga directa autorizada
  (la integración contextual depende de que la versión de Kodi y el addon
  origen expongan los datos ListItem esperados).
- Ruta de descarga predeterminada configurable.

Limitaciones de esta versión:
- Es una primera versión base, no una versión final probada en un dispositivo Kodi.
- Los addons de origen no siempre exponen la URL reproducible en ListItem.FileNameAndPath.
  En esos casos el menú contextual puede no poder capturar el enlace real.
- Solo descarga enlaces HTTP/HTTPS directos accesibles y autorizados. No resuelve
  enlaces plugin://, no extrae URLs de reproductores web y no elude DRM ni controles
  de acceso.
- La reanudación, cola de descargas, mover favoritos entre carpetas y extracción
  automática de metadatos quedan para una siguiente versión.
- El contenido de la biblioteca se guarda en addon_data/plugin.program.misfavoritos.

Prueba recomendada:
Primero instala en una copia de Kodi y crea una carpeta. Comprueba que se conserva
tras reiniciar. Después prueba el menú contextual en un elemento cuyo enlace sea
un archivo directo accesible.
