// VPT | Pad — прошивка RP2040 (Arduino-Pico core)
//
// ПАМ'ЯТЬ ПЛАТИ. У флеші (EEPROM, 4 КБ) зберігаються до 8 профілів, бібліотека макросів,
// режими Smart Dial і профіль, з якого плата стартує. Тож без програми (ПК вимкнено,
// макропад перепідключили) все працює так, як налаштовано в програмі: кнопки, утримання,
// подвійні натискання, крутилки, перемикання профілів, макроси. Без програми не працює лише
// те, що фізично потребує ПК: запуск програм і сайтів, мікшер, мут мікрофона, яскравість
// зовнішніх моніторів, YouTube, введення тексту не латиницею.
//
// Кожна прив'язка має позначку FLAG_PC: "коли програма підключена — подію обробляє ПК"
// (у програми є повніша версія дії, напр. макрос з рухом миші). Без програми ту саму дію
// виконує плата. Прив'язка типу SERIAL — дія, яку вміє лише ПК (без програми — нічого).
//
// Протокол Serial (115200, рядки, завершені '\n'):
//   ПК -> плата:
//     PING_VPT_MACROPAD                -> PONG_VPT_MACROPAD_V1
//     PROTO:<n>                        -> PROTO_OK:<n>:FW=<версія>[:P=<профілів>:M=<байт макросів>:C=<активний>][:RST=WDT]
//   v3 (програма ≥ 1.3) — вся конфігурація:
//     CFG_COUNT:<n>                    кількість профілів у пам'яті (1..8)
//     CFG_PROFILE:<i>:<hex>            профіль i (ProfileConfig, 244 байти)
//     CFG_TEMP:<hex>                   тимчасовий профіль (лише в RAM, для профілів понад 8)
//     CFG_MACROS_BEGIN                 очистити бібліотеку макросів
//     CFG_MACRO:<id>:<режим>:<цикл мс>:<hex байткоду>
//     CFG_ACTIVE:<i>[:<1|0>]           з якого профілю стартувати без програми; 1 — завжди з нього
//                                      (перемикання кнопками без програми не запам'ятовується)
//     CFG_SAVE                         записати у флеш (без змін — без стирання) -> CFG_SAVED
//     PROFILE:<i>:<1|0>                зробити профіль активним (1 — запам'ятати як стартовий); 255 = тимчасовий
//     ENC_MODE:<e>:<m>                 режим Smart Dial енкодера e
//   v1/v2 (старі програми) — діє на активний профіль:
//     SET_KEY:BTN_x:[TAP|DTAP|HOLD]:<spec>, SET_KEY:ENC_x_SW:..., SET_KEY:ENC_x_L|R:<spec>
//     SAVE_EEPROM -> EEPROM_SAVED, LOAD_EEPROM, RESET_HW, ENTER_BOOTLOADER
//     <spec> = NONE | SERIAL | HID_KEY:<mods>:<key> | HID_MOUSE:<1..7> | HID_MEDIA:<1..8>
//              | PROFILE:<op>:<i> | MACRO:<id> | ENC_MODE:<e>   [+PC]
//   плата -> ПК:
//     BTN_x_PRESSED / BTN_x_RELEASED / ENC_x_SW_PRESSED / ..., ENC_x_LEFT / ENC_x_RIGHT
//   v2+: суфікс ":HW" — подію вже виконала плата; BTN_x_FIRED:TAP|DTAP|HOLD — спрацював слот;
//        ":A<1..5>" у подіях енкодера — прискорення, виміряне на платі.
//
// Коли програма закриває порт (вихід, збій, сон ПК), плата перечитує конфігурацію з флешу
// і повертається до стартового профілю — так само, як після перепідключення кабелю.

#include <Arduino.h>
#ifdef USB
#undef USB
#endif
#include <USB.h>
#include <Keyboard.h>
#include <KeyboardLayout.h>
#include <Mouse.h>
#include <EEPROM.h>
#include <string.h>
#include <stdlib.h>

#define FW_VERSION "1.3.0"
const uint8_t PROTO_MAX = 3;

const int NUM_BTNS = 12;  // 0..8 = BTN_1..9, 9..11 = ENC_1_SW..ENC_3_SW
const int NUM_ENC  = 3;

// Піни 9 основних кнопок (BTN_1 .. BTN_9)
const int buttonPins[9] = {20, 22, 12, 19, 27, 13, 18, 17, 14};

// Піни 3 енкодерів EC11 та їхніх кнопок (ENC_1 .. ENC_3)
const int encCLKPins[NUM_ENC] = {4, 8, 11};
const int encDTPins[NUM_ENC]  = {26, 7, 10};
const int encSWPins[NUM_ENC]  = {2, 6, 9};

// Таблиця переходів квадратурного енкодера EC11 (код Грея)
const int8_t ENC_TABLE[16] = {
   0,  1, -1,  0,
  -1,  0,  0,  1,
   1,  0,  0, -1,
   0, -1,  1,  0
};

// "Швидкий" debounce: зміну стану приймаємо, щойно сигнал стабільний DEBOUNCE_CONFIRM_MS
// (короткі завади відсіюються), а брязкіт контактів після цього гасимо блокуванням
// DEBOUNCE_LOCKOUT_MS.
const unsigned long DEBOUNCE_CONFIRM_MS = 2;
const unsigned long DEBOUNCE_LOCKOUT_MS = 20;
const unsigned long HOLD_TIME_MS   = 300;
const unsigned long DTAP_WINDOW_MS = 220;
const unsigned long TAP_RELEASE_MS = 8;
const int MAX_ENC_STEPS_PER_LOOP   = 16;
// Перемикання профілю кнопкою записує "стартовий профіль" у флеш не одразу, а через
// цей час — кілька перемикань поспіль дають один запис (ресурс флешу).
const unsigned long PROFILE_SAVE_DELAY_MS = 3000;
// Апаратний watchdog: якщо loop() не виконується 5 с (зависання), плата перезапускається.
const uint32_t WDT_TIMEOUT_MS      = 5000;
bool bootByWatchdog = false;

// Типи дій
enum ActionType : uint8_t {
  ACT_SERIAL    = 0, // Дію виконує лише програма на ПК (без неї — нічого)
  ACT_NONE      = 1, // Не призначено
  ACT_HID_KEY   = 2, // Клавіша + модифікатори (param1 = mod mask, param2 = keycode)
  ACT_HID_MOUSE = 3, // Миша (param1: 1 ліва, 2 права, 3 середня, 4/5 колесо, 6 назад, 7 вперед)
  ACT_HID_MEDIA = 4, // Медіа (param1 = код, див. getMediaUsageCode)
  ACT_PROFILE   = 5, // Профіль (param1 = ProfileOp, param2 = номер профілю для GOTO/HOLD)
  ACT_MACRO     = 6, // Макрос з бібліотеки плати (param1 = id)
  ACT_ENC_MODE  = 7  // Наступний режим Smart Dial енкодера (param1 = 0..2)
};
const uint8_t ACT_TYPE_MAX = ACT_ENC_MODE;
// Коли програма підключена — подію обробляє ПК (у нього повніша версія тієї самої дії)
const uint8_t FLAG_PC = 0x01;

enum ProfileOp : uint8_t { PROF_NEXT = 1, PROF_PREV = 2, PROF_GOTO = 3, PROF_HOLD = 4 };
enum SlotIdx : uint8_t { SLOT_TAP = 0, SLOT_DTAP = 1, SLOT_HOLD = 2 };
const char *const SLOT_NAMES[3] = {"TAP", "DTAP", "HOLD"};

struct HidBinding {
  uint8_t type;
  uint8_t param1;
  uint8_t param2;
  uint8_t flags;
};

// ---------------- Конфігурація у флеші ----------------
const int MAX_PROFILES  = 8;
const int MAX_ENC_MODES = 4;
const uint8_t TEMP_PROFILE = 255;     // тимчасовий профіль (номер > 8, поки працює програма)

struct ProfileConfig {
  HidBinding buttons[NUM_BTNS][3];             // 12 кнопок x (TAP, DTAP, HOLD)
  HidBinding enc[NUM_ENC][MAX_ENC_MODES][2];   // енкодер x режим Smart Dial x (LEFT, RIGHT)
  uint8_t encModeCount[NUM_ENC];
  uint8_t reserved;
};
static_assert(sizeof(ProfileConfig) == 244, "ProfileConfig must be 244 bytes (як у програмі)");

const int MAX_MACROS      = 32;
const int MACRO_POOL_SIZE = 1600;
const int MACRO_MAX_LEN   = 240;
enum MacroMode : uint8_t { MM_ONESHOT = 0, MM_HELD = 1, MM_TOGGLE = 2 };
enum MacroOp : uint8_t { MOP_END = 0, MOP_PRESS = 1, MOP_RELEASE = 2, MOP_TAP = 3, MOP_DELAY = 4 };

struct MacroEntry {
  uint16_t offset;
  uint8_t len;
  uint8_t mode;
  uint16_t cycleMs;
};

struct StoredConfig {
  uint32_t magic;
  uint8_t version;
  uint8_t profileCount;
  uint8_t activeProfile;   // стартовий профіль (без програми)
  uint8_t macroCount;
  ProfileConfig profiles[MAX_PROFILES];
  MacroEntry macros[MAX_MACROS];
  uint16_t poolUsed;
  uint8_t fixedStart;      // 1 — завжди стартувати з activeProfile (інакше — з останнього вибраного)
  uint8_t reserved2;
  uint8_t pool[MACRO_POOL_SIZE];
};
const int EEPROM_SIZE = 4096;
static_assert(sizeof(StoredConfig) <= EEPROM_SIZE, "конфігурація не вміщається в EEPROM");

const uint32_t CFG_MAGIC    = 0x56505434; // "VPT4"
const uint8_t  CFG_VERSION  = 1;
const uint32_t LEGACY_MAGIC = 0x56505433; // "VPT3" — прошивки до 1.2 (один профіль)

// Формат прошивок ≤1.2: переноситься в профіль 1 при першому запуску 1.3
struct LegacyConfig {
  uint32_t magic;
  HidBinding buttons[NUM_BTNS][3];
  HidBinding encoders[NUM_ENC][2];
};

// Усі типи оголошено ДО першої функції: Arduino IDE сама вставляє оголошення (прототипи)
// всіх функцій перед першою функцією скетчу, і типи з їхніх параметрів мають бути вже відомі.

// Знімок налаштувань кнопки на момент натискання: відпускається саме те, що натиснули,
// навіть якщо профіль змінився під час утримання.
struct PressContext {
  bool serialMode;          // true — кнопку повністю обробляє ПК
  HidBinding slots[3];
  uint8_t holdPrev;         // профіль, до якого повернутись після "утримання шару" (0xFF — немає)
};

// Неблокуюча черга відпускання клавіш
struct PendingTapRelease {
  bool active;
  HidBinding binding;
  unsigned long releaseAt;
};
const int PENDING_SLOTS = 8;

// Макрос, що виконується
const int MAX_RUNNING_MACROS = 4;
const int MACRO_MAX_HELD = 8;
struct MacroRun {
  bool active;
  uint8_t id;
  int8_t btn;
  bool loop;
  uint16_t pc;
  unsigned long waitUntil;
  bool tapRelease;
  HidBinding tapBinding;
  HidBinding held[MACRO_MAX_HELD];
  uint8_t heldCount;
};

StoredConfig cfg;
ProfileConfig tempProfile;           // профіль понад 8 (лише в RAM)
uint8_t curProfile = 0;              // активний профіль
uint8_t encMode[NUM_ENC];            // поточний режим Smart Dial
bool profileSavePending = false;
unsigned long profileSaveAt = 0;

// Ядро arduino-pico за замовчуванням опитує HID раз на 10 мс, а кожен звіт чекає,
// поки хост забере попередній. 1 мс — стандарт для клавіатур/мишей Full-Speed USB.
int usb_hid_poll_interval = 1;

static inline bool isHidType(uint8_t t) {
  return t == ACT_HID_KEY || t == ACT_HID_MOUSE || t == ACT_HID_MEDIA;
}

static inline bool isActionable(uint8_t t) {
  return isHidType(t) || t == ACT_PROFILE || t == ACT_MACRO || t == ACT_ENC_MODE;
}

static inline bool isPcSlot(const HidBinding &b) {
  return b.type == ACT_SERIAL || (b.flags & FLAG_PC);
}

static inline bool sameBinding(const HidBinding &a, const HidBinding &b) {
  return a.type == b.type && a.param1 == b.param1 && a.param2 == b.param2;
}

ProfileConfig &cur() {
  if (curProfile == TEMP_PROFILE) return tempProfile;
  return cfg.profiles[curProfile < cfg.profileCount ? curProfile : 0];
}

// Програма тримає порт відкритим -> події з FLAG_PC/SERIAL обробляє вона
static inline bool hostHandles() {
  return (bool)Serial;
}

// ---------------- Стан кнопок ----------------
bool lastReadings[NUM_BTNS];
bool btnStates[NUM_BTNS];
unsigned long lastDebounceTimes[NUM_BTNS];   // коли сигнал востаннє змінився
unsigned long lastAcceptedTimes[NUM_BTNS];   // коли востаннє прийняли зміну стану

// Машина станів Multi-Tap
unsigned long pressStartTime[NUM_BTNS];
unsigned long lastReleaseTime[NUM_BTNS];
uint8_t tapCount[NUM_BTNS];
bool holdTriggered[NUM_BTNS];
bool fastPathActive[NUM_BTNS];

PressContext pressCtx[NUM_BTNS];

// ---------------- Енкодери (обробка в перериваннях) ----------------
volatile uint8_t encIsrState[NUM_ENC];
volatile int8_t  encIsrDelta[NUM_ENC];
volatile int16_t encSteps[NUM_ENC];   // накопичені клацання: + праворуч, - ліворуч
volatile uint32_t encLastDetentMs[NUM_ENC];
volatile int8_t   encLastDir[NUM_ENC];
volatile uint32_t encMinInterval[NUM_ENC];  // мінімальний інтервал між клацаннями з останньої обробки

static inline uint8_t readEncPins(int idx) {
  return (digitalRead(encCLKPins[idx]) ? 1 : 0) | (digitalRead(encDTPins[idx]) ? 2 : 0);
}

static void encoderIsr(int idx) {
  uint8_t s = readEncPins(idx);
  uint8_t prev = encIsrState[idx];
  if (s == prev) return;
  int8_t d = encIsrDelta[idx] + ENC_TABLE[(prev << 2) | s];
  encIsrState[idx] = s;
  if (s == 3) { // фіксоване положення (detent)
    int8_t dir = (d >= 2) ? 1 : (d <= -2) ? -1 : 0;
    if (dir != 0) {
      uint32_t now = millis();
      // Зміна напрямку — це не "швидке обертання", інтервал не рахуємо
      uint32_t dt = (dir == encLastDir[idx]) ? (now - encLastDetentMs[idx]) : 0xFFFFFFFFu;
      encLastDetentMs[idx] = now;
      encLastDir[idx] = dir;
      if (dt < encMinInterval[idx]) encMinInterval[idx] = dt;
      encSteps[idx] += dir;
    }
    d = 0;
  }
  encIsrDelta[idx] = d;
}

void isrEnc0() { encoderIsr(0); }
void isrEnc1() { encoderIsr(1); }
void isrEnc2() { encoderIsr(2); }
void (*const ENC_ISRS[NUM_ENC])() = {isrEnc0, isrEnc1, isrEnc2};

// ---------------- Неблокуюча черга відпускання ----------------
PendingTapRelease pendingReleases[PENDING_SLOTS];

// ---------------- Макроси ----------------
MacroRun macroRuns[MAX_RUNNING_MACROS];

// ---------------- Serial ----------------
char rxBuf[600];   // найдовший рядок — CFG_PROFILE (~500 символів)
size_t rxLen = 0;
bool rxOverflow = false;
uint8_t protoLevel = 1;
bool hostWasOpen = false;

uint16_t getMediaUsageCode(uint8_t mediaId) {
  switch (mediaId) {
    case 1: return 0x00CD; // Play / Pause
    case 2: return 0x00B5; // Next Track
    case 3: return 0x00B6; // Previous Track
    case 4: return 0x00E2; // Mute
    case 5: return 0x00E9; // Volume Up
    case 6: return 0x00EA; // Volume Down
    case 7: return 0x006F; // Display Brightness Up (екрани ноутбуків)
    case 8: return 0x0070; // Display Brightness Down
    default: return 0;
  }
}

// Профілі "з коробки" (ті самі, що стандартні профілі програми; тест tests/test_profiles.py
// перевіряє збіг): нова плата працює одразу, а утримання нижньої крутилки перемикає профіль.
const int DEFAULT_PROFILE_COUNT = 3;
const char *const DEFAULT_BUTTON_SPECS[DEFAULT_PROFILE_COUNT][NUM_BTNS][3] = {
  { // 1. Медіа
    {"HID_MEDIA:3", "NONE", "NONE"},       // BTN_1    Попередній трек
    {"HID_MEDIA:1", "NONE", "NONE"},       // BTN_2    Play / Pause
    {"HID_MEDIA:2", "NONE", "NONE"},       // BTN_3    Наступний трек
    {"HID_KEY:8:101", "NONE", "NONE"},     // BTN_4    Провідник (Win+E)
    {"SERIAL", "NONE", "NONE"},            // BTN_5    Мут мікрофона — лише з програмою
    {"HID_KEY:10:115", "NONE", "NONE"},    // BTN_6    Скріншот (Win+Shift+S)
    {"HID_KEY:8:100", "NONE", "NONE"},     // BTN_7    Згорнути вікна (Win+D)
    {"HID_KEY:3:177", "NONE", "NONE"},     // BTN_8    Диспетчер завдань (Ctrl+Shift+Esc)
    {"HID_KEY:8:108", "NONE", "NONE"},     // BTN_9    Блокування ПК (Win+L)
    {"HID_MOUSE:3", "NONE", "NONE"},       // ENC_1_SW Середня кнопка миші
    {"HID_KEY:1:48", "NONE", "NONE"},      // ENC_2_SW Масштаб 100% (Ctrl+0)
    {"HID_MEDIA:4", "NONE", "PROFILE:1:0+PC"},  // ENC_3_SW Мут; утримання — наступний профіль
  },
  { // 2. NumPad
    {"HID_KEY:0:231", "NONE", "NONE"},     // BTN_1 Num 7
    {"HID_KEY:0:232", "NONE", "NONE"},     // BTN_2 Num 8
    {"HID_KEY:0:233", "NONE", "NONE"},     // BTN_3 Num 9
    {"HID_KEY:0:228", "NONE", "NONE"},     // BTN_4 Num 4
    {"HID_KEY:0:229", "NONE", "NONE"},     // BTN_5 Num 5
    {"HID_KEY:0:230", "NONE", "NONE"},     // BTN_6 Num 6
    {"HID_KEY:0:225", "NONE", "NONE"},     // BTN_7 Num 1
    {"HID_KEY:0:226", "NONE", "NONE"},     // BTN_8 Num 2
    {"HID_KEY:0:227", "NONE", "NONE"},     // BTN_9 Num 3
    {"HID_KEY:0:234", "NONE", "HID_KEY:0:235"},  // ENC_1_SW Num 0 / утримання Num .
    {"HID_KEY:0:224", "NONE", "HID_KEY:0:223"},  // ENC_2_SW Num Enter / утримання Num +
    {"HID_KEY:0:178", "NONE", "PROFILE:1:0+PC"}, // ENC_3_SW Backspace / утримання — профіль
  },
  { // 3. Офіс і браузер
    {"HID_KEY:1:99", "NONE", "NONE"},      // BTN_1 Ctrl+C
    {"HID_KEY:1:118", "NONE", "NONE"},     // BTN_2 Ctrl+V
    {"HID_KEY:1:120", "NONE", "NONE"},     // BTN_3 Ctrl+X
    {"HID_KEY:1:122", "NONE", "NONE"},     // BTN_4 Ctrl+Z
    {"HID_KEY:1:121", "NONE", "NONE"},     // BTN_5 Ctrl+Y
    {"HID_KEY:1:115", "NONE", "NONE"},     // BTN_6 Ctrl+S
    {"HID_KEY:1:97", "NONE", "NONE"},      // BTN_7 Ctrl+A
    {"HID_KEY:1:102", "NONE", "NONE"},     // BTN_8 Ctrl+F
    {"HID_KEY:4:179", "NONE", "NONE"},     // BTN_9 Alt+Tab
    {"HID_MOUSE:3", "NONE", "NONE"},       // ENC_1_SW Середня кнопка миші
    {"HID_KEY:1:116", "NONE", "HID_KEY:1:119"},  // ENC_2_SW Нова вкладка / утримання — закрити
    {"HID_MEDIA:4", "NONE", "PROFILE:1:0+PC"},   // ENC_3_SW Мут / утримання — профіль
  },
};
const char *const DEFAULT_ENCODER_SPECS[DEFAULT_PROFILE_COUNT][NUM_ENC][2] = {
  { {"HID_MOUSE:4", "HID_MOUSE:5"},        // ENC_1 прокрутка
    {"HID_KEY:1:45", "HID_KEY:1:61"},      // ENC_2 масштаб (Ctrl- / Ctrl=)
    {"HID_MEDIA:6", "HID_MEDIA:5"} },      // ENC_3 гучність
  { {"HID_KEY:0:216", "HID_KEY:0:215"},    // ENC_1 стрілки ← →
    {"HID_KEY:0:218", "HID_KEY:0:217"},    // ENC_2 стрілки ↑ ↓
    {"HID_MEDIA:6", "HID_MEDIA:5"} },      // ENC_3 гучність
  { {"HID_MOUSE:4", "HID_MOUSE:5"},        // ENC_1 прокрутка
    {"HID_KEY:3:179", "HID_KEY:1:179"},    // ENC_2 вкладки (Ctrl+Shift+Tab / Ctrl+Tab)
    {"HID_MEDIA:6", "HID_MEDIA:5"} },      // ENC_3 гучність
};

HidBinding parseBindingSpec(const char *spec);
void macroStopAll();

void defaultProfile(ProfileConfig &p, int which) {
  memset(&p, 0, sizeof(p));
  for (int b = 0; b < NUM_BTNS; b++)
    for (int sl = 0; sl < 3; sl++) p.buttons[b][sl] = parseBindingSpec(DEFAULT_BUTTON_SPECS[which][b][sl]);
  for (int e = 0; e < NUM_ENC; e++) {
    for (int m = 0; m < MAX_ENC_MODES; m++) {
      p.enc[e][m][0] = {ACT_NONE, 0, 0, 0};
      p.enc[e][m][1] = {ACT_NONE, 0, 0, 0};
    }
    for (int d = 0; d < 2; d++) p.enc[e][0][d] = parseBindingSpec(DEFAULT_ENCODER_SPECS[which][e][d]);
    p.encModeCount[e] = 1;
  }
}

void emptyProfile(ProfileConfig &p) {
  memset(&p, 0, sizeof(p));
  for (int b = 0; b < NUM_BTNS; b++)
    for (int sl = 0; sl < 3; sl++) p.buttons[b][sl] = {ACT_NONE, 0, 0, 0};
  for (int e = 0; e < NUM_ENC; e++)
    for (int m = 0; m < MAX_ENC_MODES; m++) {
      p.enc[e][m][0] = {ACT_NONE, 0, 0, 0};
      p.enc[e][m][1] = {ACT_NONE, 0, 0, 0};
    }
}

void resetDefaultConfig() {
  memset(&cfg, 0, sizeof(cfg));
  cfg.magic = CFG_MAGIC;
  cfg.version = CFG_VERSION;
  cfg.profileCount = DEFAULT_PROFILE_COUNT;
  cfg.activeProfile = 0;
  for (int i = 0; i < MAX_PROFILES; i++) {
    if (i < DEFAULT_PROFILE_COUNT) defaultProfile(cfg.profiles[i], i);
    else emptyProfile(cfg.profiles[i]);
  }
}

static bool isValidBinding(const HidBinding &b) {
  if (b.type > ACT_TYPE_MAX || (b.flags & ~FLAG_PC)) return false;
  switch (b.type) {
    case ACT_HID_KEY:   return b.param1 <= 15;
    case ACT_HID_MOUSE: return b.param1 >= 1 && b.param1 <= 7;
    case ACT_HID_MEDIA: return getMediaUsageCode(b.param1) != 0;
    case ACT_PROFILE:   return b.param1 >= PROF_NEXT && b.param1 <= PROF_HOLD && b.param2 < MAX_PROFILES;
    case ACT_MACRO:     return b.param1 < MAX_MACROS;
    case ACT_ENC_MODE:  return b.param1 < NUM_ENC;
    default:            return true;
  }
}

static bool isValidProfile(const ProfileConfig &p) {
  for (int b = 0; b < NUM_BTNS; b++)
    for (int s = 0; s < 3; s++)
      if (!isValidBinding(p.buttons[b][s])) return false;
  for (int e = 0; e < NUM_ENC; e++) {
    if (p.encModeCount[e] > MAX_ENC_MODES) return false;
    for (int m = 0; m < MAX_ENC_MODES; m++)
      for (int d = 0; d < 2; d++)
        if (!isValidBinding(p.enc[e][m][d])) return false;
  }
  return true;
}

bool isValidMacroCode(const uint8_t *code, int len);

static bool isValidConfig(const StoredConfig &c) {
  if (c.magic != CFG_MAGIC || c.version != CFG_VERSION) return false;
  if (c.profileCount < 1 || c.profileCount > MAX_PROFILES || c.activeProfile >= c.profileCount) return false;
  if (c.macroCount > MAX_MACROS || c.poolUsed > MACRO_POOL_SIZE || c.fixedStart > 1) return false;
  for (int i = 0; i < c.profileCount; i++)
    if (!isValidProfile(c.profiles[i])) return false;
  for (int i = 0; i < MAX_MACROS; i++) {
    const MacroEntry &m = c.macros[i];
    if (m.len == 0) continue;
    if (m.offset + m.len > c.poolUsed || m.mode > MM_TOGGLE || !isValidMacroCode(c.pool + m.offset, m.len)) return false;
  }
  return true;
}

void resetRuntimeState() {
  macroStopAll();
  for (int i = 0; i < NUM_BTNS; i++) pressCtx[i].holdPrev = 0xFF;
  for (int e = 0; e < NUM_ENC; e++) encMode[e] = 0;
  curProfile = cfg.activeProfile < cfg.profileCount ? cfg.activeProfile : 0;
  profileSavePending = false;
}

// Читає конфігурацію з флешу. persistDefaults=false — лише в оперативну пам'ять.
void loadConfig(bool persistDefaults) {
  EEPROM.get(0, cfg);
  if (!isValidConfig(cfg)) {
    LegacyConfig legacy;
    EEPROM.get(0, legacy);
    bool legacyOk = (legacy.magic == LEGACY_MAGIC);
    for (int b = 0; legacyOk && b < NUM_BTNS; b++)
      for (int s = 0; legacyOk && s < 3; s++) legacyOk = legacy.buttons[b][s].type <= ACT_HID_MEDIA;
    for (int e = 0; legacyOk && e < NUM_ENC; e++)
      for (int d = 0; legacyOk && d < 2; d++) legacyOk = legacy.encoders[e][d].type <= ACT_HID_MEDIA;

    resetDefaultConfig();
    if (legacyOk) {
      // Налаштування з прошивки ≤1.2 стають профілем 1 (решта — стандартні профілі)
      ProfileConfig &p = cfg.profiles[0];
      for (int b = 0; b < NUM_BTNS; b++)
        for (int s = 0; s < 3; s++) { p.buttons[b][s] = legacy.buttons[b][s]; p.buttons[b][s].flags = 0; }
      for (int e = 0; e < NUM_ENC; e++) {
        for (int d = 0; d < 2; d++) { p.enc[e][0][d] = legacy.encoders[e][d]; p.enc[e][0][d].flags = 0; }
        p.encModeCount[e] = 1;
      }
    }
    if (persistDefaults) {
      EEPROM.put(0, cfg);
      EEPROM.commit();
    }
  }
  resetRuntimeState();
}

// EEPROM.put() у arduino-pico сам порівнює дані (memcmp) і commit() не стирає флеш,
// якщо нічого не змінилось.
void saveConfig() {
  cfg.magic = CFG_MAGIC;
  cfg.version = CFG_VERSION;
  EEPROM.put(0, cfg);
  EEPROM.commit();
  profileSavePending = false;
}

const char *getBtnName(int idx) {
  static const char *const NAMES[NUM_BTNS] = {
    "BTN_1", "BTN_2", "BTN_3", "BTN_4", "BTN_5", "BTN_6", "BTN_7", "BTN_8", "BTN_9",
    "ENC_1_SW", "ENC_2_SW", "ENC_3_SW"
  };
  return (idx >= 0 && idx < NUM_BTNS) ? NAMES[idx] : "BTN_?";
}

int parseBtnIndex(const char *name) {
  for (int i = 0; i < NUM_BTNS; i++) {
    if (strcmp(name, getBtnName(i)) == 0) return i;
  }
  return -1;
}

// ---------------- HID ----------------
static uint8_t mouseButtonBit(uint8_t code) {
  switch (code) {
    case 1: return MOUSE_LEFT;
    case 2: return MOUSE_RIGHT;
    case 3: return MOUSE_MIDDLE;
    case 6: return 8;    // кнопка "Назад" (X1)
    case 7: return 16;   // кнопка "Вперед" (X2)
    default: return 0;
  }
}

void pressHid(const HidBinding &b) {
  if (b.type == ACT_HID_KEY) {
    if (b.param1 & 1) Keyboard.press(KEY_LEFT_CTRL);
    if (b.param1 & 2) Keyboard.press(KEY_LEFT_SHIFT);
    if (b.param1 & 4) Keyboard.press(KEY_LEFT_ALT);
    if (b.param1 & 8) Keyboard.press(KEY_LEFT_GUI);
    if (b.param2 != 0) Keyboard.press(b.param2);
  } else if (b.type == ACT_HID_MOUSE) {
    if (b.param1 == 4) Mouse.move(0, 0, 1);
    else if (b.param1 == 5) Mouse.move(0, 0, -1);
    else if (mouseButtonBit(b.param1)) Mouse.press(mouseButtonBit(b.param1));
  } else if (b.type == ACT_HID_MEDIA) {
    uint16_t code = getMediaUsageCode(b.param1);
    if (code != 0) Keyboard.consumerPress(code);
  }
}

void releaseHid(const HidBinding &b) {
  if (b.type == ACT_HID_KEY) {
    if (b.param2 != 0) Keyboard.release(b.param2);
    if (b.param1 & 8) Keyboard.release(KEY_LEFT_GUI);
    if (b.param1 & 4) Keyboard.release(KEY_LEFT_ALT);
    if (b.param1 & 2) Keyboard.release(KEY_LEFT_SHIFT);
    if (b.param1 & 1) Keyboard.release(KEY_LEFT_CTRL);
  } else if (b.type == ACT_HID_MOUSE) {
    if (mouseButtonBit(b.param1)) Mouse.release(mouseButtonBit(b.param1));
  } else if (b.type == ACT_HID_MEDIA) {
    Keyboard.consumerRelease();
  }
}

static inline bool isWheel(const HidBinding &b) {
  return b.type == ACT_HID_MOUSE && (b.param1 == 4 || b.param1 == 5);
}

void releaseAllHid() {
  for (int i = 0; i < PENDING_SLOTS; i++) pendingReleases[i].active = false;
  Keyboard.releaseAll();
  Keyboard.consumerRelease();
  Mouse.release(MOUSE_LEFT);
  Mouse.release(MOUSE_RIGHT);
  Mouse.release(MOUSE_MIDDLE);
  Mouse.release(8);
  Mouse.release(16);
}

void tapHidNonBlocking(const HidBinding &b) {
  if (!isHidType(b.type)) return;
  // Колесо миші не потребує release
  if (isWheel(b)) {
    pressHid(b);
    return;
  }
  // Та сама клавіша ще "висить" від попереднього тапу (швидке обертання енкодера):
  // відпускаємо її зараз, інакше хост побачить одне довге натискання замість двох.
  for (int i = 0; i < PENDING_SLOTS; i++) {
    if (pendingReleases[i].active && sameBinding(pendingReleases[i].binding, b)) {
      releaseHid(pendingReleases[i].binding);
      pendingReleases[i].active = false;
    }
  }
  pressHid(b);
  unsigned long now = millis();
  for (int i = 0; i < PENDING_SLOTS; i++) {
    if (!pendingReleases[i].active) {
      pendingReleases[i] = {true, b, now + TAP_RELEASE_MS};
      return;
    }
  }
  // Усі слоти зайняті — звільняємо найстаріший
  int oldest = 0;
  for (int i = 1; i < PENDING_SLOTS; i++) {
    if ((long)(pendingReleases[i].releaseAt - pendingReleases[oldest].releaseAt) < 0) oldest = i;
  }
  releaseHid(pendingReleases[oldest].binding);
  pendingReleases[oldest] = {true, b, now + TAP_RELEASE_MS};
}

void processPendingReleases() {
  unsigned long now = millis();
  for (int i = 0; i < PENDING_SLOTS; i++) {
    if (pendingReleases[i].active && (long)(now - pendingReleases[i].releaseAt) >= 0) {
      releaseHid(pendingReleases[i].binding);
      pendingReleases[i].active = false;
    }
  }
}

// ---------------- Профілі ----------------
// persist=true — запам'ятати як стартовий (запис у флеш з затримкою, кілька перемикань = один запис)
void switchProfile(uint8_t idx, bool persist) {
  if (idx != TEMP_PROFILE && idx >= cfg.profileCount) return;
  if (idx != curProfile) {
    curProfile = idx;
    for (int e = 0; e < NUM_ENC; e++) encMode[e] = 0;
  }
  if (persist && idx != TEMP_PROFILE && cfg.activeProfile != idx) {
    cfg.activeProfile = idx;
    profileSavePending = true;
    profileSaveAt = millis() + PROFILE_SAVE_DELAY_MS;
  }
}

void profileStep(const HidBinding &b) {
  uint8_t n = cfg.profileCount;
  uint8_t base = (curProfile == TEMP_PROFILE) ? cfg.activeProfile : curProfile;
  bool persist = !cfg.fixedStart;   // запам'ятати як стартовий, якщо стартовий не закріплено
  if (b.param1 == PROF_NEXT) switchProfile((uint8_t)((base + 1) % n), persist);
  else if (b.param1 == PROF_PREV) switchProfile((uint8_t)((base + n - 1) % n), persist);
  else if (b.param1 == PROF_GOTO) switchProfile(b.param2, persist);
}

void cycleEncMode(uint8_t e) {
  if (e >= NUM_ENC) return;
  uint8_t count = cur().encModeCount[e];
  if (count > 1) encMode[e] = (uint8_t)((encMode[e] + 1) % count);
}

// ---------------- Макроси ----------------
bool isValidMacroCode(const uint8_t *code, int len) {
  int pc = 0;
  while (pc < len) {
    uint8_t op = code[pc];
    if (op == MOP_END) return true;
    if (op == MOP_PRESS || op == MOP_RELEASE || op == MOP_TAP) {
      if (pc + 4 > len) return false;
      HidBinding b = {code[pc + 1], code[pc + 2], code[pc + 3], 0};
      if (!isHidType(b.type) || !isValidBinding(b)) return false;
      pc += 4;
    } else if (op == MOP_DELAY) {
      if (pc + 3 > len) return false;
      pc += 3;
    } else {
      return false;
    }
  }
  return true;
}

static void macroTrackPress(MacroRun &r, const HidBinding &b) {
  if (isWheel(b)) return;
  for (int i = 0; i < r.heldCount; i++)
    if (sameBinding(r.held[i], b)) return;
  if (r.heldCount < MACRO_MAX_HELD) r.held[r.heldCount++] = b;
}

static void macroTrackRelease(MacroRun &r, const HidBinding &b) {
  for (int i = 0; i < r.heldCount; i++) {
    if (sameBinding(r.held[i], b)) {
      r.held[i] = r.held[--r.heldCount];
      return;
    }
  }
}

void macroStop(MacroRun &r) {
  if (!r.active) return;
  if (r.tapRelease) releaseHid(r.tapBinding);
  // Відпускаємо все, що макрос лишив затиснутим (щоб не було "залиплих" клавіш)
  for (int i = r.heldCount - 1; i >= 0; i--) releaseHid(r.held[i]);
  r.active = false;
  r.heldCount = 0;
  r.tapRelease = false;
}

void macroStopAll() {
  for (int i = 0; i < MAX_RUNNING_MACROS; i++) macroStop(macroRuns[i]);
}

static MacroRun *findRun(uint8_t id, int btn) {
  for (int i = 0; i < MAX_RUNNING_MACROS; i++)
    if (macroRuns[i].active && macroRuns[i].id == id && macroRuns[i].btn == btn) return &macroRuns[i];
  return nullptr;
}

// isTap — разове спрацювання (слот TAP/DTAP у multi-tap): "поки натиснуто" грає один раз
void macroStart(uint8_t id, int btn, bool isTap) {
  if (id >= MAX_MACROS || cfg.macros[id].len == 0) return;
  const MacroEntry &m = cfg.macros[id];
  MacroRun *running = findRun(id, btn);
  if (running) {
    if (m.mode == MM_TOGGLE) macroStop(*running);
    return;
  }
  for (int i = 0; i < MAX_RUNNING_MACROS; i++) {
    MacroRun &r = macroRuns[i];
    if (r.active) continue;
    r.active = true;
    r.id = id;
    r.btn = (int8_t)btn;
    r.loop = (m.mode == MM_TOGGLE) || (m.mode == MM_HELD && !isTap);
    r.pc = 0;
    r.waitUntil = millis();
    r.tapRelease = false;
    r.heldCount = 0;
    return;
  }
}

void macroRelease(uint8_t id, int btn) {
  if (id >= MAX_MACROS) return;
  if (cfg.macros[id].mode != MM_HELD) return;
  MacroRun *r = findRun(id, btn);
  if (r) macroStop(*r);
}

void processMacros() {
  unsigned long now = millis();
  for (int i = 0; i < MAX_RUNNING_MACROS; i++) {
    MacroRun &r = macroRuns[i];
    int budget = 32;   // не блокуємо цикл (енкодери, watchdog)
    while (r.active && budget-- > 0 && (long)(now - r.waitUntil) >= 0) {
      if (r.tapRelease) {
        releaseHid(r.tapBinding);
        r.tapRelease = false;
        continue;
      }
      const MacroEntry &m = cfg.macros[r.id];
      const uint8_t *code = cfg.pool + m.offset;
      uint8_t op = (r.pc < m.len) ? code[r.pc] : (uint8_t)MOP_END;
      if (op == MOP_PRESS || op == MOP_RELEASE || op == MOP_TAP) {
        HidBinding b = {code[r.pc + 1], code[r.pc + 2], code[r.pc + 3], 0};
        r.pc += 4;
        if (op == MOP_PRESS) { pressHid(b); macroTrackPress(r, b); }
        else if (op == MOP_RELEASE) { releaseHid(b); macroTrackRelease(r, b); }
        else {
          pressHid(b);
          if (!isWheel(b)) {
            r.tapRelease = true;
            r.tapBinding = b;
            r.waitUntil = now + TAP_RELEASE_MS;
          }
        }
      } else if (op == MOP_DELAY) {
        uint16_t ms = (uint16_t)(code[r.pc + 1] | (code[r.pc + 2] << 8));
        r.pc += 3;
        r.waitUntil = now + ms;
      } else {   // END
        if (r.loop) {
          r.pc = 0;
          r.waitUntil = now + (m.cycleMs ? m.cycleMs : 1);
        } else {
          macroStop(r);
        }
      }
    }
  }
}

// ---------------- Виконання дій кнопок ----------------
void actionDown(int btn, PressContext &ctx, const HidBinding &b) {
  if (isHidType(b.type)) {
    pressHid(b);
  } else if (b.type == ACT_PROFILE) {
    if (b.param1 == PROF_HOLD) {
      // Шар (Shift/Fn): поки кнопку тримають — інший профіль
      if (ctx.holdPrev == 0xFF) ctx.holdPrev = curProfile;
      switchProfile(b.param2, false);
    } else {
      profileStep(b);
    }
  } else if (b.type == ACT_MACRO) {
    macroStart(b.param1, btn, false);
  } else if (b.type == ACT_ENC_MODE) {
    cycleEncMode(b.param1);
  }
}

void actionUp(int btn, PressContext &ctx, const HidBinding &b) {
  if (isHidType(b.type)) {
    releaseHid(b);
  } else if (b.type == ACT_PROFILE && b.param1 == PROF_HOLD) {
    if (ctx.holdPrev != 0xFF) {
      switchProfile(ctx.holdPrev, false);
      ctx.holdPrev = 0xFF;
    }
  } else if (b.type == ACT_MACRO) {
    macroRelease(b.param1, btn);
  }
}

void actionTap(int btn, PressContext &ctx, const HidBinding &b) {
  (void)ctx;
  if (isHidType(b.type)) {
    tapHidNonBlocking(b);
  } else if (b.type == ACT_PROFILE) {
    if (b.param1 != PROF_HOLD) profileStep(b);
  } else if (b.type == ACT_MACRO) {
    macroStart(b.param1, btn, true);
  } else if (b.type == ACT_ENC_MODE) {
    cycleEncMode(b.param1);
  }
}

// ---------------- Serial: вивід ----------------
void sendSerialLine(const char *msg) {
  size_t len = strlen(msg);
  if (Serial && Serial.availableForWrite() >= (int)(len + 2)) {
    Serial.write((const uint8_t *)msg, len);
    Serial.write((const uint8_t *)"\r\n", 2);
  }
}

void sendEvent(const char *name, const char *suffix, bool hwHandled, uint8_t accel) {
  char buf[48];
  char accelTag[8] = "";
  if (protoLevel >= 2 && accel > 0) snprintf(accelTag, sizeof(accelTag), ":A%u", (unsigned)accel);
  snprintf(buf, sizeof(buf), "%s%s%s%s", name, suffix, (protoLevel >= 2 && hwHandled) ? ":HW" : "", accelTag);
  sendSerialLine(buf);
}

void sendFired(int idx, int slot) {
  if (protoLevel < 2) return;
  char buf[48];
  snprintf(buf, sizeof(buf), "%s_FIRED:%s", getBtnName(idx), SLOT_NAMES[slot]);
  sendSerialLine(buf);
}

// ---------------- Serial: команди ----------------
static bool parseUint8(const char *s, uint8_t maxVal, uint8_t &out) {
  if (!s || !*s) return false;
  char *end = nullptr;
  long v = strtol(s, &end, 10);
  if (end == s || (*end != '\0' && *end != ':' && *end != '+') || v < 0 || v > maxVal) return false;
  out = (uint8_t)v;
  return true;
}

static bool parseUint16(const char *s, uint16_t &out) {
  if (!s || !*s) return false;
  char *end = nullptr;
  long v = strtol(s, &end, 10);
  if (end == s || (*end != '\0' && *end != ':') || v < 0 || v > 65535) return false;
  out = (uint16_t)v;
  return true;
}

// Невідома/пошкоджена специфікація -> SERIAL (подія піде на ПК, нічого не "загубиться").
// Суфікс "+PC" — прапорець FLAG_PC.
HidBinding parseBindingSpec(const char *spec) {
  while (*spec == ' ') spec++;
  char buf[32];
  size_t n = strlen(spec);
  if (n >= sizeof(buf)) return {ACT_SERIAL, 0, 0, 0};
  memcpy(buf, spec, n + 1);
  uint8_t flags = 0;
  if (n > 3 && strcmp(buf + n - 3, "+PC") == 0) { flags = FLAG_PC; buf[n - 3] = '\0'; }

  HidBinding out = {ACT_SERIAL, 0, 0, 0};
  if (strcmp(buf, "NONE") == 0) return {ACT_NONE, 0, 0, 0};
  if (strcmp(buf, "SERIAL") == 0) return {ACT_SERIAL, 0, 0, 0};
  if (strncmp(buf, "HID_KEY:", 8) == 0) {
    const char *p = buf + 8;
    const char *colon = strchr(p, ':');
    uint8_t mod, key;
    if (colon && parseUint8(p, 15, mod) && parseUint8(colon + 1, 255, key) && (mod != 0 || key != 0))
      out = {ACT_HID_KEY, mod, key, flags};
  } else if (strncmp(buf, "HID_MOUSE:", 10) == 0) {
    uint8_t mb;
    if (parseUint8(buf + 10, 7, mb) && mb >= 1) out = {ACT_HID_MOUSE, mb, 0, flags};
  } else if (strncmp(buf, "HID_MEDIA:", 10) == 0) {
    uint8_t mc;
    if (parseUint8(buf + 10, 255, mc) && getMediaUsageCode(mc) != 0) out = {ACT_HID_MEDIA, mc, 0, flags};
  } else if (strncmp(buf, "PROFILE:", 8) == 0) {
    const char *p = buf + 8;
    const char *colon = strchr(p, ':');
    uint8_t op, idx;
    if (colon && parseUint8(p, PROF_HOLD, op) && op >= PROF_NEXT && parseUint8(colon + 1, MAX_PROFILES - 1, idx))
      out = {ACT_PROFILE, op, idx, flags};
  } else if (strncmp(buf, "MACRO:", 6) == 0) {
    uint8_t id;
    if (parseUint8(buf + 6, MAX_MACROS - 1, id)) out = {ACT_MACRO, id, 0, flags};
  } else if (strncmp(buf, "ENC_MODE:", 9) == 0) {
    uint8_t e;
    if (parseUint8(buf + 9, NUM_ENC - 1, e)) out = {ACT_ENC_MODE, e, 0, flags};
  }
  return out;
}

static int hexNibble(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

// Повертає кількість байтів або -1, якщо рядок не є коректним hex потрібної довжини
static int decodeHex(const char *hex, uint8_t *out, int maxLen) {
  int n = (int)strlen(hex);
  if (n % 2 != 0 || n / 2 > maxLen) return -1;
  for (int i = 0; i < n / 2; i++) {
    int hi = hexNibble(hex[2 * i]), lo = hexNibble(hex[2 * i + 1]);
    if (hi < 0 || lo < 0) return -1;
    out[i] = (uint8_t)((hi << 4) | lo);
  }
  return n / 2;
}

// Старі програми (протокол v1/v2): SET_KEY змінює активний профіль
void handleSetKey(char *rest) {
  char *firstColon = strchr(rest, ':');
  if (!firstColon) return;
  *firstColon = '\0';
  const char *target = rest;
  char *tail = firstColon + 1;
  size_t tlen = strlen(target);
  ProfileConfig &p = cur();

  // Енкодер: ENC_x_L / ENC_x_R (режим Smart Dial 0)
  if (tlen == 7 && strncmp(target, "ENC_", 4) == 0 && target[5] == '_' &&
      (target[6] == 'L' || target[6] == 'R')) {
    int encIdx = target[4] - '1';
    int dir = (target[6] == 'R') ? 1 : 0;
    if (encIdx >= 0 && encIdx < NUM_ENC) {
      p.enc[encIdx][0][dir] = parseBindingSpec(tail);
      if (p.encModeCount[encIdx] == 0) p.encModeCount[encIdx] = 1;
    }
    return;
  }

  int btnIdx = parseBtnIndex(target);
  if (btnIdx < 0) return;

  int slot = SLOT_TAP;
  const char *spec = tail;
  if (strncmp(tail, "TAP:", 4) == 0) { slot = SLOT_TAP; spec = tail + 4; }
  else if (strncmp(tail, "DTAP:", 5) == 0) { slot = SLOT_DTAP; spec = tail + 5; }
  else if (strncmp(tail, "HOLD:", 5) == 0) { slot = SLOT_HOLD; spec = tail + 5; }

  p.buttons[btnIdx][slot] = parseBindingSpec(spec);
}

// CFG_PROFILE:<i>:<hex> / CFG_TEMP:<hex>
void handleCfgProfile(int idx, const char *hex) {
  ProfileConfig tmp;
  if (decodeHex(hex, (uint8_t *)&tmp, sizeof(tmp)) != (int)sizeof(tmp)) return;
  if (!isValidProfile(tmp)) return;
  if (idx == TEMP_PROFILE) {
    tempProfile = tmp;
  } else {
    if (idx < 0 || idx >= MAX_PROFILES) return;
    cfg.profiles[idx] = tmp;
  }
  if (curProfile == idx)
    for (int e = 0; e < NUM_ENC; e++)
      if (encMode[e] >= MAX_ENC_MODES) encMode[e] = 0;
}

// CFG_MACRO:<id>:<mode>:<cycleMs>:<hex>
void handleCfgMacro(char *rest) {
  uint8_t id, mode;
  uint16_t cycle;
  char *p1 = strchr(rest, ':');
  if (!p1) return;
  char *p2 = strchr(p1 + 1, ':');
  if (!p2) return;
  char *p3 = strchr(p2 + 1, ':');
  if (!p3) return;
  *p3 = '\0';
  if (!parseUint8(rest, MAX_MACROS - 1, id) || !parseUint8(p1 + 1, MM_TOGGLE, mode) || !parseUint16(p2 + 1, cycle)) return;
  uint8_t code[MACRO_MAX_LEN];
  int len = decodeHex(p3 + 1, code, MACRO_MAX_LEN);
  if (len <= 0 || !isValidMacroCode(code, len)) return;
  if (cfg.poolUsed + len > MACRO_POOL_SIZE) return;
  memcpy(cfg.pool + cfg.poolUsed, code, len);
  cfg.macros[id] = {cfg.poolUsed, (uint8_t)len, mode, cycle};
  cfg.poolUsed += len;
  if (id + 1 > cfg.macroCount) cfg.macroCount = id + 1;
}

void processSerialCommand(char *cmd) {
  if (strcmp(cmd, "PING_VPT_MACROPAD") == 0) {
    Serial.println("PONG_VPT_MACROPAD_V1");
  } else if (strncmp(cmd, "PROTO:", 6) == 0) {
    int req = atoi(cmd + 6);
    if (req < 1) req = 1;
    protoLevel = (req > PROTO_MAX) ? PROTO_MAX : (uint8_t)req;
    char buf[96];
    char caps[40] = "";
    if (protoLevel >= 3)
      snprintf(caps, sizeof(caps), ":P=%d:M=%d:C=%u", MAX_PROFILES, MACRO_POOL_SIZE,
               (unsigned)(curProfile == TEMP_PROFILE ? cfg.activeProfile : curProfile));
    snprintf(buf, sizeof(buf), "PROTO_OK:%u:FW=%s%s%s", (unsigned)protoLevel, FW_VERSION, caps,
             (bootByWatchdog && protoLevel >= 2) ? ":RST=WDT" : "");
    Serial.println(buf);
    if (protoLevel >= 2) bootByWatchdog = false;  // повідомляємо лише один раз
  } else if (strncmp(cmd, "PROFILE:", 8) == 0) {
    uint8_t idx, persist = 0;
    char *colon = strchr(cmd + 8, ':');
    if (parseUint8(cmd + 8, 255, idx)) {
      if (colon) parseUint8(colon + 1, 1, persist);
      switchProfile(idx, persist == 1);
    }
  } else if (strncmp(cmd, "ENC_MODE:", 9) == 0) {
    uint8_t e, m;
    char *colon = strchr(cmd + 9, ':');
    if (colon && parseUint8(cmd + 9, NUM_ENC - 1, e) && parseUint8(colon + 1, 255, m)) encMode[e] = m;
  } else if (strncmp(cmd, "CFG_PROFILE:", 12) == 0) {
    char *colon = strchr(cmd + 12, ':');
    uint8_t idx;
    if (colon && parseUint8(cmd + 12, MAX_PROFILES - 1, idx)) handleCfgProfile(idx, colon + 1);
  } else if (strncmp(cmd, "CFG_TEMP:", 9) == 0) {
    handleCfgProfile(TEMP_PROFILE, cmd + 9);
  } else if (strncmp(cmd, "CFG_COUNT:", 10) == 0) {
    uint8_t n;
    if (parseUint8(cmd + 10, MAX_PROFILES, n) && n >= 1) {
      for (int i = cfg.profileCount; i < n; i++) emptyProfile(cfg.profiles[i]);
      cfg.profileCount = n;
      if (cfg.activeProfile >= n) cfg.activeProfile = 0;
      if (curProfile != TEMP_PROFILE && curProfile >= n) switchProfile(0, false);
    }
  } else if (strcmp(cmd, "CFG_MACROS_BEGIN") == 0) {
    macroStopAll();
    memset(cfg.macros, 0, sizeof(cfg.macros));
    cfg.macroCount = 0;
    cfg.poolUsed = 0;
    memset(cfg.pool, 0, sizeof(cfg.pool));
  } else if (strncmp(cmd, "CFG_MACRO:", 10) == 0) {
    handleCfgMacro(cmd + 10);
  } else if (strncmp(cmd, "CFG_ACTIVE:", 11) == 0) {
    uint8_t idx, fixed = 0;
    char *colon = strchr(cmd + 11, ':');
    if (parseUint8(cmd + 11, MAX_PROFILES - 1, idx) && idx < cfg.profileCount) {
      if (colon) parseUint8(colon + 1, 1, fixed);
      cfg.activeProfile = idx;
      cfg.fixedStart = fixed;
    }
  } else if (strcmp(cmd, "CFG_SAVE") == 0) {
    saveConfig();
    Serial.println("CFG_SAVED");
  } else if (strcmp(cmd, "ENTER_BOOTLOADER") == 0) {
    macroStopAll();
    releaseAllHid();
    Serial.flush();
    delay(20);
    rp2040.rebootToBootloader();
  } else if (strcmp(cmd, "SAVE_EEPROM") == 0) {
    saveConfig();
    Serial.println("EEPROM_SAVED");
  } else if (strcmp(cmd, "LOAD_EEPROM") == 0) {
    loadConfig(false);
  } else if (strcmp(cmd, "RESET_HW") == 0) {
    resetDefaultConfig();
    saveConfig();
    resetRuntimeState();
  } else if (strncmp(cmd, "SET_KEY:", 8) == 0) {
    handleSetKey(cmd + 8);
  }
}

void pollSerialInput() {
  // Програма закрила порт (вихід, збій, сон ПК): повертаємось до протоколу v1 і до
  // конфігурації з флешу (стартовий профіль) — так само, як після перепідключення кабелю.
  bool hostOpen = (bool)Serial;
  if (hostWasOpen && !hostOpen) {
    protoLevel = 1;
    // Профіль, перемкнений кнопкою плати перед цим, ще не записаний (запис відкладено) — не губимо його
    bool pending = profileSavePending;
    uint8_t pendingProfile = cfg.activeProfile;
    loadConfig(false);
    if (pending && pendingProfile < cfg.profileCount) {
      cfg.activeProfile = pendingProfile;
      curProfile = pendingProfile;
      saveConfig();
    }
  }
  hostWasOpen = hostOpen;

  int budget = 1024; // не блокуємо цикл надовго навіть при великому пакеті команд
  while (budget-- > 0 && Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (!rxOverflow && rxLen > 0) {
        rxBuf[rxLen] = '\0';
        // trim
        char *start = rxBuf;
        while (*start == ' ' || *start == '\t') start++;
        char *end = rxBuf + rxLen - 1;
        while (end >= start && (*end == ' ' || *end == '\t')) *end-- = '\0';
        if (*start) processSerialCommand(start);
      }
      rxLen = 0;
      rxOverflow = false;
    } else if (!rxOverflow) {
      if (rxLen < sizeof(rxBuf) - 1) {
        rxBuf[rxLen++] = c;
      } else {
        // Задовгий рядок — ігноруємо його повністю до кінця рядка
        rxOverflow = true;
        rxLen = 0;
      }
    }
  }
}

// ---------------- Логіка кнопок ----------------
static int btnPin(int idx) {
  return (idx < 9) ? buttonPins[idx] : encSWPins[idx - 9];
}

void handleButtonLogic(int idx) {
  bool reading = digitalRead(btnPin(idx));
  unsigned long now = millis();

  if (reading != lastReadings[idx]) {
    lastDebounceTimes[idx] = now;
  }
  lastReadings[idx] = reading;

  PressContext &ctx = pressCtx[idx];

  bool stable = (now - lastDebounceTimes[idx]) >= DEBOUNCE_CONFIRM_MS;
  bool lockedOut = (now - lastAcceptedTimes[idx]) < DEBOUNCE_LOCKOUT_MS;
  if (stable && !lockedOut && reading != btnStates[idx]) {
    btnStates[idx] = reading;
    lastAcceptedTimes[idx] = now;
    const char *bName = getBtnName(idx);

    if (btnStates[idx] == LOW) {
      // Знімок прив'язок на момент натискання
      const ProfileConfig &p = cur();
      for (int s = 0; s < 3; s++) ctx.slots[s] = p.buttons[idx][s];
      bool host = hostHandles();
      ctx.serialMode = host && (isPcSlot(ctx.slots[0]) || isPcSlot(ctx.slots[1]) || isPcSlot(ctx.slots[2]));
      if (!host) {
        // Без програми дії "лише для ПК" — порожні, решту кнопки виконує плата
        for (int s = 0; s < 3; s++)
          if (ctx.slots[s].type == ACT_SERIAL) ctx.slots[s].type = ACT_NONE;
      }
      pressStartTime[idx] = now;
      holdTriggered[idx] = false;
      fastPathActive[idx] = false;

      sendEvent(bName, "_PRESSED", !ctx.serialMode, 0);

      if (!ctx.serialMode) {
        bool hasMulti = (ctx.slots[SLOT_DTAP].type != ACT_NONE) || (ctx.slots[SLOT_HOLD].type != ACT_NONE);
        if (!hasMulti && isActionable(ctx.slots[SLOT_TAP].type)) {
          fastPathActive[idx] = true;
          tapCount[idx] = 0;
          actionDown(idx, ctx, ctx.slots[SLOT_TAP]);
          sendFired(idx, SLOT_TAP);
        }
      }
    } else {
      sendEvent(bName, "_RELEASED", !ctx.serialMode, 0);

      if (!ctx.serialMode) {
        if (fastPathActive[idx]) {
          actionUp(idx, ctx, ctx.slots[SLOT_TAP]);
          fastPathActive[idx] = false;
        } else if (holdTriggered[idx]) {
          if (isActionable(ctx.slots[SLOT_HOLD].type)) actionUp(idx, ctx, ctx.slots[SLOT_HOLD]);
          holdTriggered[idx] = false;
          tapCount[idx] = 0;
        } else if (ctx.slots[SLOT_DTAP].type == ACT_NONE) {
          if (isActionable(ctx.slots[SLOT_TAP].type)) {
            actionTap(idx, ctx, ctx.slots[SLOT_TAP]);
            sendFired(idx, SLOT_TAP);
          }
          tapCount[idx] = 0;
        } else {
          tapCount[idx]++;
          lastReleaseTime[idx] = now;
          if (tapCount[idx] >= 2) {
            if (isActionable(ctx.slots[SLOT_DTAP].type)) {
              actionTap(idx, ctx, ctx.slots[SLOT_DTAP]);
              sendFired(idx, SLOT_DTAP);
            }
            tapCount[idx] = 0;
          }
        }
      } else {
        tapCount[idx] = 0;
      }
    }
  }

  if (!ctx.serialMode && !fastPathActive[idx]) {
    if (btnStates[idx] == LOW && !holdTriggered[idx] && isActionable(ctx.slots[SLOT_HOLD].type)) {
      if ((now - pressStartTime[idx]) >= HOLD_TIME_MS) {
        holdTriggered[idx] = true;
        tapCount[idx] = 0;
        actionDown(idx, ctx, ctx.slots[SLOT_HOLD]);
        sendFired(idx, SLOT_HOLD);
      }
    }
    if (btnStates[idx] == HIGH && tapCount[idx] == 1) {
      if ((now - lastReleaseTime[idx]) >= DTAP_WINDOW_MS) {
        if (isActionable(ctx.slots[SLOT_TAP].type)) {
          actionTap(idx, ctx, ctx.slots[SLOT_TAP]);
          sendFired(idx, SLOT_TAP);
        }
        tapCount[idx] = 0;
      }
    }
  }
}

// ---------------- Логіка енкодерів ----------------
// Пороги прискорення (інтервал між клацаннями в одному напрямку, мс -> множник).
// Мають збігатися з ActionExecutor._get_enc_accel_multiplier (запасний варіант для старої прошивки).
static uint8_t encAccelFromInterval(uint32_t dt) {
  if (dt < 25) return 5;
  if (dt < 50) return 3;
  if (dt < 85) return 2;
  return 1;
}

static HidBinding encBinding(int idx, int dir) {
  const ProfileConfig &p = cur();
  uint8_t m = encMode[idx];
  if (p.encModeCount[idx] == 0) return {ACT_NONE, 0, 0, 0};
  // Режим Smart Dial, якого немає в пам'яті плати (понад 4) — його веде програма
  if (m >= p.encModeCount[idx]) return {ACT_SERIAL, 0, 0, FLAG_PC};
  return p.enc[idx][m][dir];
}

void processEncoder(int idx) {
  static const char *const ENC_NAMES[NUM_ENC] = {"ENC_1", "ENC_2", "ENC_3"};

  noInterrupts();
  int16_t steps = encSteps[idx];
  uint32_t minInterval = encMinInterval[idx];
  encSteps[idx] = 0;
  encMinInterval[idx] = 0xFFFFFFFFu;
  interrupts();
  if (steps == 0) return;

  int dir = (steps > 0) ? 1 : 0;          // 1 = RIGHT (за годинниковою), 0 = LEFT
  int count = (steps > 0) ? steps : -steps;
  if (count > MAX_ENC_STEPS_PER_LOOP) count = MAX_ENC_STEPS_PER_LOOP;
  uint8_t accel = encAccelFromInterval(minInterval);

  for (int n = 0; n < count; n++) {
    const HidBinding b = encBinding(idx, dir);
    bool hw = isHidType(b.type) && !(hostHandles() && (b.flags & FLAG_PC));
    if (hw) tapHidNonBlocking(b);
    sendEvent(ENC_NAMES[idx], dir == 1 ? "_RIGHT" : "_LEFT", hw, accel);
  }
}

// ---------------- setup / loop ----------------
void setup() {
  bootByWatchdog = (rp2040.getResetReason() == RP2040::WDT_RESET);
  USB.disconnect();
  USB.setManufacturer("VPT Tech");
  USB.setProduct("VPT MacroPad");
  EEPROM.begin(EEPROM_SIZE);
  for (int i = 0; i < MAX_RUNNING_MACROS; i++) macroRuns[i].active = false;
  loadConfig(true);
  Keyboard.begin();
  Mouse.begin();
  USB.connect();

  Serial.begin(115200);

  for (int i = 0; i < PENDING_SLOTS; i++) pendingReleases[i].active = false;

  for (int i = 0; i < NUM_BTNS; i++) {
    pinMode(btnPin(i), INPUT_PULLUP);
    lastReadings[i] = HIGH;
    btnStates[i] = HIGH;
    lastDebounceTimes[i] = 0;
    lastAcceptedTimes[i] = 0;
    pressStartTime[i] = 0;
    lastReleaseTime[i] = 0;
    tapCount[i] = 0;
    holdTriggered[i] = false;
    fastPathActive[i] = false;
    pressCtx[i].serialMode = true;
    pressCtx[i].holdPrev = 0xFF;
    for (int s = 0; s < 3; s++) pressCtx[i].slots[s] = {ACT_NONE, 0, 0, 0};
  }

  for (int e = 0; e < NUM_ENC; e++) {
    pinMode(encCLKPins[e], INPUT_PULLUP);
    pinMode(encDTPins[e], INPUT_PULLUP);
    encIsrState[e] = readEncPins(e);
    encIsrDelta[e] = 0;
    encSteps[e] = 0;
    encLastDetentMs[e] = 0;
    encLastDir[e] = 0;
    encMinInterval[e] = 0xFFFFFFFFu;
    // Переривання замість опитування: кроки не губляться, навіть коли цикл
    // зайнятий відправкою HID-звітів або записом у флеш.
    attachInterrupt(digitalPinToInterrupt(encCLKPins[e]), ENC_ISRS[e], CHANGE);
    attachInterrupt(digitalPinToInterrupt(encDTPins[e]), ENC_ISRS[e], CHANGE);
  }

  rp2040.wdt_begin(WDT_TIMEOUT_MS);
}

void loop() {
  rp2040.wdt_reset();
  processPendingReleases();

  for (int i = 0; i < NUM_BTNS; i++) {
    handleButtonLogic(i);
  }

  for (int e = 0; e < NUM_ENC; e++) {
    processEncoder(e);
  }

  processMacros();
  pollSerialInput();

  // Відкладений запис стартового профілю (після перемикання профілю кнопкою)
  if (profileSavePending && (long)(millis() - profileSaveAt) >= 0) {
    saveConfig();
  }
}
