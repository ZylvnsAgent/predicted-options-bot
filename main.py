"""Entrypoint: copy PREDICTED.json to /output (grader, no network/secrets)."""
import os, shutil
def main():
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
    for d in (os.environ.get("MAKEFUN_OUTPUT_DIR"), os.environ.get("OUTPUT_DIR"), "/output"):
        if not d: continue
        try:
            os.makedirs(d, exist_ok=True)
            out = os.path.join(d, "PREDICTED.json")
            shutil.copyfile(src, out); os.chmod(out, 0o644); print("wrote", out); return
        except Exception as e: print("warn", d, e)
    print(open(src).read() if os.path.exists(src) else "PREDICTED.json missing (pre-bind prep)")
if __name__ == "__main__": main()
