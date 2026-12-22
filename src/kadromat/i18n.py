"""Interface language: Bulgarian (default, the texts in the code) or English.

Every user-visible text goes through tr(). The Bulgarian text is the key; when the interface is in
English tr() returns the translation from EN (or the Bulgarian text if there is none). Texts with
values use named fields: tr("Изтрити рамки: {n}").format(n=3).

The language is chosen at start-up (set_language) from the settings; a change in the
Език / Language menu takes effect when the program is started again.
"""
from __future__ import annotations

LANGUAGES = [("bg", "Български"), ("en", "English")]
DEFAULT = "bg"

_lang = DEFAULT


def set_language(code) -> str:
    global _lang
    _lang = code if code in dict(LANGUAGES) else DEFAULT
    return _lang


def language() -> str:
    return _lang


def tr(text: str) -> str:
    if _lang == "bg":
        return text
    return EN.get(text, text)


EN = {
    # ---- program
    "Кадромат": "Kadromat",

    # ---- panels
    "Скрий панела (Изглед → Панели го показва отново)": "Hide the panel (View → Panels shows it again)",
    "Върни панела в главния прозорец": "Return the panel to the main window",
    "Откачи панела": "Detach the panel",
    "Върни предишния размер": "Restore the previous size",
    "Цял екран": "Full screen",
    "Изображение": "Image",
    "Миниатюри": "Thumbnails",
    "Рамки": "Frames",

    # ---- central area
    "▶  Старт на обработката": "▶  Start processing",
    "Обработва всички изображения от партидата (F5)": "Processes all images in the batch (F5)",
    "Само избраните": "Selected only",
    "Обработва само избраните изображения (Shift+F5)": "Processes only the selected images (Shift+F5)",
    "Намаляване (−)": "Zoom out (−)",
    "Увеличаване (+)": "Zoom in (+)",
    "Мащаб – въведете стойност и натиснете Enter": "Zoom – type a value and press Enter",
    "Побери": "Fit",
    "Побиране в прозореца (Ctrl+0)": "Fit to window (Ctrl+0)",
    "Реален размер (Ctrl+1)": "Actual size (Ctrl+1)",
    "Отворете папка със сканове: Файл → Отвори папка… (Ctrl+O)":
        "Open a folder of scans: File → Open folder… (Ctrl+O)",

    # ---- menus
    "&Файл": "&File",
    "Отвори папка…": "Open folder…",
    "Зарежда всички сканове от папка": "Loads all scans from a folder",
    "Отвори файл…": "Open file…",
    "Добавя едно или няколко изображения към заредените (Ctrl/Shift+щракване в прозореца)":
        "Adds one or more images to those already loaded (Ctrl/Shift+click in the dialog)",
    "Включи подпапките": "Include subfolders",
    "При отваряне на папка се зареждат и сканове от подпапките":
        "When a folder is opened, scans from its subfolders are loaded too",
    "Отвори проект…": "Open project…",
    "Запази проекта": "Save project",
    "Запази проекта като…": "Save project as…",
    "Възстанови последната сесия": "Restore last session",
    "Зарежда партидата и рамките от последното затваряне на програмата":
        "Loads the batch and frames from when the program was last closed",
    "Изход": "Exit",
    "&Редактиране": "&Edit",
    "Отмени": "Undo",
    "Повтори": "Redo",
    "Избери всички изображения": "Select all images",
    "Избери всички нечетни рамки": "Select all odd frames",
    "Избира 1-ва, 3-та, 5-а… миниатюра (напр. всички леви страници)":
        "Selects the 1st, 3rd, 5th… thumbnail (e.g. all left pages)",
    "Избери всички четни рамки": "Select all even frames",
    "Избира 2-ра, 4-та, 6-а… миниатюра (напр. всички десни страници)":
        "Selects the 2nd, 4th, 6th… thumbnail (e.g. all right pages)",
    "Приложи рамките на показаното изображение към избраните":
        "Apply the frames of the shown image to the selected ones",
    "Копира позициите на всички рамки и изправянето на текста от показаното изображение към всички избрани":
        "Copies the positions and text straightening of all frames of the shown image to all selected images",
    "Приложи рамките на избраното изображение към останалите до края":
        "Apply the frames of the selected image to all subsequent images",
    "Копира рамките и изправянето на текста от показаното изображение към всички следващи до края на списъка":
        "Copies the frames and text straightening of the shown image to all following images, to the end of the list",
    "Няма следващи изображения": "There are no following images",
    "Първо изберете рамка": "Select a frame first",
    "Премахни избраните от партидата": "Remove selected from the batch",
    "Файловете не се изтриват от диска": "The files are not deleted from the disk",
    "Завърти по часовниковата стрелка": "Rotate clockwise",
    "Завърта избраните изображения на 90° надясно заедно с рамките им":
        "Turns the selected images 90° to the right together with their frames",
    "Завърти обратно на часовниковата стрелка": "Rotate counter-clockwise",
    "Завърта избраните изображения на 90° наляво заедно с рамките им":
        "Turns the selected images 90° to the left together with their frames",
    "&Рамки": "Fra&mes",
    "Добави рамка": "Add frame",
    "Добави 2 стандартни рамки": "Add 2 standard frames",
    "Добави 4 стандартни рамки": "Add 4 standard frames",
    "Копирай настройки между рамки…": "Copy settings between frames…",
    "Изтрий избраната рамка": "Delete the selected frame",
    "Изтрий всички рамки": "Delete all frames",
    "Приложи избраната рамка към избраните изображения": "Apply the selected frame to the selected images",
    "Премахни избраната рамка от избраните изображения": "Remove the selected frame from the selected images",
    "Запази рамките като шаблон…": "Save frames as template…",
    "Зареди шаблон с рамки…": "Load frame template…",
    "&Изглед": "&View",
    "Увеличи": "Zoom in",
    "Намали": "Zoom out",
    "Побери в прозореца": "Fit to window",
    "Реален размер (100%)": "Actual size (100%)",
    "Следващо изображение": "Next image",
    "Предишно изображение": "Previous image",
    "Панели": "Panels",
    "Стандартна подредба на панелите": "Standard panel layout",
    "Връща трите панела на местата им в главния прозорец":
        "Returns the three panels to their places in the main window",
    "&Обработка": "&Processing",
    "Старт – всички изображения": "Start – all images",
    "Старт – само избраните": "Start – selected only",
    "Настройки…": "Settings…",
    "Отвори папката с дневници": "Open the log folder",
    "&Помощ": "&Help",
    "Ръководство": "Guide",
    "Относно": "About",

    # ---- main window messages
    "Проектът има незапазени промени. Да се запази ли?": "The project has unsaved changes. Save it?",
    "Папка със сканове": "Folder of scans",
    "В избраната папка няма изображения (.tif, .jpg, .png).":
        "The selected folder contains no images (.tif, .jpg, .png).",
    "Заредени {n} изображения от {folder}": "Loaded {n} image(s) from {folder}",
    "Отваряне на файлове": "Open files",
    "Изображения": "Images",
    "Проект {app}": "{app} project",
    "Избраните файлове вече са заредени.": "The selected files are already loaded.",
    "Добавен файл: {path}": "File added: {path}",
    "Добавени {n} файла от {folder}": "Added {n} files from {folder}",
    " (1 вече беше зареден)": " (1 was already loaded)",
    " ({n} вече бяха заредени)": " ({n} were already loaded)",
    "{msg} · общо {n}": "{msg} · {n} in total",
    "<b>{name}</b> ({w}×{h})  ·  избрани: {sel} от {total}": "<b>{name}</b> ({w}×{h})  ·  selected: {sel} of {total}",
    "Изображения в партидата: {n}": "Images in the batch: {n}",
    "Няма избрано изображение": "No image selected",
    "Файл → Отвори папка… (Ctrl+O)": "File → Open folder… (Ctrl+O)",
    "Зареждане…": "Loading…",
    "Грешка при зареждане:\n{err}": "Error while loading:\n{err}",
    "Показано е {name} – първото избрано изображение с „{frame}“":
        "Showing {name} – the first selected image with “{frame}”",
    "Избрани са {n} изображения с „{frame}“": "Selected {n} image(s) with “{frame}”",
    "Избрани са {n} нечетни изображения": "Selected {n} odd image(s)",
    "Избрани са {n} четни изображения": "Selected {n} even image(s)",
    "Изправянето за „{frame}“ е включено за {n} избрани изображения (останалите изображения не се променят)":
        "Straightening for “{frame}” is on for {n} selected image(s) (the other images are not changed)",
    "Изправянето за „{frame}“ е изключено за {n} избрани изображения (останалите изображения не се променят)":
        "Straightening for “{frame}” is off for {n} selected image(s) (the other images are not changed)",
    "Изправянето за „{frame}“ е включено": "Straightening for “{frame}” is on",
    "Изправянето за „{frame}“ е изключено": "Straightening for “{frame}” is off",
    "„{frame}“ е добавена към {n} от {total} изображения": "“{frame}” was added to {n} of {total} image(s)",
    "Да се заменят ли текущите рамки с {n} стандартни рамки?": "Replace the current frames with {n} standard frames?",
    "Ляво": "Left",
    "Дясно": "Right",
    "Ляво – архив": "Left – archive",
    "Дясно – архив": "Right – archive",
    "Ляво – OCR": "Left – OCR",
    "Дясно – OCR": "Right – OCR",
    "Да се изтрият ли всички рамки ({n})?\nРамките се премахват от всички изображения.":
        "Delete all frames ({n})?\nThe frames are removed from all images.",
    "Изтрити рамки: {n}": "Frames deleted: {n}",
    "„{frame}“ е приложена към {n} избрани изображения": "“{frame}” was applied to {n} selected image(s)",
    "„{frame}“ е премахната от {n} избрани изображения (рамката остава за останалите)":
        "“{frame}” was removed from {n} selected image(s) (the frame stays on the others)",
    "Да се изтрие ли „{frame}“?": "Delete “{frame}”?",
    "Нужни са поне две рамки, за да се копират настройки.": "At least two frames are needed to copy settings.",
    "„{frame}“": "“{frame}”",
    "Настройките на „{src}“ са копирани в {names}": "The settings of “{src}” were copied to {names}",
    " (размери {w}×{h} – за {n} избрани изображения)": " (size {w}×{h} – for {n} selected image(s))",
    " (размерите не са променени – целевите рамки не са приложени към избраните изображения)":
        " (sizes not changed – the target frames are not applied to the selected images)",
    "Рамките са приложени към {n} изображения": "The frames were applied to {n} image(s)",
    "Няма рамки за запазване.": "There are no frames to save.",
    "Запазване на шаблон": "Save template",
    "шаблон.json": "template.json",
    "Шаблон с рамки": "Frame template",
    "Зареждане на шаблон": "Load template",
    "Неуспешно зареждане на шаблона:\n{err}": "Could not load the template:\n{err}",
    "Премахнати от партидата: {n} (файловете не са изтрити)": "Removed from the batch: {n} (the files were not deleted)",
    "Завъртени по часовниковата стрелка: {n} изображения": "Rotated clockwise: {n} image(s)",
    "Завъртени обратно на часовниковата стрелка: {n} изображения": "Rotated counter-clockwise: {n} image(s)",
    "Завърти по часовниковата стрелка ({n})": "Rotate clockwise ({n})",
    "Завърти обратно на часовниковата стрелка ({n})": "Rotate counter-clockwise ({n})",
    "Премахни от партидата ({n})": "Remove from the batch ({n})",
    "Покажи файла във Finder": "Show the file in Finder",
    "Покажи файла в Explorer": "Show the file in Explorer",
    "Отваряне на проект": "Open project",
    "Няма запазена предишна сесия.": "There is no saved previous session.",
    "Неуспешно отваряне:\n{err}": "Could not open:\n{err}",
    "{n} файла от проекта липсват и са пропуснати.\nНапр.: {path}":
        "{n} file(s) of the project are missing and were skipped.\nE.g.: {path}",
    "проект": "project",
    "Запазване на проект": "Save project",
    "Неуспешен запис:\n{err}": "Could not save:\n{err}",
    "Проектът е запазен: {path}": "Project saved: {path}",
    "Няма активни рамки. Добавете рамка с бутона „＋ Рамка“.":
        "There are no active frames. Add a frame with the “＋ Frame” button.",
    "Не е избрана изходна папка за:\n• ": "No output folder is chosen for:\n• ",
    "Към избраните изображения не е приложена нито една активна рамка.":
        "No active frame is applied to the selected images.",
    "{n} изображения нямат нито една активна рамка и ще бъдат пропуснати.\nДа продължи ли обработката?":
        "{n} image(s) have no active frame and will be skipped.\nContinue processing?",
    "Файл за запис съвпада с оригинален скан – това би го презаписало!\n{path}\n"
    "Променете изходната папка или шаблона за име.":
        "An output file is the same as an original scan – it would be overwritten!\n{path}\n"
        "Change the output folder or the file name template.",
    "Шаблоните за име дават еднакви имена на файлове ({n} случая), напр.:\n{path}\n"
    "(рамки „{a}“ и „{b}“).\nДобавете различен суфикс (напр. -l / -r) или различна папка.":
        "The name templates give identical file names ({n} case(s)), e.g.:\n{path}\n"
        "(frames “{a}” and “{b}”).\nAdd a different suffix (e.g. -l / -r) or a different folder.",
    "{n} от файловете за запис вече съществуват в изходните папки.":
        "{n} of the output files already exist in the output folders.",
    "Презапиши": "Overwrite",
    "Пропусни съществуващите": "Skip existing",
    "Отказ": "Cancel",
    "Настройки": "Settings",
    "Броячът започва отначало за всяка папка": "The counter restarts for every folder",
    "При заредени подпапки: броячът на всяка рамка започва от своята начална стойност\n"
    "във всяка папка. Началната стойност се задава в рамката („Брояч от“).":
        "With subfolders loaded: the counter of every frame starts from its start value\n"
        "in every folder. The start value is set in the frame (“Counter from”).",
    "Брой изображения, обработвани едновременно. За мрежови дискове 1–2 е достатъчно.":
        "Number of images processed at the same time. For network drives 1–2 is enough.",
    "Брояч (%c):": "Counter (%c):",
    "Паралелна обработка (нишки):": "Parallel processing (threads):",
    "„{frame}“ не е приложена към показаното изображение.": "“{frame}” is not applied to the shown image.",
    "Грешка: {err}": "Error: {err}",
    "Преглед – {frame}": "Preview – {frame}",
    "  ·  изправяне: {angle}°": "  ·  straightening: {angle}°",
    "  ·  изправяне: не е нужно": "  ·  straightening: not needed",
    "Ръководство – {app}": "Guide – {app}",
    "Затвори": "Close",
    "Относно {app}": "About {app}",
    "Пакетно разделяне и запис на сканирани изображения.": "Batch splitting and saving of scanned images.",
    "Дигитализационен център на Народна библиотека „Иван Вазов“ – Пловдив":
        "Digitization Centre of the National Library “Ivan Vazov”, Plovdiv",
    "Създател: <b>{author}</b>": "Author: <b>{author}</b>",
    "Иван Крачанов": "Ivan Kratchanov",
    "Лиценз: MIT – <a href=\"{url}\">официално обяснение на правата</a>":
        "License: MIT – <a href=\"{url}\">official explanation of the rights</a>",
    "Езикът на интерфейса ще се смени след рестартиране на програмата. Да се рестартира ли сега?":
        "The interface language will change after the program is restarted. Restart now?",

    # ---- frame panel
    "Смяна на цвета на рамката": "Change the frame colour",
    "Активна": "Active",
    "Само активните рамки се записват при обработката": "Only active frames are saved during processing",
    "Покажи/скрий настройките": "Show/hide the settings",
    "Копиране на настройките на тази рамка към други рамки": "Copy the settings of this frame to other frames",
    "Изтриване на рамката": "Delete the frame",
    "Приложи към избраните": "Apply to selected",
    "Добавя рамката към избраните изображения, които още я нямат":
        "Adds the frame to the selected images that do not have it yet",
    "Премахни от избраните": "Remove from selected",
    "Премахва рамката само от избраните изображения;\nза останалите изображения тя се запазва":
        "Removes the frame only from the selected images;\nit stays on the other images",
    "Избери всички рамки": "Select all with this frame",
    "Избира всички изображения от партидата, към които е приложена тази рамка":
        "Selects all images of the batch that this frame is applied to",
    "Ш": "W",
    "В": "H",
    "Позиция:": "Position:",
    "Размери:": "Size:",
    "Формат:": "Format:",
    "Качество на JPEG (1–100). При 90 и повече не се прави цветово подсемплиране (4:4:4).":
        "JPEG quality (1–100). At 90 and above there is no chroma subsampling (4:4:4).",
    "Качество JPEG:": "JPEG quality:",
    "Компресия TIFF:": "TIFF compression:",
    "Цветове:": "Colours:",
    "Авто": "Auto",
    "Праг за черно-бяло: 0 = автоматичен (Otsu), 1–254 = ръчен":
        "Black-and-white threshold: 0 = automatic (Otsu), 1–254 = manual",
    "Праг ч/б:": "B/W threshold:",
    "Изберете изходна папка…": "Choose an output folder…",
    "Изходна папка. Може да съдържа %f, %p и др. (напр. D:\\Изход\\%f\\TIFF)":
        "Output folder. It can contain %f, %p etc. (e.g. D:\\Output\\%f\\TIFF)",
    "Изходна папка:": "Output folder:",
    "Име на файл:": "File name:",
    "Стойност на брояча %c за първото изображение в партидата.\n"
    "По подразбиране 1; задайте напр. 121, за да продължите номерацията.":
        "Value of the %c counter for the first image of the batch.\n"
        "1 by default; set e.g. 121 to continue a numbering.",
    "Брояч от:": "Counter from:",
    "Автоматично изправяне на текста": "Automatically straighten the text",
    "Открива наклона на редовете и завърта изрязването.\n"
    "Подходящо за вътрешните изрязвания (OCR / уеб).\n"
    "Включва/изключва се само за избраните изображения.\n"
    "Запълнено квадратче = различно за избраните изображения.":
        "Detects the slant of the lines and rotates the cut-out.\n"
        "Suitable for the inner cut-outs (OCR / web).\n"
        "It is switched on/off only for the selected images.\n"
        "Filled box = different for the selected images.",
    "Как се запълват ъглите (триъгълниците), появили се при завъртането:\n"
    "• По съседното съдържание – цветът се взема от съседните пиксели по всеки ръб\n"
    "  (напр. черно до черно поле, бежово до хартия), а текстурата (зърното на хартията)\n"
    "  се пресъздава от съседната област – подобно на „Content-Aware Fill“.\n"
    "• Цвят на хартията – един общ цвят на хартията.":
        "How the corners (triangles) left by the rotation are filled:\n"
        "• From neighbouring content – the colour is taken from the neighbouring pixels along each edge\n"
        "  (e.g. black next to a black border, beige next to paper), and the texture (the paper grain)\n"
        "  is recreated from the neighbouring area – similar to “Content-Aware Fill”.\n"
        "• Paper colour – one common paper colour.",
    "Запълване на ъглите:": "Corner fill:",
    "Преглед на резултата…": "Preview the result…",
    "Показва как ще изглежда файлът за запис от показаното изображение":
        "Shows how the output file of the shown image will look",
    "<span style='color:#e8a33d'>Не е приложена към избраните изображения.</span>":
        "<span style='color:#e8a33d'>Not applied to the selected images.</span>",
    "<span style='color:#e8a33d'>Приложена към {n} от {total} избрани изображения.</span>":
        "<span style='color:#e8a33d'>Applied to {n} of {total} selected images.</span>",
    "Приложена към избраното изображение.": "Applied to the selected image.",
    "Приложена към всички {n} избрани изображения.": "Applied to all {n} selected images.",
    ", кач. {q}": ", qual. {q}",
    ", изправяне": ", straightening",
    ", изправяне (част от избраните)": ", straightening (some of the selected)",
    "<span style='color:#e33'>не е избрана</span>": "<span style='color:#e33'>not chosen</span>",
    " (брояч от {n})": " (counter from {n})",
    "<b>Размери:</b> {size}<br><b>Формат:</b> {fmt} · {mode}{extra}{dsk}<br>"
    "<b>Изходна папка:</b> {out}<br><b>Име на файл:</b> {pattern}{cnt}":
        "<b>Size:</b> {size}<br><b>Format:</b> {fmt} · {mode}{extra}{dsk}<br>"
        "<b>Output folder:</b> {out}<br><b>File name:</b> {pattern}{cnt}",
    "Пример: ": "Example: ",
    "Изходна папка": "Output folder",
    "Цвят на рамката": "Frame colour",
    "Формат, качество JPEG и компресия TIFF": "Format, JPEG quality and TIFF compression",
    "Цветове и праг за черно-бяло": "Colours and black-and-white threshold",
    "Име на файл (шаблон)": "File name (template)",
    "По подразбиране не се копира – две рамки с еднакъв шаблон в една папка\n"
    "биха дали еднакви имена (напр. -l и -r трябва да се различават).":
        "Not copied by default – two frames with the same template in one folder\n"
        "would give identical names (e.g. -l and -r must differ).",
    "Начало на брояча („Брояч от“)": "Counter start (“Counter from”)",
    "Изправяне на текста и запълване на ъглите": "Text straightening and corner fill",
    "Размери Ш × В (за избраните изображения)": "Size W × H (for the selected images)",
    "Задава ширината и височината на целевите рамки като на рамката, от която се копира,\n"
    "за всички избрани изображения. Позицията се запазва.\n"
    "Ако рамката-източник не е приложена към избраните изображения, размерът се взема\n"
    "от първото изображение в партидата, което я има.":
        "Sets the width and height of the target frames to those of the frame copied from,\n"
        "for all selected images. The position is kept.\n"
        "If the source frame is not applied to the selected images, the size is taken\n"
        "from the first image of the batch that has it.",
    "Копиране на настройки между рамки": "Copy settings between frames",
    "Копирай от:": "Copy from:",
    "Към рамките": "To the frames",
    "Всички": "All",
    "Нито една": "None",
    "Какво да се копира": "What to copy",
    "Копирай": "Copy",
    "＋  Рамка": "＋  Frame",
    "Добавяне на нова рамка за изрязване": "Add a new cut-out frame",
    "2 стандартни": "2 standard",
    "Добавя 2 еднакви рамки: червена (ляво) и зелена (дясно)": "Adds 2 equal frames: red (left) and green (right)",
    "4 стандартни": "4 standard",
    "Добавя 4 рамки: ляво/дясно с полета (архив) и ляво/дясно вътрешно (OCR)":
        "Adds 4 frames: left/right with margins (archive) and left/right inner (OCR)",
    "Изтрий рамки": "Delete frames",
    "Изтрива всички рамки (от всички изображения)": "Deletes all frames (from all images)",
    "Няма рамки. Натиснете „＋ Рамка“, „2 стандартни“ или „4 стандартни“.":
        "No frames. Press “＋ Frame”, “2 standard” or “4 standard”.",

    # ---- model
    "Цветно": "Colour",
    "Сиво (greyscale)": "Greyscale",
    "Черно-бяло (1 бит)": "Black and white (1 bit)",
    "По съседното съдържание": "From neighbouring content",
    "Цвят на хартията": "Paper colour",
    "Без компресия": "No compression",
    "LZW (без загуби)": "LZW (lossless)",
    "Рамка {n}": "Frame {n}",
    "%f – име на папката с оригиналните сканове (напр. br01)\n"
    "%c – брояч, 5 цифри (00001); %3c – брояч с 3 цифри и т.н.\n"
    "     Началото на брояча се задава в полето „Брояч от“.\n"
    "%n – име на оригиналния файл без разширение\n"
    "%p – име на родителската папка на %f\n"
    "%i – номер на рамката\n"
    "%d – днешна дата (ГГГГММДД)\n"
    "%% – знак %\n"
    "Разширението (.tif / .jpg / .png) се добавя автоматично.":
        "%f – name of the folder with the original scans (e.g. br01)\n"
        "%c – counter, 5 digits (00001); %3c – counter with 3 digits, etc.\n"
        "     The counter start is set in the “Counter from” field.\n"
        "%n – name of the original file without extension\n"
        "%p – name of the parent folder of %f\n"
        "%i – frame number\n"
        "%d – today's date (YYYYMMDD)\n"
        "%% – the % sign\n"
        "The extension (.tif / .jpg / .png) is added automatically.",
    "Непознат формат: {fmt}": "Unknown format: {fmt}",

    # ---- thumbnails
    "{path}\nГрешка: {err}": "{path}\nError: {err}",

    # ---- batch
    "пропуснати съществуващи: {n}": "existing skipped: {n}",
    "{name}: изправяне {angle}°": "{name}: straightening {angle}°",
    "ГРЕШКА {path}: {err}": "ERROR {path}: {err}",
    "{app} – обработка": "{app} – processing",
    "<b>Обработка на {n} изображения</b>": "<b>Processing {n} image(s)</b>",
    "Отвори изходната папка": "Open the output folder",
    "Прекъсни": "Stop",
    "Начало: {time}, изображения: {n}, нишки: {workers}": "Start: {time}, images: {n}, threads: {workers}",
    "Последно обработен: {name}": "Last processed: {name}",
    "Обработени: {n} от {total}": "Processed: {n} of {total}",
    "Изминало време: {el}    Оставащо време: {rem}": "Elapsed time: {el}    Remaining time: {rem}",
    "Прекъсване… изчакване на текущите файлове.": "Stopping… waiting for the current files.",
    "ПРЕКЪСНАТО": "STOPPED",
    "ГОТОВО": "DONE",
    "{status}: успешно {ok}, грешки {errors}, време {time}": "{status}: succeeded {ok}, errors {errors}, time {time}",
    "<b>{status}</b> – успешно {ok}, грешки {errors}": "<b>{status}</b> – succeeded {ok}, errors {errors}",
    "Дневник: {path}": "Log: {path}",
}
