"""Code Runner: write and run Python, JavaScript, HTML and CSS.
Needs only Python 3. Node.js is optional (without it, JavaScript runs in the browser).
"""
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, scrolledtext, ttk

EXAMPLES = {
    "Python": 'name = input()\nprint("Hello", name)\n',
    "JavaScript": 'console.log("Hello from JavaScript");\n',
    "HTML": '<h1>Hello</h1>\n<button onclick="alert(\'It works!\')">Click me</button>\n',
    "CSS": 'body { font-family: sans-serif; background: #222; color: #eee; }\nbutton { padding: 10px 20px; }\n',
}
EXTENSIONS = {".py": "Python", ".js": "JavaScript", ".html": "HTML", ".htm": "HTML", ".css": "CSS"}

WORK = Path(tempfile.mkdtemp(prefix="code_runner_"))


class Runner:
    def __init__(self, root):
        self.root = root
        self.proc = None
        self.output_queue = queue.Queue(maxsize=1000)
        self.current = "Python"
        self.buffers = dict(EXAMPLES)
        root.title("Code Runner")
        root.geometry("850x650")

        bar = ttk.Frame(root, padding=5)
        bar.pack(fill="x")
        self.lang = ttk.Combobox(bar, values=list(EXAMPLES), state="readonly", width=12)
        self.lang.set(self.current)
        self.lang.pack(side="left")
        self.lang.bind("<<ComboboxSelected>>", lambda e: self.switch(self.lang.get()))
        for text, command in [("Run (F5)", self.run), ("Stop", self.stop),
                              ("Open", self.open_file), ("Save", self.save_file)]:
            ttk.Button(bar, text=text, command=command).pack(side="left", padx=3)

        self.editor = scrolledtext.ScrolledText(root, font=("Consolas", 12), undo=True, height=18)
        self.editor.pack(fill="both", expand=True, padx=5)
        self.editor.insert("1.0", self.buffers[self.current])

        ttk.Label(root, text="Input for the program (one line per input):").pack(anchor="w", padx=5)
        self.stdin = tk.Text(root, height=2, font=("Consolas", 11))
        self.stdin.pack(fill="x", padx=5)

        ttk.Label(root, text="Output:").pack(anchor="w", padx=5)
        self.output = scrolledtext.ScrolledText(root, font=("Consolas", 11), height=10,
                                                bg="#111", fg="#ddd")
        self.output.pack(fill="both", expand=True, padx=5, pady=(0, 5))

        root.bind("<F5>", lambda e: self.run())
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.poll()

    def code(self):
        return self.editor.get("1.0", "end-1c")

    def switch(self, language):
        self.buffers[self.current] = self.code()
        self.current = language
        self.lang.set(language)
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", self.buffers[language])

    def log(self, text):
        self.output.insert("end", text)
        self.output.see("end")

    def run(self):
        self.stop()
        self.output_queue = queue.Queue(maxsize=1000)
        self.output.delete("1.0", "end")
        code = self.code()

        if self.current == "Python":
            self.start_process([sys.executable, "-u"], "script.py", code)
        elif self.current == "JavaScript":
            node = shutil.which("node")
            if node:
                self.start_process([node], "script.js", code)
            else:
                self.open_in_browser(self.js_page(code))
        elif self.current == "HTML":
            # CSS from the CSS tab is applied to the HTML too
            css = self.buffers["CSS"]
            self.open_in_browser(f'<meta charset="utf-8">\n<style>{css}</style>\n{code}')
        else:  # CSS: preview it on the HTML from the HTML tab
            html = self.buffers["HTML"]
            self.open_in_browser(f'<meta charset="utf-8">\n<style>{code}</style>\n{html}')

    def start_process(self, command, filename, code):
        path = WORK / filename
        path.write_text(code, encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        self.proc = subprocess.Popen(
            command + [str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env)
        data = self.stdin.get("1.0", "end-1c") + "\n"
        threading.Thread(target=self.feed, args=(self.proc, data), daemon=True).start()
        threading.Thread(target=self.read, args=(self.proc, self.output_queue), daemon=True).start()

    @staticmethod
    def feed(proc, data):
        try:
            proc.stdin.write(data)
            proc.stdin.close()
        except OSError:
            pass  # program ended before reading its input

    @staticmethod
    def read(proc, out):
        for line in proc.stdout:
            out.put(line)
        out.put(f"\n[finished with exit code {proc.wait()}]\n")

    def poll(self):
        # limited per round, so endless printing does not freeze the window
        for _ in range(200):
            try:
                self.log(self.output_queue.get_nowait())
            except queue.Empty:
                break
        self.root.after(50, self.poll)

    def js_page(self, code):
        safe = code.replace("</script", "<\\/script")
        return f"""<meta charset="utf-8">
<pre id="out"></pre>
<script>
const show = (...a) => document.getElementById("out").textContent +=
    a.map(x => typeof x === "object" ? JSON.stringify(x) : String(x)).join(" ") + "\\n";
console.log = console.warn = console.error = show;
window.onerror = message => show(message);
</script>
<script>
{safe}
</script>"""

    def open_in_browser(self, page):
        path = WORK / "preview.html"
        path.write_text(page, encoding="utf-8")
        webbrowser.open(path.as_uri())
        self.log("Opened in your web browser.\n")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.log("\n[stopped]\n")
        self.proc = None

    def open_file(self):
        name = filedialog.askopenfilename(filetypes=[("Code", "*.py *.js *.html *.htm *.css")])
        if not name:
            return
        language = EXTENSIONS.get(Path(name).suffix.lower(), self.current)
        text = Path(name).read_text(encoding="utf-8", errors="replace")
        self.switch(language)
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text)

    def save_file(self):
        ext = {"Python": ".py", "JavaScript": ".js", "HTML": ".html", "CSS": ".css"}[self.current]
        name = filedialog.asksaveasfilename(defaultextension=ext)
        if name:
            Path(name).write_text(self.code(), encoding="utf-8")

    def close(self):
        self.stop()
        shutil.rmtree(WORK, ignore_errors=True)
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Runner(window)
    window.mainloop()
