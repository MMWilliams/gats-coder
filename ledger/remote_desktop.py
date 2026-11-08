"""Windows desktop adapter. Input is bound to a fresh observed foreground window."""
from __future__ import annotations
import base64
import ctypes
from ctypes import wintypes
import io
import hashlib
import time
import uuid

class StaleDesktopObservation(RuntimeError):
    """A bound target's pixels changed before input; a new observation is required."""

class _Mouse(ctypes.Structure):
    _fields_=[('dx',wintypes.LONG),('dy',wintypes.LONG),('mouseData',wintypes.DWORD),
              ('flags',wintypes.DWORD),('time',wintypes.DWORD),('extra',ctypes.c_size_t)]
class _Key(ctypes.Structure):
    _fields_=[('vk',wintypes.WORD),('scan',wintypes.WORD),('flags',wintypes.DWORD),
              ('time',wintypes.DWORD),('extra',ctypes.c_size_t)]
class _Union(ctypes.Union):_fields_=[('mi',_Mouse),('ki',_Key)]
class _Input(ctypes.Structure):_fields_=[('type',wintypes.DWORD),('u',_Union)]

class WindowsDesktop:
    def __init__(self):
        self.user = ctypes.windll.user32
        self.user.GetForegroundWindow.restype = wintypes.HWND
        self.user.OpenInputDesktop.restype = wintypes.HANDLE
        self.user.GetWindowRect.argtypes = [wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
        self.user.GetClassNameW.argtypes = [wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
        self.user.WindowFromPoint.argtypes = [wintypes.POINT]
        self.user.WindowFromPoint.restype = wintypes.HWND
        self.user.GetAncestor.argtypes = [wintypes.HWND,wintypes.UINT]
        self.user.GetAncestor.restype = wintypes.HWND
        self.user.GetWindowThreadProcessId.argtypes = [wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
        self.user.ClientToScreen.argtypes = [wintypes.HWND,ctypes.POINTER(wintypes.POINT)]
        for name in ('IsWindowVisible','IsWindowEnabled'):
            getattr(self.user,name).argtypes = [wintypes.HWND]
        self.observation = None

    def gui_info(self):
        class GUIInfo(ctypes.Structure):
            _fields_=[('cbSize',wintypes.DWORD),('flags',wintypes.DWORD),
                ('hwndActive',wintypes.HWND),('hwndFocus',wintypes.HWND),
                ('hwndCapture',wintypes.HWND),('hwndMenuOwner',wintypes.HWND),
                ('hwndMoveSize',wintypes.HWND),('hwndCaret',wintypes.HWND),('rcCaret',wintypes.RECT)]
        info=GUIInfo();info.cbSize=ctypes.sizeof(info)
        if not self.user.GetGUIThreadInfo(0,ctypes.byref(info)):
            raise RuntimeError('Cannot bind the current input focus')
        return info

    def binding(self):
        info=self.gui_info()
        hwnd=self.user.GetForegroundWindow();rect=wintypes.RECT()
        self.user.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
        if not self.user.GetWindowRect(hwnd,ctypes.byref(rect)):
            raise RuntimeError('Cannot bind current window geometry')
        return (hwnd,info.hwndFocus,info.hwndActive,rect.left,rect.top,rect.right,rect.bottom)

    def control(self, hwnd):
        rect=wintypes.RECT(); name=ctypes.create_unicode_buffer(256); pid=wintypes.DWORD()
        if not hwnd or not self.user.GetWindowRect(hwnd,ctypes.byref(rect)):
            raise RuntimeError('Observed native control no longer exists')
        self.user.GetClassNameW(hwnd,name,256)
        self.user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
        return (hwnd,(rect.left,rect.top,rect.right,rect.bottom),name.value,
                bool(self.user.IsWindowVisible(hwnd)),bool(self.user.IsWindowEnabled(hwnd)),pid.value)

    def caret(self):
        info=self.gui_info()
        if not info.hwndCaret:return None
        point=wintypes.POINT(info.rcCaret.left,info.rcCaret.top)
        if not self.user.ClientToScreen(info.hwndCaret,ctypes.byref(point)):
            raise RuntimeError('Cannot bind the text insertion point')
        return (info.hwndCaret,(point.x,point.y,point.x+max(1,info.rcCaret.right-info.rcCaret.left),
                               point.y+max(1,info.rcCaret.bottom-info.rcCaret.top)))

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
        binding=self.binding()
        controls={hwnd:self.control(hwnd)}
        callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        def collect(child, unused):
            if len(controls)>=2048:return False
            try:
                value=self.control(child)
                if value[3]:controls[child]=value
            except RuntimeError:pass
            return True
        callback=callback_type(collect)
        self.user.EnumChildWindows.argtypes=[wintypes.HWND,callback_type,wintypes.LPARAM]
        self.user.EnumChildWindows(hwnd,callback,0)
        shot = ImageGrab.grab(all_screens=False)
        frame=shot.copy();caret=self.caret()
        if self.binding()!=binding:raise RuntimeError('Input focus changed while observing; observe again.')
        original = shot.size
        shot.thumbnail((640,400))
        stream=io.BytesIO(); shot.convert('RGB').save(stream,format='JPEG',quality=55)
        # The provider's conservative image accounting includes base64 bytes.
        # Reduce the actual observed bitmap instead of pretending its cost is zero.
        while stream.tell()>20000 and shot.width>320:
            shot.thumbnail((int(shot.width*.8),int(shot.height*.8)))
            stream=io.BytesIO();shot.convert('RGB').save(stream,format='JPEG',quality=45)
        self.observation = dict(id=str(uuid.uuid4()),time=time.monotonic(),hwnd=hwnd,
                                original=original,size=shot.size,binding=binding,frame=frame,controls=controls,caret=caret)
        return dict(type='screenshot',data='data:image/jpeg;base64,'+base64.b64encode(stream.getvalue()).decode(),
                    observation_id=self.observation['id'],width=shot.width,height=shot.height,title=title.value)

    def target(self,item,action,args):
        if action=='desktop_click':
            x,y=args['x'],args['y'];w,h=item['size']
            if type(x) is not int or type(y) is not int or not (0<=x<w and 0<=y<h):
                raise ValueError('Click is outside the observed screenshot')
            point=(round(x*item['original'][0]/w),round(y*item['original'][1]/h))
            hwnd=self.user.WindowFromPoint(wintypes.POINT(*point))
        else:hwnd=item['binding'][1];point=None
        known=item['controls'].get(hwnd)
        if not known or not known[3] or not known[4] or self.control(hwnd)!=known:
            raise RuntimeError('Target control changed, is disabled, or was not observed. Observe again.')
        if self.user.GetAncestor(hwnd,2)!=item['hwnd']:
            raise RuntimeError('Input target is outside the observed foreground window.')
        left,top,right,bottom=known[1]
        if point and (right-left>400 or bottom-top>160):
            x,y=point
            left,top,right,bottom=max(left,x-80),max(top,y-48),min(right,x+80),min(bottom,y+48)
        rect=(max(0,left),max(0,top),min(item['original'][0],right),min(item['original'][1],bottom))
        if rect[2]<=rect[0] or rect[3]<=rect[1]:raise RuntimeError('Target is outside the captured primary display.')
        caret=item.get('caret') if not point else None
        if not point and self.caret()!=caret:
            raise RuntimeError('Text insertion position changed. Observe and approve again.')
        return rect,caret,point

    @staticmethod
    def target_pixels(frame,rect,caret):
        from PIL import ImageDraw
        crop=frame.crop(rect)
        if caret:
            left,top,right,bottom=caret[1]
            # Exclude only the native caret. All other target pixels must match.
            ImageDraw.Draw(crop).rectangle((left-rect[0],top-rect[1],right-rect[0]-1,bottom-rect[1]-1),fill=0)
        return crop.tobytes()

    def validate(self, observation_id, action=None, args=None):
        item=self.observation
        if not self.unlocked() or not item or item['id'] != observation_id or time.monotonic()-item['time'] > 120:
            raise RuntimeError('Observation expired. Observe the desktop again before requesting input.')
        if self.user.GetForegroundWindow() != item['hwnd']:
            raise RuntimeError('Foreground window changed. Observe again before requesting input.')
        if self.binding()!=item['binding']:
            raise RuntimeError('Input focus or window geometry changed. Observe and approve again.')
        if action is not None:
            from PIL import ImageGrab
            rect,caret,_=self.target(item,action,args or {})
            current=ImageGrab.grab(all_screens=False)
            if current.size!=item['original']:
                raise RuntimeError('Captured display dimensions changed. Observe and approve again.')
            if self.target_pixels(current,rect,caret)!=self.target_pixels(item['frame'],rect,caret):
                raise StaleDesktopObservation('Target pixels changed during approval. Observe and approve the updated control.')
        return item

    def act(self, name, args):
        if name not in {'desktop_click','desktop_type','desktop_key'}:raise ValueError('Unknown desktop action')
        item=self.validate(args['observation_id'],name,args)
        try:self._perform(item,name,args)
        finally:self.observation=None
        return {'action':name,'input_sent':True,'verified_outcome':False}

    def _send(self,events):
        data=(_Input*len(events))(*events)
        if self.user.SendInput(len(events),data,ctypes.sizeof(_Input))!=len(events):
            raise RuntimeError('Windows rejected all or part of the input; inspect the outcome before retrying.')

    def _send_unicode_unit(self,code):
        self._send([_Input(1,_Union(ki=_Key(0,code,4,0,0))),_Input(1,_Union(ki=_Key(0,code,6,0,0)))])

    def _focus_unchanged(self,item):
        if not self.unlocked() or self.binding()!=item['binding']:
            raise RuntimeError('Input focus changed while typing; remaining text was not entered.')

    def _perform(self,item,name,args):
        if name == 'desktop_click':
            x,y=args['x'],args['y']; w,h=item['size']
            if type(x) is not int or type(y) is not int or not (0<=x<w and 0<=y<h):
                raise ValueError('Click is outside the observed screenshot')
            self.user.SetCursorPos(round(x*item['original'][0]/w),round(y*item['original'][1]/h))
            self._focus_unchanged(item)
            self.target(item,name,args)
            self._send([_Input(0,_Union(mi=_Mouse(0,0,0,2,0,0))),_Input(0,_Union(mi=_Mouse(0,0,0,4,0,0)))])
        elif name == 'desktop_type':
            text=args['text']
            if not isinstance(text,str) or len(text)>4000: raise ValueError('Text exceeds input bound')
            units=text.encode('utf-16-le')
            for i in range(0,len(units),2):
                self._focus_unchanged(item)
                code=int.from_bytes(units[i:i+2],'little')
                self._send_unicode_unit(code)
        elif name == 'desktop_key':
            keys={'ENTER':13,'TAB':9,'ESC':27,'BACKSPACE':8,'DELETE':46,'UP':38,'DOWN':40,'LEFT':37,'RIGHT':39,'CTRL':17,'ALT':18,'SHIFT':16}
            keys.update({chr(i):i for i in range(65,91)})
            names=args['key'].upper().split('+')
            if not 1<=len(names)<=3 or len(set(names))!=len(names) or any(k not in keys for k in names) or set(names)=={'CTRL','ALT','DELETE'}:
                raise ValueError('Unsupported key combination')
            pressed=[]
            try:
                for key in names:
                    self._focus_unchanged(item)
                    self._send([_Input(1,_Union(ki=_Key(keys[key],0,0,0,0)))])
                    pressed.append(key)
            finally:
                for key in reversed(pressed):self._send([_Input(1,_Union(ki=_Key(keys[key],0,2,0,0)))])
        else: raise ValueError('Unknown desktop action')
