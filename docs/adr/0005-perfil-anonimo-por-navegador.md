# Perfil anónimo por navegador en lugar de cuentas

La **Memoria** de **Vox** pertenece a un **Perfil** anónimo identificado por un identificador guardado en el navegador, sin registro ni inicio de sesión. El **Usuario** puede consultar, editar y borrar toda su **Memoria** desde el **Panel de memoria**.

## Considered Options

- **Cuentas con registro y login**: permitirían **Memoria** multi-dispositivo, pero añaden autenticación y fricción para quien prueba el sistema.
- **Un único perfil global**: lo más simple, pero impide separar **Perfiles** y borrar datos de uno sin afectar al resto.

## Consequences

- La **Memoria** no viaja entre navegadores ni dispositivos del mismo **Usuario**.
- Borrar los datos del navegador pierde el acceso al **Perfil** salvo que se haya exportado o recuperado su identificador.
