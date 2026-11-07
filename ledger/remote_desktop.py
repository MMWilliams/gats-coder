"""Windows desktop adapter. Input is bound to a fresh observed foreground window."""
from __future__ import annotations
import base64
import ctypes
from ctypes import wintypes
import io
import hashlib
import time
import uuid

class WindowsDesktop:
    def __init__(self):
        self.user = ctypes.windll.user32
        self.user.GetForegroundWindow.restype = wintypes.HWND
        self.user.OpenInputDesktop.restype = wintypes.HANDLE
        self.observation = None

    def binding(self):
        class GUIInfo(ctypes.Structure):
            _fields_=[('cbSize',wintypes.DWORD),('flags',wintypes.DWORD),
                ('hwndActive',wintypes.HWND),('hwndFocus',wintypes.HWND),
                ('hwndCapture',wintypes.HWND),('hwndMenuOwner',wintypes.HWND),
                ('hwndMoveSize',wintypes.HWND),('hwndCaret',wintypes.HWND),('rcCaret',wintypes.RECT)]
        info=GUIInfo();info.cbSize=ctypes.sizeof(info)
        if not self.user.GetGUIThreadInfo(0,ctypes.byref(info)):
            raise RuntimeError('Cannot bind the current input focus')
        hwnd=self.user.GetForegroundWindow();rect=wintypes.RECT()
        self.user.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
        if not self.user.GetWindowRect(hwnd,ctypes.byref(rect)):
            raise RuntimeError('Cannot bind current window geometry')
        return (hwnd,info.hwndFocus,info.hwndActive,rect.left,rect.top,rect.right,rect.bottom)

    def fingerprint(self):
        from PIL import ImageGrab
        return hashlib.sha256(ImageGrab.grab(all_screens=False).tobytes()).hexdigest()

    def unlocked(self):
        handle = self.user.OpenInputDesktop(0, False, 0x0001)
        if not handle: return False
        try:
            name = ctypes.create_unicode_buffer(256); needed = wintypes.DWORD()
            self.user.GetUserObjectInformationW.argtypes = [wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
            return bool(self.user.GetUserObjectInformationW(handle,2,name,512,ctypes.byref(needed))) and name.value == 'Default'
        finally:
            self.user.CloseDesktop.argtypes=[wintypes.HANDLE]
            self.user.CloseDesktop(handle)

    def observe(self):
        if not self.unlocked(): raise RuntimeError('Desktop is locked or on a secure screen; unlock locally to continue.')
        from PIL import ImageGrab
        self.user.SetProcessDPIAware()
        hwnd = self.user.GetForegroundWindow()
        title = ctypes.create_unicode_buffer(512)
        self.user.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
        self.user.GetWindowTextW(hwnd,title,512)
        shot = ImageGrab.grab(all_screens=False)
        fingerprint=hashlib.sha256(shot.tobytes()).hexdigest()
        binding=self.binding()
        original = shot.size
        shot.thumbnail((640,400))
        stream=io.BytesIO(); shot.convert('RGB').save(stream,format='JPEG',quality=55)
        # The provider's conservative image accounting includes base64 bytes.
        # Reduce the actual observed bitmap instead of pretending its cost is zero.
        while stream.tell()>20000 and shot.width>320:
            shot.thumbnail((int(shot.width*.8),int(shot.height*.8)))
            stream=io.BytesIO();shot.convert('RGB').save(stream,format='JPEG',quality=45)
        self.observation = dict(id=str(uuid.uuid4()),time=time.monotonic(),hwnd=hwnd,
                                original=original,size=shot.size,binding=binding,fingerprint=fingerprint)
        return dict(type='screenshot',data='data:image/jpeg;base64,'+base64.b64encode(stream.getvalue()).decode(),
                    observation_id=self.observation['id'],width=shot.width,height=shot.height,title=title.value)

    def validate(self, observation_id):
        item=self.observation
        if not self.unlocked() or not item or item['id'] != observation_id or time.monotonic()-item['time'] > 120:
            raise RuntimeError('Observation expired. Observe the desktop again before requesting input.')
        if self.user.GetForegroundWindow() != item['hwnd']:
            raise RuntimeError('Foreground window changed. Observe again before requesting input.')
        if self.binding()!=item['binding']:
            raise RuntimeError('Input focus or window geometry changed. Observe and approve again.')
        if self.fingerprint()!=item['fingerprint']:
            raise RuntimeError('Desktop pixels changed during approval. Observe and approve the updated target.')
        return item

    def act(self, name, args):
        item=self.validate(args['observation_id'])
        if name == 'desktop_click':
            x,y=args['x'],args['y']; w,h=item['size']
            if type(x) is not int or type(y) is not int or not (0<=x<w and 0<=y<h):
                raise ValueError('Click is outside the observed screenshot')
            self.user.SetCursorPos(round(x*item['original'][0]/w),round(y*item['original'][1]/h))
            self.user.mouse_event(2,0,0,0,0); self.user.mouse_event(4,0,0,0,0)
        elif name == 'desktop_type':
            text=args['text']
            if not isinstance(text,str) or len(text)>4000: raise ValueError('Text exceeds input bound')
            class Mouse(ctypes.Structure):
                _fields_=[('dx',wintypes.LONG),('dy',wintypes.LONG),('mouseData',wintypes.DWORD),('flags',wintypes.DWORD),('time',wintypes.DWORD),('extra',ctypes.c_size_t)]
            class Key(ctypes.Structure):
                _fields_=[('vk',wintypes.WORD),('scan',wintypes.WORD),('flags',wintypes.DWORD),('time',wintypes.DWORD),('extra',ctypes.c_size_t)]
            class Union(ctypes.Union): _fields_=[('mi',Mouse),('ki',Key)]
            class Input(ctypes.Structure): _fields_=[('type',wintypes.DWORD),('u',Union)]
            units=text.encode('utf-16-le')
            for i in range(0,len(units),2):
                if not self.unlocked() or self.binding()!=item['binding']:
                    raise RuntimeError('Input focus changed while typing; remaining text was not entered.')
                code=int.from_bytes(units[i:i+2],'little')
                events=(Input*2)(Input(1,Union(ki=Key(0,code,4,0,0))),Input(1,Union(ki=Key(0,code,6,0,0))))
                if self.user.SendInput(2,events,ctypes.sizeof(Input)) != 2: raise RuntimeError('Windows rejected keyboard input')
        elif name == 'desktop_key':
            keys={'ENTER':13,'TAB':9,'ESC':27,'BACKSPACE':8,'DELETE':46,'UP':38,'DOWN':40,'LEFT':37,'RIGHT':39,'CTRL':17,'ALT':18,'SHIFT':16}
            keys.update({chr(i):i for i in range(65,91)})
            names=args['key'].upper().split('+')
            if not 1<=len(names)<=3 or any(k not in keys for k in names) or set(names)=={'CTRL','ALT','DELETE'}:
                raise ValueError('Unsupported key combination')
            for key in names:self.user.keybd_event(keys[key],0,0,0)
            for key in reversed(names):self.user.keybd_event(keys[key],0,2,0)
        else: raise ValueError('Unknown desktop action')
        self.observation=None
        return {'action':name,'input_sent':True,'verified_outcome':False}
