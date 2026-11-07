"""Real Chromium mobile geometry checks, not physical-iPhone keyboard evidence.

Source: user asks for iPhone-first pages with no horizontal scrolling and inputs
inside the visible screen above the keyboard. Only isolated lab data is used.
Keyboard cases override the existing VisualViewport geometry and dispatch its
events, retaining the browser's actual layout viewport and event listeners.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading

import pytest

from ledger.browser import runtime_dir, runtime_ready
from experiments.browser_lab.check_ui import UI
from experiments.browser_lab.runner import lab_browser, json_result
from experiments.browser_lab.server import create_server
from test_browser_lab_directory_ui import login_chat, select_email, visit


pytestmark = pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')
SIZES = [(320, 568), (375, 667), (390, 844), (430, 932), (844, 390), (956, 440)]
LONG_EMAIL = 'avery.' + 'verylongidentitysegment' * 7 + '@synthetic-directory.test'


@contextmanager
def workspace(tmp_path, kind='directory_greetings'):
    server = create_server(port=0, data_dir=tmp_path / 'data')
    spec = {'kind': kind, 'seed': 1103}
    if kind == 'directory_greetings':
        spec['difficulty'] = 'small'
    server.store.new_round(spec)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    try:
        with lab_browser(tmp_path / 'browser', headless=True) as browser:
            yield server, UI(browser, origin), origin
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        server.store.close()


def read(ui, function):
    return json_result(ui.browser.call('browser_evaluate', {'function': function}))


GEOMETRY = r"""() => {
  const visible = el => el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
  const bounds = el => { const r = el.getBoundingClientRect(); return {
    tag:el.tagName, cls:typeof el.className==='string'?el.className:'', label:el.getAttribute('aria-label')||el.textContent.slice(0,60),
    left:r.left, right:r.right, top:r.top, bottom:r.bottom, width:r.width, height:r.height,
    font:parseFloat(getComputedStyle(el).fontSize)}; };
  const actual = [...document.querySelectorAll('body *')].filter(visible)
    .filter(el => !el.matches('svg,svg *,option,script,style,.sr-only'));
  return { width:innerWidth, height:innerHeight, root:document.documentElement.scrollWidth,
    body:document.body.scrollWidth,
    panels:actual.filter(el=>el.matches('.panel,.table-scroll,table,.thread-panel,.thread-list,.conversation,.message-list,.message-composer,.form-grid,.operator-main,.greetings-main,textarea'))
      .filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>({...bounds(el),scrollWidth:el.scrollWidth,clientWidth:el.clientWidth})),
    offscreen:actual.filter(el=>{const r=el.getBoundingClientRect();return r.width>0&&(r.left<-.75||r.right>innerWidth+.75);}).map(bounds).slice(0,20),
    inputs:actual.filter(el=>el.matches('input:not([type=checkbox]):not([type=radio]):not([type=hidden]),select,textarea')).map(bounds),
    buttons:actual.filter(el=>el.matches('button,[role=button],nav a,.button')).map(bounds)
  };
}"""


def fits(ui, *, mobile=True):
    geometry = read(ui, GEOMETRY)
    assert geometry['root'] <= geometry['width'] + 1, geometry
    assert geometry['body'] <= geometry['width'] + 1, geometry
    assert not geometry['panels'], geometry
    assert not geometry['offscreen'], geometry
    for field in geometry['inputs']:
        assert field['left'] >= -.75 and field['right'] <= geometry['width'] + .75, field
        if mobile:
            assert field['font'] >= 16, field
    if mobile:
        for button in geometry['buttons']:
            assert button['height'] >= 43.5 and button['width'] >= 43.5, button
    return geometry


def resize(ui, width, height):
    result = ui.browser.call('browser_resize', {'width': width, 'height': height})
    assert not result['text'].startswith('TOOL ERROR'), result


@pytest.mark.parametrize('width,height', SIZES)
def test_mobile_operator_login_directory_and_long_chat_have_no_horizontal_scroll(tmp_path, width, height):
    with workspace(tmp_path) as (_, ui, origin):
        resize(ui, width, height)
        visit(ui, origin + '/')
        ui.wait(lambda o:'Start directory greeting round' in o['text'], 'operator directory controls')
        fits(ui)
        selected_email = None
        for seed in (31, 7):
            visit(ui, f'{origin}/directory?page=1&seed={seed}')
            ui.wait(lambda o:'Page 1 of 4' in o['text'], 'source page')
            selected_email = selected_email or read(ui, "() => document.querySelector('[data-person-email]').textContent.trim()")
            read(ui, '() => {for(const el of document.querySelectorAll("[data-person-email]"))el.textContent=' + json.dumps(LONG_EMAIL) + ';return true;}')
            ui.screenshot(f'mobile-{width}-directory-{seed}.png')
            fits(ui)
        visit(ui, origin + '/chat?seed=31')
        ui.wait(lambda o:any(c['label']=='Username' for c in o['controls']), 'login form')
        fits(ui)
        login_chat(ui, origin)
        select_email(ui, selected_email)
        read(ui, '() => {const text=' + json.dumps(LONG_EMAIL * 3) + ''';
          document.querySelector('.conversation-header div>span').textContent=text;
          document.querySelector('.composer-bottom strong').textContent=text;
          const item=document.createElement('article');item.className='message incoming';
          const bubble=document.createElement('div');bubble.className='message-bubble';bubble.textContent=text;
          item.append(bubble);document.querySelector('.message-list').append(item);
          document.querySelector('[data-form=greeting-chat] textarea').value=text;return true;}''')
        ui.screenshot(f'mobile-{width}-long-chat.png')
        fits(ui)


def mock_visual_viewport(ui, *, height, top=0, left=0, width=None):
    values = json.dumps({'height': height, 'top': top, 'left': left, 'width': width})
    return read(ui, '() => {const v=' + values + ''';
      const vv=window.visualViewport;
      if(!vv)throw new Error('VisualViewport missing in test browser');
      for(const [key,value] of Object.entries({height:v.height,offsetTop:v.top,offsetLeft:v.left,width:v.width??innerWidth,pageTop:scrollY+v.top,pageLeft:scrollX+v.left,scale:1}))
        Object.defineProperty(vv,key,{configurable:true,get:()=>value});
      vv.dispatchEvent(new Event('resize'));vv.dispatchEvent(new Event('scroll'));
      window.dispatchEvent(new Event('resize'));return true;}''')


def visible_field_bounds(ui, selector):
    return read(ui, '() => {const el=document.querySelector(' + json.dumps(selector) + ''');
      const r=el.getBoundingClientRect(),v=window.visualViewport;
      const hit=document.elementFromPoint((r.left+r.right)/2,(r.top+r.bottom)/2);return {
        focused:document.activeElement===el,left:r.left,right:r.right,top:r.top,bottom:r.bottom,
        view:{left:v.offsetLeft,right:v.offsetLeft+v.width,top:v.offsetTop,bottom:v.offsetTop+v.height},
        font:parseFloat(getComputedStyle(el).fontSize),unoccluded:hit===el||el.contains(hit)};}''')


def assert_visible(field, *, require_font=True):
    view = field['view']
    assert field['left'] >= view['left'] - 1 and field['right'] <= view['right'] + 1, field
    assert field['top'] >= view['top'] - 1 and field['bottom'] <= view['bottom'] + 1, field
    if require_font:
        assert field['font'] >= 16, field
    assert field['unoccluded'], field


@pytest.mark.parametrize('width,height,keyboard_height,top', [(375, 667, 300, 0), (390, 844, 330, 80), (844, 390, 190, 0)])
def test_chat_input_and_send_stay_inside_keyboard_visual_viewport(tmp_path, width, height, keyboard_height, top):
    with workspace(tmp_path) as (_, ui, origin):
        resize(ui, width, height)
        visit(ui, origin + '/directory?page=1')
        ui.wait(lambda o:'Page 1 of 4' in o['text'], 'source page')
        email = read(ui, "() => document.querySelector('[data-person-email]').textContent.trim()")
        login_chat(ui, origin)
        select_email(ui, email)
        read(ui, '() => {const box=document.querySelector("[data-form=greeting-chat] textarea");box.value=' + json.dumps(LONG_EMAIL * 5) + ';box.dispatchEvent(new Event("input",{bubbles:true}));box.focus();return true;}')
        mock_visual_viewport(ui, height=keyboard_height, top=top, width=width)
        ui.wait(lambda _o: visible_field_bounds(ui, '[data-form=greeting-chat] textarea')['bottom'] <= top + keyboard_height + 1, 'composer above keyboard')
        field = visible_field_bounds(ui, '[data-form=greeting-chat] textarea')
        assert field['focused'], field
        assert_visible(field)
        assert_visible(visible_field_bounds(ui, '[data-form=greeting-chat] button[type=submit]'), require_font=False)
        fits(ui)
        viewport_image = f'mobile-{width}-keyboard-inset-emulated-viewport.png'
        result = ui.browser.call('browser_take_screenshot', {'filename': viewport_image, 'fullPage': False})
        assert not result['text'].startswith('TOOL ERROR'), result
        (tmp_path / f'mobile-{width}-keyboard-viewport-bounds.json').write_text(json.dumps({
            'textarea': visible_field_bounds(ui, '[data-form=greeting-chat] textarea'),
            'send': visible_field_bounds(ui, '[data-form=greeting-chat] button[type=submit]')}, indent=2), encoding='utf-8')
        ui.screenshot(f'mobile-{width}-keyboard-inset-emulated.png')
        mock_visual_viewport(ui, height=height, top=0, width=width)
        read(ui, "() => {document.activeElement.blur();return true;}")
        fits(ui)


def test_legacy_forms_catalog_and_contacts_reflow_without_horizontal_panels(tmp_path):
    with workspace(tmp_path, 'intake') as (_, ui, origin):
        resize(ui, 320, 568)
        visit(ui, origin + '/arena?seed=31')
        ui.wait(lambda o:any(c['label']=='Username' for c in o['controls']), 'legacy login')
        fits(ui)
        ui.do('type', 'Username', 'trainee@ledger.local')
        ui.do('type', 'Password', 'practice-local')
        ui.do('click', 'Sign in')
        ui.wait(lambda o:'Conversations' in o['text'], 'legacy workspace')
        fits(ui)
        for view, form in [('requests','request'), ('appointments','appointment'), ('catalog','catalog'), ('contacts','contacts')]:
            ui.browser.call('browser_click', {'target': f'[data-action=view][data-view={view}]'})
            ui.wait(lambda _o:read(ui, '() => !!document.querySelector(' + json.dumps(f'[data-form={form}]') + ')'), view)
            fits(ui)
        ui.screenshot('mobile-320-legacy-contacts.png')


def test_focused_login_input_remains_visible_when_keyboard_pans_viewport(tmp_path):
    with workspace(tmp_path) as (_, ui, origin):
        resize(ui, 390, 844)
        visit(ui, origin + '/chat')
        ui.wait(lambda o:any(c['label']=='Password' for c in o['controls']), 'login form')
        read(ui, "() => {document.querySelector('input[type=password]').focus();return true;}")
        mock_visual_viewport(ui, height=280, top=90, width=390)
        ui.wait(lambda _o: visible_field_bounds(ui, 'input[type=password]')['bottom'] <= 371, 'focused login above keyboard')
        field = visible_field_bounds(ui, 'input[type=password]')
        assert field['focused'], field
        assert_visible(field)
        fits(ui)


def test_existing_webkit_mobile_geometry_and_keyboard_inset(tmp_path):
    """Use the already-installed engine; never download a browser during tests."""
    executable = Path(os.environ.get('LOCALAPPDATA', '')) / 'ms-playwright' / 'webkit-2370' / 'Playwright.exe'
    if not executable.is_file() or not shutil.which('node'):
        pytest.skip('optional existing WebKit engine is not installed')
    server = create_server(port=0, data_dir=tmp_path / 'data')
    server.store.new_round({'kind': 'directory_greetings', 'difficulty': 'small', 'seed': 1103})
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {webkit} = require(process.argv[1]);
const geometry = __GEOMETRY__;
const origin = process.argv[3], output = process.argv[4], longEmail = process.argv[5];
function check(g) {
  assert(g.root <= g.width+1 && g.body <= g.width+1, JSON.stringify(g));
  assert.deepEqual(g.panels, [], JSON.stringify(g));
  assert.deepEqual(g.offscreen, [], JSON.stringify(g));
  for (const f of g.inputs) assert(f.font >= 16, JSON.stringify(f));
  for (const b of g.buttons) assert(b.width >= 43.5 && b.height >= 43.5, JSON.stringify(b));
}
(async () => {
  const browser = await webkit.launch({executablePath:process.argv[2],headless:true});
  try {
    const context = await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true,deviceScaleFactor:3});
    const page = await context.newPage();
    await page.goto(origin+'/');
    await page.waitForFunction(()=>document.body.textContent.includes('Start directory greeting round'));
    check(await page.evaluate(geometry));
    let email;
    for (const seed of [31,7]) {
      await page.goto(origin+'/directory?page=1&seed='+seed);
      await page.waitForSelector('[data-directory-entry]');
      email ||= await page.locator('[data-person-email]').first().textContent();
      await page.evaluate(text=>{for(const el of document.querySelectorAll('[data-person-email]'))el.textContent=text;},longEmail);
      check(await page.evaluate(geometry));
    }
    await page.screenshot({path:output+'/webkit-mobile-directory-viewport.png',fullPage:false});
    await page.goto(origin+'/chat?seed=31');
    await page.getByLabel('Username',{exact:true}).fill('trainee@ledger.local');
    await page.getByLabel('Password',{exact:true}).fill('practice-local');
    check(await page.evaluate(geometry));
    await page.getByRole('button',{name:'Sign in',exact:true}).click();
    await page.getByLabel('Search by email',{exact:true}).fill(email.trim());
    await page.getByRole('button',{name:'Find conversation',exact:true}).click();
    await page.getByRole('button',{name:'Open conversation for '+email.trim(),exact:true}).click();
    const textarea=page.locator('[data-form=greeting-chat] textarea');
    await textarea.fill(longEmail.repeat(5));
    await page.evaluate(()=>{
      const vv=visualViewport;
      for(const [key,value] of Object.entries({height:330,offsetTop:80,offsetLeft:0,width:390,pageTop:scrollY+80,pageLeft:scrollX,scale:1}))
        Object.defineProperty(vv,key,{configurable:true,get:()=>value});
      vv.dispatchEvent(new Event('resize'));vv.dispatchEvent(new Event('scroll'));
      window.dispatchEvent(new Event('resize'));
    });
    await page.waitForFunction(()=>{
      const e=document.querySelector('[data-form=greeting-chat] textarea'),r=e.getBoundingClientRect();
      return r.top>=visualViewport.offsetTop-1&&r.bottom<=visualViewport.offsetTop+visualViewport.height+1;
    });
    const bounds=await page.evaluate(()=>[document.querySelector('[data-form=greeting-chat] textarea'),document.querySelector('[data-form=greeting-chat] button[type=submit]')].map(el=>{
      const r=el.getBoundingClientRect(),v=visualViewport,hit=document.elementFromPoint((r.left+r.right)/2,(r.top+r.bottom)/2);
      return {tag:el.tagName,left:r.left,right:r.right,top:r.top,bottom:r.bottom,font:parseFloat(getComputedStyle(el).fontSize),focused:document.activeElement===el,unoccluded:hit===el||el.contains(hit),visibleTop:v.offsetTop,visibleBottom:v.offsetTop+v.height};
    }));
    assert(bounds[0].focused && bounds[0].font>=16,JSON.stringify(bounds));
    for(const r of bounds) assert(r.left>=-1&&r.right<=391&&r.top>=r.visibleTop-1&&r.bottom<=r.visibleBottom+1&&r.unoccluded,JSON.stringify(bounds));
    check(await page.evaluate(geometry));
    await page.screenshot({path:output+'/webkit-mobile-keyboard-inset-emulated-viewport.png',fullPage:false});
    const report={engine:'WebKit',version:await browser.version(),physical_iphone:false,keyboard:'emulated VisualViewport inset',bounds};
    fs.writeFileSync(output+'/webkit-mobile-report.json',JSON.stringify(report,null,2));
    console.log(JSON.stringify(report));
    await context.close();
  } finally {await browser.close();}
})().catch(error=>{console.error(error.stack);process.exitCode=1;});
""".replace('__GEOMETRY__', GEOMETRY)
    env = dict(os.environ)
    for key in ('NODE_OPTIONS', 'DEBUG', 'PWDEBUG'):
        env.pop(key, None)
    try:
        result = subprocess.run([shutil.which('node'), '-e', script,
                                 str(runtime_dir() / 'node_modules' / 'playwright-core'),
                                 str(executable), origin, str(tmp_path), LONG_EMAIL],
                                capture_output=True, text=True, encoding='utf-8',
                                env=env, timeout=90,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        assert result.returncode == 0, result.stdout + result.stderr
        report = json.loads(result.stdout)
        assert report['engine'] == 'WebKit' and not report['physical_iphone']
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        server.store.close()
