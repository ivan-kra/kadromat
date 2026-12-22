"""Кадромат main window."""
from __future__ import annotations

import copy
import json
import os
import sys
from collections import OrderedDict

from PySide6.QtCore import (
    QByteArray, QEvent, QItemSelection, QItemSelectionModel, QLibraryInfo, QLocale, QPoint, QProcess, QRect, QSize, Qt,
    QThreadPool, QTimer, QTranslator, QUrl,
)
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QGuiApplication, QIcon, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QDockWidget, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea, QSpinBox, QStyle, QStyleFactory,
    QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from . import __version__, i18n, imaging
from .batch import BatchDialog, Task
from .canvas import ImageCanvas
from .i18n import tr
from .framepanel import CopySettingsDialog, FrameBox, FramePanel, copy_frame_settings
from .model import (
    LEGACY_PROJECT_EXT, PROJECT_EXT, PROJECT_EXTS, FrameDef, ImageEntry, Project, output_path, preset_frame,
    natural_key, scan_folder,
)
from .thumbs import ROLE_ENTRY, PreviewJob, ThumbList, _Signals, np_to_qimage

APP_NAME = "Кадромат"          # also the settings folder name: not translated
AUTHOR = "Иван Крачанов"
LICENSE_URL = "https://opensource.org/license/mit"
RESTART_QUESTION = "Езикът на интерфейса ще се смени след рестартиране на програмата. Да се рестартира ли сега?"


def app_title() -> str:
    """Program name as shown to the user: Кадромат, in English Kadromat."""
    return tr(APP_NAME)


def image_filter() -> str:
    return tr("Изображения") + " (*.tif *.tiff *.jpg *.jpeg *.png *.bmp)"


def project_filter(open_old=False) -> str:
    exts = f"*{PROJECT_EXT} *{LEGACY_PROJECT_EXT}" if open_old else f"*{PROJECT_EXT}"
    return tr("Проект {app}").format(app=app_title()) + f" ({exts})"


# --------------------------------------------------------------------------- paths / settings

def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


IS_MAC = sys.platform == "darwin"


def data_dir() -> str:
    """Portable: keep settings next to the program; fall back to %APPDATA% if not writable.
    On macOS settings live in ~/Library/Application Support (an .app must not write into itself)."""
    if IS_MAC:
        d = os.path.join(os.path.expanduser("~/Library/Application Support"), APP_NAME)
        os.makedirs(d, exist_ok=True)
        return d
    d = os.path.join(app_dir(), "data")
    try:
        os.makedirs(d, exist_ok=True)
        test = os.path.join(d, ".w")
        with open(test, "w") as fh:
            fh.write("1")
        os.remove(test)
        return d
    except OSError:
        d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
        os.makedirs(d, exist_ok=True)
        return d


def resource(name: str) -> str:
    base = getattr(sys, "_MEIPASS", app_dir())
    for p in (os.path.join(base, "resources", name), os.path.join(app_dir(), "resources", name)):
        if os.path.exists(p):
            return p
    return ""


class Settings:
    def __init__(self):
        self.path = os.path.join(data_dir(), "settings.json")
        self.d = {}
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                self.d = json.load(fh)
        except (OSError, ValueError):
            self.d = {}

    def get(self, k, default=None):
        return self.d.get(k, default)

    def set(self, k, v):
        self.d[k] = v

    def save(self):
        try:
            tmp = self.path + ".part"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.d, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass


HELP_HTML = """
<h2>Кадромат – кратко ръководство</h2>
<h3>Работен процес</h3>
<ol>
<li><b>Файл → Отвори папка…</b> (Ctrl+O) – избира папка със сканове. Отметката
<b>Файл → Включи подпапките</b> (включена по подразбиране) определя дали се зареждат и подпапките. Папка може и да се провлачи в прозореца.
Отделни изображения се зареждат с <b>Файл → Отвори файл…</b> (Ctrl+Shift+F) –
в прозореца можете да изберете няколко файла с <b>Ctrl</b>/<b>Shift</b>+щракване или с плъзгане на мишката.
Всяко следващо „Отвори файл…“ <b>добавя</b> файловете към вече заредените (повторно избран файл не се добавя втори път).
Нова партида започва с <b>Отвори папка…</b>; ненужни миниатюри се махат с десен бутон → „Премахни от партидата“.</li>
<li>Изберете миниатюри долу: щракване, <b>Shift</b>/<b>Ctrl</b>+щракване или <b>Ctrl+A</b> за всички.
<b>Редактиране → Избери всички нечетни / четни рамки</b> избира 1-ва, 3-та, 5-а… или 2-ра, 4-та, 6-а… миниатюра.</li>
<li>Добавете рамки с бутона <b>＋ Рамка</b> в десния панел. <b>2 стандартни</b> добавя две еднакви рамки –
червена (ляво) и зелена (дясно); <b>4 стандартни</b> добавя четири (архив и OCR).
<b>Новата рамка се добавя само към избраните изображения</b> (ако няма избрани – към всички).
Бутонът <b>Изтрий рамки</b> изтрива всички рамки наведнъж.
Щракнете върху кутийка на рамка, за да я разгънете и настроите: размери, формат, качество, цветове,
изходна папка, шаблон за име и начало на брояча. Бутонът <b>⧉</b> на рамката (или
<b>Рамки → Копирай настройки между рамки…</b>) копира избрани настройки от една рамка към други.</li>
<li>Наместете рамките в централната област с мишката (влачене на вътрешността – преместване;
влачене на ръб или ъгъл – оразмеряване). Промяната се прилага към <b>всички избрани</b> изображения,
към които рамката е приложена. Останалите изображения не се засягат – така могат да се коригират
само „сбърканите“ кадри.</li>
<li>Кутийката на рамката показва към колко от избраните изображения е приложена. Бутоните
<b>Приложи към избраните</b> и <b>Премахни от избраните</b> добавят или махат рамката само за избраните
изображения (напр. корицата може да има само една рамка). Миниатюрите показват рамките на всяко изображение.
При щракване върху кутийка на рамка, която показаното изображение няма, в центъра се показва първото
избрано изображение с тази рамка. Бутонът <b>Избери всички рамки</b> в кутийката избира всички
изображения от партидата, към които е приложена рамката.</li>
<li>За да зададете едни и същи рамки до края на партидата, наместете ги на едно изображение и натиснете <b>P</b>
(или десен бутон върху миниатюрата → <b>Приложи рамките на избраното изображение към останалите до края</b>).
Всички следващи изображения получават същите рамки – позиция, размери и включено или изключено изправяне на текста.
Ръчно коригираните рамки на следващите изображения <b>се заменят</b>; действието се отменя с <b>Ctrl+Z</b>.
Ако са избрани няколко изображения, се вземат рамките на показаното в центъра. С <b>X</b> избраната рамка се премахва от избраните изображения.</li>
<li><b>▶ Старт</b> (F5) обработва всички изображения от партидата; <b>Само избраните</b> (Shift+F5) – само избраните.
За всяко изображение се записват само рамките, приложени към него.</li>
</ol>
<h3>Шаблон за име на файл</h3>
<table cellpadding="2">
<tr><td><b>%f</b></td><td>име на папката с оригиналните сканове (напр. br01)</td></tr>
<tr><td><b>%c</b></td><td>брояч с 5 цифри (00001). <b>%3c</b> – с 3 цифри и т.н.</td></tr>
<tr><td><b>%n</b></td><td>име на оригиналния файл (без разширение)</td></tr>
<tr><td><b>%p</b></td><td>име на родителската папка</td></tr>
<tr><td><b>%i</b></td><td>номер на рамката</td></tr>
<tr><td><b>%d</b></td><td>дата ГГГГММДД</td></tr>
<tr><td><b>%%</b></td><td>знак %</td></tr>
</table>
<p>Пример: папка <i>br01</i>, рамка 1 с шаблон <b>%f-%c-l</b> и рамка 2 с <b>%f-%c-r</b> →
<i>br01-00005-l.tif</i>, <i>br01-00005-r.tif</i>.</p>
<p><b>Брояч от:</b> полето под шаблона за име задава стойността на <b>%c</b> за първия скан в партидата
(по подразбиране 1). Всяка рамка има собствено начало – напр. 121, за да продължи номерацията на книга,
сканирана на части. Броячът следва поредния номер на скана в партидата, затова лявата и дясната
страница от един скан получават еднакъв номер. При заредени подпапки броячът започва отначало за всяка
папка (може да се промени в <b>Обработка → Настройки</b>).
Токените могат да се използват и в изходната папка, напр. <i>D:\\Изход\\%f\\TIFF</i>.</p>
<h3>Клавиши</h3>
<table cellpadding="2">
<tr><td><b>+ / −</b>, Ctrl+колелце</td><td>увеличаване / намаляване</td></tr>
<tr><td><b>Ctrl+колелце</b> (в миниатюрите)</td><td>по-големи / по-малки миниатюри</td></tr>
<tr><td><b>Ctrl+0</b> / <b>Ctrl+1</b></td><td>побиране в прозореца / 100%</td></tr>
<tr><td><b>Интервал</b> + влачене, средно копче</td><td>местене на изображението („ръка“)</td></tr>
<tr><td><b>Стрелки</b> (Shift = ×10)</td><td>преместване на избраната рамка с 1 px</td></tr>
<tr><td><b>Ctrl+стрелки</b></td><td>промяна на ширината/височината на избраната рамка</td></tr>
<tr><td><b>PgUp / PgDn</b></td><td>предишно / следващо изображение</td></tr>
<tr><td><b>R</b> / <b>Shift+R</b></td><td>завъртане на избраните изображения по / обратно на часовниковата стрелка</td></tr>
<tr><td><b>P</b></td><td>прилагане на рамките на избраното изображение към останалите до края</td></tr>
<tr><td><b>X</b></td><td>премахване на избраната рамка от избраните изображения</td></tr>
<tr><td><b>F</b></td><td>показване / скриване на панела „Рамки“</td></tr>
<tr><td><b>Ctrl+Z / Ctrl+Y</b></td><td>отмяна / повторение на промени по рамките</td></tr>
<tr><td><b>Delete</b> (в миниатюрите)</td><td>премахване от партидата (файлът не се изтрива)</td></tr>
<tr><td><b>F5 / Shift+F5</b></td><td>старт на всички / само избраните</td></tr>
</table>
<h3>Панели и два монитора</h3>
<p>Трите области (<b>Изображение</b>, <b>Миниатюри</b>, <b>Рамки</b>) са панели. Плъзнете панел за заглавната
му лента, за да го преместите на друго място в прозореца или върху друг панел, или го пуснете извън
прозореца – например на втория монитор. Двойно щракване върху заглавната лента откача панела или го връща
обратно. Откаченият панел има бутон <b>Цял екран</b> в заглавната лента – разпъва го на целия монитор, на който се
намира; размерът се променя и с плъзгане на краищата. Подредбата се запазва при затваряне на програмата. <b>Изглед → Панели</b> показва скрит панел, а
<b>Изглед → Стандартна подредба на панелите</b> връща всичко по местата му.</p>
<h3>Завъртане на изображения</h3>
<p>Ако страница е сканирана напречно (напр. илюстрация в пейзажна ориентация), изберете миниатюрата ѝ (или няколко) и
натиснете <b>R</b> – завъртане на 90° по часовниковата стрелка, или <b>Shift+R</b> – обратно на часовниковата стрелка.
Същите команди има в менюто при десен бутон върху миниатюрите и в <b>Редактиране</b>. Рамките на завъртяните
изображения се завъртат заедно с тях и запазват пропорциите си – покриват същата част от страницата. Изрязаните
файлове се записват завъртени; оригиналните сканове не се променят. Завъртането може да се отмени с Ctrl+Z.</p>
<h3>Изправяне на текста</h3>
<p>Опцията „Автоматично изправяне на текста“ на рамка открива наклона на редовете (до ±5°)
и завърта изрязването. Опцията се включва/изключва <b>само за избраните изображения</b> – напр.
изберете страниците с илюстрации и изключете изправянето само за тях. Ако избраните изображения имат
различна стойност, квадратчето е запълнено наполовина; щракване го включва за всички избрани.
Когато рамки се прилагат към други изображения, изправянето се копира заедно с тях.
Ъглите (триъгълниците), останали без изображение, се запълват според
настройката <b>Запълване на ъглите</b>:</p>
<ul>
<li><b>По съседното съдържание</b> (препоръчително) – цветът се взема от съседните пиксели по всеки ръб
(черно до черно поле, бежово до хартия), а текстурата (зърното на хартията или плата) се пресъздава от
съседната област – подобно на „Content-Aware Fill“ във Photoshop. Буквите не се копират.</li>
<li><b>Цвят на хартията</b> – един общ цвят, изчислен от хартията.</li>
</ul>
<p>Използвайте „Преглед на резултата…“, за да проверите ефекта.</p>
<h3>Файлове</h3>
<p>TIFF файловете се записват без компресия (или LZW по избор) със същата резолюция (DPI) и
ICC цветови профил като оригинала. Всеки файл се записва първо като временен и се преименува
едва след успешен запис. Дневник на всяка обработка се пази в папка <i>data\\logs</i>.</p>
<h3>Език на интерфейса</h3>
<p>Менюто <b>Език / Language</b> превключва интерфейса между български и английски. Изборът се запазва в
настройките и се прилага след рестартиране – програмата предлага да се рестартира веднага и отваря отново
заредената партида. Езикът не влияе на записваните файлове.</p>
<h3>Създател и лиценз</h3>
<p>Създател: <b>Иван Крачанов</b>. Copyright © 2026 Иван Крачанов.</p>
<p>Кадромат се разпространява под <b>лиценз MIT</b>. Всеки може безплатно да използва, копира, променя, обединява с
други програми, публикува, разпространява, преотстъпва и продава копия на програмата, при условие че бележката за
авторските права и текстът на лиценза се запазват във всички копия. Програмата се предоставя „както е“, без
каквато и да е гаранция.</p>
<p>Пълният текст е във файла <i>LICENSE</i> до програмата. Официално обяснение на лиценза:
<a href="https://opensource.org/license/mit">https://opensource.org/license/mit</a></p>
"""


HELP_HTML_EN = """
<h2>Kadromat – short guide</h2>
<h3>Workflow</h3>
<ol>
<li><b>File → Open folder…</b> (Ctrl+O) chooses a folder of scans. The check mark
<b>File → Include subfolders</b> (on by default) decides whether subfolders are loaded too. A folder can also be dragged onto the window.
Single images are loaded with <b>File → Open file…</b> (Ctrl+Shift+F) –
in the dialog you can choose several files with <b>Ctrl</b>/<b>Shift</b>+click or by dragging the mouse.
Every further “Open file…” <b>adds</b> the files to those already loaded (a file chosen again is not added twice).
A new batch starts with <b>Open folder…</b>; unneeded thumbnails are removed with right-click → “Remove from the batch”.</li>
<li>Select thumbnails at the bottom: click, <b>Shift</b>/<b>Ctrl</b>+click or <b>Ctrl+A</b> for all.
<b>Edit → Select all odd / even frames</b> selects the 1st, 3rd, 5th… or the 2nd, 4th, 6th… thumbnail.</li>
<li>Add frames with the <b>＋ Frame</b> button in the right panel. <b>2 standard</b> adds two equal frames –
red (left) and green (right); <b>4 standard</b> adds four (archive and OCR).
<b>A new frame is added only to the selected images</b> (to all of them if none are selected).
The <b>Delete frames</b> button deletes all frames at once.
Click a frame's box to expand and set it up: size, format, quality, colours,
output folder, file name template and counter start. The frame's <b>⧉</b> button (or
<b>Frames → Copy settings between frames…</b>) copies chosen settings from one frame to others.</li>
<li>Place the frames in the central area with the mouse (drag the inside to move;
drag an edge or a corner to resize). The change applies to <b>all selected</b> images
the frame is applied to. The other images are not affected – so only the “wrong” shots
can be corrected.</li>
<li>The frame's box shows how many of the selected images it is applied to. The buttons
<b>Apply to selected</b> and <b>Remove from selected</b> add or remove the frame only for the selected
images (e.g. the cover may have only one frame). The thumbnails show the frames of every image.
When you click the box of a frame that the shown image does not have, the centre shows the first
selected image with that frame. The <b>Select all with this frame</b> button in the box selects all
images of the batch the frame is applied to.</li>
<li>To use the same frames to the end of the batch, place them on one image and press <b>P</b>
(or right-click the thumbnail → <b>Apply the frames of the selected image to all subsequent images</b>).
All following images get the same frames – position, size and straightening of the text on or off.
Frames corrected by hand on the following images <b>are replaced</b>; <b>Ctrl+Z</b> undoes the action.
If several images are selected, the frames of the one shown in the centre are used. <b>X</b> removes the selected frame from the selected images.</li>
<li><b>▶ Start</b> (F5) processes all images of the batch; <b>Selected only</b> (Shift+F5) only the selected ones.
For every image only the frames applied to it are saved.</li>
</ol>
<h3>File name template</h3>
<table cellpadding="2">
<tr><td><b>%f</b></td><td>name of the folder with the original scans (e.g. br01)</td></tr>
<tr><td><b>%c</b></td><td>counter with 5 digits (00001). <b>%3c</b> – with 3 digits, etc.</td></tr>
<tr><td><b>%n</b></td><td>name of the original file (without extension)</td></tr>
<tr><td><b>%p</b></td><td>name of the parent folder</td></tr>
<tr><td><b>%i</b></td><td>frame number</td></tr>
<tr><td><b>%d</b></td><td>date YYYYMMDD</td></tr>
<tr><td><b>%%</b></td><td>the % sign</td></tr>
</table>
<p>Example: folder <i>br01</i>, frame 1 with the template <b>%f-%c-l</b> and frame 2 with <b>%f-%c-r</b> →
<i>br01-00005-l.tif</i>, <i>br01-00005-r.tif</i>.</p>
<p><b>Counter from:</b> the field below the name template sets the value of <b>%c</b> for the first scan of the batch
(1 by default). Every frame has its own start – e.g. 121 to continue the numbering of a book
scanned in parts. The counter follows the scan's position in the batch, so the left and right
page of one scan get the same number. With subfolders loaded the counter starts again for every
folder (this can be changed in <b>Processing → Settings</b>).
The tokens can be used in the output folder too, e.g. <i>D:\\Output\\%f\\TIFF</i>.</p>
<h3>Keys</h3>
<table cellpadding="2">
<tr><td><b>+ / −</b>, Ctrl+wheel</td><td>zoom in / out</td></tr>
<tr><td><b>Ctrl+wheel</b> (in the thumbnails)</td><td>larger / smaller thumbnails</td></tr>
<tr><td><b>Ctrl+0</b> / <b>Ctrl+1</b></td><td>fit to window / 100%</td></tr>
<tr><td><b>Space</b> + drag, middle button</td><td>move the image (“hand”)</td></tr>
<tr><td><b>Arrows</b> (Shift = ×10)</td><td>move the selected frame by 1 px</td></tr>
<tr><td><b>Ctrl+arrows</b></td><td>change the width/height of the selected frame</td></tr>
<tr><td><b>PgUp / PgDn</b></td><td>previous / next image</td></tr>
<tr><td><b>R</b> / <b>Shift+R</b></td><td>rotate the selected images clockwise / counter-clockwise</td></tr>
<tr><td><b>P</b></td><td>apply the frames of the selected image to all subsequent images</td></tr>
<tr><td><b>X</b></td><td>remove the selected frame from the selected images</td></tr>
<tr><td><b>F</b></td><td>show / hide the “Frames” panel</td></tr>
<tr><td><b>Ctrl+Z / Ctrl+Y</b></td><td>undo / redo changes to the frames</td></tr>
<tr><td><b>Delete</b> (in the thumbnails)</td><td>remove from the batch (the file is not deleted)</td></tr>
<tr><td><b>F5 / Shift+F5</b></td><td>start all / selected only</td></tr>
</table>
<h3>Panels and two monitors</h3>
<p>The three areas (<b>Image</b>, <b>Thumbnails</b>, <b>Frames</b>) are panels. Drag a panel by its title
bar to move it elsewhere in the window or onto another panel, or drop it outside the
window – for example on the second monitor. Double-clicking the title bar detaches the panel or puts it
back. A detached panel has a <b>Full screen</b> button in its title bar – it fills the whole monitor the panel is
on; the size can also be changed by dragging the edges. The arrangement is kept when the program is closed. <b>View → Panels</b> shows a hidden panel, and
<b>View → Standard panel layout</b> puts everything back in its place.</p>
<h3>Rotating images</h3>
<p>If a page was scanned sideways (e.g. an illustration in landscape orientation), select its thumbnail (or several) and
press <b>R</b> to rotate 90° clockwise, or <b>Shift+R</b> to rotate counter-clockwise.
The same commands are in the right-click menu of the thumbnails and in <b>Edit</b>. The frames of the rotated
images turn with them and keep their proportions – they cover the same part of the page. The cut-out
files are saved rotated; the original scans are not changed. A rotation can be undone with Ctrl+Z.</p>
<h3>Straightening the text</h3>
<p>The frame option “Automatically straighten the text” detects the slant of the lines (up to ±5°)
and rotates the cut-out. The option is switched on/off <b>only for the selected images</b> – e.g.
select the pages with illustrations and switch straightening off only for them. If the selected images have
different values, the check box is half filled; a click switches it on for all selected.
When frames are applied to other images, the straightening setting is copied with them.
The corners (triangles) left without image are filled according to
the <b>Corner fill</b> setting:</p>
<ul>
<li><b>From neighbouring content</b> (recommended) – the colour is taken from the neighbouring pixels along each edge
(black next to a black border, beige next to paper), and the texture (the grain of the paper or cloth) is recreated from
the neighbouring area – similar to “Content-Aware Fill” in Photoshop. Letters are not copied.</li>
<li><b>Paper colour</b> – one common colour, computed from the paper.</li>
</ul>
<p>Use “Preview the result…” to check the effect.</p>
<h3>Files</h3>
<p>TIFF files are saved uncompressed (or LZW if chosen) with the same resolution (DPI) and
ICC colour profile as the original. Every file is first written as a temporary file and renamed
only after it was written successfully. A log of every run is kept in the <i>data\\logs</i> folder.</p>
<h3>Interface language</h3>
<p>The <b>Език / Language</b> menu switches the interface between Bulgarian and English. The choice is kept in the
settings and applied after a restart – the program offers to restart at once and reopens the loaded
batch. The language does not affect the saved files.</p>
<h3>Author and license</h3>
<p>Author: <b>Ivan Kratchanov</b>. Copyright © 2026 Ivan Kratchanov.</p>
<p>Kadromat is distributed under the <b>MIT license</b>. Anyone may use, copy, modify, merge with
other programs, publish, distribute, sublicense and sell copies of the program free of charge, provided that the
copyright notice and the license text are kept in all copies. The program is provided “as is”, without
warranty of any kind.</p>
<p>The full text is in the <i>LICENSE</i> file next to the program. Official explanation of the license:
<a href="https://opensource.org/license/mit">https://opensource.org/license/mit</a></p>
"""


DOCK_STATE_VERSION = 1


class DockTitleBar(QWidget):
    """Panel title with maximize (when detached), detach/attach and hide buttons.

    A detached panel stays a Qt tool window, so the menu shortcuts keep working in it and it can be
    dragged back into the main window. Mouse events on the title are left to QDockWidget."""

    def __init__(self, title, dock):
        super().__init__(dock)
        self.dock = dock
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 2, 2, 2)
        lay.setSpacing(2)
        lay.addWidget(QLabel(title))
        lay.addStretch(1)
        self.max_btn = self._button(self.dock.toggle_maximized)
        self.float_btn = self._button(lambda: dock.setFloating(not dock.isFloating()))
        close_btn = self._button(dock.close)
        close_btn.setIcon(self.style().standardIcon(QStyle.SP_TitleBarCloseButton))
        close_btn.setToolTip(tr("Скрий панела (Изглед → Панели го показва отново)"))
        for b in (self.max_btn, self.float_btn, close_btn):
            lay.addWidget(b)
        self.sync()

    def _button(self, slot):
        b = QToolButton(self)
        b.setAutoRaise(True)
        b.setIconSize(QSize(12, 12))
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(slot)
        return b

    def sync(self, *_):
        st = self.style()
        floating = self.dock.isFloating()
        self.float_btn.setIcon(st.standardIcon(QStyle.SP_TitleBarNormalButton))
        self.float_btn.setToolTip(tr("Върни панела в главния прозорец") if floating else tr("Откачи панела"))
        self.max_btn.setVisible(floating)
        maxed = self.dock.is_maximized()
        self.max_btn.setIcon(st.standardIcon(QStyle.SP_TitleBarNormalButton if maxed else QStyle.SP_TitleBarMaxButton))
        self.max_btn.setToolTip(tr("Върни предишния размер") if maxed else tr("Цял екран"))


class PanelDock(QDockWidget):
    """One of the main areas as a panel that can be moved, tabbed or detached to another monitor."""

    def __init__(self, title, name, widget, main):
        super().__init__(title, main)
        self.main = main
        self.setObjectName(name)   # needed to remember the arrangement
        self.setWidget(widget)
        self.setAllowedAreas(Qt.AllDockWidgetAreas)
        self.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable |
                         QDockWidget.DockWidgetClosable)
        self.setAcceptDrops(True)  # a detached panel is its own window: scans can be dropped on it too
        self._normal_geo = None    # size to return to from "full screen"
        self.title_bar = DockTitleBar(title, self)
        self.setTitleBarWidget(self.title_bar)
        self.topLevelChanged.connect(self.title_bar.sync)

    def is_maximized(self) -> bool:
        """Detached and filling the (working area of the) monitor it is on."""
        if not self.isFloating():
            return False
        a, g = self.screen().availableGeometry(), self.geometry()
        return (abs(a.left() - g.left()) <= 2 and abs(a.top() - g.top()) <= 2 and
                abs(a.width() - g.width()) <= 2 and abs(a.height() - g.height()) <= 2)

    def toggle_maximized(self):
        if not self.isFloating():
            return
        a = self.screen().availableGeometry()
        if self.is_maximized():
            g = self._normal_geo
            if g is None or not a.intersects(g):     # e.g. maximized in an earlier session
                w, h = int(a.width() * 0.7), int(a.height() * 0.7)
                g = QRect(a.left() + (a.width() - w) // 2, a.top() + (a.height() - h) // 2, w, h)
            self.setGeometry(g)
        else:
            if abs(self.width() - a.width()) > 2 or abs(self.height() - a.height()) > 2:
                self._normal_geo = self.geometry()
            self.setGeometry(a)
        self.title_bar.sync()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.title_bar.sync()

    def dragEnterEvent(self, ev):
        self.main.dragEnterEvent(ev)

    def dropEvent(self, ev):
        self.main.dropEvent(ev)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings()
        self.project = Project()
        self.project_path: str | None = None
        self.dirty = False
        self.undo_stack, self.redo_stack = [], []
        self.preview_cache: OrderedDict = OrderedDict()
        self.current: ImageEntry | None = None
        self.selected_uid: str | None = None
        self._preview_req = 0
        self._preview_rot: dict[int, int] = {}     # preview request -> rotation it was loaded with
        self._shown_key = None                      # (path, rotation) in the central view
        self._preview_sig = _Signals()
        self._preview_sig.done.connect(self._on_preview)
        self._preview_pool = QThreadPool(self)
        self._preview_pool.setMaxThreadCount(1)

        self.setWindowTitle(app_title())
        ic = resource("icon.ico")
        if ic:
            self.setWindowIcon(QIcon(ic))
        self.setAcceptDrops(True)
        self._build_ui()
        self._build_menus()
        self._load_settings()
        self._update_title()
        self._update_actions()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        # central area
        center = QWidget()
        cv = QVBoxLayout(center)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(2)
        top = QHBoxLayout()
        top.setContentsMargins(4, 4, 4, 0)
        self.start_btn = QPushButton(tr("▶  Старт на обработката"))
        self.start_btn.setToolTip(tr("Обработва всички изображения от партидата (F5)"))
        self.start_btn.setStyleSheet(
            "QPushButton { background: #2e9d44; color: white; font-weight: bold; padding: 6px 14px; border-radius: 4px; }"
            "QPushButton:hover { background: #36b04e; } QPushButton:disabled { background: #9bbfa3; }")
        self.start_btn.clicked.connect(lambda: self.start_batch(False))
        self.start_sel_btn = QPushButton(tr("Само избраните"))
        self.start_sel_btn.setToolTip(tr("Обработва само избраните изображения (Shift+F5)"))
        self.start_sel_btn.clicked.connect(lambda: self.start_batch(True))
        self.info_lbl = QLabel()
        top.addWidget(self.start_btn)
        top.addWidget(self.start_sel_btn)
        top.addSpacing(12)
        top.addWidget(self.info_lbl, 1)
        cv.addLayout(top)

        self.canvas = ImageCanvas()
        cv.addWidget(self.canvas, 1)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(4, 0, 4, 4)
        zo = QToolButton(); zo.setText("−"); zo.setToolTip(tr("Намаляване (−)")); zo.clicked.connect(lambda: self.canvas.zoom_by(1 / 1.25))
        zi = QToolButton(); zi.setText("+"); zi.setToolTip(tr("Увеличаване (+)")); zi.clicked.connect(lambda: self.canvas.zoom_by(1.25))
        self.zoom_spin = QSpinBox()
        self.zoom_spin.setRange(1, 1600)
        self.zoom_spin.setSuffix(" %")
        self.zoom_spin.setKeyboardTracking(False)
        self.zoom_spin.setToolTip(tr("Мащаб – въведете стойност и натиснете Enter"))
        self.zoom_spin.valueChanged.connect(self._zoom_spin_changed)
        fit = QToolButton(); fit.setText(tr("Побери")); fit.setToolTip(tr("Побиране в прозореца (Ctrl+0)")); fit.clicked.connect(self.canvas.fit)
        one = QToolButton(); one.setText("100%"); one.setToolTip(tr("Реален размер (Ctrl+1)")); one.clicked.connect(lambda: self.canvas.set_zoom(1.0))
        for w in (zo, zi, self.zoom_spin, fit, one):
            bottom.addWidget(w)
        bottom.addStretch(1)
        self.pos_lbl = QLabel()
        bottom.addWidget(self.pos_lbl)
        cv.addLayout(bottom)

        self.thumbs = ThumbList()
        self.thumbs.sizeReady = self._on_size_ready
        self.thumbs.itemSelectionChanged.connect(self._on_selection_changed)
        self.thumbs.removeRequested.connect(self.remove_selected)
        self.thumbs.contextRequested.connect(self._thumb_menu)

        self.panel = FramePanel()
        self.panel.setMinimumWidth(360)
        self.panel.addRequested.connect(self.add_frame)
        self.panel.addStandardRequested.connect(lambda: self.add_standard_frames(4))
        self.panel.addTwoRequested.connect(lambda: self.add_standard_frames(2))
        self.panel.deleteAllRequested.connect(self.delete_all_frames)

        # the three areas are dock panels: they can be rearranged, detached and moved to another monitor
        self.dock_view = PanelDock(tr("Изображение"), "dock_view", center, self)
        self.dock_thumbs = PanelDock(tr("Миниатюри"), "dock_thumbs", self.thumbs, self)
        self.dock_frames = PanelDock(tr("Рамки"), "dock_frames", self.panel, self)
        self.docks = [self.dock_view, self.dock_thumbs, self.dock_frames]
        self.setDockOptions(QMainWindow.AnimatedDocks | QMainWindow.AllowNestedDocks | QMainWindow.AllowTabbedDocks)
        self._arrange_docks()

        self.canvas.zoomChanged.connect(self._on_zoom)
        self.canvas.frameSelected.connect(self.select_frame)
        self.canvas.rectEditStarted.connect(lambda uid: self._push_undo())
        self.canvas.rectChanged.connect(self._on_canvas_rect)
        self.canvas.rectEditFinished.connect(lambda uid: self._after_edit())
        self.canvas.cursorPos.connect(lambda x, y: self.pos_lbl.setText(f"x: {x}  y: {y}"))
        self.canvas.navigate.connect(self.navigate)
        self.statusBar().showMessage(tr("Отворете папка със сканове: Файл → Отвори папка… (Ctrl+O)"))

    def _arrange_docks(self):
        """Standard arrangement: image above the thumbnails, frames on the right."""
        for d in self.docks:
            d.setFloating(False)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.dock_view)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_frames)
        self.splitDockWidget(self.dock_view, self.dock_thumbs, Qt.Vertical)
        for d in self.docks:
            d.show()

    def _size_docks(self):
        self.resizeDocks([self.dock_view, self.dock_frames], [max(400, self.width() - 430), 420], Qt.Horizontal)
        h = max(300, self.height() - 60)
        self.resizeDocks([self.dock_view, self.dock_thumbs], [int(h * 0.72), int(h * 0.28)], Qt.Vertical)

    def reset_layout(self):
        self._arrange_docks()
        QTimer.singleShot(0, self._size_docks)

    def _bring_docks_on_screen(self):
        """A panel left on a monitor that is no longer connected is moved to the main monitor."""
        for d in self.docks:
            g = d.geometry()
            if d.isFloating() and QGuiApplication.screenAt(QPoint(g.center().x(), g.top() + 8)) is None:
                a = QGuiApplication.primaryScreen().availableGeometry()
                d.setGeometry(a.left() + 60, a.top() + 60, min(g.width(), a.width() - 120),
                              min(g.height(), a.height() - 120))

    def _act(self, menu, text, slot=None, shortcut=None, checkable=False, tip=None):
        a = QAction(text, self)
        if shortcut:
            if isinstance(shortcut, (list, tuple)):
                a.setShortcuts([QKeySequence(s) for s in shortcut])
            else:
                a.setShortcut(QKeySequence(shortcut))
        a.setCheckable(checkable)
        if tip:
            a.setStatusTip(tip)
        if slot:
            a.triggered.connect(slot)
        menu.addAction(a)
        return a

    def _build_menus(self):
        mb = self.menuBar()
        m = mb.addMenu(tr("&Файл"))
        self._act(m, tr("Отвори папка…"), self.open_folder, "Ctrl+O", tip=tr("Зарежда всички сканове от папка"))
        self._act(m, tr("Отвори файл…"), self.open_file, ["Ctrl+Shift+F", "Ctrl+Shift+O"],
                  tip=tr("Добавя едно или няколко изображения към заредените (Ctrl/Shift+щракване в прозореца)"))
        self.act_subfolders = self._act(m, tr("Включи подпапките"), checkable=True,
                                        tip=tr("При отваряне на папка се зареждат и сканове от подпапките"))
        m.addSeparator()
        self._act(m, tr("Отвори проект…"), self.open_project, "Ctrl+Shift+P")
        self._act(m, tr("Запази проекта"), self.save_project, "Ctrl+S")
        self._act(m, tr("Запази проекта като…"), lambda: self.save_project(True))
        self._act(m, tr("Възстанови последната сесия"), self.restore_session,
                  tip=tr("Зарежда партидата и рамките от последното затваряне на програмата"))
        m.addSeparator()
        self._act(m, tr("Изход"), self.close, "Ctrl+Q" if IS_MAC else "Alt+F4")

        m = mb.addMenu(tr("&Редактиране"))
        self.act_undo = self._act(m, tr("Отмени"), self.undo, "Ctrl+Z")
        self.act_redo = self._act(m, tr("Повтори"), self.redo, ["Ctrl+Y", "Ctrl+Shift+Z"])
        m.addSeparator()
        self._act(m, tr("Избери всички изображения"), self.thumbs.selectAll, "Ctrl+A")
        self._act(m, tr("Избери всички нечетни рамки"), lambda: self.select_parity(1),
                  tip=tr("Избира 1-ва, 3-та, 5-а… миниатюра (напр. всички леви страници)"))
        self._act(m, tr("Избери всички четни рамки"), lambda: self.select_parity(0),
                  tip=tr("Избира 2-ра, 4-та, 6-а… миниатюра (напр. всички десни страници)"))
        self._act(m, tr("Приложи рамките на показаното изображение към избраните"), self.apply_current_to_selected,
                  tip=tr("Копира позициите на всички рамки и изправянето на текста от показаното изображение към всички избрани"))
        self.act_apply_following = self._act(
            m, tr("Приложи рамките на избраното изображение към останалите до края"), self.apply_current_to_following, "P",
            tip=tr("Копира рамките и изправянето на текста от показаното изображение към всички следващи до края на списъка"))
        self.act_apply_following.setAutoRepeat(False)
        self._act(m, tr("Премахни избраните от партидата"), self.remove_selected,
                  tip=tr("Файловете не се изтриват от диска"))
        m.addSeparator()
        self._act(m, tr("Завърти по часовниковата стрелка"), lambda: self.rotate_selected(True), "R",
                  tip=tr("Завърта избраните изображения на 90° надясно заедно с рамките им"))
        self._act(m, tr("Завърти обратно на часовниковата стрелка"), lambda: self.rotate_selected(False), "Shift+R",
                  tip=tr("Завърта избраните изображения на 90° наляво заедно с рамките им"))

        m = mb.addMenu(tr("&Рамки"))
        self._act(m, tr("Добави рамка"), self.add_frame, "Ctrl+N")
        self._act(m, tr("Добави 2 стандартни рамки"), lambda: self.add_standard_frames(2))
        self._act(m, tr("Добави 4 стандартни рамки"), lambda: self.add_standard_frames(4))
        self._act(m, tr("Копирай настройки между рамки…"), lambda: self.copy_settings(self.selected_uid))
        self._act(m, tr("Изтрий избраната рамка"), lambda: self.delete_frame(self.selected_uid))
        self._act(m, tr("Изтрий всички рамки"), self.delete_all_frames)
        m.addSeparator()
        self._act(m, tr("Приложи избраната рамка към избраните изображения"),
                  lambda: self.apply_frame_to_selected(self.selected_uid))
        self.act_unapply = self._act(m, tr("Премахни избраната рамка от избраните изображения"),
                                     lambda: self.remove_frame_from_selected(self.selected_uid), "X")
        self.act_unapply.setAutoRepeat(False)
        m.addSeparator()
        self._act(m, tr("Запази рамките като шаблон…"), self.save_template)
        self._act(m, tr("Зареди шаблон с рамки…"), self.load_template)

        m = mb.addMenu(tr("&Изглед"))
        self._act(m, tr("Увеличи"), lambda: self.canvas.zoom_by(1.25), ["+", "=", "Ctrl++", "Ctrl+="])
        self._act(m, tr("Намали"), lambda: self.canvas.zoom_by(1 / 1.25), ["-", "Ctrl+-"])
        self._act(m, tr("Побери в прозореца"), self.canvas.fit, "Ctrl+0")
        self._act(m, tr("Реален размер (100%)"), lambda: self.canvas.set_zoom(1.0), "Ctrl+1")
        m.addSeparator()
        self._act(m, tr("Следващо изображение"), lambda: self.navigate(1), "PgDown")
        self._act(m, tr("Предишно изображение"), lambda: self.navigate(-1), "PgUp")
        m.addSeparator()
        sub = m.addMenu(tr("Панели"))
        for d in self.docks:
            sub.addAction(d.toggleViewAction())
        self.dock_frames.toggleViewAction().setShortcut(QKeySequence("F"))
        self.dock_frames.toggleViewAction().setAutoRepeat(False)
        self._act(m, tr("Стандартна подредба на панелите"), self.reset_layout,
                  tip=tr("Връща трите панела на местата им в главния прозорец"))

        m = mb.addMenu(tr("&Обработка"))
        self.act_start = self._act(m, tr("Старт – всички изображения"), lambda: self.start_batch(False), "F5")
        self.act_start_sel = self._act(m, tr("Старт – само избраните"), lambda: self.start_batch(True), "Shift+F5")
        m.addSeparator()
        self._act(m, tr("Настройки…"), self.settings_dialog)
        self._act(m, tr("Отвори папката с дневници"), lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(os.path.join(data_dir(), "logs"))))

        m = mb.addMenu("Език / &Language")
        grp = QActionGroup(self)
        for code, label in i18n.LANGUAGES:
            a = self._act(m, label, lambda _=False, c=code: self.set_language(c), checkable=True)
            a.setChecked(code == i18n.language())
            grp.addAction(a)

        m = mb.addMenu(tr("&Помощ"))
        self._act(m, tr("Ръководство"), self.show_help, "F1")
        self._act(m, tr("Относно"), self.show_about)

    # ------------------------------------------------------------------ settings / session
    def _load_settings(self):
        s = self.settings
        if s.get("subfolders_default_on") is None:
            # from v1.4 subfolders are included by default, also for settings saved by earlier versions
            s.set("subfolders_default_on", True)
            s.set("include_subfolders", True)
        self.act_subfolders.setChecked(bool(s.get("include_subfolders", True)))
        self.thumbs.set_thumb_size(int(s.get("thumb_size", self.thumbs.thumb_size)), emit=False)
        self.project.counter_per_folder = bool(s.get("counter_per_folder", True))
        old_start = int(s.get("counter_start", 1))   # v1.0 had one global counter start
        for d in s.get("frames", []):
            try:
                f = FrameDef.from_dict(d)
            except TypeError:
                continue
            if "counter_start" not in d:
                f.counter_start = old_start
            self.project.frames.append(f)
        self._rebuild_panel()
        geo = s.get("geometry")
        if geo:
            self.restoreGeometry(QByteArray.fromBase64(geo.encode()))
        else:
            scr = QGuiApplication.primaryScreen().availableGeometry()
            self.resize(int(scr.width() * 0.85), int(scr.height() * 0.85))
        st = s.get("dock_state")
        if st and self.restoreState(QByteArray.fromBase64(st.encode()), DOCK_STATE_VERSION):
            self._bring_docks_on_screen()
        else:
            QTimer.singleShot(0, self._size_docks)

    def _save_settings(self):
        s = self.settings
        s.set("include_subfolders", self.act_subfolders.isChecked())
        s.set("thumb_size", self.thumbs.thumb_size)
        s.d.pop("counter_start", None)
        s.set("counter_per_folder", self.project.counter_per_folder)
        s.set("frames", self.project.frames_to_list())
        s.set("geometry", bytes(self.saveGeometry().toBase64()).decode())
        s.set("dock_state", bytes(self.saveState(DOCK_STATE_VERSION).toBase64()).decode())
        s.d.pop("hsplit", None)
        s.d.pop("vsplit", None)
        s.save()

    def session_path(self):
        return os.path.join(data_dir(), "last_session" + PROJECT_EXT)

    def closeEvent(self, ev):
        self._save_settings()
        if self.project.images:
            try:
                self.project.save(self.session_path())
            except OSError:
                pass
        if self.dirty and self.project.images and self.project_path:
            r = QMessageBox.question(self, app_title(), tr("Проектът има незапазени промени. Да се запази ли?"),
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                ev.ignore()
                return
            if r == QMessageBox.Save:
                self.save_project()
        super().closeEvent(ev)

    def _update_title(self):
        name = os.path.basename(self.project_path) if self.project_path else (
            os.path.basename(self.project.source_root) if self.project.source_root else "")
        self.setWindowTitle(f"{app_title()} – {name}{' *' if self.dirty else ''}" if name else app_title())

    def _mark_dirty(self):
        if not self.dirty:
            self.dirty = True
            self._update_title()

    # ------------------------------------------------------------------ loading images
    def open_folder(self, folder=None):
        if not folder:
            folder = QFileDialog.getExistingDirectory(self, tr("Папка със сканове"), self.settings.get("last_folder", ""))
        if not folder:
            return
        folder = os.path.normpath(folder)
        self.settings.set("last_folder", folder)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            paths = scan_folder(folder, self.act_subfolders.isChecked())
        finally:
            QApplication.restoreOverrideCursor()
        if not paths:
            QMessageBox.information(self, app_title(), tr("В избраната папка няма изображения (.tif, .jpg, .png)."))
            return
        self._load_batch(paths, folder, self.act_subfolders.isChecked())
        self.statusBar().showMessage(tr("Заредени {n} изображения от {folder}").format(n=len(paths), folder=folder), 8000)

    def open_file(self):
        files, _ = QFileDialog.getOpenFileNames(self, tr("Отваряне на файлове"), self.settings.get("last_folder", ""),
                                                image_filter())
        if not files:
            return
        # same order as when a whole folder is opened, regardless of the click order in the dialog
        paths = sorted({os.path.normpath(f) for f in files}, key=lambda p: natural_key(os.path.basename(p)))
        folder = os.path.dirname(paths[0])
        self.settings.set("last_folder", folder)
        if not self.project.images:        # empty batch: start a new one from these files
            self._load_batch(paths, folder, False)
            added = paths
        else:                              # otherwise add to what is already loaded
            have = {os.path.normcase(e.path) for e in self.project.images}
            new = [ImageEntry(path=x) for x in paths if os.path.normcase(x) not in have]
            added = [e.path for e in new]
            if new:
                self.project.images.extend(new)
                if not self.project.source_root:
                    self.project.source_root = folder
                self._read_sizes()
                for e in new:
                    for fr in self.project.frames:
                        self.project.ensure_rect(e, fr)
                self.thumbs.populate(self.project)
                self._mark_dirty()
                self._update_actions()
        skipped = len(paths) - len(added)
        if not added:
            msg = tr("Избраните файлове вече са заредени.")
        elif len(added) == 1:
            msg = tr("Добавен файл: {path}").format(path=added[0])
        else:
            msg = tr("Добавени {n} файла от {folder}").format(n=len(added), folder=folder)
        if added and skipped:
            msg += tr(" (1 вече беше зареден)") if skipped == 1 else tr(" ({n} вече бяха заредени)").format(n=skipped)
        self.statusBar().showMessage(tr("{msg} · общо {n}").format(msg=msg, n=len(self.project.images)), 8000)

    def _load_batch(self, paths, folder, include_subfolders):
        """Replace the batch with the given images; the current frames carry over."""
        p = Project(frames=self.project.frames, source_root=folder,
                    include_subfolders=include_subfolders,
                    counter_per_folder=self.project.counter_per_folder)
        p.images = [ImageEntry(path=x) for x in paths]
        self.project = p
        self._read_sizes()
        for e in p.images:                 # remembered frames apply to the whole new batch
            for f in p.frames:
                p.ensure_rect(e, f)
        self._set_project(p, None)

    def _set_project(self, p: Project, path):
        self.project = p
        self.project_path = path
        self.undo_stack.clear(); self.redo_stack.clear()
        self.current = None
        self._read_sizes()
        self._rebuild_panel()
        self.thumbs.populate(p)
        self.dirty = path is None and bool(p.images)
        self._update_title()
        if self.thumbs.count():
            self.thumbs.setCurrentRow(0)
        else:
            self._show_entry(None)
        self._update_actions()

    def _read_sizes(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for e in self.project.images:
                if e.size[0] <= 0:
                    try:
                        e.set_source_size(imaging.read_size(e.path))
                    except Exception:  # noqa: BLE001
                        e.size = (0, 0)
        finally:
            QApplication.restoreOverrideCursor()

    def _on_size_ready(self, path, size):
        """`size` is the size of the file on disk (before turning)."""
        for e in self.project.images:
            if e.path == path and tuple(e.size) != e.display_size(size):
                e.set_source_size(size)

    # ------------------------------------------------------------------ selection / preview
    def selected_entries(self):
        return self.thumbs.entries_selected()

    def _pick_shown(self, sel):
        """Image for the centre view: the first selected scan that uses the frame being edited
        (or simply the first selected scan)."""
        if not sel:
            return None
        uid = self.selected_uid
        if uid:
            for e in sel:
                if uid in e.rects:
                    return e
        return sel[0]

    def _on_selection_changed(self):
        sel = self.selected_entries()
        cur = self._pick_shown(sel)
        if cur is not self.current:
            self._show_entry(cur)
        else:
            self._sync_panel_rects()
        self._update_info()
        self._update_actions()

    def _update_info(self):
        sel = self.selected_entries()
        n_all = len(self.project.images)
        if self.current:
            w, h = self.current.size
            self.info_lbl.setText(tr("<b>{name}</b> ({w}×{h})  ·  избрани: {sel} от {total}").format(
                name=self.current.name, w=w, h=h, sel=len(sel), total=n_all))
        else:
            self.info_lbl.setText(tr("Изображения в партидата: {n}").format(n=n_all) if n_all else "")

    def _show_entry(self, e: ImageEntry | None):
        self.current = e
        self._shown_key = (e.path, e.rotation) if e is not None else None
        if e is None:
            self.canvas.set_image(None, (0, 0))
            self.canvas.set_frames([], {})
            self.canvas.set_message(tr("Няма избрано изображение") if self.project.images else
                                    tr("Файл → Отвори папка… (Ctrl+O)"))
            self._sync_panel_rects()
            return
        self._sync_canvas_frames()
        self._sync_panel_rects()
        key = (e.path, e.rotation)
        if key in self.preview_cache:
            self.preview_cache.move_to_end(key)
            qimg = self.preview_cache[key]
            self.canvas.set_message("")
            self.canvas.set_image(qimg, e.size if e.size[0] else (qimg.width(), qimg.height()))
            return
        pm = self.thumbs.rotated_pixmap(e.path, e.rotation)
        if pm is not None and e.size[0] > 0:
            self.canvas.set_image(pm.toImage(), e.size)   # blurry placeholder while loading
        self.canvas.set_message(tr("Зареждане…"))
        self._preview_req += 1
        self._preview_rot[self._preview_req] = e.rotation
        self._preview_pool.clear()
        self._preview_pool.start(PreviewJob(self._preview_req, e.path, self._preview_sig, e.rotation))

    def _on_preview(self, req, path, qimg, size):
        rotation = self._preview_rot.pop(req, 0)
        if qimg is None:
            if self.current and self.current.path == path:
                self.canvas.set_message(tr("Грешка при зареждане:\n{err}").format(err=size))
            return
        self.preview_cache[(path, rotation)] = qimg
        while len(self.preview_cache) > 3:
            self.preview_cache.popitem(last=False)
        if self.current and self.current.path == path and self.current.rotation == rotation:
            if tuple(self.current.size) != tuple(size):
                self.current.size = tuple(size)
            self.canvas.set_message("")
            self.canvas.set_image(qimg, size)
            self._sync_canvas_frames()
            self._update_info()

    def navigate(self, step):
        n = self.thumbs.count()
        if not n:
            return
        rows = sorted(self.thumbs.row(it) for it in self.thumbs.selectedItems())
        r = (rows[0] if rows else -1) + step
        r = max(0, min(n - 1, r))
        self.thumbs.setCurrentRow(r)
        self.thumbs.scrollToItem(self.thumbs.item(r))

    # ------------------------------------------------------------------ frames <-> views
    def _rebuild_panel(self):
        self.panel.clear()
        for f in self.project.frames:
            self._add_box(f)
        if self.selected_uid and self.project.frame(self.selected_uid):
            self.panel.select(self.selected_uid)
        else:
            self.selected_uid = None
        self._sync_canvas_frames()
        self._sync_panel_rects()

    def _add_box(self, f: FrameDef):
        box = FrameBox(f)
        box.example_fn = self._example_name
        box.activated.connect(self.select_frame)
        box.settingsChanged.connect(self._on_frame_settings)
        box.geometryEdited.connect(self._on_panel_geometry)
        box.deleteRequested.connect(self.delete_frame)
        box.previewRequested.connect(self.preview_frame)
        box.copyRequested.connect(self.copy_settings)
        box.applyRequested.connect(self.apply_frame_to_selected)
        box.unapplyRequested.connect(self.remove_frame_from_selected)
        box.deskewToggled.connect(self._on_deskew_toggled)
        box.selectScansRequested.connect(self.select_scans_with_frame)
        self.panel.add_box(box)
        box._update_example()

    def _example_name(self, f: FrameDef) -> str:
        if self.current:
            idx = self.project.images.index(self.current)
            pos = self.project.positions()[idx]
            e = self.current
        else:
            e, pos = ImageEntry(path=os.path.join("C:\\", "br01", "scan.tif")), 1
        return output_path(f, self.project.frame_no(f.uid), e, pos)

    def _sync_canvas_frames(self):
        rects = {}
        if self.current:
            for f in self.project.frames:
                r = self.project.rect_for(self.current, f)
                if r is not None:
                    rects[f.uid] = r
        self.canvas.set_frames(self.project.frames if self.current else [], rects)
        self.canvas.set_selected(self.selected_uid)

    def _sync_panel_rects(self):
        targets = self._targets()
        for f in self.project.frames:
            box = self.panel.boxes.get(f.uid)
            if not box:
                continue
            n_with = sum(1 for e in targets if f.uid in e.rects)
            box.set_applied(n_with, len(targets))
            box.set_deskew_state([self.project.deskew_for(e, f) for e in targets if f.uid in e.rects])
            if self.current:
                box.set_rect(self.project.rect_for(self.current, f), self.current.size)
            else:
                box.set_rect(None, (0, 0))

    def select_frame(self, uid):
        self.selected_uid = uid
        self.panel.select(uid)
        if uid and self.current is not None and uid not in self.current.rects:
            # the shown scan does not use this frame: jump to the first selected scan that does
            e = self._pick_shown(self.selected_entries())
            if e is not None and e is not self.current and uid in e.rects:
                self._show_entry(e)
                self._update_info()
                row = self.project.images.index(e)
                if 0 <= row < self.thumbs.count():
                    self.thumbs.scrollToItem(self.thumbs.item(row))
                self.statusBar().showMessage(tr("Показано е {name} – първото избрано изображение с „{frame}“").format(
                    name=e.name, frame=self.project.frame(uid).name), 5000)
        self.canvas.set_selected(uid)

    def _targets(self):
        sel = self.selected_entries()
        if self.current and self.current not in sel:
            sel = [self.current] + sel
        return sel

    def _on_canvas_rect(self, uid, rect):
        f = self.project.frame(uid)
        if not f:
            return
        for e in self._targets():
            if uid in e.rects:          # only scans the frame is applied to
                e.rects[uid] = list(imaging.clamp_rect(rect, e.size)) if e.size[0] else list(rect)
        f.default_rect = list(rect)
        box = self.panel.boxes.get(uid)
        if box and self.current:
            box.set_rect(self.current.rects[uid], self.current.size)
        self.thumbs.refresh()
        self._mark_dirty()

    def _on_panel_geometry(self, uid, key, value):
        f = self.project.frame(uid)
        if not f or not self.current or uid not in self.current.rects:
            return
        self._push_undo()
        i = "xywh".index(key)
        for e in self._targets():
            if uid not in e.rects:
                continue
            r = list(e.rects[uid])
            r[i] = value
            e.rects[uid] = list(imaging.clamp_rect(r, e.size)) if e.size[0] else r
        f.default_rect = list(self.current.rects[uid])
        self._sync_canvas_frames()
        self._sync_panel_rects()
        self._after_edit()

    def _after_edit(self):
        self.thumbs.refresh()
        self._mark_dirty()
        self._update_actions()

    def _on_frame_settings(self, uid):
        self.canvas.viewport().update()
        self.thumbs.refresh()
        self._mark_dirty()
        box = self.panel.boxes.get(uid)
        if box:
            box._update_example()

    def select_scans_with_frame(self, uid):
        """Select every scan of the batch that uses the frame (button „Избери всички рамки“)."""
        f = self.project.frame(uid)
        if not f:
            return
        self.selected_uid = uid
        self.panel.select(uid)
        rows = [i for i in range(self.thumbs.count()) if uid in self.thumbs.item(i).data(ROLE_ENTRY).rects]
        self._select_rows(rows)
        self.canvas.set_selected(uid)
        self.statusBar().showMessage(tr("Избрани са {n} изображения с „{frame}“").format(n=len(rows), frame=f.name), 5000)

    def select_parity(self, odd: int):
        """Select every odd (1, 3, 5…) or even (2, 4, 6…) thumbnail."""
        rows = [i for i in range(self.thumbs.count()) if (i + 1) % 2 == odd]
        self._select_rows(rows)
        msg = tr("Избрани са {n} нечетни изображения") if odd else tr("Избрани са {n} четни изображения")
        self.statusBar().showMessage(msg.format(n=len(rows)), 5000)

    def _select_rows(self, rows):
        """Replace the thumbnail selection by the given rows in one step."""
        sm = self.thumbs.selectionModel()
        qsel = QItemSelection()
        for r in rows:
            idx = self.thumbs.model().index(r, 0)
            qsel.select(idx, idx)
        self.thumbs.blockSignals(True)
        sm.select(qsel, QItemSelectionModel.ClearAndSelect)
        if rows:
            sm.setCurrentIndex(self.thumbs.model().index(rows[0], 0), QItemSelectionModel.NoUpdate)
        self.thumbs.blockSignals(False)
        self._on_selection_changed()
        if rows:
            self.thumbs.scrollToItem(self.thumbs.item(rows[0]))

    def _on_deskew_toggled(self, uid, on):
        """Straightening is switched only for the selected scans that use the frame."""
        f = self.project.frame(uid)
        if not f:
            return
        self._push_undo()
        entries = [e for e in self._targets() if uid in e.rects]
        self.project.set_deskew(entries, f, on)
        self._sync_panel_rects()
        self._after_edit()
        if entries:
            msg = (tr("Изправянето за „{frame}“ е включено за {n} избрани изображения "
                      "(останалите изображения не се променят)") if on else
                   tr("Изправянето за „{frame}“ е изключено за {n} избрани изображения "
                      "(останалите изображения не се променят)"))
            self.statusBar().showMessage(msg.format(frame=f.name, n=len(entries)), 6000)
        else:
            msg = tr("Изправянето за „{frame}“ е включено") if on else tr("Изправянето за „{frame}“ е изключено")
            self.statusBar().showMessage(msg.format(frame=f.name), 5000)

    def add_frame(self):
        size = self.current.size if self.current else (0, 0)
        f = preset_frame(len(self.project.frames), size)
        used = {x.color for x in self.project.frames}
        from .model import FRAME_COLORS
        for c in FRAME_COLORS:
            if c not in used:
                f.color = c
                break
        self.project.frames.append(f)
        # a new frame goes only to the selected scans (all scans if nothing is selected)
        targets = self._targets() or self.project.images
        for e in targets:
            self.project.ensure_rect(e, f)
        self._add_box(f)
        self.select_frame(f.uid)
        self._sync_canvas_frames()
        self._sync_panel_rects()
        self.thumbs.refresh()
        self._mark_dirty()
        if self.project.images:
            self.statusBar().showMessage(
                tr("„{frame}“ е добавена към {n} от {total} изображения").format(
                    frame=f.name, n=len(targets), total=len(self.project.images)), 6000)

    def add_standard_frames(self, count=4):
        if self.project.frames:
            r = QMessageBox.question(self, app_title(),
                                     tr("Да се заменят ли текущите рамки с {n} стандартни рамки?").format(n=count))
            if r != QMessageBox.Yes:
                return
            self._clear_frames()
        names = ([tr("Ляво"), tr("Дясно")] if count == 2 else
                 [tr("Ляво – архив"), tr("Дясно – архив"), tr("Ляво – OCR"), tr("Дясно – OCR")])
        for i in range(count):
            self.add_frame()
            f = self.project.frames[-1]
            f.name = names[i]
            self.panel.boxes[f.uid].load_from_frame()
        self.select_frame(self.project.frames[0].uid)
        self.canvas.viewport().update()

    def _clear_frames(self):
        self.project.frames.clear()
        for e in self.project.images:
            e.rects.clear()
            e.deskew.clear()
        self.panel.clear()
        self.selected_uid = None
        self.undo_stack.clear(); self.redo_stack.clear()

    def delete_all_frames(self):
        if not self.project.frames:
            return
        n = len(self.project.frames)
        if QMessageBox.question(self, app_title(), tr("Да се изтрият ли всички рамки ({n})?\n"
                                                  "Рамките се премахват от всички изображения.").format(n=n)
                                ) != QMessageBox.Yes:
            return
        self._clear_frames()
        self._sync_canvas_frames()
        self.thumbs.refresh()
        self._mark_dirty()
        self._update_actions()
        self.statusBar().showMessage(tr("Изтрити рамки: {n}").format(n=n), 5000)

    def apply_frame_to_selected(self, uid):
        f = self.project.frame(uid)
        targets = self._targets()
        if not f or not targets:
            return
        self._push_undo()
        src = self.project.rect_for(self.current, f) if self.current else None
        for e in targets:
            if uid not in e.rects:
                r = src or f.default_rect
                e.rects[uid] = list(imaging.clamp_rect(r, e.size)) if e.size[0] else list(r)
                if src:      # straightening follows the shown scan too
                    e.deskew[uid] = self.project.deskew_for(self.current, f)
        self._sync_canvas_frames()
        self._sync_panel_rects()
        self._after_edit()
        self.statusBar().showMessage(tr("„{frame}“ е приложена към {n} избрани изображения").format(
            frame=f.name, n=len(targets)), 5000)

    def remove_frame_from_selected(self, uid):
        f = self.project.frame(uid) if uid else None
        if not f:
            if self.project.images:
                self.statusBar().showMessage(tr("Първо изберете рамка"), 5000)
            return
        targets = [e for e in self._targets() if uid in e.rects]
        if not targets:
            return
        self._push_undo()
        for e in targets:
            e.rects.pop(uid, None)
            e.deskew.pop(uid, None)
        self._sync_canvas_frames()
        self._sync_panel_rects()
        self._after_edit()
        self.statusBar().showMessage(tr("„{frame}“ е премахната от {n} избрани изображения "
                                        "(рамката остава за останалите)").format(frame=f.name, n=len(targets)), 6000)

    def delete_frame(self, uid):
        f = self.project.frame(uid) if uid else None
        if not f:
            return
        if QMessageBox.question(self, app_title(), tr("Да се изтрие ли „{frame}“?").format(frame=f.name)) != QMessageBox.Yes:
            return
        self.project.frames.remove(f)
        for e in self.project.images:
            e.rects.pop(uid, None)
            e.deskew.pop(uid, None)
        self.panel.remove_box(uid)
        if self.selected_uid == uid:
            self.selected_uid = None
        self._sync_canvas_frames()
        self.thumbs.refresh()
        self._mark_dirty()

    def copy_settings(self, src_uid=None):
        if len(self.project.frames) < 2:
            QMessageBox.information(self, app_title(), tr("Нужни са поне две рамки, за да се копират настройки."))
            return
        dlg = CopySettingsDialog(self.project.frames, src_uid, self)
        if dlg.exec() != QDialog.Accepted:
            return
        src_uid, targets, groups = dlg.result_values()
        self.apply_copy_settings(src_uid, targets, groups)

    def apply_copy_settings(self, src_uid, targets, groups):
        src = self.project.frame(src_uid)
        if not src or not targets:
            return
        dsts = [f for f in (self.project.frame(u) for u in targets) if f and f is not src]
        if not dsts:
            return
        # Reference scan for the source frame (the source may be applied only to unselected scans):
        # the first selected scan that uses it, otherwise the first scan of the batch that uses it.
        tgt_entries = self._targets()
        ref = next((e for e in tgt_entries if src.uid in e.rects), None) or \
            next((e for e in self.project.images if src.uid in e.rects), None)
        ref_size = list(ref.rects[src.uid][2:]) if ref else list(src.default_rect[2:])
        ref_deskew = self.project.deskew_for(ref, src) if ref else src.deskew
        if groups & {"deskew", "size"}:
            self._push_undo()
        for f in dsts:
            old = f.deskew
            copy_frame_settings(src, f, groups)
            if "deskew" in groups:
                # straightening is per scan: set it only for the selected scans that use the target frame
                f.deskew = old
                self.project.set_deskew([], f, ref_deskew)
                for e in tgt_entries:
                    if f.uid in e.rects:
                        e.deskew[f.uid] = self.project.deskew_for(e, src) if src.uid in e.rects else ref_deskew
        n_imgs = 0
        if "size" in groups:
            # sizes are set for the selected scans that use the target frame; a scan that also uses
            # the source frame takes its own source size, the others take the reference size
            done = set()
            for e in tgt_entries:
                sw, sh = e.rects[src.uid][2:] if src.uid in e.rects else ref_size
                for f in dsts:
                    if f.uid not in e.rects:
                        continue
                    r = list(e.rects[f.uid])
                    r[2], r[3] = sw, sh
                    e.rects[f.uid] = list(imaging.clamp_rect(r, e.size)) if e.size[0] else r
                    done.add(id(e))
            n_imgs = len(done)
            for f in dsts:
                f.default_rect[2:] = ref_size
        for f in dsts:
            box = self.panel.boxes.get(f.uid)
            if box:
                box.load_from_frame()
        self._sync_canvas_frames()
        self._sync_panel_rects()
        self._after_edit()
        names = ", ".join(tr("„{frame}“").format(frame=f.name) for f in dsts)
        msg = tr("Настройките на „{src}“ са копирани в {names}").format(src=src.name, names=names)
        if n_imgs:
            msg += tr(" (размери {w}×{h} – за {n} избрани изображения)").format(w=ref_size[0], h=ref_size[1], n=n_imgs)
        elif "size" in groups:
            msg += tr(" (размерите не са променени – целевите рамки не са приложени към избраните изображения)")
        self.statusBar().showMessage(msg, 8000)

    def apply_current_to_selected(self):
        if self.current:
            self._apply_current_to(self._targets())

    def apply_current_to_following(self):
        """Frames of the shown scan -> every scan after it, to the end of the list."""
        if not self.current:
            return
        following = self.project.images[self.project.images.index(self.current) + 1:]
        if not following:
            self.statusBar().showMessage(tr("Няма следващи изображения"), 5000)
            return
        self._apply_current_to(following)

    def _apply_current_to(self, targets):
        """Give the scans the same frames as the shown one: which frames, where, and straightening on/off."""
        self._push_undo()
        for e in targets:
            for f in self.project.frames:
                r = self.project.rect_for(self.current, f)
                if r is None:
                    e.rects.pop(f.uid, None)     # same set of frames as the shown scan
                    e.deskew.pop(f.uid, None)
                else:
                    e.rects[f.uid] = list(imaging.clamp_rect(r, e.size)) if e.size[0] else list(r)
                    e.deskew[f.uid] = self.project.deskew_for(self.current, f)
        self._sync_canvas_frames()
        self._sync_panel_rects()
        self._after_edit()
        self.statusBar().showMessage(tr("Рамките са приложени към {n} изображения").format(n=len(targets)), 5000)

    def save_template(self):
        if not self.project.frames:
            QMessageBox.information(self, app_title(), tr("Няма рамки за запазване."))
            return
        p, _ = QFileDialog.getSaveFileName(self, tr("Запазване на шаблон"), os.path.join(data_dir(), tr("шаблон.json")),
                                           tr("Шаблон с рамки") + " (*.json)")
        if p:
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({"app": APP_NAME, "frames": self.project.frames_to_list()}, fh, ensure_ascii=False, indent=1)

    def load_template(self):
        p, _ = QFileDialog.getOpenFileName(self, tr("Зареждане на шаблон"), data_dir(), tr("Шаблон с рамки") + " (*.json)")
        if not p:
            return
        try:
            with open(p, "r", encoding="utf-8") as fh:
                frames = [FrameDef.from_dict(d) for d in json.load(fh)["frames"]]
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, app_title(), tr("Неуспешно зареждане на шаблона:\n{err}").format(err=e))
            return
        self._push_undo()
        self.project.frames = frames
        for e in self.project.images:
            e.rects.clear()
            e.deskew.clear()
            for f in frames:
                self.project.ensure_rect(e, f)
        self.undo_stack.clear()
        self._rebuild_panel()
        self.thumbs.refresh()
        self._mark_dirty()

    # ------------------------------------------------------------------ undo
    def _push_undo(self):
        self.undo_stack.append(self.project.snapshot_rects())
        if len(self.undo_stack) > 60:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self._update_actions()

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self.project.snapshot_rects())
            self.project.restore_rects(self.undo_stack.pop())
            self._refresh_after_restore()

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.project.snapshot_rects())
            self.project.restore_rects(self.redo_stack.pop())
            self._refresh_after_restore()

    def _refresh_after_restore(self):
        if self.current is not None and (self.current.path, self.current.rotation) != self._shown_key:
            self._show_entry(self.current)       # undo/redo of a rotation
            self._update_info()
        self._sync_canvas_frames()
        self._sync_panel_rects()
        self.thumbs.refresh()
        self._mark_dirty()
        self._update_actions()

    def _update_actions(self):
        self.act_undo.setEnabled(bool(self.undo_stack))
        self.act_redo.setEnabled(bool(self.redo_stack))
        has = bool(self.project.images)
        self.start_btn.setEnabled(has)
        self.act_start.setEnabled(has)
        has_sel = bool(self.thumbs.selectedItems())
        self.start_sel_btn.setEnabled(has_sel)
        self.act_start_sel.setEnabled(has_sel)

    # ------------------------------------------------------------------ batch removal
    def remove_selected(self):
        sel = self.selected_entries()
        if not sel:
            return
        first_row = min(self.thumbs.row(it) for it in self.thumbs.selectedItems())
        ids = {id(e) for e in sel}
        self.project.images = [e for e in self.project.images if id(e) not in ids]
        self.current = None
        self.thumbs.populate(self.project)
        if self.thumbs.count():
            self.thumbs.setCurrentRow(min(first_row, self.thumbs.count() - 1))
        else:
            self._show_entry(None)
        self._mark_dirty()
        self._update_info()
        self._update_actions()
        self.statusBar().showMessage(tr("Премахнати от партидата: {n} (файловете не са изтрити)").format(n=len(sel)), 6000)

    def rotate_selected(self, clockwise: bool):
        """Turn the selected scans (or the shown one) by 90 degrees together with their frames."""
        targets = self.selected_entries() or ([self.current] if self.current else [])
        if not targets:
            return
        for e in targets:
            if e.size[0] <= 0:          # the frames can only be turned when the image size is known
                try:
                    e.set_source_size(imaging.read_size(e.path))
                except Exception:  # noqa: BLE001
                    pass
        self._push_undo()
        self.project.rotate(targets, clockwise)
        if any(e is self.current for e in targets):
            self._show_entry(self.current)
        else:
            self._sync_panel_rects()
        self.thumbs.refresh()
        self._mark_dirty()
        self._update_info()
        msg = (tr("Завъртени по часовниковата стрелка: {n} изображения") if clockwise else
               tr("Завъртени обратно на часовниковата стрелка: {n} изображения"))
        self.statusBar().showMessage(msg.format(n=len(targets)), 5000)

    def _thumb_menu(self, gpos):
        if not self.thumbs.selectedItems():
            return
        m = QMenu(self)
        n = len(self.thumbs.selectedItems())
        a_cw = m.addAction(tr("Завърти по часовниковата стрелка ({n})").format(n=n) + "\tR")
        a_ccw = m.addAction(tr("Завърти обратно на часовниковата стрелка ({n})").format(n=n) + "\tShift+R")
        a_cw.triggered.connect(lambda: self.rotate_selected(True))
        a_ccw.triggered.connect(lambda: self.rotate_selected(False))
        m.addSeparator()
        a_rm = m.addAction(tr("Премахни от партидата ({n})").format(n=n))
        a_apply = m.addAction(tr("Приложи рамките на показаното изображение към избраните"))
        a_following = m.addAction(tr("Приложи рамките на избраното изображение към останалите до края") + "\tP")
        m.addSeparator()
        a_open = m.addAction(tr("Покажи файла във Finder") if IS_MAC else tr("Покажи файла в Explorer"))
        act = m.exec(gpos)
        if act == a_rm:
            self.remove_selected()
        elif act == a_apply:
            self.apply_current_to_selected()
        elif act == a_following:
            self.apply_current_to_following()
        elif act == a_open and self.current:
            import subprocess
            if IS_MAC:
                subprocess.Popen(["open", "-R", self.current.path])
            else:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(self.current.path)])

    # ------------------------------------------------------------------ zoom ui
    def _on_zoom(self, z):
        self.zoom_spin.blockSignals(True)
        self.zoom_spin.setValue(max(1, round(z * 100)))
        self.zoom_spin.blockSignals(False)

    def _zoom_spin_changed(self, v):
        if abs(v - self.canvas.zoom * 100) >= 1:
            self.canvas.set_zoom(v / 100.0)

    # ------------------------------------------------------------------ project files
    def open_project(self):
        p, _ = QFileDialog.getOpenFileName(self, tr("Отваряне на проект"), self.settings.get("last_project_dir", ""),
                                           project_filter(open_old=True))
        if p:
            self._load_project_file(p, p)

    def restore_session(self):
        p = self.session_path()
        if not os.path.exists(p):          # session saved before the program was renamed
            p = os.path.splitext(p)[0] + LEGACY_PROJECT_EXT
        if not os.path.exists(p):
            QMessageBox.information(self, app_title(), tr("Няма запазена предишна сесия."))
            return
        self._load_project_file(p, None)

    def _load_project_file(self, p, as_path):
        try:
            proj = Project.load(p)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, app_title(), tr("Неуспешно отваряне:\n{err}").format(err=e))
            return
        missing = [e.path for e in proj.images if not os.path.exists(e.path)]
        if missing:
            QMessageBox.warning(self, app_title(), tr("{n} файла от проекта липсват и са пропуснати.\n"
                                                   "Напр.: {path}").format(n=len(missing), path=missing[0]))
            proj.images = [e for e in proj.images if os.path.exists(e.path)]
        if as_path:
            self.settings.set("last_project_dir", os.path.dirname(as_path))
        self._set_project(proj, as_path)
        self.dirty = False
        self._update_title()

    def save_project(self, save_as=False):
        p = self.project_path
        if save_as or not p:
            start = os.path.join(self.settings.get("last_project_dir", self.project.source_root or ""),
                                 (os.path.basename(self.project.source_root) or tr("проект")) + PROJECT_EXT)
            p, _ = QFileDialog.getSaveFileName(self, tr("Запазване на проект"), start, project_filter())
            if not p:
                return
        try:
            self.project.save(p)
        except OSError as e:
            QMessageBox.warning(self, app_title(), tr("Неуспешен запис:\n{err}").format(err=e))
            return
        self.project_path = p
        self.settings.set("last_project_dir", os.path.dirname(p))
        self.dirty = False
        self._update_title()
        self.statusBar().showMessage(tr("Проектът е запазен: {path}").format(path=p), 5000)

    # ------------------------------------------------------------------ drag & drop
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if not paths:
            return
        if len(paths) == 1 and os.path.isdir(paths[0]):
            self.open_folder(paths[0])
        elif len(paths) == 1 and paths[0].lower().endswith(PROJECT_EXTS):
            self._load_project_file(paths[0], paths[0])

    # ------------------------------------------------------------------ batch
    def start_batch(self, only_selected: bool):
        if not self.project.images:
            return
        frames = [f for f in self.project.frames if f.enabled]
        if not frames:
            QMessageBox.warning(self, app_title(), tr("Няма активни рамки. Добавете рамка с бутона „＋ Рамка“."))
            return
        no_dir = [f.name for f in frames if not f.out_dir]
        if no_dir:
            QMessageBox.warning(self, app_title(), tr("Не е избрана изходна папка за:\n• ") + "\n• ".join(no_dir))
            return
        entries = self.selected_entries() if only_selected else list(self.project.images)
        positions = self.project.positions()
        index = {id(e): i for i, e in enumerate(self.project.images)}
        tasks, seen, dups, src_clash, existing = [], {}, [], [], 0
        sources = {os.path.normcase(os.path.abspath(e.path)) for e in self.project.images}
        out_dirs = []
        no_frames = 0
        for e in entries:
            outs = []
            pos = positions[index[id(e)]]
            for f in frames:
                rect = self.project.rect_for(e, f)
                if rect is None:          # frame not applied to this scan
                    continue
                op = output_path(f, self.project.frame_no(f.uid), e, pos)
                key = os.path.normcase(os.path.abspath(op))
                if key in seen:
                    dups.append((op, seen[key], f.name))
                seen[key] = f.name
                if key in sources:
                    src_clash.append(op)
                if os.path.exists(op):
                    existing += 1
                d = os.path.dirname(op)
                if d not in out_dirs:
                    out_dirs.append(d)
                outs.append((self.project.frame_for(e, f), list(rect), op))
            if outs:
                tasks.append(Task(e.path, outs, e.rotation))
            else:
                no_frames += 1
        if not tasks:
            QMessageBox.warning(self, app_title(), tr("Към избраните изображения не е приложена нито една активна рамка."))
            return
        if no_frames:
            if QMessageBox.question(self, app_title(),
                                    tr("{n} изображения нямат нито една активна рамка и ще бъдат пропуснати.\n"
                                       "Да продължи ли обработката?").format(n=no_frames)) != QMessageBox.Yes:
                return
        if src_clash:
            QMessageBox.critical(self, app_title(), tr("Файл за запис съвпада с оригинален скан – това би го презаписало!\n{path}\n"
                                                    "Променете изходната папка или шаблона за име.").format(path=src_clash[0]))
            return
        if dups:
            op, a, b = dups[0]
            QMessageBox.critical(self, app_title(),
                                 tr("Шаблоните за име дават еднакви имена на файлове ({n} случая), напр.:\n{path}\n"
                                    "(рамки „{a}“ и „{b}“).\nДобавете различен суфикс (напр. -l / -r) или различна папка."
                                    ).format(n=len(dups), path=op, a=a, b=b))
            return
        skip = False
        if existing:
            mb = QMessageBox(self)
            mb.setWindowTitle(app_title())
            mb.setIcon(QMessageBox.Question)
            mb.setText(tr("{n} от файловете за запис вече съществуват в изходните папки.").format(n=existing))
            b_over = mb.addButton(tr("Презапиши"), QMessageBox.AcceptRole)
            b_skip = mb.addButton(tr("Пропусни съществуващите"), QMessageBox.AcceptRole)
            mb.addButton(tr("Отказ"), QMessageBox.RejectRole)
            mb.exec()
            if mb.clickedButton() not in (b_over, b_skip):
                return
            skip = mb.clickedButton() is b_skip
        workers = int(self.settings.get("workers", 2))
        dlg = BatchDialog(tasks, workers, skip, out_dirs, os.path.join(data_dir(), "logs"), self)
        dlg.exec()

    # ------------------------------------------------------------------ dialogs
    def settings_dialog(self):
        d = QDialog(self)
        d.setWindowTitle(tr("Настройки"))
        form = QFormLayout(d)
        per = QCheckBox(tr("Броячът започва отначало за всяка папка"))
        per.setToolTip(tr("При заредени подпапки: броячът на всяка рамка започва от своята начална стойност\n"
                          "във всяка папка. Началната стойност се задава в рамката („Брояч от“)."))
        per.setChecked(self.project.counter_per_folder)
        workers = QSpinBox(); workers.setRange(1, max(1, os.cpu_count() or 4))
        workers.setValue(int(self.settings.get("workers", 2)))
        workers.setToolTip(tr("Брой изображения, обработвани едновременно. За мрежови дискове 1–2 е достатъчно."))
        form.addRow(tr("Брояч (%c):"), per)
        form.addRow(tr("Паралелна обработка (нишки):"), workers)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText(tr("Отказ"))
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
        form.addRow(bb)
        if d.exec() == QDialog.Accepted:
            self.project.counter_per_folder = per.isChecked()
            self.settings.set("workers", workers.value())
            for b in self.panel.boxes.values():
                b._update_example()
            self._mark_dirty()

    def preview_frame(self, uid):
        f = self.project.frame(uid)
        if not f or not self.current:
            return
        if self.project.rect_for(self.current, f) is None:
            QMessageBox.information(self, app_title(), tr("„{frame}“ не е приложена към показаното изображение.").format(frame=f.name))
            return
        f = self.project.frame_for(self.current, f)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            src, info = imaging.read_image(self.current.path)
            src, info = imaging.rotate_quarter(src, info, self.current.rotation)
            arr, angle = imaging.render_frame(src, info, f, self.project.rect_for(self.current, f))
            qimg = np_to_qimage(arr if arr.dtype != bool else arr.astype("uint8") * 255)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, app_title(), tr("Грешка: {err}").format(err=e))
            return
        QApplication.restoreOverrideCursor()
        d = QDialog(self)
        d.setWindowTitle(tr("Преглед – {frame}").format(frame=f.name))
        lay = QVBoxLayout(d)
        txt = f"{self.current.name} → {os.path.basename(self._example_name(f))}  ·  {arr.shape[1]}×{arr.shape[0]} px"
        if f.deskew:
            txt += (tr("  ·  изправяне: {angle}°").format(angle=f"{angle:+.2f}") if angle
                    else tr("  ·  изправяне: не е нужно"))
        lay.addWidget(QLabel(txt))
        sa = QScrollArea()
        lbl = QLabel()
        scr = QGuiApplication.primaryScreen().availableGeometry()
        pm = QPixmap.fromImage(qimg).scaled(QSize(int(scr.width() * 0.8), int(scr.height() * 0.78)),
                                            Qt.KeepAspectRatio, Qt.SmoothTransformation)
        lbl.setPixmap(pm)
        sa.setWidget(lbl)
        sa.setAlignment(Qt.AlignCenter)
        lay.addWidget(sa, 1)
        d.resize(pm.width() + 40, pm.height() + 80)
        d.exec()

    def show_help(self):
        d = QDialog(self)
        d.setWindowTitle(tr("Ръководство – {app}").format(app=app_title()))
        d.resize(760, 720)
        lay = QVBoxLayout(d)
        tb = QTextBrowser()
        tb.setOpenExternalLinks(True)
        tb.setHtml(HELP_HTML_EN if i18n.language() == "en" else HELP_HTML)
        lay.addWidget(tb)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText(tr("Затвори"))
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.exec()

    def show_about(self):
        QMessageBox.about(self, tr("Относно {app}").format(app=app_title()),
                          f"<h3>{app_title()} {__version__}</h3>"
                          f"<p>{tr('Пакетно разделяне и запис на сканирани изображения.')}</p>"
                          f"<p>{tr('Дигитализационен център на Народна библиотека „Иван Вазов“ – Пловдив')}</p>"
                          "<p>" + tr("Създател: <b>{author}</b>").format(author=tr(AUTHOR)) + "</p>"
                          "<p>" + tr("Лиценз: MIT – <a href=\"{url}\">официално обяснение на правата</a>").format(
                              url=LICENSE_URL) + "</p>")

    def set_language(self, code):
        """Save the interface language; it is applied when the program starts again."""
        self.settings.set("language", code)
        self.settings.save()
        if code == i18n.language():      # already shown in this language
            return
        # asked in the newly chosen language, so the user can read it
        msg = i18n.EN.get(RESTART_QUESTION, RESTART_QUESTION) if code == "en" else RESTART_QUESTION
        if QMessageBox.question(self, app_title(), msg) != QMessageBox.Yes:
            return
        if not self.close():             # e.g. "unsaved changes" -> Cancel
            return
        args = sys.argv[1:] if getattr(sys, "frozen", False) else [os.path.abspath(sys.argv[0])] + sys.argv[1:]
        args = [a for a in args if a != RESTORE_ARG]
        if self.project.images:          # reopen the same work
            args = [a for a in args if not os.path.isdir(a) and not a.lower().endswith(PROJECT_EXTS)]
            args.append(self.project_path if self.project_path else RESTORE_ARG)   # session saved on close
        QProcess.startDetached(sys.executable, args)


RESTORE_ARG = "--restore-session"    # used when the program restarts itself after a language change


def install_qt_translation(app, lang):
    """Qt's own texts (standard buttons such as Yes / No / Cancel, context menus) in the chosen language."""
    tr_ = QTranslator(app)
    for d in (QLibraryInfo.path(QLibraryInfo.TranslationsPath), resource("translations")):
        if d and tr_.load(QLocale(lang), "qtbase", "_", d):
            app.installTranslator(tr_)
            return tr_
    return None


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle(QStyleFactory.create("Fusion"))
    lang = i18n.set_language(Settings().get("language", i18n.DEFAULT))
    app._qt_translator = install_qt_translation(app, lang)
    w = MainWindow()
    w.show()
    args = sys.argv[1:]
    if RESTORE_ARG in args:
        args.remove(RESTORE_ARG)
        if not args:
            w.restore_session()
    if args:
        a = args[0]
        if os.path.isdir(a):
            w.open_folder(a)
        elif a.lower().endswith(PROJECT_EXTS) and os.path.exists(a):
            w._load_project_file(a, a)
    sys.exit(app.exec())
