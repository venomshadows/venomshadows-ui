"""v0.4.0: кнопка «Наверх» в каркасе приложения."""
import pytest

try:  # CI ставит только pytest: браузерные тесты там пропускаются
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
except ImportError:
    PlaywrightTimeout = TimeoutError

from test_core_rendering import tree

PAD = '<div data-test-pad style="height:4000px"></div>'


def test_scroll_top_rendered_in_app(client):
    html = client.get('/demo/components').text
    button = tree(html).find('button', **{'class': 'scroll-top'})
    assert len(button) == 1
    attrs = button[0].attrs
    assert attrs['type'] == 'button'
    assert attrs['aria-label'] == 'Наверх' and attrs['title'] == 'Наверх'
    assert 'hidden' in attrs and 'data-scroll-top' in attrs and 'data-sidebar-behind' in attrs


def test_scroll_top_absent_on_login(client):
    assert 'data-scroll-top' not in client.get('/demo/login').text


def test_scroll_top_opt_out(render):
    source = ('{% extends "venom_ui/app.html" %}{% set scroll_top = false %}'
              '{% block content %}x{% endblock %}')
    assert 'data-scroll-top' not in render(source)
    assert 'data-scroll-top' in render(source.replace('{% set scroll_top = false %}', ''))


def test_scroll_top_macro_label(render):
    html = render('{% import "venom_ui/macros.html" as ui %}{{ ui.scroll_top("К началу") }}')
    assert 'aria-label="К началу"' in html


def _open(page, live_url, width, path='/demo/components', height=800):
    page.set_viewport_size({'width': width, 'height': height})
    page.goto(live_url + path)
    page.evaluate('document.fonts.ready')


def _pad(page, selector='.page'):
    page.evaluate(f'document.querySelector({selector!r}).insertAdjacentHTML("beforeend", {PAD!r})')


VISIBLE = """() => {
    const b = document.querySelector('[data-scroll-top]');
    const s = getComputedStyle(b);
    return b.classList.contains('is-visible') && s.visibility === 'visible' && s.opacity === '1';
}"""


def _visible(page, expected=True):
    """Ждёт ожидаемого состояния; False — если его нет через 2 с."""
    try:
        page.wait_for_function(VISIBLE if expected else f'() => !({VISIBLE})()', timeout=2000)
    except PlaywrightTimeout:
        return not expected
    return expected


def _hidden(page):
    page.wait_for_timeout(300)  # дать обработчику прокрутки отработать
    return not _visible(page, False)


@pytest.mark.parametrize('width', [1600, 1280, 400])
def test_scroll_top_browser(page, live_url, width, screenshot):
    _open(page, live_url, width)
    _pad(page)
    button = page.locator('[data-scroll-top]')
    assert _hidden(page)
    page.evaluate('scrollTo(0, innerHeight * 0.5)')
    assert _hidden(page)
    page.evaluate('scrollTo(0, innerHeight * 2)')
    assert _visible(page)
    box = button.bounding_box()
    size = 40 if width <= 640 else 44
    assert round(box['width']) == size and round(box['height']) == size
    gap = 12 if width <= 640 else 16
    assert abs(box['x'] + box['width'] - (page.evaluate('document.body.getBoundingClientRect().width') - gap)) <= 1
    assert abs(box['y'] + box['height'] - (800 - gap)) <= 1
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    if width in (1600, 400):
        screenshot(page, f'scroll-top-{width}')
    button.click()
    page.wait_for_function('scrollY === 0')
    assert _hidden(page)


def test_scroll_top_keyboard_focus(page, live_url):
    _open(page, live_url, 1280)
    _pad(page)
    page.evaluate('scrollTo(0, innerHeight * 2)')
    assert _visible(page)
    page.locator('[data-scroll-top]').focus()
    assert page.evaluate("document.querySelector('[data-scroll-top]').matches(':focus-visible')")
    page.keyboard.press('Enter')
    page.wait_for_function('scrollY === 0')
    assert page.evaluate("document.activeElement.id") == 'main'


def test_scroll_top_smooth_without_reduced_motion(browser, live_url):
    context = browser.new_context(reduced_motion='no-preference')
    page = context.new_page()
    try:
        _open(page, live_url, 1280)
        _pad(page)
        page.evaluate('scrollTo(0, 3000)')
        page.wait_for_timeout(300)
        page.evaluate('''() => {
            window.__positions = [];
            addEventListener('scroll', () => __positions.push(scrollY), { passive: true });
            document.querySelector('[data-scroll-top]').click();
        }''')
        page.wait_for_function('scrollY === 0', timeout=5000)
        # плавно: были промежуточные положения, а не один прыжок в 0
        assert page.evaluate('__positions.some(y => y > 0 && y < 3000)')
    finally:
        context.close()


def test_scroll_top_lifts_over_bottom_panel(page, live_url):
    _open(page, live_url, 1280)
    _pad(page)
    page.evaluate('''document.body.insertAdjacentHTML('beforeend',
        '<div data-scroll-top-avoid style="position:fixed;left:0;right:0;bottom:0;height:72px"></div>')''')
    page.evaluate('scrollTo(0, innerHeight * 2)')
    assert _visible(page)
    box = page.locator('[data-scroll-top]').bounding_box()
    assert box['y'] + box['height'] <= 800 - 72


def test_scroll_top_inner_root(page, live_url):
    _open(page, live_url, 1280)
    page.evaluate(f'''() => {{
        const main = document.getElementById('main');
        main.setAttribute('data-scroll-top-root', '');
        main.style.cssText = 'height:600px;overflow:auto';
        main.insertAdjacentHTML('beforeend', {PAD!r});
    }}''')
    main = page.locator('#main')
    assert _hidden(page)
    main.evaluate('el => el.scrollTo(0, 1500)')
    assert _visible(page)
    page.locator('[data-scroll-top]').click()
    page.wait_for_function("document.getElementById('main').scrollTop === 0")
    assert _hidden(page)


def test_scroll_top_inert_behind_drawer(page, live_url):
    _open(page, live_url, 400, '/demo/sidebar')
    page.locator('[data-sidebar-toggle]').click()
    assert page.evaluate("document.querySelector('[data-scroll-top]').inert")


@pytest.mark.parametrize('width', [1280, 400])
def test_scroll_top_above_bulk_bar(page, live_url, width, screenshot):
    _open(page, live_url, width, '/demo/list')
    page.locator('[data-row-select]').first.check()
    bar = page.locator('[data-bulk-bar]')
    assert bar.is_visible()
    page.evaluate('''() => document.querySelector('[data-bulk-bar]').insertAdjacentHTML('beforebegin',
        '<div data-test-pad style="height:4000px"></div>')''')
    page.evaluate('scrollTo(0, innerHeight * 2)')
    assert _visible(page)
    button = page.locator('[data-scroll-top]').bounding_box()
    panel = bar.bounding_box()
    assert panel['y'] + panel['height'] >= 799  # панель прилипла к низу окна
    assert button['y'] + button['height'] <= panel['y']
    screenshot(page, f'scroll-top-bulk-{width}')


def _toggle_row(page):
    """Клик скриптом: check() прокрутил бы страницу к флажку."""
    page.locator('[data-row-select]').first.evaluate('el => el.click()')


def _bulk_page(page, live_url, width):
    _open(page, live_url, width, '/demo/list')
    page.evaluate('''() => document.querySelector('[data-bulk-bar]').insertAdjacentHTML('beforebegin',
        '<div data-test-pad style="height:4000px"></div>')''')
    page.evaluate('scrollTo(0, innerHeight * 2)')
    assert _visible(page)


def _overlap(a, b):
    return (a['x'] < b['x'] + b['width'] and b['x'] < a['x'] + a['width']
            and a['y'] < b['y'] + b['height'] and b['y'] < a['y'] + a['height'])


@pytest.mark.parametrize('width', [1280, 400])
def test_scroll_top_relifts_without_scroll(page, live_url, width):
    _bulk_page(page, live_url, width)
    button = page.locator('[data-scroll-top]')
    base = button.bounding_box()
    _toggle_row(page)
    page.wait_for_function("""() => {
        const b = document.querySelector('[data-scroll-top]').getBoundingClientRect();
        return b.bottom <= document.querySelector('[data-bulk-bar]').getBoundingClientRect().top;
    }""", timeout=2000)
    _toggle_row(page)
    page.wait_for_function(f"document.querySelector('[data-scroll-top]').getBoundingClientRect().y === {base['y']}", timeout=2000)


@pytest.mark.parametrize('width', [1280, 400])
def test_scroll_top_hidden_while_bulk_menu_open(page, live_url, width):
    _bulk_page(page, live_url, width)
    _toggle_row(page)
    assert _visible(page)
    menu = page.locator('[data-bulk-bar] details').first
    menu.locator('summary').click()
    assert menu.get_attribute('open') is not None
    assert _hidden(page)
    page.keyboard.press('Escape')
    assert _visible(page)


@pytest.mark.parametrize('width', [1280, 400])
def test_scroll_top_no_lift_at_page_end(page, live_url, width):
    _bulk_page(page, live_url, width)
    _toggle_row(page)
    page.evaluate('scrollTo(0, document.documentElement.scrollHeight)')
    assert _visible(page)
    page.wait_for_timeout(300)
    button = page.locator('[data-scroll-top]').bounding_box()
    bar = page.locator('[data-bulk-bar]').bounding_box()
    assert not _overlap(button, bar)
    gap = 12 if width <= 640 else 16
    assert abs(button['y'] + button['height'] - (800 - gap)) <= 1  # на своём месте, без подъёма


def test_scroll_top_tall_panel_hides(page, live_url):
    _open(page, live_url, 1280)
    _pad(page)
    page.evaluate('''document.body.insertAdjacentHTML('beforeend',
        '<div data-scroll-top-avoid style="position:fixed;left:0;right:0;bottom:0;height:500px"></div>')''')
    page.evaluate('scrollTo(0, innerHeight * 2)')
    assert _hidden(page)


def test_scroll_top_mouse_click_releases_focus(page, live_url):
    _open(page, live_url, 1280)
    _pad(page)
    page.evaluate('scrollTo(0, innerHeight * 2)')
    assert _visible(page)
    page.locator('[data-scroll-top]').click()
    page.wait_for_function('scrollY === 0')
    assert page.evaluate("document.activeElement === document.body")


def test_scroll_top_instant_with_reduced_motion(page, live_url):
    _open(page, live_url, 1280)
    _pad(page)
    page.evaluate('scrollTo(0, 3000)')
    assert _visible(page)
    assert page.evaluate("() => { document.querySelector('[data-scroll-top]').click(); return scrollY; }") == 0


def test_scroll_top_drawer_inert_released(page, live_url):
    _open(page, live_url, 400, '/demo/sidebar')
    page.locator('[data-sidebar-toggle]').click()
    page.keyboard.press('Escape')
    assert not page.evaluate("document.querySelector('[data-scroll-top]').inert")


@pytest.mark.parametrize('width', [1280])
def test_scroll_top_back_when_panel_hidden_with_open_menu(page, live_url, width):
    _bulk_page(page, live_url, width)
    _toggle_row(page)
    page.locator('[data-bulk-bar] details').first.evaluate('el => el.open = true')
    assert _hidden(page)
    page.locator('[data-bulk-bar]').evaluate('el => el.hidden = true')  # без клика снаружи
    assert _visible(page)
