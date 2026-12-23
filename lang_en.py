# lang_en.py
"""Англійські тексти інтерфейсу: український текст із коду -> переклад (див. i18n.py).
Позначки {name} — місця підстановки, їх треба зберігати."""

EN = {
    # ------------------------------------------------------------------ дії та їхні назви
    "НЕ ПРИЗНАЧЕНО": "NOT ASSIGNED",
    "Гучність системи": "System volume",
    "Прокрутка": "Scroll",
    "Прокрутка вгору": "Scroll up",
    "Прокрутка вниз": "Scroll down",
    "Яскравість монітора": "Monitor brightness",
    "Масштаб": "Zoom",
    "Таймлайн (← / →)": "Timeline (← / →)",
    "Розмір пензля ([ / ])": "Brush size ([ / ])",
    "Скасувати / повторити": "Undo / redo",
    "Перемкнути режим крутилки": "Switch dial mode",
    "Режим сну": "Sleep",
    "Знімок екрана": "Screenshot",
    "Диспетчер завдань": "Task Manager",
    "Згорнути всі вікна": "Show desktop",
    "Заблокувати ПК": "Lock PC",
    "Наступний профіль": "Next profile",
    "Попередній профіль": "Previous profile",
    "Пауза / відтворення": "Play / pause",
    "Наступний трек": "Next track",
    "Попередній трек": "Previous track",
    "Вимкнути звук": "Mute",
    "Вимкнути мікрофон": "Mute microphone",
    "Гучність +": "Volume +",
    "Гучність −": "Volume −",
    "Копіювати": "Copy",
    "Вставити": "Paste",
    "Вирізати": "Cut",
    "undo::Скасувати": "Undo",
    "Повторити": "Redo",
    "Виділити все": "Select all",
    "Зберегти": "Save",
    "Закрити вікно": "Close window",
    "Пошук": "Find",
    "Перемкнути вікно": "Switch window",
    "Провідник": "File Explorer",
    "Масштаб 100%": "Zoom 100%",
    "Нова вкладка": "New tab",
    "Закрити вкладку": "Close tab",
    "Наступна вкладка": "Next tab",
    "Попередня вкладка": "Previous tab",
    "Середня кнопка миші": "Middle mouse button",
    "Стрілка ←": "Arrow ←",
    "Стрілка →": "Arrow →",
    "Стрілка ↑": "Arrow ↑",
    "Стрілка ↓": "Arrow ↓",
    "YouTube: вперед": "YouTube: forward",
    "YouTube: назад": "YouTube: back",
    "YouTube: вперед {n} с": "YouTube: forward {n} s",
    "YouTube: назад {n} с": "YouTube: back {n} s",
    "YouTube: пауза / відтворення": "YouTube: play / pause",
    "YouTube: наступне відео": "YouTube: next video",
    "YouTube: попереднє відео": "YouTube: previous video",
    "YouTube: на початок": "YouTube: restart",
    "YouTube: гучність +": "YouTube: volume +",
    "YouTube: гучність −": "YouTube: volume −",
    "YouTube: звук вкл / викл": "YouTube: mute on / off",
    "YouTube: швидкість +": "YouTube: speed +",
    "YouTube: швидкість −": "YouTube: speed −",
    "YouTube: швидкість 1×": "YouTube: speed 1×",
    "YouTube: субтитри": "YouTube: captions",
    "YouTube: режим кінотеатру": "YouTube: theater mode",
    "YouTube: лайк": "YouTube: like",
    "YouTube: перемотка": "YouTube: seek",
    "YouTube: гучність плеєра": "YouTube: player volume",
    "YouTube: швидкість": "YouTube: speed",
    "Гучність: {app}": "Volume: {app}",
    "Вимкнути звук: {app}": "Mute: {app}",
    "Текст: {text}": "Text: {text}",
    "Макрос: {name}": "Macro: {name}",
    "Група: {name}": "Group: {name}",
    "Перейти: {name}": "Go to: {name}",
    "Тимчасовий профіль: {name}": "While held: {name}",
    "Комбінація: {keys}": "Shortcut: {keys}",

    # короткі підписи на кнопках макета
    "Пауза / пуск": "Play / pause",
    "Без звуку": "Mute",
    "Мікрофон": "Microphone",
    "Робочий стіл": "Desktop",
    "Блокування": "Lock",
    "Сон": "Sleep",
    "Режим крутилки": "Dial mode",
    "Середня кнопка": "Middle click",

    # режими макросу
    "Один раз": "Once",
    "Повторювати, поки тримаю": "Repeat while held",
    "Увімк / вимк повтор": "Toggle repeat",
    "Поки тримаю": "While held",
    "Увімк / вимк": "Toggle",

    # стандартні профілі
    "Медіа": "Media",
    "Офіс і браузер": "Office & browser",
    "Профіль": "Profile",
    "Профіль {n}": "Profile {n}",

    # ------------------------------------------------------------------ підказки до дій
    "Перемикає на наступний профіль (після останнього — знову на перший).":
        "Switches to the next profile (after the last one — back to the first).",
    "Перемикає на попередній профіль.": "Switches to the previous profile.",
    "Одразу вмикає профіль, який ви виберете зі списку.": "Switches straight to the profile you pick from the list.",
    "Поки кнопку тримаєте, діє інший профіль (вибирається зі списку) — як Shift на клавіатурі дає інші символи. "
    "Відпустили — повертається попередній.":
        "While you hold the button, another profile (picked from the list) is active — like Shift gives other "
        "characters on a keyboard. Release it and the previous profile is back.",
    "Перемикає режим крутилки (напр. гучність → прокрутка → масштаб). Програма сама ставить це на утримання "
    "натискання крутилки, коли ви додаєте їй другий режим — правим кліком по її центру.":
        "Switches the dial mode (e.g. volume → scroll → zoom). The app puts this on press-and-hold of the dial "
        "by itself when you add a second mode — by right-clicking the center of the dial.",
    "Крутилка змінює яскравість монітора. З програмою — усіх моніторів (DDC/CI), без програми — клавішами "
    "яскравості (екран ноутбука).":
        "The dial changes monitor brightness. With the app — on all monitors (DDC/CI), without it — with the "
        "brightness keys (laptop screen).",
    "Крутилка прокручує сторінку чи документ під курсором.":
        "The dial scrolls the page or document under the cursor.",
    "Крутилка збільшує та зменшує масштаб (Ctrl + / Ctrl −) у браузері й більшості програм.":
        "The dial zooms in and out (Ctrl + / Ctrl −) in browsers and most apps.",
    "Крутилка натискає ← / → — покадрова перемотка у відеоредакторах і плеєрах.":
        "The dial presses ← / → — frame-by-frame seeking in video editors and players.",
    "Крутилка натискає [ / ] — розмір пензля у Photoshop, Krita тощо.":
        "The dial presses [ / ] — brush size in Photoshop, Krita and similar apps.",
    "Поворот ліворуч — скасувати (Ctrl+Z), праворуч — повторити (Ctrl+Y).":
        "Turn left to undo (Ctrl+Z), right to redo (Ctrl+Y).",
    "Відкриває диспетчер завдань (Ctrl+Shift+Esc).": "Opens Task Manager (Ctrl+Shift+Esc).",
    "Згортає всі вікна й показує робочий стіл (Win+D).": "Minimizes all windows and shows the desktop (Win+D).",
    "Знімок частини екрана — «Ножиці» (Win+Shift+S).": "Captures part of the screen — Snipping Tool (Win+Shift+S).",
    "Блокує комп'ютер (Win+L).": "Locks the computer (Win+L).",
    "Переводить комп'ютер у режим сну.": "Puts the computer to sleep.",
    "Пауза / відтворення в будь-якому плеєрі — як медіаклавіша на клавіатурі.":
        "Play / pause in any player — like the media key on a keyboard.",
    "Наступний трек у плеєрі.": "Next track in the player.",
    "Попередній трек у плеєрі.": "Previous track in the player.",
    "Крутилка змінює загальну гучність Windows.": "The dial changes the overall Windows volume.",
    "Гучність системи на крок вище.": "Turns the system volume up one step.",
    "Гучність системи на крок нижче.": "Turns the system volume down one step.",
    "Вмикає / вимикає звук системи. Коли звук вимкнено, кнопка на макеті позначається червоним.":
        "Mutes / unmutes the system sound. While muted, the button on the layout turns red.",
    "Вимикає / вмикає мікрофон для всіх програм (Discord, Zoom, Teams…). Стан видно на кнопці макета й в OSD.":
        "Mutes / unmutes the microphone for all apps (Discord, Zoom, Teams…). The state is shown on the layout "
        "button and in the OSD.",
    "Керує відео YouTube у браузері. Потрібне розширення «VPT Pad — YouTube Control» (кнопка «?» біля заголовка "
    "YouTube).":
        "Controls YouTube video in the browser. Needs the “VPT Pad — YouTube Control” extension (the “?” button "
        "next to the YouTube heading).",
    "Крутилка керує відео YouTube у браузері. Потрібне розширення «VPT Pad — YouTube Control».":
        "The dial controls YouTube video in the browser. Needs the “VPT Pad — YouTube Control” extension.",
    "Крутилка змінює гучність лише вибраної програми (гри, Discord, браузера), не чіпаючи інші.":
        "The dial changes the volume of the selected app only (a game, Discord, a browser), leaving others alone.",
    "Вимикає / вмикає звук лише вибраної програми.": "Mutes / unmutes the selected app only.",
    "Вводить збережений текст туди, де стоїть курсор (будь-якою мовою, з емодзі).":
        "Types the saved text at the cursor (any language, emoji included).",
    "Відкриває посилання в браузері за замовчуванням.": "Opens the link in the default browser.",
    "Запускає програму (через її ярлик, з усіма параметрами) або відкриває файл чи папку.":
        "Starts the app (through its shortcut, with all its options) or opens a file or folder.",
    "Запускає програму з меню «Пуск» (зокрема з Microsoft Store).":
        "Starts an app from the Start menu (including Microsoft Store apps).",
    "Запускає програму командою Windows.": "Starts an app with a Windows command.",
    "Запускає всі програми й посилання групи по черзі, з вашими затримками.":
        "Starts all apps and links of the group one by one, with your delays.",
    "Виконує макрос — записану послідовність натискань і пауз (вкладка «Макроси»).":
        "Runs a macro — a recorded sequence of key presses and pauses (the Macros tab).",
    "Клік — вибрати · можна перетягнути на кнопку макета": "Click to select · or drag onto a layout button",
    "Натискає {keys}.": "Presses {keys}.",
    "Макрос поки порожній — відкрийте редактор (олівець), щоб записати дії.":
        "The macro is empty — open the editor (pencil) to record actions.",
    "(ще {n})": "({n} more)",
    "Режим: {mode}.": "Mode: {mode}.",
    "один раз": "once",
    "повторюється, поки тримаєте": "repeats while held",
    "повтор вмикається й вимикається натисканням": "a press starts the repeat, the next one stops it",
    "Працює і без програми — зберігається в пам'яті макропада": "Works without the app — stored in the macropad",
    "Потрібна запущена програма VPT | Pad": "Needs the VPT | Pad app running",
    "Дія для обертання — ставиться в центр крутилки": "A rotation action — goes in the center of a dial",

    # ------------------------------------------------------------------ клавіші
    "Win (клавіша Windows)": "Win (Windows key)",
    "Пробіл": "Space",
    "Menu (контекстне меню)": "Menu (context menu)",
    "Print Screen — знімок екрана": "Print Screen — screenshot",
    "Стрілка вгору": "Up arrow",
    "Стрілка вниз": "Down arrow",
    "Стрілка ліворуч": "Left arrow",
    "Стрілка праворуч": "Right arrow",
    "ЛКМ": "LMB",
    "ПКМ": "RMB",
    "СКМ": "MMB",
    "Ліва кнопка миші": "Left mouse button",
    "Права кнопка миші": "Right mouse button",
    "Середня кнопка миші (натиснути коліщатко)": "Middle mouse button (press the wheel)",
    "Назад": "Back",
    "Вперед": "Forward",
    "Бокова кнопка миші «Назад» (X1)": "Side mouse button “Back” (X1)",
    "Бокова кнопка миші «Вперед» (X2)": "Side mouse button “Forward” (X2)",
    "Кол. ↑": "Whl ↑",
    "Кол. ↓": "Whl ↓",
    "Коліщатко ↑": "Wheel ↑",
    "Коліщатко ↓": "Wheel ↓",
    "Коліщатко миші — прокрутка вгору": "Mouse wheel — scroll up",
    "Коліщатко миші — прокрутка вниз": "Mouse wheel — scroll down",

    # ------------------------------------------------------------------ віртуальна клавіатура
    "Основні": "Main",
    "Навігація\nNum\nF13–F24\nМиша": "Navigation\nNumpad\nF13–F24\nMouse",
    "Основні клавіші": "Main keys",
    "Навігація, цифровий блок (Num), F13–F24 і кнопки миші": "Navigation, numpad, F13–F24 and mouse buttons",
    "Миша": "Mouse",
    "Комбінація:": "Shortcut:",
    "клацніть клавіші по черзі — напр. Ctrl, потім C": "click the keys one by one — e.g. Ctrl, then C",
    "З клавіатури": "From keyboard",
    "Натисніть комбінацію на своїй клавіатурі — вона з'явиться тут (напр. Ctrl+Shift+S). Esc — скасувати.":
        "Press the shortcut on your own keyboard and it appears here (e.g. Ctrl+Shift+S). Esc to cancel.",
    "Натисніть комбінацію…  Esc — скасувати": "Press the shortcut…  Esc to cancel",
    "Очистити": "Clear",
    "Очистити комбінацію": "Clear the shortcut",
    "Сховати клавіатуру": "Hide the keyboard",
    "ВІРТУАЛЬНА КЛАВІАТУРА": "VIRTUAL KEYBOARD",
    "СХОВАТИ КЛАВІАТУРУ": "HIDE KEYBOARD",
    "Будь-яка комбінація клавіш: клацніть клавіші по черзі, потім кнопку макета":
        "Any key combination: click the keys one by one, then a layout button",

    # ------------------------------------------------------------------ редактор макросів
    "Кожне натискання кнопки виконує макрос один раз.": "Each press runs the macro once.",
    "Поки кнопку тримаєте, макрос повторюється по колу. Відпустили — зупиняється.":
        "The macro repeats while you hold the button and stops when you release it.",
    "Перше натискання запускає повтор по колу, друге — зупиняє.":
        "The first press starts repeating, the second one stops it.",
    "{ms} мс": "{ms} ms",
    "{s} с": "{s} s",
    " мс": " ms",
    "пауза {ms}": "pause {ms}",
    "Пауза": "Pause",
    "Ввести текст": "Type text",
    "Курсор у точку": "Move cursor to",
    "Натиснути": "Press",
    "Затиснути": "Hold down",
    "Відпустити": "Release",
    "Прокрутити": "Scroll",
    "Клік": "Click",
    "введення тексту": "typing text",
    "рух курсора": "moving the cursor",
    "клавіша {key}": "the {key} key",
    "комбінація {keys}": "the {keys} shortcut",
    "задовгий для пам'яті плати": "too long for the macropad memory",
    "Клавіші — крок макросу": "Keys — macro step",
    "Яку клавішу чи комбінацію натиснути?": "Which key or shortcut to press?",
    "Ще клавіші: Num, F13–F24, миша": "More keys: numpad, F13–F24, mouse",
    "Що зробити:": "What to do:",
    "Натиснути й одразу відпустити": "Press and release right away",
    "Затиснути й тримати — до кроку «Відпустити» (напр. Shift під час кліків)":
        "Press and keep holding until a “Release” step (e.g. Shift while clicking)",
    "Відпустити затиснуту раніше клавішу": "Release a key held down earlier",
    "Кілька клавіш натискаються разом як комбінація — модифікатори першими.":
        "Several keys are pressed together as a shortcut — modifiers first.",
    "натисніть на клавіатурі  ·  Esc — закрити": "press it on your keyboard  ·  Esc to close",
    "клацніть клавіші нижче": "click the keys below",
    "Натисніть клавішу чи комбінацію — або клацніть на клавіатурі нижче":
        "Press a key or shortcut — or click it on the keyboard below",
    "Додати крок": "Add step",
    "Збережений текст": "Saved text",
    "Текст — крок макросу": "Text — macro step",
    "Який текст ввести?": "What text to type?",
    "Програма введе його туди, де стоїть курсор — будь-якою мовою, з емодзі та новими рядками.":
        "The app types it at the cursor — any language, with emoji and line breaks.",
    "Напр.: Дякую, гарного дня!": "E.g.: Thanks, have a great day!",
    "Enter — новий рядок · Ctrl+Enter — зберегти": "Enter — new line · Ctrl+Enter — save",
    "Курсор у точку — крок макросу": "Move cursor — macro step",
    "Куди перемістити курсор?": "Where to move the cursor?",
    "Координати на екрані в пікселях (0, 0 — лівий верхній кут основного монітора).":
        "Screen coordinates in pixels (0, 0 is the top-left corner of the main monitor).",
    "Взяти позицію курсора": "Pick cursor position",
    "Через 3 секунди запам'ятає, де стоїть курсор — встигніть навести його":
        "Remembers where the cursor is in 3 seconds — move it there in time",
    "Наведіть курсор… {n}": "Point the cursor… {n}",
    "Запис": "Recording",
    "Зупинити": "Stop",
    "Готово": "Done",
    "Закрити редактор — усі зміни вже збережено": "Close the editor — all changes are already saved",
    "Назва макросу — клацніть, щоб змінити": "Macro name — click to change",
    "Скасувати зміну (Ctrl+Z)": "Undo (Ctrl+Z)",
    "Повернути зміну (Ctrl+Y)": "Redo (Ctrl+Y)",
    "Інші дії з макросом": "More macro actions",
    "Як спрацьовує:": "Runs:",
    "Пауза між колами": "Pause between repeats",
    "Скільки чекати після останнього кроку, перш ніж почати макрос знову":
        "How long to wait after the last step before starting again",
    "Записати": "Record",
    "Записати дії: натискайте клавіші й кнопки миші — кроки з'являться в списку. Esc — зупинити":
        "Record actions: press keys and mouse buttons — the steps appear in the list. Esc to stop",
    "Налаштування запису": "Recording options",
    "Клавіші": "Keys",
    "Додати натискання клавіші чи комбінації (напр. Ctrl+C)": "Add a key press or shortcut (e.g. Ctrl+C)",
    "Текст": "Text",
    "Додати введення тексту": "Add typed text",
    "Додати паузу між кроками": "Add a pause between steps",
    "Клік кнопкою миші, прокрутка коліщатком або курсор у точку":
        "A mouse click, wheel scroll or cursor move",
    "Перевірити": "Test",
    "Виконати макрос один раз через 3 секунди — встигніть перейти у потрібне вікно":
        "Runs the macro once in 3 seconds — switch to the right window in time",
    "Перетягуйте кроки мишею · подвійний клік — змінити · Del — видалити · правий клік — ще":
        "Drag steps to reorder · double-click to edit · Del to delete · right-click for more",
    "Макрос поки порожній": "The macro is empty",
    "Натисніть «Записати» й виконайте дії на клавіатурі та миші — кроки з'являться тут.\n"
    "Або додавайте кроки по одному кнопками «Клавіші», «Текст», «Пауза», «Миша».":
        "Press “Record” and perform the actions with your keyboard and mouse — the steps appear here.\n"
        "Or add steps one by one with the Keys, Text, Pause and Mouse buttons.",
    "Кроків ще немає": "No steps yet",
    "✓ Працює і без програми": "✓ Works without the app",
    "Якщо макрос призначено на кнопку, плата виконає його сама — навіть коли програму закрито або комп'ютер інший.":
        "Once assigned to a button, the macropad runs it by itself — even with the app closed or on another computer.",
    "Лише з програмою": "Only with the app",
    "Плата не може виконати це сама: {issue}.\nМакрос спрацює, поки програма запущена на цьому комп'ютері.":
        "The macropad can't do this by itself: {issue}.\nThe macro works while the app is running on this computer.",
    "подвійний клік — змінити": "double-click to edit",
    "Інша…": "Other…",
    "Тривалість паузи, мс:": "Pause length, ms:",
    "Клік лівою кнопкою": "Left click",
    "Клік правою кнопкою": "Right click",
    "Клік середньою (коліщатком)": "Middle click (wheel)",
    "Бокова «Назад»": "Side button “Back”",
    "Бокова «Вперед»": "Side button “Forward”",
    "Прокрутити вгору": "Scroll up",
    "Прокрутити вниз": "Scroll down",
    "Перемістити курсор у точку…": "Move the cursor to a point…",
    "Усі паузи": "All pauses",
    "Зробити всі паузи такими, мс:": "Make every pause this long, ms:",
    "Усі паузи однакові…": "Make all pauses equal…",
    "Прибрати всі паузи": "Remove all pauses",
    "Дублювати макрос": "Duplicate macro",
    "Очистити всі кроки": "Clear all steps",
    "Видалити макрос": "Delete macro",
    "Очистити макрос": "Clear macro",
    "Прибрати всі кроки макросу?\n\nЦе можна скасувати (Ctrl+Z).": "Remove all steps?\n\nYou can undo this (Ctrl+Z).",
    "Змінити…": "Edit…",
    "Натиснути (і відпустити)": "Press (and release)",
    "Додати паузу після": "Add a pause after",
    "Дублювати\tCtrl+D": "Duplicate\tCtrl+D",
    "Вище\tCtrl+↑": "Move up\tCtrl+↑",
    "Нижче\tCtrl+↓": "Move down\tCtrl+↓",
    "Видалити\tDel": "Delete\tDel",
    "Додати клавіші…": "Add keys…",
    "Додати текст…": "Add text…",
    "Додати паузу 100 мс": "Add a 100 ms pause",
    "Відлік 3 с перед записом": "3 s countdown before recording",
    "Зберігати паузи між діями": "Keep pauses between actions",
    "Записувати кнопки й коліщатко миші": "Record mouse buttons and wheel",
    "Записувати рух курсора": "Record cursor movement",
    "Запис почнеться через {n} с — перейдіть у потрібне вікно.  Esc — скасувати":
        "Recording starts in {n} s — switch to the right window.  Esc to cancel",
    "Запис через {n}…": "Recording in {n}…",
    "Макрос виконається через {n} с — перейдіть у потрібне вікно.  Esc — скасувати":
        "The macro runs in {n} s — switch to the right window.  Esc to cancel",
    "Виконання через {n}…": "Running in {n}…",
    "Іде запис  {clock}  ·  {steps}.  Виконуйте дії — вони з'являються нижче.  Esc або «Зупинити» — завершити.":
        "Recording  {clock}  ·  {steps}.  Perform your actions — they appear below.  Esc or “Stop” to finish.",
    "Запис  {clock}  ·  {steps}   ·   Esc — зупинити": "Recording  {clock}  ·  {steps}   ·   Esc to stop",
    "Відтворення макросу…": "Running the macro…",

    # ------------------------------------------------------------------ головне вікно
    "Система": "System",
    "Клавіатура": "Keyboard",
    "Запуск": "Launch",
    "Макроси": "Macros",
    "Налаштування програми": "App settings",
    "Довідка: покрокові підказки та інструкція": "Help: guided tips and the manual",
    "Покрокові підказки": "Guided tips",
    "Інструкція користувача (PDF)": "User manual (PDF)",
    "Інструкція": "Manual",
    "Файл інструкції не знайдено:": "The manual file was not found:",
    "Не вдалося відкрити інструкцію:\n{e}": "Couldn't open the manual:\n{e}",
    "Подвійний": "Double",
    "Утримання": "Hold",
    "клік": "click",
    "подвійний": "double",
    "подвійний клік": "double click",
    "утримання": "hold",
    "Подвійний клік": "Double click",
    "Поворот крутилки: дія спрацьовує на кожен крок": "Dial turn: the action fires on every step",
    "ПРИЗНАЧИТИ": "ASSIGN",
    "ЗБЕРЕЖЕНО": "SAVED",
    "НЕ СУМІСНО": "NOT COMPATIBLE",
    "Ця дія — для обертання: виберіть центр крутилки": "A rotation action: select the center of a dial",
    "Центр крутилки — лише для дій зі значком крутилки": "The dial center only takes actions with the dial icon",
    "Натискання крутилки — для дій кнопок; дії зі значком крутилки ставте в центр":
        "Pressing the dial takes button actions; put actions with the dial icon in its center",
    "Ця дія — для крутилки: перетягніть її на центр крутилки": "A dial action: drag it onto the center of a dial",
    "Кнопка {n}": "Button {n}",
    "Крутилка {n} · натискання": "Dial {n} · press",
    "Крутилка {n} · поворот ліворуч": "Dial {n} · turn left",
    "Крутилка {n} · поворот праворуч": "Dial {n} · turn right",
    "Крутилка {n} · обертання": "Dial {n} · rotation",
    "Крутилка {n}: {action}": "Dial {n}: {action}",
    "Нічого не призначено": "Nothing assigned",
    "Спрацьовує на кожен крок повороту": "Fires on every step of the turn",
    "Клік — вибрати · правий клік — меню": "Click to select · right-click for menu",
    "Клік — увімкнути · правий клік — меню": "Click to switch · right-click for menu",
    "Видалити призначення": "Remove assignment",
    "Прибрати всі призначення": "Remove all assignments",
    "Прибрати {slot}: «{action}»": "Remove {slot}: “{action}”",
    "{part}: призначення прибрано": "{part}: assignment removed",
    "{part}: режим «{action}»": "{part}: “{action}” mode",
    "{part}: залишено один режим": "{part}: only one mode left",
    "Профіль «{name}» очищено": "Profile “{name}” cleared",
    "Профіль «{name}»: набір «{preset}»": "Profile “{name}”: “{preset}” set",
    "Скасовано · {what}": "Undone · {what}",
    "Повернуто · {what}": "Redone · {what}",
    "redo::Повернути": "Redo",
    "Немає змін, які можна скасувати": "Nothing to undo",
    "Немає змін, які можна повернути": "Nothing to redo",

    # режими крутилки
    "Режими:": "Modes:",
    "Режим перемикається <b>утриманням</b> натискання крутилки": "<b>Press and hold</b> the dial to switch modes",
    "Кілька режимів крутилки": "Several dial modes",
    "Звичайне натискання працює як і раніше": "A normal press works as before",
    "Режими крутилки": "Dial modes",
    "Режими крутилки {n} перемикаються утриманням її натискання, а на утриманні зараз «{action}».\n\n"
    "Замінити його перемиканням режимів?":
        "Dial {n} modes are switched by pressing and holding it, but “{action}” is on hold now.\n\n"
        "Replace it with mode switching?",
    "Утримання цієї крутилки перемикає її режими.\n\nЗамінити його новою дією? Режими тоді перемикатись не будуть.":
        "Pressing and holding this dial switches its modes.\n\nReplace it with the new action? "
        "The modes will no longer be switchable.",
    "Додати «{name}» як ще один режим": "Add “{name}” as another mode",
    "Щоб додати режим — спершу виберіть дію зі значком крутилки": "To add a mode, first select an action with the dial icon",
    "Залишити лише один режим": "Keep only one mode",

    # групи дій
    "Профілі": "Profiles",
    "Перейти на профіль…": "Go to profile…",
    "Тимчасовий профіль…": "Profile while held…",
    "На який профіль перейти?": "Which profile to go to?",
    "Який профіль — поки тримаю кнопку?": "Which profile while the button is held?",
    "Крутилка": "Dial",
    "Звук і плеєр": "Sound & player",
    "Чи підключене розширення для браузера і де його взяти": "Is the browser extension connected and where to get it",
    "На початок": "Restart",
    "Назад {sec} с": "Back {sec} s",
    "Вперед {sec} с": "Forward {sec} s",
    "{sec} с": "{sec} s",
    "Крок перемотки:": "Seek step:",
    "На скільки секунд перемотують кнопки «Назад» і «Вперед» вище":
        "How many seconds the Back and Forward buttons above skip",
    "Попереднє відео": "Previous video",
    "Наступне відео": "Next video",
    "Швидкість −": "Speed −",
    "Швидкість +": "Speed +",
    "Швидкість 1×": "Speed 1×",
    "Швидкість": "Speed",
    "Звук вкл / викл": "Mute on / off",
    "Субтитри": "Captions",
    "Кінотеатр": "Theater",
    "Лайк": "Like",
    "Перемотка": "Seek",
    "Гучність": "Volume",
    "Гучність окремих програм": "Volume of individual apps",
    "1. Виберіть програму (вона має зараз відтворювати звук):": "1. Pick an app (it has to be playing sound now):",
    "2. Призначте дію для неї:": "2. Assign an action for it:",
    "Сканування…": "Scanning…",
    "Програм не знайдено": "No apps found",
    "Оновити список програм, що зараз відтворюють звук": "Refresh the list of apps playing sound",
    "Зміна гучності": "Change volume",
    "Спершу виберіть програму у списку вище": "First pick an app in the list above",
    "Гарячі клавіші": "Shortcuts",
    "Швидке введення тексту": "Quick text",
    "Текст… (Shift+Enter — новий рядок)": "Text… (Shift+Enter — new line)",
    "Enter — додати текст у список, Shift+Enter — новий рядок": "Enter — add the text to the list, Shift+Enter — new line",
    "Додати": "Add",
    "Додати ({n})": "Add ({n})",
    "Програми, папки та сайти": "Apps, folders & websites",
    "Вибрати папку…": "Choose a folder…",
    "Кнопка макропада відкриватиме цю папку у Провіднику":
        "The macropad button will open this folder in File Explorer",
    "Вибрати програму…": "Choose an app…",
    "Усі програми з меню «Пуск» (зокрема з Microsoft Store) з пошуком. Портативну програму чи ярлик — кнопкою "
    "«Інший файл…» у вікні вибору.":
        "All apps from the Start menu (including Microsoft Store) with search. For a portable app or a shortcut "
        "use “Other file…” in the picker.",
    "Сайт: youtube.com або steam://…": "Website: youtube.com or steam://…",
    "Збережені програми, папки та сайти:": "Saved apps, folders and websites:",
    "Мульти-запуск (групи)": "Multi-launch (groups)",
    "Назва групи…": "Group name…",
    "Створити": "Create",
    "Редагувати": "Edit",
    "Видалити": "Delete",
    "Редагувати групу": "Edit group",
    "Видалити групу": "Delete group",
    "Видалити групу запуску «{name}»?": "Delete the launch group “{name}”?",
    "Вона призначена на кнопки ({n}) — з них її теж буде прибрано.":
        "It is assigned to buttons ({n}) and will be removed from them too.",
    "Група «{name}» уже є — виберіть іншу назву": "A group named “{name}” already exists — choose another name",
    "Створити макрос": "Create macro",
    "Новий макрос відкриється в редакторі: запишіть дії або додайте кроки вручну":
        "The new macro opens in the editor: record actions or add steps by hand",
    "Мої макроси": "My macros",
    "Макрос": "Macro",
    "{name} (копія)": "{name} (copy)",
    "Редагувати: {steps}": "Edit: {steps}",
    "Редагувати (макрос ще порожній)": "Edit (the macro is still empty)",
    "Клік по макросу — вибрати, щоб призначити на кнопку. Подвійний клік або олівець — відкрити редактор.":
        "Click a macro to select it for a button. Double-click or use the pencil to open the editor.",
    "Макрос — це послідовність натискань клавіш, кліків, пауз і тексту, яку виконує одна кнопка. "
    "Створіть перший — його можна просто записати.":
        "A macro is a sequence of key presses, clicks, pauses and text run by one button. "
        "Create your first one — you can simply record it.",
    "Видалити макрос «{name}»?": "Delete the macro “{name}”?",
    "Він призначений на кнопки ({n}) — з них його теж буде прибрано.":
        "It is assigned to buttons ({n}) and will be removed from them too.",
    "Макрос «{name}» уже є — виберіть іншу назву": "A macro named “{name}” already exists — choose another name",
    "Назва не може бути порожньою": "The name can't be empty",
    "«{action}» призначено на кнопки ({n}).\n\nВидалити зі збережених і прибрати з цих кнопок?":
        "“{action}” is assigned to buttons ({n}).\n\nDelete it from the saved list and from these buttons?",
    "Згорнути": "Collapse",
    "Розгорнути": "Expand",

    # ------------------------------------------------------------------ профілі
    "Новий профіль або імпорт з файлу": "New profile or import from a file",
    "Новий профіль": "New profile",
    "Імпорт профілю з файлу (.json)…": "Import a profile from a file (.json)…",
    "Експорт профілю (.json)…": "Export profile (.json)…",
    "Експорт профілю": "Export profile",
    "Імпорт профілю": "Import profile",
    "Профіль VPT | Pad": "VPT | Pad profile",
    "Не вдалося записати файл:\n{e}": "Couldn't write the file:\n{e}",
    "Не вдалося прочитати файл:\n{e}": "Couldn't read the file:\n{e}",
    "У цьому файлі немає профілю VPT | Pad.\nПотрібен файл .json, збережений через «Експорт профілю».":
        "There is no VPT | Pad profile in this file.\nChoose a .json file saved with “Export profile”.",
    "Утримання шару": "While held",
    "Перейменувати…": "Rename…",
    "Перейменувати": "Rename",
    "Нова назва профілю:": "New profile name:",
    "Дублювати профіль": "Duplicate profile",
    "Завантажити готовий набір": "Load a ready-made set",
    "Готовий набір": "Ready-made set",
    "Замінити всі призначення профілю «{name}» набором «{preset}»?":
        "Replace all assignments of the profile “{name}” with the “{preset}” set?",
    "Очистити призначення": "Clear assignments",
    "Очистити профіль": "Clear profile",
    "Прибрати всі призначення з профілю «{name}»?\n\nПеремикання профілів на кнопках залишиться.":
        "Remove all assignments from the profile “{name}”?\n\nButtons that switch profiles will stay.",
    "Видалити профіль": "Delete profile",
    "Видалити профіль «{name}»?\n\nЦю дію не можна скасувати. Порада: спершу експортуйте його у файл.":
        "Delete the profile “{name}”?\n\nThis can't be undone. Tip: export it to a file first.",
    "Прив'язати до програми (.exe)…": "Link to an app (.exe)…",
    "Прив'язано до {exe}…": "Linked to {exe}…",
    "Прив'язка до програми": "Link to an app",
    "{exe} уже прив'язано до профілю «{name}».\n\nПрив'язати до цього профілю замість нього?":
        "{exe} is already linked to the profile “{name}”.\n\nLink it to this profile instead?",
    "Вмикається сам у програмі <b>{exe}</b>": "Turns on by itself in <b>{exe}</b>",
    "Працює лише з програмою: у пам'яті макропада зберігаються перші {n} профілів":
        "Works only with the app: the macropad memory holds the first {n} profiles",
    "Профіль вмикатиметься сам, коли ви переходите в цю програму.\n"
    "Назва процесу (напр. photoshop.exe), порожньо — без прив'язки:":
        "The profile turns on by itself when you switch to this app.\n"
        "Process name (e.g. photoshop.exe), leave empty for no link:",
    "Або виберіть зі списку відкритих програм:": "Or pick one of the open apps:",
    "Виберіть відкриту програму…": "Choose an open app…",

    # ------------------------------------------------------------------ вибір програм і групи запуску
    "Виберіть файл": "Choose a file",
    "Відкриває папку у Провіднику.": "Opens the folder in File Explorer.",
    "Програми та ярлики": "Apps and shortcuts",
    "Усі файли": "All files",
    "Провідник Windows": "File Explorer",
    "Провідник Windows несподівано закрився. Програма працює далі.\n\nВідкрити його ще раз?":
        "File Explorer closed unexpectedly. The app keeps running.\n\nOpen it again?",
    "Вибір програми": "Choose an app",
    "Виберіть програму": "Choose an app",
    "Виберіть програму (можна кілька)": "Choose an app (or several)",
    "Усі програми з меню «Пуск», зокрема з Microsoft Store.": "All apps from the Start menu, including Microsoft Store.",
    "Кілька — з Ctrl або Shift.": "Hold Ctrl or Shift for several.",
    "Пошук програми…": "Search apps…",
    "Інший файл…": "Other file…",
    "Портативна програма, файл чи ярлик, якого немає в меню «Пуск»":
        "A portable app, file or shortcut that isn't in the Start menu",
    "Виберіть програму або ярлик": "Choose an app or a shortcut",
    "Завантажуємо програми з Microsoft Store…": "Loading Microsoft Store apps…",
    "завантажуємо програми з Microsoft Store…": "loading Microsoft Store apps…",
    "Нічого не знайдено. Немає в списку? «Інший файл…»": "Nothing found. Not in the list? Use “Other file…”",
    "Microsoft Store / меню «Пуск»": "Microsoft Store / Start menu",
    "Програма з меню «Пуск»": "An app from the Start menu",
    "Не знайдено: {name}": "Not found: {name}",
    "Невідома дія: {action}": "Unknown action: {action}",
    "Група запуску": "Launch group",
    "Назва групи — клацніть, щоб змінити": "Group name — click to change",
    "Закрити — усі зміни вже збережено": "Close — all changes are already saved",
    "Додати елемент": "Add item",
    "Тут поки порожньо.\nДодайте програми, папки чи сайти.": "Nothing here yet.\nAdd apps, folders or websites.",
    "Затримка після запуску цієї програми (перед наступною)": "Delay after starting this app (before the next one)",
    "с": "s",
    "Запускати раніше": "Start earlier",
    "Запускати пізніше": "Start later",
    "Файл не знайдено — програму видалено або переміщено": "File not found — the app was removed or moved",
    "Програму…": "App…",
    "Папку…": "Folder…",
    "Виберіть папку": "Choose a folder",
    "Сайт або посилання…": "Website or link…",
    "Посилання": "Link",
    "Адреса сайту або посилання (steam://, mailto: …):": "Website address or link (steam://, mailto: …):",

    # ------------------------------------------------------------------ налаштування
    "Налаштування": "Settings",
    "Запускати разом з Windows": "Start with Windows",
    "Програма запускатиметься згорнутою в трей одразу після входу в Windows.":
        "The app starts minimized to the tray right after you sign in to Windows.",
    "Windows не дозволила змінити автозапуск": "Windows didn't allow changing autostart",
    "Автоперемикання профілів за програмою": "Switch profiles automatically by app",
    "Профіль, прив'язаний до програми (.exe), вмикається сам, коли ви переходите в цю програму, і вимикається, "
    "коли виходите з неї. Прив'язка — правим кліком по профілю.":
        "A profile linked to an app (.exe) turns on when you switch to that app and off when you leave it. "
        "Right-click a profile to link it.",
    "Екранний індикатор поверх ігор (OSD)": "On-screen indicator over games (OSD)",
    "Невелике вікно в куті екрана показує гучність, перемикання профілів, стан мікрофона тощо — навіть поверх ігор.":
        "A small window in the corner of the screen shows volume, profile changes, microphone state and more — "
        "even over games.",
    "Пояснення до дій при наведенні": "Explain actions on hover",
    "Коли наводите курсор на дію у списку, з'являється пояснення: що вона робить і чи працює без програми.":
        "Hovering an action in the list shows what it does and whether it works without the app.",
    "МАКРОПАД  ·  прошивка {fw}, протокол v{proto}": "MACROPAD  ·  firmware {fw}, protocol v{proto}",
    "МАКРОПАД  ·  не підключено": "MACROPAD  ·  not connected",
    "Прошити плату з файлу (.uf2)…": "Flash firmware from a file (.uf2)…",
    "З якого профілю макропад стартує без програми:": "Profile the macropad starts with when the app isn't running:",
    "Останній вибраний": "Last selected",
    "Прошивка 1.3+: у пам'яті макропада зберігаються перші 8 профілів, макроси і режими крутилок —\n"
    "без програми працює все, що не потребує ПК (запуск програм, мікшер, мут мікрофона, YouTube).\n"
    "Старіша прошивка зберігає лише цей один профіль.":
        "Firmware 1.3+: the macropad stores the first 8 profiles, macros and dial modes —\n"
        "without the app everything works except what needs the PC (launching apps, mixer, mic mute, YouTube).\n"
        "Older firmware stores only this one profile.",
    "ПРОФІЛЬ": "PROFILE",
    "Очистити призначення цього профілю…": "Clear assignments of this profile…",
    "Відновити стандартні профілі…": "Restore default profiles…",
    "Стандартні профілі": "Default profiles",
    "Замінити всі профілі стандартними: «{a}», «{b}», «{c}»?\n\n"
    "Ваші поточні профілі буде видалено. Макроси, групи запуску та збережені\n"
    "програми залишаться. Порада: спершу експортуйте потрібні профілі.":
        "Replace all profiles with the defaults: “{a}”, “{b}”, “{c}”?\n\n"
        "Your current profiles will be deleted. Macros, launch groups and saved\n"
        "apps will stay. Tip: export the profiles you need first.",
    "ПРОГРАМА  ·  версія {v}": "APP  ·  version {v}",
    "Перевірити оновлення": "Check for updates",
    "У вас найновіша версія": "You have the latest version",
    "Завантажити версію {version}": "Download version {version}",
    "Не вдалося перевірити — немає зв'язку. Спробувати ще раз": "Couldn't check — no connection. Try again",
    "Закрити": "Close",
    "Скасувати": "Cancel",

    # ------------------------------------------------------------------ плата, зв'язок, прошивка
    "Пошук…": "Searching…",
    "Підключено": "Connected",
    "Відключено": "Disconnected",
    "Порт зайнятий": "Port busy",
    "Відновлення…": "Reconnecting…",
    "Прошивка: {fw}  •  протокол v{proto}": "Firmware: {fw}  •  protocol v{proto}",
    "У пам'яті макропада: {n} з {total} профілів, макроси, режими крутилок":
        "In the macropad memory: {n} of {total} profiles, macros, dial modes",
    "Плата перезапускалась після зависання (watchdog), {time}": "The board restarted after a freeze (watchdog), {time}",
    "Макропад підключено, але його порт зайняла інша програма (напр. монітор порту в Arduino IDE).\n"
    "Закрийте її — з'єднання відновиться само.":
        "The macropad is plugged in, but another app is using its port (e.g. the Arduino IDE serial monitor).\n"
        "Close it — the connection comes back by itself.",
    "Макропад не знайдено. Підключіть його USB-кабелем — програма побачить його сама.\n"
    "Уже підключено? Спробуйте інший порт або кабель: деякі кабелі лише заряджають.":
        "No macropad found. Plug it in with a USB cable — the app detects it by itself.\n"
        "Already plugged in? Try another port or cable: some cables only charge.",
    "Макропад перезапустився після зависання (watchdog). Налаштування відновлено.":
        "The macropad restarted after a freeze (watchdog). Your settings were restored.",
    "Плату перезапущено (watchdog)": "Board restarted (watchdog)",
    "Файл прошивки": "Firmware file",
    "Прошивка UF2": "UF2 firmware",
    "Прошивка плати": "Firmware update",
    "Прошивка плати…": "Flashing firmware…",
    "Спершу підключіть макропад.": "Connect the macropad first.",
    "Цей файл не підходить: {info}.": "This file can't be used: {info}.",
    "Прошити макропад файлом\n{file}?\n\nЗараз на платі: {current}. Плата перезавантажиться, а призначення кнопок "
    "програма відновить автоматично.":
        "Flash the macropad with\n{file}?\n\nCurrent firmware: {current}. The board will restart and the app will "
        "restore the button assignments automatically.",
    "Прошивка не пройшла перевірку": "Firmware check failed",
    "Прошивку оновлено!": "Firmware updated!",
    "Прошивку не записано": "Firmware not written",
    "Плату не знайдено": "Board not found",
    "розмір файлу не кратний 512 байтам": "the file size is not a multiple of 512 bytes",
    "файл завеликий для прошивки": "the file is too large for firmware",
    "це не файл UF2": "it is not a UF2 file",
    "прошивка не для RP2040": "the firmware is not for RP2040",
    "некоректний блок UF2": "it contains an invalid UF2 block",
    "пошкоджена послідовність блоків": "its block sequence is damaged",
    "файл обрізаний": "the file is truncated",

    # ------------------------------------------------------------------ оновлення програми
    "Оновити програму": "Update the app",
    "Доступна версія {version}": "Version {version} is available",
    "Пошук оновлень…": "Checking for updates…",
    "Завантаження…": "Downloading…",
    "Завантаження {version}…": "Downloading {version}…",
    "Завантаження {version}… {pct}%": "Downloading {version}… {pct}%",
    "Готово до оновлення!": "Ready to update!",
    "Сервер оновлень недоступний": "Update server unavailable",
    "Помилка перевірки цілісності": "Integrity check failed",
    "Файли оновлення не знайдено": "No update files found",
    "Помилка завантаження": "Download failed",
    "Оновлення готове": "Update ready",
    "Оновлення доступне": "Update available",
    "Знайдено нову версію програми та прошивки.\nМакропад буде автоматично перезавантажено.\nОновити зараз?":
        "A new version of the app and firmware is available.\nThe macropad will restart automatically.\nUpdate now?",
    "Знайдено нову версію програми.\nОновити зараз?": "A new version of the app is available.\nUpdate now?",
    "Знайдено нову версію прошивки.\nМакропад буде автоматично перезавантажено.\nОновити зараз?":
        "A new firmware version is available.\nThe macropad will restart automatically.\nUpdate now?",
    "Макропад не підключено — його прошивку можна буде оновити пізніше.":
        "The macropad isn't connected — its firmware can be updated later.",
    "Інсталятор не пройшов перевірку": "The installer failed the check",
    "Оновлення скасовано": "Update canceled",

    # ------------------------------------------------------------------ OSD, YouTube, трей
    "Звук вимкнено": "Sound off",
    "Звук увімкнено": "Sound on",
    "Мікрофон вимкнено": "Microphone off",
    "Мікрофон увімкнено": "Microphone on",
    "{app}: звук вимкнено": "{app}: sound off",
    "{app}: звук увімкнено": "{app}: sound on",
    "Розширення YouTube не підключене": "YouTube extension not connected",
    "YouTube: немає відкритого відео": "YouTube: no open video",
    "YouTube: на цій сторінці недоступно": "YouTube: not available on this page",
    "YouTube: не вдалося виконати": "YouTube: couldn't do that",
    "Відтворення": "Playing",
    "Пряма трансляція": "Live stream",
    "Гучність YouTube": "YouTube volume",
    "Швидкість {n:g}×": "Speed {n:g}×",
    "Субтитри увімкнено": "Captions on",
    "Субтитри вимкнено": "Captions off",
    "Субтитри недоступні": "Captions unavailable",
    "Режим кінотеатру": "Theater mode",
    "Лайк поставлено": "Liked",
    "Лайк знято": "Like removed",
    "Кнопку лайка не знайдено": "Like button not found",
    "Для керування YouTube потрібно встановити\nнаше розширення для браузера.":
        "To control YouTube, install our\nbrowser extension.",
    "Зараз розширення не підключене.": "The extension isn't connected now.",
    "Розширення підключене (версія {v}).": "The extension is connected (version {v}).",
    "Підключене старе розширення — оновіть його,\nщоб працювали всі дії YouTube.":
        "An old extension is connected — update it\nso that all YouTube actions work.",
    "Скачати розширення": "Get the extension",
    "Відкрити VPT | Pad": "Open VPT | Pad",
    "Вихід": "Quit",
    "VPT | Pad працює у фоні": "VPT | Pad keeps running",
    "Значок програми — у треї біля годинника (можливо, під стрілкою ˄). Через нього можна відкрити вікно, "
    "змінити профіль або вийти.":
        "Its icon is in the tray near the clock (maybe under the ˄ arrow). Use it to open the window, "
        "change the profile or quit.",

    # ------------------------------------------------------------------ покрокові підказки
    "Ласкаво просимо до VPT | Pad": "Welcome to VPT | Pad",
    "За хвилину покажемо головне: де вибирати дії, як призначити їх на кнопки й крутилки та як працюють профілі."
    "<br><br>Повернутися до підказок можна будь-коли — кнопка <b>«?»</b> поруч із налаштуваннями. Там же — повна "
    "інструкція з картинками.":
        "In a minute we'll show the essentials: where to pick actions, how to assign them to buttons and dials, "
        "and how profiles work.<br><br>You can come back to these tips any time — the <b>“?”</b> button next to "
        "the settings. The full illustrated manual is there too.",
    "Ваш макропад": "Your macropad",
    "9 кнопок і 3 крутилки — розташовані так само, як на пристрої. На кожній кнопці видно, що на ній призначено; "
    "у центрі крутилки — її поточний режим. <b>Клікніть кнопку</b>, щоб вибрати її для налаштування, а "
    "<b>наведіть курсор</b> — побачите всі її дії.<br><br>Точки в кутку кнопки: {tap} клік, {dtap} подвійний "
    "клік, {hold} утримання.":
        "9 buttons and 3 dials, arranged just like on the device. Each button shows what is assigned to it; the "
        "center of a dial shows its current mode. <b>Click a button</b> to select it for setup, or <b>hover</b> "
        "to see all its actions.<br><br>Dots in the corner of a button: {tap} click, {dtap} double click, "
        "{hold} hold.",
    "Крутилка має чотири зони": "A dial has four zones",
    "<b>Верхня дуга</b> — натискання на крутилку.<br><b>Ліва й права зони</b> — дія на кожен крок повороту "
    "ліворуч / праворуч.<br><b>Центр</b> — що робить сама крутилка: гучність, прокрутка, яскравість тощо."
    "<br><br>Наведіть курсор на зону — підказка скаже, що це за зона і що на ній призначено.":
        "<b>Top arc</b> — pressing the dial.<br><b>Left and right zones</b> — an action for every step of a left / "
        "right turn.<br><b>Center</b> — what the dial itself does: volume, scroll, brightness and so on."
        "<br><br>Hover a zone — the tip tells you what it is and what is assigned to it.",
    "Бібліотека дій": "Action library",
    "Дії згруповані за вкладками: <b>Система, Медіа, Клавіатура, Запуск, Макроси</b>. Клікніть дію, щоб вибрати "
    "її, — або просто <b>перетягніть її мишею</b> на кнопку макета.<br><br>Дії зі значком <b>крутилки</b> "
    "праворуч — для обертання: їх ставлять у центр крутилки.<br><br>Наведіть курсор на дію — підказка пояснить, "
    "що вона робить і чи працює без програми.":
        "Actions are grouped in tabs: <b>System, Media, Keyboard, Launch, Macros</b>. Click an action to select "
        "it — or just <b>drag it</b> onto a layout button.<br><br>Actions with the <b>dial</b> icon on the right "
        "are for rotation: they go in the center of a dial.<br><br>Hover an action to see what it does and "
        "whether it works without the app.",
    "Клік, подвійний клік, утримання": "Click, double click, hold",
    "Одна кнопка (або натискання крутилки) може виконувати до трьох різних дій. Спершу виберіть тут, на що "
    "реагувати, а потім — саму дію.":
        "One button (or pressing a dial) can do up to three different things. First choose here what it should "
        "react to, then pick the action.",
    "Збережіть призначення": "Save the assignment",
    "Коли вибрано кнопку й дію, натисніть <b>«Призначити»</b> — і кнопка одразу почне працювати.<br><br>"
    "Прибрати дію: виберіть кнопку макета й натисніть <b>Del</b> (або правий клік → «Видалити "
    "призначення»). Помилились — <b>Ctrl+Z</b> усе поверне.":
        "With a button and an action selected, press <b>“Assign”</b> — the button starts working right away."
        "<br><br>To remove an action, select the layout button and press <b>Del</b> (or right-click → “Remove "
        "assignment”). Made a mistake? <b>Ctrl+Z</b> brings it back.",
    "Профіль — окремий набір призначень, напр. для ігор, монтажу чи роботи. Клік — увімкнути профіль, "
    "<b>«+»</b> — створити новий.<br><br><b>Правий клік</b> по профілю відкриває меню: перейменувати, "
    "прив'язати до програми (.exe) для автоперемикання, дублювати, експорт / імпорт, готові набори.":
        "A profile is a separate set of assignments, e.g. for games, editing or work. Click to switch to a "
        "profile, <b>“+”</b> creates a new one.<br><br><b>Right-click</b> a profile for its menu: rename, link to "
        "an app (.exe) for automatic switching, duplicate, export / import, ready-made sets.",
    "Підключення і пам'ять макропада": "Connection and macropad memory",
    "Тут видно, чи підключено макропад. Налаштування автоматично записуються в його пам'ять (до 8 профілів), "
    "тож клавіші, медіа, перемикання профілів і прості макроси працюють навіть без запущеної програми.":
        "This shows whether the macropad is connected. Your settings are saved to its memory automatically (up to "
        "8 profiles), so keys, media, profile switching and simple macros work even without the app.",
    "Налаштування і довідка": "Settings and help",
    "<b>Шестерня</b> — налаштування: автозапуск разом з Windows, екранний індикатор (OSD), автоперемикання "
    "профілів, з якого профілю стартує макропад, оновлення прошивки.<br><br><b>Знак питання</b> — довідка: ці "
    "підказки ще раз і повна інструкція з картинками та відповідями на часті питання.":
        "<b>The gear</b> — settings: language, starting with Windows, on-screen indicator (OSD), automatic profile "
        "switching, the profile the macropad starts with, firmware updates.<br><br><b>The question mark</b> — help: "
        "these tips again and the full illustrated manual with answers to common questions.",
    "Закрити підказки (Esc)": "Close the tips (Esc)",
    "Крок {n} з {total}": "Step {n} of {total}",
    "Пропустити": "Skip",
    "Почати": "Start",
    "Далі": "Next",
}
