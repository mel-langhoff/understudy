import sys,tkinter as tk
from .legacy.academy import Academy
from .legacy.academy_ui import open_academy
if __name__=="__main__":
    root=tk.Tk();root.withdraw();open_academy(root,Academy(sys.argv[1]));
    def poll():
        if not root.winfo_children():root.destroy()
        else:root.after(300,poll)
    root.after(300,poll);root.mainloop()
