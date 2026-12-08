# venomshadows-ui

Общий интерфейс Flask-сервисов venomshadows: локальный Roboto, дизайн-токены,
SVG-иконки, каркасы Jinja, формы, уведомления и поведение браузера.
Пакет отвечает за отображение; проверка прав, валидация и сохранение данных
остаются в приложении сервиса.

## Установка и подключение

В `pyproject.toml` проекта:

```toml
[project]
dependencies = [
  "venomshadows-ui @ git+https://github.com/venomshadows/venomshadows-ui@v0.4.0",
]
```

```python
from flask import Flask
from markupsafe import Markup, escape
from flask_wtf.csrf import generate_csrf
from venomshadows_ui import NavItem, VenomUI

app = Flask(__name__)
# Маршруты index, settings_page и logout регистрируются самим сервисом.
VenomUI(
    app,
    service="brand",
    home_endpoint="index",
    logout_endpoint="logout",
    logo="brand/logo.webp",
    nav=[
        NavItem("brands", "index", "Бренды", match=("index", "brand_")),
        NavItem("settings", "settings_page", "Настройки"),
    ],
    csrf_field=lambda: Markup(
        '<input type="hidden" name="csrf_token" value="{}">'
    ).format(escape(generate_csrf())),
)
```

Пример CSRF использует Flask-WTF из приложения; пакет не навязывает библиотеку.
Хук `csrf_field` должен возвращать доверенную разметку с экранированным значением.
Без хука `venom_ui.csrf()` возвращает пустую строку. Сам хук не проверяет токен:
проверку POST-запросов, включая выход, настраивает сервис.
Для фабрики приложения доступны `ui = VenomUI()` и `ui.init_app(app, ...)`.
`match` принимает точное имя endpoint, префикс blueprint с точкой или семейство
view с подчёркиванием на конце. В шаблоне `nav_active` переопределяет выбор.

Логотип берётся из `static` приложения. Там же должны находиться
`favicon/favicon-32.png`, `favicon/favicon-16.png`, `favicon/apple-touch-icon.png`.
Статика пакета доступна через `venom_ui.static('ui.css')`, обычно по `/_ui/`.
Порядок стилей: `tokens.css`, `ui.css`, `list.css`, `dashboard.css`, затем блок `head` сервиса.
Скрипты `ui.js` и `list.js` подключены с `defer`; код страницы размещайте
в отдельном скрипте с `defer` через блок `scripts`.

## Страница

```jinja
{% extends "venom_ui/app.html" %}
{% import "venom_ui/macros.html" as ui %}
{% set nav_active = 'settings' %}
{% block title %}Настройки{% endblock %}
{% block content %}
<div class="page">
  {{ ui.page_header('Настройки', lead='Параметры подключения.') }}
  <div class="settings-stack">
    {% call ui.settings_section('telegram', 'Telegram', configured,
        action=url_for('settings_save'), section='telegram') %}
      <div class="field-grid">
        {{ ui.field('token', 'Токен бота', value=token) }}
        {{ ui.field('chat_id', 'Chat ID', value=chat_id) }}
      </div>
      {{ ui.settings_actions() }}
    {% endcall %}
  </div>
</div>
{% endblock %}
```

Блок `sidebar` содержит только содержимое бокового меню: каркас `aside`,
заголовок из `sidebar_title`, бургер и подложку добавляет `app.html`.
Пустой блок не создаёт ни меню, ни бургер. Блок `subnav` расположен перед
уведомлениями, `content` — после. Заголовок и сетка страницы не добавляют
ограничения максимальной ширины.

Для входа расширяйте `venom_ui/auth.html`, задавайте `auth_step`, `auth_total` (на страницах статуса без шагов — `auth_hide_steps = true`),
`auth_labels` и блок `auth_content`. Для собственного каркаса используйте
`venom_ui/base.html` и блок `body`.

## Макросы

Импорт: `{% import "venom_ui/macros.html" as ui %}`; `with context` не нужен.
Вызовы с содержимым оформляются через `{% call ui.…(...) %}…{% endcall %}`.

| Макрос | Назначение |
| --- | --- |
| `icon(name, class_='')` | Декоративная SVG-иконка из набора пакета. |
| `logo(context='topbar')` | Логотип сервиса с общей маской. |
| `engine_logo(engine)` | Логотип `yandex` или `google` размером 20px. |
| `topbar(active=None, burger=False)` | Реестр навигации и POST-выход с CSRF. |
| `sidebar(title)` | Каркас бокового меню; содержимое через caller. |
| `subnav(items, active)` | Вкладки из `(key, url, label[, engine])`. |
| `page_header(title, count=None, lead=None)` | Заголовок, счётчик и описание; caller для действий необязателен. |
| `btn(label, variant='primary', type='submit', icon=None, small=False, attrs={})` | Кнопка; варианты `primary`, `secondary`, `danger`, дополнительные атрибуты через словарь. |
| `field(name, label, value='', type='text', hint=None, error=None, placeholder='', required=False, attrs={})` | Поле с подписью и связанными подсказкой/ошибкой; `attrs.id` переопределяет id. |
| `checkbox(name, label, checked=False, hint=None, error=None, required=False, attrs={})` | Флажок с кликабельной строкой и значением `1`. |
| `select(name, label, options, selected=None, hint=None, error=None, required=False, attrs={})` | Выбор из пар `(value, label)`. |
| `textarea(name, label, value='', rows=4, hint=None, error=None, placeholder='', required=False, attrs={})` | Многострочный ввод с нативной проверкой обязательности. |
| `secret_field(name, label, has_value, placeholder_hint='', clearable=False, hint=None, error=None, required=False, attrs={}, reveal=False, clear_label='Очистить', placeholder_unset=None)` | Пустое поле замены SMTP-пароля; флажок очистки называется `<name>__clear`. |
| `icon_button(icon, label, variant=None, compact=False, attrs={})` | Кнопка с иконкой; соседние контролы размещайте во flex-контейнере с `align-items: center; gap: .5rem` минимум, чтобы зона нажатия 44px не перекрывала их. |
| `copy_button(target_id, label='Копировать')` | Копирование поля или текста элемента по id. |
| `api_key_block(key, id='api-key')` | Ключ целиком в `pre` с копированием; пустой ключ не выводится. |
| `file_picker(name, id, label, multiple=False, accept='', required=False, hint=None, error=None, attrs={})` | Настоящий file input с русскими подписями и статусом выбора. |
| `state_marker(on, on_text='Настроено', off_text='Не настроено')` | Точка и текст состояния подключения. |
| `status_pill(tone, label, icon=None)` | Плашка `success`, `danger`, `warning`, `partial`, `accent` или `neutral`. |
| `settings_section(id, title, marker_on, marker_on_text='Настроено', marker_off_text='Не настроено', hint=None, action=None, section=None, form_attrs={})` | Панель с caller; при `action` добавляет POST-форму, CSRF и скрытое поле `section` (по умолчанию id). |
| `settings_actions(save_label='Сохранить', test_label=None, test_action=None)` | Сохранение и дополнительная проверка через `formaction` той же формы. |
| `flash_stack()` | Flash-сообщения Flask; уже вызывается каркасом приложения. |
| `banner(category, text, details=None, actions=None, closable=True, inline=False)` | Уведомление с SVG и необязательными подробностями (строка или список). |
| `empty_state(title, text=None, icon='inbox', sidebar=False, text_mobile=None, sidebar_label='Открыть меню')` | Пустое состояние; caller для действия необязателен. |
| `modal(id, title)` | Нативный dialog с caller и кнопкой закрытия. |
| `confirm_dialog()` | Общий диалог подтверждения; уже включён один раз в app. |
| `auth_steps(current, total, labels)` | Нумерованные с единицы шаги входа. |
| `scroll_top(label='Наверх')` | Плавающая кнопка «Наверх»; уже включена один раз в app. |

Макросы списков импортируются отдельно: `{% import "venom_ui/list.html" as list %}`.

| Макрос из `list.html` | Назначение |
| --- | --- |
| `filter_bar(target, …)`, `search(…)`, `chips(…)`, `dropdown(…)`, `input(…)` | Панель поиска и фильтров; содержимое панели через caller. |
| `data_table(id, columns, …, select_name=None, reveal_on_filter=False, attrs={})`, `sort_th(…)` | Таблица с сортировкой; строки через caller. |
| `row_attrs(…)`, `select_cell(id, label, name=None)` | Данные строки и флажок выбора; name включает отправку id формой. |
| `bulk_bar(target, …)`, `lazy_sentinel(target)`, `empty_row(colspan, …)` | Массовые действия, постепенное раскрытие и пустое состояние. |

Категории баннеров: `success`, `info`, `warning`, `error`; `danger` отображается
как `error`, `message` и неизвестные категории — как `info`. Текст и атрибуты
экранирует Jinja. Не передавайте непроверенный `Markup` в макросы.

SMTP-пароль никогда не передавайте в шаблон: `has_value` — только булево значение.
На сервере пустое поле должно сохранять прежний пароль; `<name>__clear=1`
должно удалять его. Telegram-токены и API-ключи всегда видимы: `field(type='text')`
или `api_key_block`. Действия выпуска и отзыва задаёт сервис отдельными кнопками.
Базовое правило полей использует `:where()` и специфичность элемента: `[aria-invalid="true"]` / `:user-invalid` задают рамку ошибки, а `:focus-visible` — рамку фокуса.

Формы нельзя вкладывать в `settings_section` с заполненным `action`.

## Поведение ui.js

| Атрибут | Контракт |
| --- | --- |
| `data-confirm="Текст"` | На форме или кнопке: запрос подтверждения; атрибут кнопки приоритетнее формы, повторная отправка сохраняет submitter и браузерную валидацию. |
| `data-confirm-ok="Удалить"` | Подпись подтверждения (по умолчанию «Продолжить»). |
| `data-confirm-danger` | Присутствие атрибута включает опасный вариант кнопки. |
| `data-busy-label="Сохраняется…"` | На форме или submitter: блокирует повторную отправку, меняет подпись и aria-busy; `pageshow` восстанавливает прежние состояния. |
| `data-copy-target="id"` | На кнопке: копирует value поля или textContent; обратная связь на 1,5 секунды, без Clipboard API использует выделение и execCommand. |
| `data-sidebar-toggle` / `data-sidebar-close` | Открытие и закрытие drawer: aria-expanded, inert, Escape, удержание и возврат фокуса; от 861px закрывается автоматически. |
| `data-banner-close` | Удаляет ближайший `data-banner` и пустой `data-flash-stack`. |
| `data-file-input="status-id"` / `data-file-status` | Связывает file input со статусом; `data-empty-text` задаёт пустой статус; change, reset и pageshow обновляют его. |
| `data-dialog-open="id"` / `data-dialog-close` | Открывает dialog по id или закрывает ближайший dialog. |
| `data-scroll-top-root` | На блоке со своей прокруткой: кнопка «Наверх» следит за ним и прокручивает его вместо окна. |
| `data-scroll-top-avoid` | На закреплённой у нижнего края панели: кнопка «Наверх» поднимается над ней (`.bulk-bar` и `.table-scroll__hbar` учитываются сами). |

Макросы проставляют служебные атрибуты сами. У кнопок только с иконкой обязательно
задайте `aria-label`. Для AJAX код проекта может отменить submit через
`preventDefault()`; автоматический busy тогда не включается. На страницах без
`confirm_dialog()` подтверждение использует нативный `window.confirm`.
Программная отправка, которая должна пройти подтверждение, использует
`form.requestSubmit(button)`, поскольку `form.submit()` обходит события браузера.

Единственный глобальный объект — `window.VenomUI`:
`copyFrom(button)`, `resetBusy(form)`, `setSidebarOpen(open, restoreFocus=true)`,
`updateFileStatus(input)`. Это вспомогательные функции для страниц с динамическим
DOM; обычным страницам достаточно data-атрибутов.

## Правила оформления

- Размеры текста: только `--text-caption`, `--text-sm`, `--text-base`,
  `--text-heading`, `--text-title`; вес — `--weight-regular` или `--weight-medium`.
- Цвета компонентов берите из смысловых `--color-*`, размеры и тени — из токенов.
  `code` и `kbd` допускают `.85em`. Uppercase только у подписей полей и шапки таблицы.
- Иконки — `venom_icon` / `ui.icon`, без эмодзи и текстовых значков.
- Брейкпоинты: 860, 699, 640, 480 и 360px; нижние границы диапазонов — на 1px выше.
  `pointer: fine` разрешает компактным кнопкам 36px, остальные имеют минимум 44px.
- Сайдбар — `--sidebar-w`; поля секции — `.field-grid`; на телефоне одна колонка.
- Шрифт хранится в пакете, внешние Google Fonts не нужны. Уменьшенное движение
  отключает фоновые анимации, переходы и спиннер.

## Демо и проверки

```powershell
python -m venv .venv
.venv\Scripts\pip install -e .[test]
.venv\Scripts\python tests\demo_app.py
```

Страницы: `http://127.0.0.1:5077/demo/settings`, `/demo/components`,
`/demo/sidebar`, `/demo/login`, `/demo/list`, `/demo/list-server`, `/demo/cards`. Формы демонстрируют разметку; обработчиков
сохранения, проверки подключений и авторизации в демо нет.

```powershell
.venv\Scripts\python -m pytest -q
# Необязательные проверки поведения и ширин 1600/860/360 в браузере:
.venv\Scripts\pip install playwright
.venv\Scripts\python -m playwright install chromium
$env:VENOM_UI_BROWSER = 'chromium' # или установленный chrome / msedge
$env:VENOM_UI_SCREENSHOTS = 'C:\Temp\venom-ui-screenshots' # необязательно
.venv\Scripts\python -m pytest -q
```

CSS-проверки охватывают все `static/*.css`, включая слой списков, а проверка
упаковки требует наличия каждого ресурса, на который ссылаются шаблоны.
Числовой `font-weight` внутри `@font-face` — обязательный дескриптор шрифта,
поэтому исключён из проверки весов компонентов.

Секции настроек получают якорь `#settings-<id>` (например, `#settings-telegram`); имя скрытого поля `section` не меняется.

`base.html` добавляет класс `.js` элементу `<html>` до загрузки CSS: `list.css` использует `html.js`, чтобы скрывать строки после первой порции только при включённом JavaScript.

## Списки

Страница со списком наследует `venom_ui/app.html`: каркас подключает общие стили и скрипты.
В режиме `client` поиск, фильтры и сортировка работают по данным `row_attrs`
в браузере. В режиме `server` GET-параметры обрабатывает сервис, который
возвращает строки, счётчики и выбранные фильтры; этот режим работает и без JS.
Режим должен совпадать у `filter_bar` и `data_table`.

В режиме `client` состояние хранится в URL и `sessionStorage` отдельно для пути страницы и id
таблицы; параметры URL имеют приоритет. В режиме `server` состояние хранится только в URL.
`fixed=true` у `data_table` ограничивает
высоту области прокрутки (`--table-max-height`, по умолчанию `70vh`), чтобы
заголовок оставался виден на длинных списках. `stacked=true` включает карточки
на узком экране. Правило `.js [data-lazy-pending]` скрывает строки после первой
порции до запуска списка; без JavaScript все строки доступны.

Для обычной POST-формы передайте имя поля один раз через `select_name`:
`data_table` передаёт его в caller, а `select_cell` добавляет имя и значение id.
Флажок «выбрать все» всегда без имени и не отправляется.

```jinja
<form method="post" action="/bulk">
  {{ venom_ui.csrf() }}
  {% call(select_name) list.data_table('items', columns, selectable=true, select_name='ids') %}
    <tbody>
    {% for row in rows %}
      <tr {{ list.row_attrs(row.title, id=row.id) }}>
        {{ list.select_cell(row.id, row.title, name=select_name) }}
        <td>{{ row.title }}</td>
      </tr>
    {% endfor %}
    </tbody>
  {% endcall %}
  {{ ui.btn('Обработать выбранные') }}
</form>
```

Сервис получает выбранные значения через `request.form.getlist('ids')`.

## Группа флажков

`ui.checkbox_group(name, label, options, checked=(), hint=None, columns_min='14rem', scroll=False, id=None, collapsible=False, error=None, attrs={})`
создаёт fieldset с legend и общей сеткой кликабельных строк.
`options` — пары `(value, label)`, `checked` — выбранные значения;
числовые и строковые ключи сравниваются как строки. Одиночное значение тоже допустимо.
При повторении имени на странице задайте уникальный id: он связывает подсказку с группой.
Все флажки отправляются под одним именем: `request.form.getlist(name)`.

```jinja
{{ ui.checkbox_group('brands', 'Бренды', [(1, 'Alpha'), (2, 'Beta')],
    checked=[2], hint='Выберите бренды для проверки.', columns_min='14rem') }}
```

Ширина колонок задаётся CSP-совместимыми пресетами `10rem`, `14rem`, `18rem`
(модификаторы --narrow и --wide; у стандартного пресета нет модификатора); неизвестное значение использует `14rem`.
На экране до 640px стандартный и узкий пресеты используют минимум 7.5rem: две колонки при 360px, если контейнер не уже 260px, иначе одна. Широкий пресет остаётся одноколоночным.
`scroll=True` добавляет `checkbox-group--scroll`: область вариантов прокручивается
при высоте более `18rem`. Изменить предел можно переменной
`--checkbox-group-max-height` в CSS сервиса.
Обычный fieldset внутри `.bulk-bar` и `.settings-section` также получает сброс
рамки и отступов и оформление legend как `.field__label`.

collapsible=True оборачивает ту же группу в details.checkbox-menu.
Кнопка показывает «Бренды · выбрано N»; ui.js обновляет счётчик, закрывает
меню по Escape и клику снаружи и возвращает фокус на summary.
Без JS работает обычный details. Панель открывается вверх, прокручивается
при высоте более 50vh и подходит для нижней .bulk-bar.
Поля с подписью и кнопки в bulk-bar выравниваются по нижнему краю.

## Обзор (dashboard)

`base.html` подключает `dashboard.css` после `list.css`. Макросы импортируются
без контекста; данные и URL подготавливает сервис. Полный пример маршрута
для приложения с уже подключённым `VenomUI`:

```python
from datetime import date, datetime, timedelta, timezone
from flask import render_template
from venomshadows_ui.charts import line_chart

@app.get('/dashboard')
def dashboard():
    today = date.today()
    rows = [dict(day=today - timedelta(days=29-i), found=100+i, clean=200-i)
            for i in range(30)]
    events = [dict(main='example.org', pill_tone='success',
                   pill_label='Проверен', at=datetime.now(timezone.utc))]
    return render_template('dashboard.html',
        chart=line_chart(rows, [('found', 'Найдены'), ('clean', 'Чистые')],
                         label_key='day'), events=events)
```

Шаблон `dashboard.html`:

```jinja
{% extends 'venom_ui/app.html' %}
{% import 'venom_ui/macros.html' as ui %}
{% import 'venom_ui/dashboard.html' as dash %}
{% block content %}
<div class="page">
  {{ ui.page_header('Обзор') }}
  {% call dash.stats('Состояние сейчас') %}
    {{ dash.stat(300, 'Активных доменов', '/domains') }}
    {{ dash.stat(129, 'Найдены', '/domains?show=found', 'danger', 'alert-triangle') }}
  {% endcall %}
  {% call dash.panel('daily', 'Доменов по дням', hint='за 30 дн.') %}
    {{ dash.chart(chart, 'Количество на конец дня',
                  [('label', 'День'), ('found', 'Найдены'), ('clean', 'Чистые')]) }}
  {% endcall %}
  {% call dash.grid() %}
    {% call dash.main() %}
      {% call dash.panel('events', 'Последние изменения') %}
        {{ dash.feed(events, 8, 'Изменений пока не было.') }}
      {% endcall %}
    {% endcall %}
    {% call dash.side() %}
      {% call dash.panel('errors', 'Ошибки') %}
        {{ dash.side_list([], 5, 'Ошибок нет.') }}
      {% endcall %}
    {% endcall %}
  {% endcall %}
</div>
{% endblock %}
```

`line_chart(rows, series, *, label_key='label', summary=None, band_title=None)` принимает
хронологический список словарей и пары `(key, label)`. Значения — конечные
неотрицательные числа (не bool); ноль считается наблюдением. Строка, где все
серии равны `None`, означает отсутствие наблюдения. Начальные такие строки
сохраняют полную ось X и её недельные отметки; линии, области, подсказки и
таблица начинаются с первого наблюдения, подпись сообщает длину всего окна.
При менее двух наблюдений или пустом списке серий возвращается `None`.
Пропущенный ключ или недопустимое значение (включая `None` после первого
наблюдения) вызывает `ValueError` с именем ключа. Даты `date`/`datetime` и строки,
точно соответствующие `\d{4}-\d{2}-\d{2}` (`YYYY-MM-DD`), форматируются как
`ДД.ММ`; остальные строковые подписи сохраняются. Исходные
строки не меняются. `rows` результата — поверхностные копии (вложенные
значения общие); ключ `label` зарезервирован и заменяется готовой подписью.
Результат содержит `series` (key, label, line, area, last,
color), `y_ticks`, `x_ticks` (pos, label, edge, minor), `bands`, `rows` и
`summary`. Автоматическую подпись SVG можно заменить аргументом `summary`.
`band_title=None` оставляет подсказки дней в формате «ДД.ММ. Серия: N, …»;
функция `band_title(row) -> str` заменяет весь текст подсказки и получает
исходную строку каждого наблюдённого дня, включая дополнительные поля сервиса.
Четыре токена `--color-series-1..4` назначаются по порядку серий циклически;
первые два сохраняют цвета Яндекс/ЕАИС и Google/Blocklist из сервисов.
`--color-chart-grid` задаёт цвет сетки, `--color-chart-base` — нулевой линии.
Высота графика задаётся `--chart-h` и `--chart-h-small` для узкого экрана,
ширина оси — `--chart-axis-w`, минимальная ширина метрик — `--stat-min-w`.
Колонки таблицы — пары `(key, header)`, включая `('label', 'День')`;
первый столбец является заголовком строки. Таблица показывает новые дни сверху.

`dash.stats(label, id='dash-stats')` создаёт скрытый заголовок второго уровня;
для нескольких блоков метрик передайте разные `id`.
`dash.stat` поддерживает тона `ok`, `danger`, `warn`, `muted`, SVG `icon` и
`note`. `dash.panel(id, title, hint=None, count=None, count_tone='neutral')`
использует уникальный на странице `id`; тона счётчика совпадают с `status_pill`.
Нулевой счётчик скрыт; пустой `pill_label` в ленте не создаёт бейдж.
`dash.grid`, `dash.main`, `dash.side` принимают caller и создают соответственно
`dash-grid`, `dash-grid__main`, `dash-grid__side`.

`dash.feed(items, visible, empty_text)` принимает словари с `main`,
`pill_tone`, `pill_label`, `at`. Для собственного содержимого используйте
`{% call(item) dash.feed(events, 8, 'Пусто') %}...{% endcall %}`:
caller возвращает целый `<li class="hfeed__item">` или вызов
`dash.feed_item(main, pill_tone, pill_label, at)`. `main` экранируется;
ссылку можно передать как результат собственного Jinja-макроса.

`dash.side_list(items, visible, empty_text, ok_empty=True, more_href=None)`
принимает `main` и необязательные `href`, `note`, `at`; caller также может
вернуть целый `<li class="hdrops__item">`. `more_href` заменяет раскрытие
ссылкой «Все (N)» при наличии скрытых строк. `visible` ограничивается снизу
единицей. `ok_empty=False` убирает зелёную иконку пустого состояния.

`dash.when(at)` выводит `<time>` с полной датой в title. `VenomUI` регистрирует
фильтры `venom_rel_time` и `venom_dt_full`: ISO-строки и datetime,
московская зона отображения, наивные даты считаются московскими. Пустое
значение даёт «—», некорректная строка выводится экранированной как есть.

### Миграция index/rkn

Локальные `stat`/hstats → `dash.stats` + `dash.stat`,
панели → `dash.panel`, график и таблица → `dash.chart`, лента → `dash.feed`,
выпадения/блокировки/ошибки → `dash.side_list`, `when` → `dash.when`.
`index_chart`/`chart`, `_nice_step`, `_day_label` заменяются `line_chart`:
index предварительно переносит вложенные `row[source].indexed` в плоские
поля и сохраняет строки `day` в формате `YYYY-MM-DD`; rkn передаёт
`eais`/`blocklist`. index/rkn передают `band_title`, чтобы сохранить подсказки
с долями и общим количеством из своих дополнительных полей строки.
В начальные дни без наблюдений сервис
записывает `None` во все серии, сохраняя строки полного окна (наблюдённые
нули остаются нулями). Текст пустого графика унифицирован:
«Истории пока мало — данные накопятся после проверок.» (в index было «после обходов»).
Удалите только dashboard-правила из локального CSS; карточки домена,
timeline, полосы истории,
агрегация `daily_counts` и специальные панели провайдеров остаются локальными.
Классы `.hmuted`, `.hsource`, `.hchange*`, `.dash-sweep*` остаются в сервисах.
Старые даты теперь видны как «22 сент.» (с годом для другого года), вместо
«22.09 в 18:00»; полная дата и время доступны в title.
Витрина: `/demo/dashboard` (30 дней, 3 серии, 6 метрик, 25 событий);
`/demo/dashboard?young=1` показывает 12 наблюдений в полном 30-дневном окне.

## Заголовок таблицы на телефоне

При `stacked=true` и ширине до 699px заголовок занимает одну строку высотой 44px:
сортируемые колонки и флажок выбора всех строк прокручиваются горизонтально
внутри заголовка, без видимой полосы прокрутки и переноса текста.
Флажок выбора всех и активная сортировка показаны первыми через CSS order; DOM-порядок сохранён.
Остальные заголовки визуально скрыты, но остаются доступны скринридерам.
Сортировка сохраняется в обоих режимах: кнопки в `client`, ссылки в `server`.


## Строки подробностей

В обоих режимах после `<tr data-row>` можно разместить одну или несколько
`list.detail_row(colspan, id=None, hidden=True)` с содержимым через caller.
В режиме `client` они перемещаются вместе с владельцем при сортировке и скрываются вместе с ним
при фильтрации и ленивом показе. Счётчики и выбор учитывают только `data-row`.
Открытое состояние сохраняется при смене фильтров. На телефоне подробности
занимают всю ширину под карточкой владельца.

```jinja
<tr {{ list.row_attrs(row.title, id=row.id) }}>
  <td>{{ row.title }}</td>
  <td><button type="button" data-detail-toggle aria-expanded="false"
              aria-controls="detail-{{ row.id }}">Подробности</button></td>
</tr>
{% call list.detail_row(2, id='detail-' ~ row.id) %}
  {{ ui.textarea('text-' ~ row.id, 'Текст', value=row.text) }}
{% endcall %}
```

`aria-controls` содержит id подробностей (несколько id разделяются пробелами).
У каждого блока должен быть уникальный id; кнопка находится внутри владельца.
Без `aria-controls` кнопка управляет всеми подробностями владельца; пустое или
несовпавшее значение не меняет строки и `aria-expanded`.
Удаляйте владельцев через `VenomList.removeRows(rows)`: функция принимает коллекцию
элементов `data-row`, удаляет каждого вместе со всеми следующими `data-row-detail`
и отправляет один `venomlist:refresh` на каждый затронутый список.
Например: `VenomList.removeRows(document.querySelectorAll('#domains .is-selected'))`.
Прямое удаление только владельца оставит осиротевшие подробности.
Демо `/demo/list` и `/demo/list-server` показывают подробности каждой третьей строки.

## Списки карточек и sort_control

`list.card_list(id, label=None)` создаёт `<ul class="card-list" data-list-body>`;
он также получает `data-list` для инициализации и `tabindex="-1"` для возврата фокуса.
caller содержит `li` с `list.row_attrs`. Поиск, чипы, счётчики, URL/sessionStorage,
сортировка, `lazy_sentinel` (порциями по 50) и `bulk_bar` работают как у таблицы.
`list.select_box(id, label, name=None)` создаёт флажок без табличной ячейки;
`name='ids'` позволяет отправлять выбранные значения обычной POST-формой.

`list.sort_control(columns, sort=None, dir='asc', target=None, selectable=False)`
выводит однострочную прокручиваемую группу заголовков с теми же кнопками,
иконками, что и таблица. Это `<div class="sort-control" role="group" aria-label="Сортировка">`:
активная кнопка имеет `aria-pressed="true"` и скрытую подпись направления
«по возрастанию» / «по убыванию», обновляемую при сортировке; `aria-sort` остаётся
только у табличных заголовков. `columns` имеет тот же формат.
Размещайте группу непосредственно перед списком либо передавайте `target=id`.
`selectable=True` добавляет выбор всех подходящих карточек без имени поля.

```jinja
{% call list.filter_bar('versions') %}
  {{ list.search() }}
  {{ list.chips('status', 'Статус', statuses) }}
{% endcall %}
{{ list.sort_control(columns, sort='date', dir='desc', selectable=true) }}
{% call list.card_list('versions', label='Версии шаблонов') %}
  {% for row in rows %}
  <li {{ list.row_attrs(row.title, {'status': row.status},
                         {'date': row.date, 'title': row.title}, id=row.id) }}>
    {{ list.select_box(row.id, row.title, name='ids') }}
    {{ row.title }}
  </li>
  {% endfor %}
  <li data-empty-row hidden>Ничего не найдено</li>
{% endcall %}
{{ list.lazy_sentinel('versions') }}
{% call list.bulk_bar('versions') %}{{ ui.btn('Применить') }}{% endcall %}
```

Произвольный контейнер отмечайте `data-list` и уникальным `id`, а тело —
`data-list-body` (это может быть тот же элемент). Владельцы `data-row` должны
быть непосредственными детьми тела. Старые таблицы с `tbody` продолжают работать.
После добавления строк отправляйте `venomlist:refresh` на контейнер; для нового
списка вызывайте `VenomList.init(container)`. Демо `/demo/cards` содержит 40 карточек.

Рекомендуемая структура карточки: `.card-list__content` объединяет флажок,
`.card-list__thumbnail` (миниатюра) и `.card-list__text` (заголовок, дата, статус).
Эти классы входят в пакет и подходят для списков brand и complaints.
На `.card-list` можно переопределить локальные переменные `--list-gap` (интервал),
`--list-card-pad` (отступ карточки) и `--list-thumbnail-size` (размер миниатюры).

## Общие параметры полей

`field`, `textarea`, `select`, `checkbox`, `secret_field` и `file_picker` принимают
`required`, `attrs`, `hint`, `error`. Дополнительные атрибуты попадают на сам control;
`attrs.id` меняет также связанные подписи. Подсказка и ошибка связаны через
`aria-describedby`, ошибка добавляет `aria-invalid="true"`. Явные ARIA-атрибуты
в `attrs` имеют приоритет. `textarea` и `field` поддерживают `placeholder`;
у `secret_field` он называется `placeholder_hint`. У select, checkbox и file
нет placeholder: используйте пустую option либо постоянную подпись.
`required=True` у `secret_field` требует новый пароль даже при сохранённом значении.
`checkbox_group` принимает `hint`, `error`, `attrs` для fieldset; `required` к группе
не применяется, поскольку требование к каждому checkbox заставило бы выбрать всё.

```jinja
{{ ui.textarea('domains', 'Добавить домены', required=true,
               placeholder='example.org', attrs={'data-domains': ''},
               hint='Один домен на строку', error=errors.get('domains')) }}
```


## Опции index в 0.1.3

Демо `/demo/list?example=index` включает пересекающиеся фильтры, теги и передачу
состояния; `/demo/list` сохраняет прежние настройки по умолчанию.

| Опция | По умолчанию | Конфигурация index |
| --- | --- | --- |
| `chips(..., none_value='__none__')`, `dropdown(..., none_value='__none__')` | Значение зарезервировано для пустого набора | `('__none__', 'Без тегов')`; пустая строка по-прежнему означает все строки |
| `chips(..., count_scope=None)` | Все активные поля, кроме своей группы | `count_scope=['tag']` учитывает только тег; `[]` считает по всему списку |
| `filter_bar(..., persist='session', persist_ttl=None)` | Сохранение при изменении, без срока | `persist='handoff', persist_ttl=300`; `persist='none'` не читает и не пишет хранилище |
| `search(..., mode='words')` | Все слова запроса в любом порядке | `mode='substring'` ищет весь нормализованный запрос подряд |
| `data_table(..., reveal_on_filter=False)` | Ленивый показ порциями по 50 | `True` раскрывает подходящие строки при фильтрации и сортировке |

`data-filter-NAME` содержит токены через пробел; одиночные значения продолжают
работать. Чипы и dropdown проверяют принадлежность токена, а не равенство всей
строки. `none_value` можно заменить, если значение `__none__` занято данными.
Серверные списки по-прежнему получают готовые результаты и счётчики от сервиса.
Оба режима поиска приводят регистр и заменяют «ё» на «е».

```jinja
{% import 'venom_ui/list.html' as list %}
{% call list.filter_bar('domains', persist='handoff', persist_ttl=300) %}
  {{ list.search(mode='substring') }}
  {{ list.chips('show', 'Показать', [('', 'Все'), ('dropped', 'Выпали'),
      ('errors', 'Ошибки')], count_scope=['tag']) }}
  {{ list.dropdown('tag', 'Тег', [('', 'Все теги'), ('__none__', 'Без тегов'),
      ('1', 'Первый'), ('2', 'Второй')]) }}
{% endcall %}
<form method="post" action="/domains/archive">
  {{ venom_ui.csrf() }}
  {% call(select_name) list.data_table('domains', columns, selectable=true,
      select_name='domain_ids', reveal_on_filter=true) %}
  <tbody>
    <tr {{ list.row_attrs('example.org', {'show': 'dropped errors', 'tag': '1 2'},
        {'domain': 'example.org'}, id=42) }}>
      {{ list.select_cell(42, 'example.org', name=select_name) }}
      <td>example.org</td>
    </tr>
  </tbody>
  {% endcall %}
  {{ ui.btn('В архив') }}
</form>
{{ list.lazy_sentinel('domains') }}
```

Handoff сохраняется в `sessionStorage` при переходе по ссылке в этой вкладке или
отправке формы, но не при каждом изменении и не при обычной перезагрузке.
Ключ `venomlist:<pathname>#<table-id>` изолирует пути и списки. Снимок содержит
`path`, `timestamp` (миллисекунды) и `values`; следующая загрузка того же пути
потребляет его один раз, даже если он просрочен или URL задаёт свои фильтры.
Для handoff `persist_ttl=None` означает 300 секунд. Явные параметры списка в URL
имеют приоритет и не смешиваются с сохранёнными значениями.
Снимок с меткой времени в будущем отбрасывается.

«Выбрать все» теперь всегда выбирает **все подходящие строки**, включая ещё не
показанные. Счётчик, событие `venomlist:selection` и обычная POST-форма получают
полный набор. Отключённые флажки не выбираются; фильтрация сохраняет `checked`
строк, которые перестали подходить, но временно делает их `disabled`: они не
входят в счётчик, событие и POST. Сброс фильтра восстанавливает исходное состояние
`disabled` и сохранённый выбор. Сам выбор не меняет порцию ленивого показа.
Это второе намеренное исключение из обратной совместимости дефолтного поведения
с v0.1.2, наряду с исправлением select-all (пункт 5 спецификации): раньше фильтр
снимал выбор со скрытых строк, теперь временно блокирует их флажки и восстанавливает выбор.

### Событие выбора `venomlist:selection` (0.1.8)

Событие отправляется на контейнере `[data-list]` и всплывает. При первой
инициализации пустой выбор не порождает событие; непустой выбор (например,
чекбоксы, восстановленные браузером при возврате назад) отправляется с
`detail.initial === true`. Все последующие изменения набора выбранных ID
отправляются с `detail.initial === false`, включая снятие выбора до пустого.
Повторный `VenomList.init()`, refresh или перестановка строк без изменения
набора выбранных ID не порождают повторного события.

`detail.ids` — массив строковых ID выбранных доступных строк: `data-id`,
а при его отсутствии или пустом значении — `value` чекбокса. Для клиентского
списка учитываются все подходящие строки, включая ещё не показанные ленивым
показом; отключённые флажки исключаются. При снятии всего выбора это `[]`.
`detail.initial` — булев признак начального уведомления, позволяющий отличить
восстановленный выбор от последующих изменений.

### Дополнения core

`ui.settings_section(..., form_attrs={})` передаёт дополнительные атрибуты форме:
`form_attrs={'autocomplete': 'off'}` удобно для настроек index.
`ui.icon_button(icon, label, variant=None, compact=False, attrs={})` создаёт кнопку
с SVG и доступным именем. Например,
`ui.icon_button('trash', 'Удалить домен', variant='danger', compact=true,
attrs={'data-delete': '42'})`: визуальный размер 28px, область нажатия 44px через
псевдоэлемент, высота строки не увеличивается. По умолчанию размер 44px.
Для соседних compact-кнопок используйте контейнер `.list-row-actions` с gap 8px:
добавочный отступ второй кнопки 8px даёт 16px между видимыми кнопками,
поэтому их области нажатия 44px не пересекаются.
Шапка таблицы и `sort_control` имеют одинаковую яркую нижнюю границу внутри panel.
Drawer игнорирует Escape с `defaultPrevented`: внутренний редактор может вызвать
`event.preventDefault()` и оставить меню открытым.

### Flash с подробностями и отменой

`ui.flash_stack()` принимает строки и словари `text`, `details` (список строк),
`actions` (список действий). Каждое действие содержит `label`, `action` (URL),
`fields` (словарь скаляров или списков) и необязательный `variant='secondary'`
или `'danger'`. Значения списка становятся повторяющимися hidden-полями.
Действия — POST-формы с `venom_ui.csrf()` и стандартной кнопкой пакета.

```python
flash({'text': 'Домены отправлены в архив',
       'details': ['one.example', 'two.example'],
       'actions': [{'label': 'Отменить', 'action': url_for('undo_archive'),
                    'fields': {'domain_ids': [42, 43]}, 'variant': 'secondary'}]},
      'success')
```

`ui.banner(category, text, details=None, actions=None, closable=True, inline=False)`
использует тот же рендерер действий. `{% call ui.banner('info', 'Готово') %}…{% endcall %}`
добавляет произвольную разметку действий; её можно совмещать с `actions`.
Старые позиционные аргументы `details, closable, inline` поддерживаются.
Категории `warn`, `danger`, `message` соответствуют `warning`, `error`, `info`;
неизвестные категории остаются `info`. Строки и поля экранируются автоматически.
В наследнике `venom_ui/app.html` можно переопределить `{% block flash %}`.


### Подтверждение массового действия

`data-confirm="Удалить {n} {noun}?"` и
`data-confirm-forms="домен|домена|доменов"` подставляют число выбранных строк и
русское склонение (1 домен, 2 домена, 5/11 доменов, 21 домен).
`window.VenomUI.pluralRu(n, one, few, many)` экспортирует тот же помощник для сервиса.

```jinja
{% call list.bulk_bar('domains') %}
  {{ ui.btn('Удалить', variant='danger', attrs={
      'form': 'bulk-form', 'data-confirm': 'Удалить {n} {noun}?',
      'data-confirm-forms': 'домен|домена|доменов'}) }}
{% endcall %}
```

Поля подтверждения можно задать форме или кнопке (кнопка имеет приоритет).
Число берётся из `data-confirm-count`, если он указан; иначе из списка,
заданного `data-confirm-target="domains"` / `data-target="domains"`, родительской
bulk bar или списка. Для формы без явной связи учитываются её поля
`data-row-select`, включая внешние поля с `form="..."` и ещё не показанные строки.
Отключённые флажки не учитываются. Обычный текст `data-confirm` остаётся прежним.

`.table-scroll` теперь имеет `position: relative`, чтобы абсолютные
`.visually-hidden` подписи длинной таблицы оставались в её области прокрутки
и не увеличивали высоту страницы.

Статусные `.pill` сохраняют текст в одной строке (`white-space: nowrap`),
в том числе «не проверялся» в узких таблицах.

### Произвольное поле фильтра

`list.input(name, label, value='', type='text', attrs={}, label_visible=False)`
добавляет поле на общую ось поиска, чипов и dropdown. По умолчанию подпись
доступна скринридеру; `label_visible=True` показывает её как подпись dropdown.
`attrs` передаёт HTML-атрибуты, например `min`, `max`, `required` или `id`.

```jinja
{% call list.filter_bar('complaints', mode='server', action='/complaints') %}
  {{ list.search() }}
  {{ list.chips('status', 'Статус', statuses) }}
  {{ list.dropdown('brand', 'Бренд', brands) }}
  {{ list.input('date', 'Дата', value=request.args.get('date', ''), type='date',
      attrs={'min': '2025-01-01'}, label_visible=true) }}
{% endcall %}
```

В client поле фильтрует по `data-filter-<name>` с теми же правилами токенов,
участвует в URL, persistence, count_scope и сбросе. В server изменение (`change`)
автоматически отправляет GET-форму; обработчик сервиса фильтрует данные сам.
Дата в client — точное совпадение токена ISO, не диапазон. Примеры:
`/demo/list?example=input` и `/demo/list-server?example=input`.

Значения `data-filter-*` с пробелами теперь трактуются как несколько токенов:
`data-filter-tag="one two"` совпадает с фильтром `one` или `two`, но не `one two`.
Совместимость прежнего точного сравнения гарантирована только для одного токена.
`count_scope` принимает только список имён полей (не строку).
`filter_bar(..., reset_keep=['example'])` сохраняет нефильтрующие GET-параметры
при отправке и сбросе серверных фильтров. `reset_keep` принимает только список
имён полей (не строку). `card_list(..., reveal_on_filter=True)`
поддерживает раскрытие всех результатов по тем же правилам, что и таблица.
Декоративный разделитель `--border-bright` над `--bg-panel` сохраняет выбранный
контраст около 2.6:1; это не заявление о соответствии границ UI WCAG 1.4.11.

## Миграция на 0.1.5

Основание: [аудит ноября 2026](../design-audit-2026-11.md), PKG-01…PKG-27.
Новые параметры необязательны. Старые вызовы сохраняют HTML, кроме явно
перечисленных исправлений в CHANGELOG. `stacked=False` остаётся умолчанием;
`'auto'` — явный синоним `True`, а не автоматическое определение ширины таблицы.

Без изменений в сервисах обновляются: disabled-кнопки без заливки, края лент,
перенос мобильных заголовков сортировки, чипов и кнопок страницы, положение
пустого сообщения таблицы, горизонтальная полоса широких таблиц, sticky-шапка
узких таблиц без `fixed`, перенос первой ячейки карточки, скрытие `td[data-empty]`
в карточках, summary «Показать ещё»/«Таблица данных», отступы настроек и нижний
предел размера `code`/`kbd` 13px. Сортировка остаётся кликом со SVG-стрелками.

В сервисах удалите локальные переопределения `.list-chips` и `thead tr`, задайте
stack-флаги колонок и добавьте `settings_toc` при шести и более секциях.
Для узкой прокручиваемой строки сортировки передайте
`attrs={'class': 'data-table--stacked-scroll'}` в `data_table`.
И десктопная, и мобильная сортировка поддерживают клиентский и серверный режим.
У `th` сохраняется `aria-sort`, мобильные кнопки сообщают направление текстом.

### Новые параметры и макросы

| API | Назначение |
|---|---|
| `secret_field(..., reveal=False, clear_label='Очистить', placeholder_unset=None)` | Опциональная кнопка показа, подпись очистки, placeholder незаданного пароля. Старые вызовы не меняются. |
| `settings_toc(sections, label='Разделы настроек')` | Пары `(id, title)` или словари `{id, title}`, ссылки на `#settings-<id>`. |
| `empty_state(title, text=None, icon='inbox', sidebar=False, text_mobile=None, sidebar_label='Открыть меню')` | Мобильный текст и кнопка существующего sidebar. |
| `status_dot(tone, label)` | `ok / warning / danger / neutral`; обязательное доступное имя и title. |
| `settings_section(..., no_marker=True)` | Только `no_marker=True` убирает маркер; `None`, `False`, `0`, `''` сохраняют «Не настроено». |
| `external_link(href, label, class_='')` | Иконка новой вкладки, `target=_blank`, `rel="noopener noreferrer"`, доступное предупреждение. Допускаются HTTP(S) и относительные ссылки; остальные схемы заменяются на `#`. |
| `kv_list(items=(), label=None)`, `kv_item(term, value=None)` | Пары ключ/значение; Markup сохраняется, обычный текст экранируется. Вложенный `call` для сложных значений. |
| `data_table(..., stacked=False, attrs={})` | Колонки `stack='show'/'hide'/'secondary'`, `primary=False`. `attrs` добавляет класс и атрибуты таблицы. |
| `cell(column, value, empty='—')` | Подпись, `data-stack`, `data-table__primary`, `data-empty` для `None`, `''`, пустого маркера. |
| `secondary_cells(colspan)` | `call`-ячейка с `details` «Ещё», видимая в stacked-режиме. |
| `filter_bar(..., count='always')` | `always / auto / none`; `auto` скрывает счётчик, когда показаны все. По умолчанию «N из M»; `count_format='shown'` включает «показано N из M». |
| `chips(..., label_visible=False)` | Опциональная видимая подпись; при `False` прежний `aria-label`. |
| `input(name, label, value='', type='text', attrs={}, label_visible=False, nav=False)` | При `nav=True` GET-переход по change, без фильтрации списка. |
| `card_list(id, label=None, reveal_on_filter=False, grid=False)` | Опциональная адаптивная сетка. |
| `.btn-link--danger` | Текстовая кнопка удаления с подчёркиванием при наведении. |
| `VenomUI.overflowEdges(el)` | Подключение маски краёв к пользовательской прокручиваемой ленте; также `[data-overflow-edges]`. |

```jinja
{% import 'venom_ui/macros.html' as kv %}
{% call kv.kv_list(label='Сведения') %}
  {% call kv.item('Нагрузка') %}<progress value="42" max="100">42%</progress>{% endcall %}
{% endcall %}

{# В обычной таблице secondary остаётся обычной ячейкой. В карточке — под «Ещё». #}
{{ list.cell(columns[0], row.name) }}
{{ list.cell(columns[1], row.details) }}
{% call list.secondary_cells(2) %}
  {{ kv.kv_list([('Подробности', row.details)]) }}
{% endcall %}
```

### Правила оформления (стандарт владельца 25.09)

1. **Секреты.** Токен Telegram-бота и API-ключи видны: обычный `field`, без
   «Показать». Собственный ключ сервиса для копирования — `api_key_block`.
   Скрыт только SMTP-пароль: `secret_field(name, label, has_value=bool(stored),
   clearable=True)`. Значение не возвращается в HTML, пустое поле сохраняет
   текущее, `<name>__clear` удаляет его на сервере. `reveal` и `clear_label`
   доступны для будущего решения владельца; к токенам, ключам и паролям
   кабинетов их не применять до решения «Спорное» 13 аудита.
2. **Пустые списки.** `empty_row(hidden=True)` — строка «по фильтру ничего не
   найдено», управляемая `list.js`. Если исходных данных вообще нет, вместо
   пустой таблицы и фильтров — `empty_state` с действием через `call`.
   Это не основание убирать фильтры из существующих списков, в том числе коротких.
   `sidebar=True` предлагает открыть левую колонку на телефоне.
3. **Stack-флаги.** На ≤699px `show` виден, `hide` скрыт, непустые `secondary`
   автоматически собираются JS в «Ещё» с доступным именем «Ещё: <текст primary>».
   Узлы переносятся с сохранением обработчиков и состояния полей; при расширении
   экрана возвращаются в исходные ячейки. Повторный `VenomList.init()` безопасен.
   Без JS вторичные данные видны. Готовый `secondary_cells` сервиса сохраняется
   (вложенные значения через `kv_list`, не вложенные `td`).
   Одна колонка `primary=True` — заголовок карточки без подписи, 14px/500.
   Сервис использует `cell` или выставляет те же атрибуты вручную. Пустые ячейки
   помечает `data-empty`. Вне карточного режима эти флаги не скрывают данные.
   Список >30 строк без действий — `compact=True`; >8 колонок — `fixed=True`
   либо общая горизонтальная полоса. `fixed` ограничивает высоту 70vh.
4. **Заголовки и вход.** `<title>`: «Объект — Раздел — Сервис», h1 — объект,
   раздел — lead/subnav. Меню: «Обзор», «Бренды», …, «Настройки» последним.
   Не дублируйте подписи логина/пароля placeholder-ами: auth.html предоставляет
   только оболочку, поля задаёт сервис; в демо дублирования нет.
5. **Настройки.** Hint — одна фраза, инструкция — `details` «Как настроить» под
   полями. Якоря `#settings-<id>`; ≥6 секций — `settings_toc`; без состояния —
   `no_marker=True`. Липкий верх TOC задаёт `--settings-toc-top`. Ширина страницы
   полная, без новых рамок и узких колонок.
6. **Ленты.** topbar прокручивается с маской и тонкой полосой, активная вкладка
   видна при загрузке. subnav с 641px и чипы с 700px — ленты с маской; ниже —
   перенос. Шапка таблицы без горизонтального переполнения липнет к странице;
   у `fixed` — к своей области. При горизонтальном переполнении браузер создаёт
   внутренний scroll-контейнер: доступ к прокрутке обеспечивает плавающая нижняя
   полоса; для одновременного закрепления заголовков широкой таблицы используйте `fixed`.

Тема остаётся тёмной; светлая палитра требует отдельного решения. Сохраняются
локальные Roboto, шкала 13/14/16/18/24, веса 400/500, логотип 5rem, sidebar 320px,
вторая строка меню на ≤640px, единый banner и прежние фильтры.

В заголовках колонок необязательный `column.short` задаёт видимый короткий текст
(например, `label="Количество доменов", short="Домены"`). Полный `label`
остаётся в `title` и доступном имени заголовка и элемента сортировки; это работает
для `sort_th`, обычных заголовков и мобильной сортировки. Без `short` HTML прежний.


## Миграция на 0.1.7: если у сервиса своя сборка «Ещё» — удалить её или поставить data-secondary=manual

Удалите собственный JS-сборщик и CSS-индикатор `summary::after`, чтобы использовать
автосборку пакета. Классы и `title` исходной ячейки копируются на
`.data-table__secondary-item`; специфичные стили старой обёртки сервиса
(например `.domain-secondary-item`) перенесите на этот класс.
Либо оставьте сборщик сервиса и отключите автосборку таблицы:
`list.data_table(..., attrs={'data-secondary': 'manual'})`
(HTML: `<table data-secondary="manual" ...>`).

Для сервисов на 0.1.6 с прежним defer-сборщиком, включая site, изменения не
обязательны: автозапуск пакета ждёт DOMContentLoaded. Строки с чужими
`details.data-table__secondary` или `.data-table__secondary-cell` пропускаются
при init, refresh, resize и последующих изменениях DOM. Атрибут manual также
можно установить позже: пакет вернёт свои узлы в исходные ячейки.
Частично добавленные secondary-ячейки подхватываются автоматически;
событие `venomlist:refresh` по-прежнему обновляет весь список.
Полное доступное имя мобильной сортировки включает текущее направление;
при коротком названии оно формируется скрытым текстом без aria-label.

## Ссылки на сервисы

Начиная с 0.1.11 шапка автоматически показывает ссылки на все сервисы справа
от логотипа: полосу на экранах от 1440px и меню «Сервисы» на меньших.
Текущий сервис выделен и не является ссылкой; регистр и пробелы имени не важны.
Переходы открываются в той же вкладке. На странице входа блока нет.

Единый список меняется только в `SERVICES` в `src/venomshadows_ui/__init__.py`.
Сервисам достаточно поднять пин пакета до `v0.1.11`, менять шаблоны не нужно.
Для отключения передайте `service_links=False` в `VenomUI(app, ...)`
или `VenomUI.init_app(app, ...)`.

## Кнопка «Наверх»

С 0.4.0 каркас `venom_ui/app.html` сам добавляет в правый нижний угол кнопку
«Наверх» (`<button>`, `aria-label` и подсказка «Наверх», иконка `chevron-up`).
Сервисам достаточно поднять пин пакета до `v0.4.0`, менять шаблоны не нужно.
На страницах входа (`auth.html`) и в собственном каркасе на `base.html` кнопки нет;
там её можно вывести вызовом `{{ ui.scroll_top() }}` в конце `body`.

- Кнопка появляется, когда страницу прокрутили примерно на высоту экрана,
  в самом верху скрыта. Без JavaScript остаётся скрытой (`hidden`).
- Клик прокручивает плавно, при `prefers-reduced-motion: reduce` — мгновенно.
  С клавиатуры фокус переходит на `#main`.
- 44px с отступом 1rem; до 640px — 40px (зона нажатия 44px) с отступом .75rem.
  Учитывается `env(safe-area-inset-*)` (действует при `viewport-fit=cover`). Под кнопкой `.page` оставляет запас снизу.
- Закреплённые у нижнего края `.bulk-bar`, `.table-scroll__hbar` и элементы
  с `data-scroll-top-avoid` поднимают кнопку над собой, если закрывают её место;
  слишком высокая панель (больше половины окна) прячет кнопку. Пока внутри такой
  панели открыто меню (`details[open]`), кнопка скрыта. Появление, скрытие и смена
  высоты панели учитываются без прокрутки.
- Если страница прокручивается не окном, а своим блоком, пометьте блок
  `data-scroll-top-root`.
- Отключить на странице: `{% set scroll_top = false %}` на верхнем уровне шаблона (вне блоков).
- При открытой шторке меню кнопка получает `inert`; при печати скрыта.

## Единый вход

Начиная с 0.2.0 пакет предоставляет `venomshadows_ui.sso.SSOClient` и общий
формат подписанных сообщений `venomshadows_ui.sso_tokens`. Зависимость: cryptography>=41.
Auth выдаёт одноразовый билет Ed25519 на 60 секунд, сервис проверяет подпись,
аудиторию и state и создаёт свою сессию. Общей cookie домена нет.
Уведомление о выходе действует 300 секунд, отзыв SID хранится 13 часов.

Переменные окружения: `VENOM_SSO_PUBLIC_KEY` — base64url 32 сырых байт открытого
ключа без padding; `VENOM_SSO_DB` — путь SQLite (по умолчанию
`app.instance_path/venom_sso.db`). Без ключа SSO выключен и маршруты не создаются.
Некорректный заданный ключ вызывает ошибку запуска. Вместо окружения можно
передать `public_key=` (строку либо Ed25519PublicKey).

После настройки Flask и VenomUI (проверка SSO сама вставляется первой в `before_request`):

```python
from flask import session
from venomshadows_ui.sso import SSOClient

sso = SSOClient(app, service="site",
    is_authenticated=lambda: bool(session.get("authenticated")),
    establish=lambda: session.update(authenticated=True),
    clear=lambda: session.clear(),
    login_endpoint="auth.login", home_endpoint="index")
```

`establish()` без аргументов выставляет все признаки полного входа сервиса
(включая прохождение второго пароля). После него клиент сам сохраняет
`sso_sid` и `sso_expires_at`: min(12 часов, exp_session). `clear()` удаляет признаки
входа. Клиент проверяет срок и отзыв перед каждым запросом. Сервис настраивает
SECRET_KEY и cookie Secure/HttpOnly/SameSite=Lax; срок cookie должен позволять
12-часовую сессию. При прямом входе нужно удалить старые `sso_sid` и
`sso_expires_at`, если форма допускает смену уже вошедшего пользователя.

В GET-обработчике входа перед отрисовкой своей формы:

```python
from flask import request

if request.args.get("direct") != "1":
    response = sso.login_redirect(request.args.get("next"))
    if response is not None:
        return response
# Далее существующая форма логина и двух паролей.
```

`login_redirect(next_path)` возвращает redirect либо None. Проверка `/healthz`
имеет общий дедлайн 1,5 с, включая DNS; оба результата кэшируются на 30 с в процессе. При None
форма, отрисованная в том же запросе, показывает баннер недоступности.
`/sso/start` при недоступности ведёт на запасной вход с `direct=1&sso_unavailable=1`.
Параметр `direct=1` обязателен для обхода автоматического перенаправления при
выборе запасного входа. Значение next ограничено безопасным локальным путём.

В глобальном ограничителе доступа разрешите `request.endpoint in sso.public_endpoints`:
GET `/sso/start`, GET `/sso/callback`, POST `/sso/logout` доступны без входа.
В своей CSRF-проверке пропускайте **только**
`request.endpoint in sso.csrf_exempt_endpoints`. Для Flask-WTF:
`sso.exempt_csrf(csrf)`. Машинный POST `/sso/logout` принимает JSON `{"token":"..."}`
и авторизуется подписью; остальные POST сохраняют обычную CSRF-защиту.
Обработчик выхода сервиса (POST-форма «Выйти», защищённая CSRF) вызывает
`sso.logout_response()`: сессия очищается, при доступном auth возвращается 303
на подтверждение общего выхода, в том числе после запасного входа.
При None сервис перенаправляет на свою форму с `direct=1`.
Прямые сессии без SID не отзываются центральным сервисом.

В `venom_ui/auth.html` кнопка и баннер подключаются автоматически; текущие формы
не меняются (проверены наследующие шаблоны site и top). Для своей страницы:
`{% import 'venom_ui/macros.html' as ui %}{{ ui.sso_login_button() }}`.
Блок `auth_sso` позволяет переопределить размещение кнопки.

Генерация ключей вне репозитория:
`python -m venomshadows_ui.sso_keygen <путь-к-private.pem>`.
Файл создаётся эксклюзивно с режимом 0600, существующий не перезаписывается;
stdout содержит только открытый ключ. На Windows режим POSIX не управляет ACL:
каталог ключа должен иметь закрытый ACL владельца; 0600 обеспечивается на POSIX.
Закрытый ключ нужен только auth. API формата:
`sign(private_key, payload)`, `verify(public_key, token, *, typ, aud, max_age, now=None)`,
`new_id()`, `load_private_key(path_or_base64url)`, `load_public_key(base64url)`,
`generate_keypair()` → `(pem_bytes, public_base64url)`.
Проверка требует точного набора полей из design.md, допускает ±30 секунд;
ошибки проверки дают `TokenError`. SQLite сохраняет использованные JTI до
`exp + 30`, чтобы допуск часов не открывал окно повторного использования.

### Подключение за 5 шагов

Пример по интеграции site: существующее Flask-приложение `app`, blueprint
`auth_bp` с именем `auth`, домашняя страница `pages.index`, форма `login.html`
и проверка паролей остаются в сервисе. Установите пакет с пином не ниже v0.3.0 (выше указан актуальный)
и задайте `VENOM_SSO_PUBLIC_KEY`. Без ключа остаётся прямой вход.

1. Установите клиент в фабрике приложения после настройки Flask и VenomUI:

   ```python
   from flask import session
   from venomshadows_ui.sso import SSOClient

   def establish_sso_session():
       session['stage'] = 'full'  # Используйте константу полного входа сервиса.
       session.permanent = True

   sso = SSOClient(
       app, service='site',
       is_authenticated=lambda: session.get('stage') == 'full',
       establish=establish_sso_session, clear=lambda: session.clear(),
       login_endpoint='auth.login', home_endpoint='pages.index',
       extra_public_endpoints=('auth.login_submit', 'pages.robots'),
       logout_endpoints=('auth.logout',),
   )
   ```

   `extra_public_endpoints` (по умолчанию пусто) дополняет протокольные endpoints; `login_endpoint`
   сервиса и `'static'` добавляются автоматически. Указывайте имена endpoints,
   а не URL. Если GET и POST входа имеют разные имена, добавьте POST отдельно.
   При необходимости добавьте endpoint статики blueprint, например `venom_ui.static`.
   Эти endpoints доступны после очистки устаревшей сессии.

   `logout_endpoints` — набор имён обработчиков кнопки «Выйти», не строка.
   При None клиент на каждом запросе берёт `logout_endpoint` из VenomUI;
   без VenomUI набор пустой. Явный пустой набор отключает перехват выхода.

   `machine_paths=('/api/', '/healthz')` — префиксы `request.path` для всех
   методов, включая POST. Устаревшая сессия очищается, затем запрос продолжается;
   API-ключ по-прежнему проверяет сервис. `/healthz/ready` также соответствует
   префиксу, `/apiary` — нет. Переданный набор заменяет стандартный;
   `machine_paths=()` отключает исключения по пути. Это не CSRF-исключения.
   Остальные страницы при устаревшей сессии получают 303 на вход для GET
   и браузерных POST (`Sec-Fetch-Mode: navigate`; без этого заголовка — Accept
   предпочитает text/html и нет X-Requested-With).
   Для POST next ведёт на главную. Остальные запросы получают 401 JSON;
   view не выполняется. Прямые сессии без `sso_sid` не затрагиваются.
   Подклассы версии 0.2.0 с расширением `public_endpoints` и вызовом
   `super()._check_session()` продолжают работать; для этой настройки наследование
   больше не требуется.

2. Добавьте SSO в существующий `login_required` и применяйте его к защищённым view:

   ```python
   from functools import wraps
   from flask import current_app, redirect, request, session, url_for

   def login_required(view):
       @wraps(view)
       def wrapped(*args, **kwargs):
           if session.get('stage') != 'full':
               sso = current_app.extensions['venom_sso']
               next_path = request.full_path if request.query_string else request.path
               response = sso.login_redirect(next_path)
               if response is not None:
                   return response
               return redirect(url_for('auth.login', direct=1,
                                       sso_unavailable=int(sso.unavailable)))
           return view(*args, **kwargs)
       return wrapped
   ```

3. В GET страницы входа предусмотрите запасной вход `/login?direct=1`:

   ```python
   from flask import current_app, redirect, render_template, request, session, url_for

   @auth_bp.get('/login')
   def login():
       if session.get('stage') == 'full':
           return redirect(url_for('pages.index'))
       if request.args.get('direct') != '1':
           response = current_app.extensions['venom_sso'].login_redirect(
               request.args.get('next'))
           if response is not None:
               return response
       return render_template('login.html', error=None)
   ```

   Существующий POST `auth.login_submit` проверяет пароли и CSRF как прежде.
   Шаблон на основе `venom_ui/auth.html` уже содержит SSO-кнопку и баннер
   недоступности. `direct=1` позволяет открыть форму без обращения к auth.

4. Замените обработчик выхода (POST с CSRF) на:

   ```python
   @auth_bp.post('/logout')
   def logout():
       sso = current_app.extensions['venom_sso']
       response = sso.logout_response()
       if response is not None:
           return response
       return redirect(url_for('auth.login', direct=1), 303)
   ```

5. Исключите подписанный back-channel logout из CSRF. Для Flask-WTF после
   создания клиента вызовите `sso.exempt_csrf(csrf)`, где `csrf` — ваш `CSRFProtect`.
   Для собственной проверки, как в site, добавьте в начало существующего guard:

   ```python
   sso = current_app.extensions.get('venom_sso')
   if sso and request.endpoint in sso.csrf_exempt_endpoints:
       return None
   # Далее существующая проверка CSRF сервиса.
   ```

   Исключение касается только `venom_sso.logout`; форма входа и обычный `/logout`
   сохраняют CSRF-защиту для вошедшего пользователя. Если полного входа уже нет
   (сессия отсутствует, истекла или отозвана), клиент перехватывает выход до CSRF:
   очищает остатки сессии и ведёт на подтверждение auth либо на локальный вход
   `?direct=1`, если auth недоступен. Если есть глобальный guard входа, разрешите в нём
   `sso.public_endpoints`; машинные маршруты должны проходить собственную
   проверку ключа независимо от браузерной сессии.

### Защита SSO и эксплуатация

- Пустой или пробельный публичный ключ выключает SSO. При этом первый обработчик
  запроса сбрасывает любую сессию с `sso_sid`; прямые сессии сохраняются.
- Проверка отзыва/срока работает до обработчиков сервиса, даже зарегистрированных
  раньше клиента. Не переставляйте другие обработчики перед ней вручную.
  При отказе GET получает 303 на вход с безопасным `next`, браузерный POST — 303
  с `next` на главную, остальные запросы — 401 JSON;
  view не выполняется. Публичные endpoints и `machine_paths` после очистки доступны.
- Перед `establish()` сессия полностью очищается; `next` сохраняется отдельно.
  Старый CSRF-токен и кэш Flask-WTF в `g` удаляются: генератор выдаст новый токен.
  Собственный CSRF-механизм должен создавать токен при его отсутствии в сессии.
- `auth_url` должен быть HTTPS origin без пути (даже `/`), query, fragment и
  credentials. Для тестов допускается HTTP через явный `allow_http=True`.
  Health не следует редиректам; любые исключения означают недоступность.
  Сеть выполняется вне lock, одна проба в полёте; остальные запросы используют
  действующий кэш или считают auth недоступным. Зависший DNS может оставить один
  daemon-поток до завершения системного вызова, но не блокирует новые запросы.
- `/sso/logout` ограничен 4 KiB (превышение: 413). Повтор валидного токена с
  погашенным JTI или отозванным SID возвращает 200 `{"ok":true}`. Истёкший за допуск
  часов токен требует новой подписи auth. Verify и consume используют одно время.
- Используйте отдельный `VENOM_SSO_DB` на каждый сервис. Новые файл БД и конечный
  каталог создаются с POSIX-правами 0600/0700; существующие права не меняются.
  Ошибка SQLite даёт callback/logout 503 для повтора. Ошибка проверки отзыва
  сбрасывает SSO-сессию. Прямые сессии не обращаются к БД.
- Callback, его ошибки и ответы на URL с `ticket` получают
  `Referrer-Policy: no-referrer` и `Cache-Control: no-store`. Исключите query callback
  из access-логов приложения и reverse proxy: заголовки не удаляют ticket из логов.
  SameSite=Strict может блокировать cookie cross-site callback и ломать state;
  используйте Lax.
- Keygen записывает временный файл 0600 в том же каталоге, делает fsync и атомарно
  публикует его без перезаписи существующего файла или symlink: Windows rename,
  POSIX link/unlink (обычный POSIX rename перезаписывает цель). При сбое временный
  файл удаляется. Загрузчик закрытого ключа предупреждает в лог о POSIX-правах шире
  0600. Передача `Path` явно отличает путь от 43-символьного сырого ключа.

## Адрес клиента и лимит попыток входа

С версии 0.3.0 модуль `venomshadows_ui.login_guard` предоставляет общий лимит
для прямого и двухшагового входа. Подключайте его в фабрике приложения:

```python
from venomshadows_ui.login_guard import trust_proxy, client_ip, LoginLimiter

trust_proxy(app)
limiter = LoginLimiter(app)
```

`trust_proxy(app, hops=None)` доверяет только X-Forwarded-For и X-Forwarded-Proto
от заданного числа прокси: аргумент `hops`, иначе `VENOM_PROXY_HOPS`, иначе 1.
Допустимы целые 0..3; 0 означает прямой доступ без ProxyFix. Вызывайте один раз,
до LoginLimiter; собственный ProxyFix сервиса нужно удалить. Прокси должен
добавлять настоящий адрес клиента справа, а приложение быть доступным через
указанное число доверенных прокси. Host, port и prefix из заголовков не принимаются.

`client_ip()` читает только `request.remote_addr` после ProxyFix. Чистая функция
`address_key(address)` оставляет IPv4, переводит IPv4-mapped IPv6 в IPv4,
объединяет остальные IPv6 в сеть /64, возвращает `unknown` для пустого или
некорректного адреса. Заголовки напрямую для определения адреса не читайте.

`LoginLimiter(app, path=None, *, per_address=5, total=50, window=300, block=300)`
разрешает по умолчанию 5 попыток с адреса и 50 всего за 300 секунд. После
неудачи при заполненном общем лимите блокирует вход на 300 секунд.
SQLite-файл выбирается по `path`, затем `VENOM_LOGIN_DB`, затем
`app.instance_path/venom_login.db`. Новые файл и конечный каталог создаются
с правами 0600/0700 на POSIX, используется WAL. Счётчики общие для воркеров
и сохраняются после перезапуска; таблицы имеют префикс `venom_login_`.
Экземпляр доступен как `app.extensions['venom_login_limiter']`.

В каждом POST обоих шагов после CSRF-проверки, до проверки пароля:

```python
marker = limiter.reserve()
if marker is None:
    return render_template('login.html', error=limiter.message), 429
success = check_current_step()  # Проверка логина/пароля текущего шага сервиса.
limiter.finish(marker, success=success)
# Далее переход на следующий шаг/главную или вывод ошибки пароля.
```

Оба шага используют один limiter. Незавершённый запрос тоже занимает место.
Успех удаляет только свою попытку: ошибки других запросов и второго шага
сохраняются. При ошибке SQLite `reserve()` пишет в лог и возвращает None,
поэтому сервис отвечает 429. Ошибка БД в `finish()` пишется в лог и не ломает
ответ; попытка остаётся занятой до конца окна.

Важно:
- ProxyFix, добавленный сервисом уже после `trust_proxy`, пакет не обнаружит, и адрес
  станет браться на прокси левее (подделываемо). Не оборачивайте `app.wsgi_app` в ProxyFix вообще.
- `VENOM_LOGIN_DB` задаётся в `.env` каждого сервиса своим путём; общий файл на
  несколько сервисов сделал бы общим и счётчик «50 всего».
- Срабатывание общего блока пишется в лог (`Login blocked for everyone`).
