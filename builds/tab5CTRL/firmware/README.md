# tab5CTRL · firmware 0.12 (M5Stack Tab5)

`tab5CTRL.tox` 1.4.0 needs exactly this version. / Cal exactament aquesta versió. / Hace falta exactamente esta versión.

## English
1. Install Python, then: `python -m pip install esptool`
2. Plug the Tab5's **USB-C** port into the computer with a data cable. In TouchDesigner, keep `Connect` off.
3. Open a terminal in the `bin` folder and run the command below, with your port instead of `COM3` (Windows: Device Manager › Ports).
4. When it ends, the Tab5 restarts and waits for TouchDesigner. Turn on `Connect`.

This replaces the factory program; you can put it back with M5Burner, from M5Stack.

## Català
1. Instal·la Python i després: `python -m pip install esptool`
2. Connecta el port **USB-C** de la Tab5 a l'ordinador amb un cable de dades. A TouchDesigner, deixa `Connect` apagat.
3. Obre un terminal a la carpeta `bin` i executa l'ordre de sota, amb el teu port en lloc de `COM3` (Windows: Administrador de dispositius › Ports).
4. En acabar, la Tab5 es reinicia i espera TouchDesigner. Encén `Connect`.

Substitueix el programa de fàbrica; es pot recuperar amb M5Burner, de M5Stack.

## Castellano
1. Instala Python y después: `python -m pip install esptool`
2. Conecta el puerto **USB-C** de la Tab5 al ordenador con un cable de datos. En TouchDesigner, deja `Connect` apagado.
3. Abre un terminal en la carpeta `bin` y ejecuta el comando de abajo, con tu puerto en lugar de `COM3` (Windows: Administrador de dispositivos › Puertos).
4. Al terminar, la Tab5 se reinicia y espera a TouchDesigner. Enciende `Connect`.

Sustituye el programa de fábrica; se puede recuperar con M5Burner, de M5Stack.

## Command / Ordre / Comando
```
python -m esptool --chip esp32p4 --port COM3 --before usb-reset --after hard-reset write-flash 0x2000 bootloader.bin 0x8000 partitions.bin 0xe000 boot_app0.bin 0x10000 tab5CTRL_0.12.bin
```
Tested with esptool 5.3 on one Tab5 (ESP32-P4 revision 1.3).

## Build it yourself
Arduino CLI, board `m5stack:esp32:m5stack_tab5` (core 3.3.10), M5Unified and M5GFX 0.3.2:
```
arduino-cli compile -b m5stack:esp32:m5stack_tab5 tab5CTRL
```
To publish a build, add `-ffile-prefix-map=<your tools folder>=tools` to the C and C++ flags: otherwise the `.bin` carries your user name.

## Licences
The source in `tab5CTRL/` is CC BY 4.0, like the rest of the library. The `.bin` files also contain third-party code, under its own licences:
M5Unified and M5GFX (MIT, © M5Stack) · LovyanGFX (FreeBSD, © lovyan03) · efont (3-clause BSD, © The Electronic Font Open Laboratory) ·
Arduino core for ESP32 (LGPL 2.1, © Espressif) · ESP-IDF (Apache 2.0, © Espressif) and the libraries it includes.
