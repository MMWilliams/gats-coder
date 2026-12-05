"""Owned harmless native GUI fixture. Stdio commands never name outside windows."""
import ctypes
from ctypes import wintypes
import json
import queue
import sys
import threading
import tkinter as tk

ctypes.windll.user32.SetProcessDPIAware()
ctypes.windll.user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
ctypes.windll.user32.GetAncestor.restype = wintypes.HWND
ctypes.windll.user32.SetForegroundWindow.argtypes = [wintypes.HWND]
root = tk.Tk()
root.title('Ledger controlled input acceptance fixture')
root.geometry('660x380+80+80')
root.configure(bg='#e8edf2')
root.update_idletasks()
user=ctypes.windll.user32
user.CreateWindowExW.argtypes=[wintypes.DWORD,wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.DWORD,
    ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.HWND,wintypes.HMENU,wintypes.HINSTANCE,ctypes.c_void_p]
user.CreateWindowExW.restype=wintypes.HWND
user.SetFocus.argtypes=[wintypes.HWND]
user.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
user.SetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPCWSTR]
user.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]


class NativeEntry:
    def __init__(self,y):
        self.hwnd=user.CreateWindowExW(0,'EDIT','',0x50010080|0x00800000,
                                      30,y,570,44,root.winfo_id(),None,None,None)
        if not self.hwnd:raise RuntimeError('Could not create owned native EDIT fixture')
    def get(self):
        value=ctypes.create_unicode_buffer(4096)
        user.GetWindowTextW(self.hwnd,value,4096)
        return value.value
    def delete(self,*args):user.SetWindowTextW(self.hwnd,'')
    def focus_force(self):user.SetFocus(self.hwnd)
    def rect(self):
        r=wintypes.RECT();user.GetWindowRect(self.hwnd,ctypes.byref(r))
        return [r.left,r.top,r.right-r.left,r.bottom-r.top]


entry = NativeEntry(50)
button = tk.Button(root, text='Harmless counter', font=('Arial', 14))
button.place(x=30, y=130, width=240, height=56)
other = NativeEntry(230)
clock = tk.Label(root, bg='#e8edf2', text='Animation', font=('Arial', 12))
clock.place(x=360, y=140, width=230, height=36)
events = {'clicks': 0, 'returns': 0, 'ticks': 0}
button.configure(command=lambda: events.update(clicks=events['clicks']+1))
proc_type=ctypes.WINFUNCTYPE(ctypes.c_ssize_t,wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
user.SetWindowLongPtrW.argtypes=[wintypes.HWND,ctypes.c_int,ctypes.c_void_p]
user.SetWindowLongPtrW.restype=ctypes.c_void_p
user.CallWindowProcW.argtypes=[ctypes.c_void_p,wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
user.CallWindowProcW.restype=ctypes.c_ssize_t
@proc_type
def entry_proc(hwnd,message,wparam,lparam):
    if message==0x100 and wparam==13:events['returns']+=1
    return user.CallWindowProcW(old_entry_proc,hwnd,message,wparam,lparam)
old_entry_proc=user.SetWindowLongPtrW(entry.hwnd,-4,entry_proc)
commands = queue.Queue()


def reader():
    for line in sys.stdin:
        commands.put(json.loads(line))


def state():
    root.update_idletasks()
    return dict(hwnd=ctypes.windll.user32.GetAncestor(root.winfo_id(), 2),
                text=entry.get(), other_text=other.get(), **events,
                button=[button.winfo_rootx(), button.winfo_rooty(), button.winfo_width(), button.winfo_height()],
                entry=entry.rect())


def focus(widget):
    root.attributes('-topmost', True)
    root.lift()
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    current_thread = ctypes.windll.kernel32.GetCurrentThreadId()
    foreground_thread = user.GetWindowThreadProcessId(user.GetForegroundWindow(), None)
    attached = foreground_thread != current_thread and user.AttachThreadInput(current_thread, foreground_thread, True)
    try:
        user.SetForegroundWindow(user.GetAncestor(root.winfo_id(), 2))
        widget.focus_force()
    finally:
        if attached: user.AttachThreadInput(current_thread, foreground_thread, False)
    root.after(60, lambda: root.attributes('-topmost', False))


def tick():
    events['ticks'] += 1
    clock.configure(text=f'Unrelated animation {events["ticks"]}')
    root.after(80, tick)


def dispatch():
    try:
        while True:
            command = commands.get_nowait()
            action = command['action']
            if action == 'focus': focus(entry)
            elif action == 'other_focus': focus(other)
            elif action == 'change_button': button.configure(text='Changed action target')
            elif action == 'move_button': button.place(x=290,y=130,width=240,height=56)
            elif action == 'move': root.geometry('660x380+160+130')
            elif action == 'reset':
                entry.delete(0, 'end'); other.delete(0, 'end')
                button.configure(text='Harmless counter')
                root.geometry('660x380+80+80'); focus(entry)
            elif action == 'close': root.destroy(); return
            elif action != 'state': raise ValueError('Unknown fixture command')
            root.after(90, lambda: print(json.dumps(state()), flush=True))
    except queue.Empty:
        pass
    root.after(10, dispatch)


threading.Thread(target=reader, daemon=True).start()
root.after(100, lambda: focus(entry))
root.after(250, lambda: print(json.dumps(state()), flush=True))
root.after(10, dispatch)
root.after(200, tick)
root.mainloop()
