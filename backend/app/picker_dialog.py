"""Desktop dialog helper. Only the selected path crosses the process boundary."""

import json
import sys
from tkinter import Tk, filedialog


def choose(workspace: str, source_type: str) -> str:
    root = Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
        if source_type == "local_file":
            return filedialog.askopenfilename(
                parent=root, initialdir=workspace, title="Choose a Python file in your workspace",
                filetypes=[("Python files", "*.py")],
            )
        return filedialog.askdirectory(
            parent=root, initialdir=workspace, title="Choose a folder in your workspace",
            mustexist=True,
        )
    finally:
        root.destroy()


if __name__ == "__main__":
    print(json.dumps(choose(sys.argv[1], sys.argv[2]) or ""))
