import pty, os, select, time, re

master_fd, slave_fd = pty.openpty()
pid = os.fork()
if pid == 0:
    os.setsid()
    os.dup2(slave_fd, 0); os.dup2(slave_fd, 1); os.dup2(slave_fd, 2)
    os.close(master_fd); os.close(slave_fd)
    os.execvp("claude", ["claude", "auth", "login"])
else:
    os.close(slave_fd)
    output = b""
    start = time.time()
    while time.time() - start < 20:
        r, _, _ = select.select([master_fd], [], [], 0.5)
        if r: output += os.read(master_fd, 8192)
        if b"oauth" in output: break
    text = output.decode(errors="replace")
    for part in text.split():
        clean = re.sub(r"\x1b\[[^m]*m|\[\?[0-9]+[hl]", "", part)
        if clean.startswith("https://claude.ai/"):
            print(f"URL:{clean}", flush=True)
            break
    print("WAITING_FOR_CODE", flush=True)
    code_path = "/home/utkarsh/auth-code-input.txt"
    while time.time() - start < 240:
        if os.path.exists(code_path):
            with open(code_path) as f: code = f.read().strip()
            os.remove(code_path)
            time.sleep(2)
            while True:
                r, _, _ = select.select([master_fd], [], [], 0.3)
                if r: os.read(master_fd, 8192)
                else: break
            for ch in code:
                os.write(master_fd, ch.encode())
                time.sleep(0.03)
            time.sleep(0.3)
            os.write(master_fd, b"\r")
            print(f"TYPED:{code[:20]}...", flush=True)
            time.sleep(20)
            result = b""
            while True:
                r, _, _ = select.select([master_fd], [], [], 1)
                if r:
                    try: result += os.read(master_fd, 8192)
                    except: break
                else: break
            clean_r = re.sub(r"\x1b\[[^\x1b]*[a-zA-Z]", "", result.decode(errors="replace"))
            print(f"RESULT:{clean_r[-400:]}", flush=True)
            break
        time.sleep(1)
    os.close(master_fd)
    try: os.kill(pid, 9); os.waitpid(pid, 0)
    except: pass
    print("DONE", flush=True)
