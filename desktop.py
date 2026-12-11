"""Local desktop launcher. Opens official Zalo Web in separate Chrome profiles."""
import os,sys,shutil,subprocess,webbrowser,re
from pathlib import Path
import tkinter as tk
from tkinter import messagebox,simpledialog
ROOT=Path.home()/".chatnoibo"/"zalo-profiles"
ROOT.mkdir(parents=True,exist_ok=True)
def chrome():
    candidates=[shutil.which("google-chrome"),shutil.which("chrome")]
    if sys.platform=="darwin": candidates+=["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    elif os.name=="nt":
        candidates += [str(Path(os.environ.get(k,""))/"Google/Chrome/Application/chrome.exe") for k in ("LOCALAPPDATA","PROGRAMFILES","PROGRAMFILES(X86)") if os.environ.get(k)]
    return next((x for x in candidates if x and Path(x).is_file()),None)
def open_profile(name):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}",name): raise ValueError("Tên hồ sơ chỉ gồm chữ Latin, số, _ và -")
    exe=chrome()
    if not exe: raise ValueError("Cần cài Google Chrome chính thức")
    profile=ROOT/name;profile.mkdir(exist_ok=True)
    subprocess.Popen([exe,"--user-data-dir="+str(profile),"--new-window","https://chat.zalo.me/"])
def guarded(fn):
    try: fn()
    except Exception as e: messagebox.showerror("Chat Nội Bộ",str(e))
def reload():
    listing.delete(0,tk.END)
    for p in sorted(ROOT.iterdir()):
        if p.is_dir() and re.fullmatch(r"[A-Za-z0-9_-]{1,40}",p.name): listing.insert(tk.END,p.name)
def add():
    name=simpledialog.askstring("Zalo","Tên hồ sơ (vd: cong-viec)")
    if name: open_profile(name);reload()
def selected():
    sel=listing.curselection()
    if sel: open_profile(listing.get(sel[0]))
root=tk.Tk();root.title("Chat Nội Bộ — Long Ngo");root.geometry("550x420")
tk.Label(root,text="CHAT NỘI BỘ",font=("Arial",18,"bold")).pack(pady=12)
url=tk.Entry(root,width=55);url.insert(0,os.environ.get("CHAT_URL","http://127.0.0.1:8765"));url.pack()
def open_chat():
    from urllib.parse import urlsplit
    p=urlsplit(url.get())
    if p.scheme not in ("http","https") or not p.hostname: raise ValueError("URL không hợp lệ")
    if p.scheme=="http" and p.hostname not in ("localhost","127.0.0.1","::1"): raise ValueError("LAN yêu cầu HTTPS")
    webbrowser.open(url.get())
tk.Button(root,text="Mở Dashboard / Chat",command=lambda:guarded(open_chat)).pack(pady=8)
tk.Label(root,text="Hồ sơ Zalo Web độc lập (Chrome chính thức)").pack()
listing=tk.Listbox(root);listing.pack(fill="both",expand=True,padx=20)
tk.Button(root,text="Thêm tài khoản Zalo",command=lambda:guarded(add)).pack(side="left",padx=20,pady=12)
tk.Button(root,text="Mở tài khoản đã chọn",command=lambda:guarded(selected)).pack(side="right",padx=20,pady=12)
reload();root.mainloop()
