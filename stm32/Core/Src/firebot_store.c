/* firebot_store.c - settings kept in the last two flash pages ("EEPROM" for STM32F103).
 * Two pages are used in turn, so a power cut while saving keeps the previous settings. */
#include <string.h>
#include "firebot_internal.h"

const ParamInfo PARAM_INFO[PARAM_COUNT] = {
#define X_INFO(id, n, d, lo, hi) {n, d, lo, hi},
  PARAM_LIST(X_INFO)
#undef X_INFO
};

#define STORE_MAGIC 0x46423230U                 /* "FB20" */
typedef struct { uint32_t magic, seq, count; float v[PARAM_COUNT]; uint32_t crc; } Record;
_Static_assert(sizeof(Record) <= FB_FLASH_PAGE_BYTES && sizeof(Record) % 4 == 0, "settings do not fit in one page");

static uint32_t crc32(const void *data, uint32_t n) {
  const uint8_t *d = (const uint8_t *)data;
  uint32_t c = 0xFFFFFFFFU;
  while (n--) { c ^= *d++; for (int i = 0; i < 8; i++) c = (c >> 1) ^ (0xEDB88320U & (0U - (c & 1U))); }
  return ~c;
}
static bool valid(const Record *r) {
  return r->magic == STORE_MAGIC && r->count == PARAM_COUNT && r->crc == crc32(r, sizeof(Record) - 4);
}
static const Record *newest(void) {
  const Record *a = (const Record *)FB_FLASH_PAGE_A, *b = (const Record *)FB_FLASH_PAGE_B;
  bool va = valid(a), vb = valid(b);
  if (va && vb) return (int32_t)(a->seq - b->seq) > 0 ? a : b;
  return va ? a : vb ? b : 0;
}

void defaultParams(void) { for (int i = 0; i < PARAM_COUNT; i++) prm[i] = PARAM_INFO[i].def; }

bool loadParams(void) {
  defaultParams();
  const Record *r = newest();
  if (!r) return false;
  for (int i = 0; i < PARAM_COUNT; i++) {
    float v = r->v[i];
    if (v >= PARAM_INFO[i].lo && v <= PARAM_INFO[i].hi) prm[i] = v;
  }
  return true;
}

/* the program image must not reach into the settings pages */
static bool pagesFree(void) {
#ifdef FB_HOST_TEST
  return true;
#else
  extern uint32_t _sidata, _sdata, _edata;
  uint32_t end = (uint32_t)&_sidata + ((uint32_t)&_edata - (uint32_t)&_sdata);
  return end <= FB_FLASH_PAGE_A;
#endif
}

bool saveParams(void) {                          /* stalls the CPU about 40 ms: only when not driving */
  static Record rec;
  if (!pagesFree()) return false;
  const Record *old = newest();
  if (old && memcmp(old->v, prm, sizeof(rec.v)) == 0) return true;       /* unchanged: no flash wear */
  uint32_t page = (old == (const Record *)FB_FLASH_PAGE_A) ? FB_FLASH_PAGE_B : FB_FLASH_PAGE_A;
  rec.magic = STORE_MAGIC; rec.seq = old ? old->seq + 1U : 1U; rec.count = PARAM_COUNT;
  memcpy(rec.v, prm, sizeof(rec.v));
  rec.crc = crc32(&rec, sizeof(Record) - 4);

  FLASH_EraseInitTypeDef erase = {0};
  uint32_t pageError = 0;
  erase.TypeErase = FLASH_TYPEERASE_PAGES;
  erase.PageAddress = page;
  erase.NbPages = 1;
  HAL_FLASH_Unlock();
  bool ok = HAL_FLASHEx_Erase(&erase, &pageError) == HAL_OK;
  const uint32_t *w = (const uint32_t *)&rec;
  for (uint32_t i = 0; ok && i < sizeof(Record) / 4; i++)
    ok = HAL_FLASH_Program(FLASH_TYPEPROGRAM_WORD, page + 4U * i, w[i]) == HAL_OK;
  HAL_FLASH_Lock();
  return ok && valid((const Record *)page);
}
