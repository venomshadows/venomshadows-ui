"""Service navigation contracts and offline Chrome layout checks."""
from dataclasses import FrozenInstanceError, replace

import pytest
from flask import Flask
from venomshadows_ui import SERVICES, NavItem, VenomUI
from test_core_rendering import tree


@pytest.mark.parametrize('service,current', [('site', 'site'), (' RKN ', 'rkn'), ('unknown', None)])
def test_service_rendering(app, service, current):
    context = replace(app.extensions['venom_ui'], service=service)
    app.jinja_env.globals['venom_ui'] = context
    assert isinstance(context.service_links, tuple)
    with app.test_request_context('/'):
        html = app.jinja_env.from_string('{% import "venom_ui/macros.html" as ui %}{{ ui.topbar() }}').render()
    dom = tree(html)
    for cls in ('service-links', 'service-menu__panel'):
        nav = dom.find('nav', **{'class': cls})[0]
        items = nav.children
        assert [item.text for item in items] == ['dep', 'drop', 'site', 'brand', 'top', 'index', 'rkn', 'complaints']
        for item, service_link in zip(items, SERVICES):
            if service_link.key == current:
                assert item.tag == 'span' and item.attrs['aria-current'] == 'page'
            else:
                assert item.tag == 'a'
                assert item.attrs['href'] == f'https://{service_link.key}.venomshadows.ru/'
                assert 'target' not in item.attrs
        assert len(nav.find('a')) == (7 if current else 8)


def test_service_registry_immutable():
    assert isinstance(SERVICES, tuple)
    with pytest.raises(FrozenInstanceError):
        SERVICES[0].label = 'changed'


def test_disabled_and_login(app, client):
    isolated = Flask(__name__)
    context = VenomUI().init_app(isolated, service='site', nav=[NavItem('a', 'index', 'A')],
        home_endpoint='index', logout_endpoint='logout', logo='logo.webp', service_links=False)
    assert not context.service_links_enabled
    app.jinja_env.globals['venom_ui'] = context
    assert 'topbar__services' not in client.get('/demo/components').text
    app.jinja_env.globals['venom_ui'] = app.extensions['venom_ui']
    assert 'topbar__services' not in client.get('/demo/login').text


@pytest.mark.parametrize('width', [1600, 1440, 1439, 1280, 1024, 860, 641, 640, 480, 400, 360])
@pytest.mark.parametrize('demo', ['components', 'sidebar'])
def test_service_browser(page, live_url, width, screenshot, app, demo):
    names = ['Домены', 'Дропы', 'Бренды', 'Серверы', 'Настройки', 'Журнал']
    nav = tuple(NavItem(f'k{i}', 'index', name) for i, name in enumerate(names))
    app.jinja_env.globals['venom_ui'] = replace(app.extensions['venom_ui'], nav=nav, service='site')
    path = f'/demo/{demo}'
    html = app.test_client().get(path).text
    page.route('**' + path, lambda route: route.fulfill(body=html, content_type='text/html'))
    page.set_viewport_size({'width': width, 'height': 900})
    page.goto(live_url + path)
    page.evaluate('document.fonts.ready')
    assert_header_geometry(page, width)
    bar = page.locator('.service-links')
    menu = page.locator('[data-service-menu]')
    assert bar.is_visible() == (width >= 1440)
    assert menu.is_visible() == (width < 1440)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    if width <= 480:
        assert_mobile_header(page)
    if demo == 'components' and width in (1600, 1280, 400, 360):
        screenshot(page, f'services-{width}')
    if width >= 1440:
        box = bar.bounding_box()
        nav = page.locator('.topbar__nav').bounding_box()
        assert box['x'] + box['width'] <= nav['x']
    else:
        toggle = menu.locator('summary')
        toggle.click()
        panel = menu.locator('nav')
        assert panel.locator('.service-link').count() == 8
        box = panel.bounding_box()
        assert box['x'] >= 0 and box['x'] + box['width'] <= width
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        if width == 400 and demo == 'components':
            screenshot(page, 'services-400-open')
        page.keyboard.press('Escape')
        assert menu.get_attribute('open') is None
        assert toggle.evaluate('el => el === document.activeElement')
        toggle.click()
        page.mouse.click(5, 850)
        assert menu.get_attribute('open') is None
        if width <= 640:
            brand = page.locator('.topbar__brand').bounding_box()
            logout = page.locator('.topbar__logout').bounding_box()
            button = toggle.bounding_box()
            assert brand['y'] < button['y'] + button['height'] and button['y'] < brand['y'] + brand['height']
            if width > 480:
                assert logout['y'] < button['y'] + button['height']
        toggle.click()
    # Fulfill locally: verify actual same-tab navigation without contacting a service.
    page.route('https://dep.venomshadows.ru/', lambda route: route.fulfill(body='<h1>dep</h1>'))
    link = (bar if width >= 1440 else menu).get_by_role('link', name='dep', exact=True)
    link.click()
    page.wait_for_url('https://dep.venomshadows.ru/')
    assert len(page.context.pages) == 1


@pytest.mark.parametrize('service', ['site', 'RKN', 'complaints'])
@pytest.mark.parametrize('width', [360, 400, 480])
def test_current_mobile_with_sidebar(page, live_url, app, service, width):
    app.jinja_env.globals['venom_ui'] = replace(app.extensions['venom_ui'], service=service)
    html = app.test_client().get('/demo/sidebar').text
    page.route('**/demo/sidebar', lambda route: route.fulfill(body=html, content_type='text/html'))
    page.set_viewport_size({'width': width, 'height': 900})
    page.goto(live_url + '/demo/sidebar')
    toggle = page.locator('.service-menu__toggle')
    toggle.click()
    panel = page.locator('.service-menu__panel').bounding_box()
    assert panel['x'] >= 0 and panel['x'] + panel['width'] <= width
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    brand = page.locator('.topbar__brand').bounding_box()
    button = toggle.bounding_box()
    logout = page.locator('.topbar__logout').bounding_box()
    assert button['y'] < brand['y'] + brand['height']
    assert_mobile_header(page)


def assert_mobile_header(page):
    from playwright.sync_api import expect
    expect(page.locator('.service-menu__toggle')).to_have_accessible_name('Сервисы, текущий: ' + page.locator('.service-menu__panel [aria-current]').text_content().strip())
    logo = page.locator('.brand-logo--topbar')
    assert logo.bounding_box()['height'] == pytest.approx(56)
    assert logo.evaluate("el => getComputedStyle(el).height") == '56px'
    selectors = ['.topbar__brand', '.service-menu__toggle', '.topbar__logout', '.topbar__nav', '.burger']
    boxes = [page.locator(s).bounding_box() for s in selectors if page.locator(s).is_visible()]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert (a['x'] + a['width'] <= b['x'] + .1 or b['x'] + b['width'] <= a['x'] + .1
                    or a['y'] + a['height'] <= b['y'] + .1 or b['y'] + b['height'] <= a['y'] + .1)


def assert_header_geometry(page, width):
    # Clip each real tab rectangle to its scroll viewport; offscreen tabs are not painted.
    boxes = page.evaluate("""() => {
        const rect = el => { const r = el.getBoundingClientRect();
            return {left:r.left, right:r.right, top:r.top, bottom:r.bottom}; };
        const visible = el => el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
        const nav = document.querySelector('.topbar__nav');
        const clip = rect(nav);
        return [...document.querySelectorAll('.topbar__brand, .burger, .service-menu__toggle, .service-links .service-link, .topbar__nav a, .topbar__logout')]
            .filter(visible).map(el => {
                const r = rect(el);
                if (nav.contains(el)) {
                    r.left = Math.max(r.left, clip.left); r.right = Math.min(r.right, clip.right);
                    r.top = Math.max(r.top, clip.top); r.bottom = Math.min(r.bottom, clip.bottom);
                }
                return {...r, name: el.className + ':' + el.textContent.trim()};
            }).filter(r => r.right > r.left && r.bottom > r.top);
    }""")
    for i, a in enumerate(boxes):
        assert a['left'] >= -.1 and a['right'] <= width + .1, a
        for b in boxes[i + 1:]:
            assert (a['right'] <= b['left'] + .1 or b['right'] <= a['left'] + .1
                    or a['bottom'] <= b['top'] + .1 or b['bottom'] <= a['top'] + .1), (a, b)
    assert page.locator('.topbar__nav a').count() == 6
    if width >= 1440:
        for selector in ('.service-links', '.topbar__nav'):
            assert page.locator(selector).evaluate('el => el.scrollWidth <= el.clientWidth'), selector
        assert page.locator('.service-links').evaluate("el => getComputedStyle(el).overflowX === 'visible'")
