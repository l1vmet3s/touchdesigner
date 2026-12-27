#pragma once
// USB-C sin la clase de Arduino, que mete cada byte en una cola y tira lo que no cabe. Aquí se copian paquetes enteros y, si el
// búfer se llena, el paquete se queda en el USB y el ordenador espera: no se pierde nada.
#include <Arduino.h>
#include <esp_intr_alloc.h>
#include <hal/usb_serial_jtag_ll.h>

struct UsbLink {
  static const uint32_t RX = 65536, TX = 8192;      // potencias de 2
  uint8_t *rx = nullptr, *tx = nullptr;
  volatile uint32_t rh = 0, rt = 0, th = 0, tt = 0;
  volatile bool full = false, stuck = false;        // stuck: nadie lee al otro lado; se tira lo que haya que enviar
  uint32_t wait = 10;
  portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;

  static void IRAM_ATTR isr(void *arg) {
    UsbLink &u = *(UsbLink *)arg;
    uint32_t st = usb_serial_jtag_ll_get_intsts_mask();
    if (st & USB_SERIAL_JTAG_INTR_SERIAL_OUT_RECV_PKT) {
      uint32_t h = u.rh;
      if (RX - (h - u.rt) < 64) { u.full = true; usb_serial_jtag_ll_disable_intr_mask(USB_SERIAL_JTAG_INTR_SERIAL_OUT_RECV_PKT); }
      else {
        usb_serial_jtag_ll_clr_intsts_mask(USB_SERIAL_JTAG_INTR_SERIAL_OUT_RECV_PKT);
        for (int n = 0; n < 64 && usb_serial_jtag_ll_rxfifo_data_available(); n++) u.rx[h++ & (RX - 1)] = USB_SERIAL_JTAG.ep1.rdwr_byte;
        u.rh = h;
      }
    }
    if (st & USB_SERIAL_JTAG_INTR_SERIAL_IN_EMPTY) {
      portENTER_CRITICAL_ISR(&u.mux);
      u.stuck = false;
      usb_serial_jtag_ll_clr_intsts_mask(USB_SERIAL_JTAG_INTR_SERIAL_IN_EMPTY);
      if (u.th == u.tt) usb_serial_jtag_ll_disable_intr_mask(USB_SERIAL_JTAG_INTR_SERIAL_IN_EMPTY);
      else for (int n = 0; n < 64 && u.tt != u.th && usb_serial_jtag_ll_txfifo_writable(); n++) { USB_SERIAL_JTAG.ep1.rdwr_byte = u.tx[u.tt & (TX - 1)]; u.tt = u.tt + 1; }
      usb_serial_jtag_ll_txfifo_flush();            // con el búfer vacío, cierra un último paquete de 64
      portEXIT_CRITICAL_ISR(&u.mux);
    }
  }
  bool begin() {
    rx = (uint8_t *)heap_caps_malloc(RX, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    tx = (uint8_t *)heap_caps_malloc(TX, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    if (!rx || !tx) return false;
    USB_SERIAL_JTAG.conf0.phy_sel = 0; USB_SERIAL_JTAG.conf0.pad_pull_override = 0;
    USB_SERIAL_JTAG.conf0.dp_pullup = 1; USB_SERIAL_JTAG.conf0.usb_pad_enable = 1;
    usb_serial_jtag_ll_disable_intr_mask(USB_SERIAL_JTAG_LL_INTR_MASK);
    esp_err_t e = esp_intr_alloc(ETS_USB_SERIAL_JTAG_INTR_SOURCE, ESP_INTR_FLAG_LEVEL3 | ESP_INTR_FLAG_IRAM, isr, this, nullptr);
    usb_serial_jtag_ll_ena_intr_mask(USB_SERIAL_JTAG_INTR_SERIAL_OUT_RECV_PKT);
    return e == ESP_OK;
  }
  int available() { return rh - rt; }
  size_t read(uint8_t *b, size_t n) {
    uint32_t t = rt, at = t & (RX - 1);
    n = min(min((uint32_t)n, rh - t), RX - at);
    memcpy(b, rx + at, n);
    __sync_synchronize();
    rt = t + n;
    if (full && RX - (rh - rt) >= 4096) { full = false; usb_serial_jtag_ll_ena_intr_mask(USB_SERIAL_JTAG_INTR_SERIAL_OUT_RECV_PKT); }
    return n;
  }
  int read() { uint8_t c; return read(&c, 1) ? c : -1; }
  size_t write(const uint8_t *b, size_t n) {
    size_t done = 0; uint32_t t = millis();
    while (done < n && !stuck) {
      portENTER_CRITICAL(&mux);
      uint32_t k = min((uint32_t)(n - done), TX - (th - tt));
      for (uint32_t i = 0; i < k; i++) tx[(th + i) & (TX - 1)] = b[done + i];
      th = th + k;
      usb_serial_jtag_ll_ena_intr_mask(USB_SERIAL_JTAG_INTR_SERIAL_IN_EMPTY);
      portEXIT_CRITICAL(&mux);
      done += k;
      if (k) t = millis();
      else if (millis() - t > wait) { portENTER_CRITICAL(&mux); tt = th; stuck = true; portEXIT_CRITICAL(&mux); }
      else delay(1);
    }
    return done;
  }
  void printf(const char *f, ...) {
    char b[256]; va_list a; va_start(a, f); int n = vsnprintf(b, sizeof(b), f, a); va_end(a);
    if (n > 0) write((uint8_t *)b, min(n, (int)sizeof(b) - 1));
  }
  void setTxTimeoutMs(uint32_t ms) { wait = ms; }
} Usb;
